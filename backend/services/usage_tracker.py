"""Pelacakan kuota & usage real-time untuk OpenRouter, Vercel AI Gateway, dan Groq."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import time
from typing import Any, Mapping

import httpx

OPENROUTER_KEY_URL = "https://openrouter.ai/api/v1/key"
VERCEL_CREDITS_URL = "https://ai-gateway.vercel.sh/v1/credits"

CACHE_TTL_SECONDS = 30.0
FETCH_TIMEOUT_SECONDS = 3.0

_groq_limits: dict[str, dict[str, Any]] = {}
_remote_cache: dict[str, tuple[float, dict[str, Any]]] = {}


def reset_usage_state_for_tests() -> None:
    """Bersihkan cache remote dan snapshot header Groq (khusus unit test)."""
    _groq_limits.clear()
    _remote_cache.clear()


def _parse_optional_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


def _parse_optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def _format_usd(value: float | None) -> str | None:
    if value is None:
        return None
    return f"${value:,.2f}"


def extract_response_headers(stream_or_resp: Any) -> dict[str, str]:
    """Ekstrak HTTP response headers secara aman dari wrapper litellm/openai/httpx."""
    if stream_or_resp is None:
        return {}

    candidates: list[Any] = [
        getattr(stream_or_resp, "_response_headers", None),
        getattr(getattr(getattr(stream_or_resp, "completion_stream", None), "response", None), "headers", None),
        getattr(getattr(stream_or_resp, "response", None), "headers", None),
        getattr(stream_or_resp, "headers", None),
    ]
    hidden = getattr(stream_or_resp, "_hidden_params", None)
    if isinstance(hidden, Mapping):
        candidates.append(hidden.get("additional_headers"))

    merged: dict[str, str] = {}
    for raw in candidates:
        if isinstance(raw, Mapping) or hasattr(raw, "items"):
            try:
                for k, v in raw.items():
                    key = str(k).lower()
                    if key not in merged and v is not None:
                        merged[key] = str(v)
            except Exception:
                continue
    return merged


def extract_error_headers(exc: BaseException | None) -> dict[str, str]:
    """Ekstrak HTTP response headers dari exception (mis. 429 RateLimitError)."""
    if exc is None:
        return {}
    candidates: list[Any] = [
        getattr(getattr(exc, "response", None), "headers", None),
        getattr(exc, "headers", None),
    ]
    merged: dict[str, str] = {}
    for raw in candidates:
        if isinstance(raw, Mapping) or hasattr(raw, "items"):
            try:
                for k, v in raw.items():
                    key = str(k).lower()
                    if key not in merged and v is not None:
                        merged[key] = str(v)
            except Exception:
                continue
    return merged


def record_groq_headers(
    model_id: str,
    headers: Mapping[str, Any] | None,
    *,
    status_code: int | None = None,
) -> dict[str, Any] | None:
    """Simpan snapshot header x-ratelimit-* terbaru untuk model Groq tertentu."""
    if not model_id:
        return None

    lowered: dict[str, str] = {}
    if headers:
        for k, v in headers.items():
            if v is not None:
                lowered[str(k).lower()] = str(v)

    limit_req = _parse_optional_int(lowered.get("x-ratelimit-limit-requests"))
    rem_req = _parse_optional_int(lowered.get("x-ratelimit-remaining-requests"))
    reset_req = lowered.get("x-ratelimit-reset-requests")
    limit_tok = _parse_optional_int(lowered.get("x-ratelimit-limit-tokens"))
    rem_tok = _parse_optional_int(lowered.get("x-ratelimit-remaining-tokens"))
    reset_tok = lowered.get("x-ratelimit-reset-tokens")
    retry_after = lowered.get("retry-after")

    has_rate_headers = any(
        val is not None
        for val in (limit_req, rem_req, reset_req, limit_tok, rem_tok, reset_tok, retry_after)
    )
    is_rate_limited = status_code == 429 or rem_req == 0 or rem_tok == 0
    if not has_rate_headers and not is_rate_limited:
        return None

    prev = _groq_limits.get(model_id, {})
    snapshot = {
        "model": model_id,
        "limit_requests": limit_req if limit_req is not None else prev.get("limit_requests"),
        "remaining_requests": rem_req if rem_req is not None else prev.get("remaining_requests"),
        "reset_requests": reset_req if reset_req is not None else prev.get("reset_requests"),
        "limit_tokens": limit_tok if limit_tok is not None else prev.get("limit_tokens"),
        "remaining_tokens": rem_tok if rem_tok is not None else prev.get("remaining_tokens"),
        "reset_tokens": reset_tok if reset_tok is not None else prev.get("reset_tokens"),
        "retry_after": retry_after,
        "rate_limited": bool(is_rate_limited),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    _groq_limits[model_id] = snapshot
    return dict(snapshot)


def get_groq_limits_snapshot() -> dict[str, dict[str, Any]]:
    """Ambil salinan snapshot limit Groq saat ini per model."""
    return {k: dict(v) for k, v in _groq_limits.items()}


async def fetch_openrouter_usage(
    api_key: str,
    *,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Ambil metadata & sisa kuota OpenRouter key secara real-time via /api/v1/key."""
    key = (api_key or "").strip()
    if not key:
        return {"live": False}

    now = time.monotonic()
    cached = _remote_cache.get("openrouter")
    if not force_refresh and cached and (now - cached[0]) < CACHE_TTL_SECONDS:
        return dict(cached[1])

    try:
        async with httpx.AsyncClient(timeout=FETCH_TIMEOUT_SECONDS) as client:
            resp = await client.get(
                OPENROUTER_KEY_URL,
                headers={"Authorization": f"Bearer {key}"},
            )
        if resp.status_code != 200:
            return {"live": False, "error": f"HTTP {resp.status_code}"}

        payload = resp.json()
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, dict):
            return {"live": False, "error": "InvalidResponse"}

        free_daily_raw = data.get("free_model_daily_requests")
        free_daily: dict[str, int] | None = None
        if isinstance(free_daily_raw, dict):
            used = _parse_optional_int(free_daily_raw.get("used")) or 0
            limit = _parse_optional_int(free_daily_raw.get("limit")) or 0
            rem = _parse_optional_int(free_daily_raw.get("remaining"))
            if rem is None and limit > 0:
                rem = max(0, limit - used)
            free_daily = {
                "used": used,
                "limit": limit,
                "remaining": rem if rem is not None else 0,
            }

        result: dict[str, Any] = {
            "live": True,
            "label": data.get("label"),
            "limit": _parse_optional_float(data.get("limit")),
            "limit_remaining": _parse_optional_float(data.get("limit_remaining")),
            "limit_reset": data.get("limit_reset"),
            "usage": _parse_optional_float(data.get("usage")),
            "usage_daily": _parse_optional_float(data.get("usage_daily")),
            "usage_weekly": _parse_optional_float(data.get("usage_weekly")),
            "usage_monthly": _parse_optional_float(data.get("usage_monthly")),
            "is_free_tier": data.get("is_free_tier"),
            "free_model_daily_requests": free_daily,
            "error": None,
        }
        _remote_cache["openrouter"] = (now, result)
        return dict(result)
    except Exception as exc:
        return {"live": False, "error": type(exc).__name__}


async def fetch_vercel_usage(
    api_key: str,
    *,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Ambil sisa kredit Vercel AI Gateway secara real-time via /v1/credits."""
    key = (api_key or "").strip()
    if not key:
        return {"live": False}

    now = time.monotonic()
    cached = _remote_cache.get("vercel")
    if not force_refresh and cached and (now - cached[0]) < CACHE_TTL_SECONDS:
        return dict(cached[1])

    try:
        async with httpx.AsyncClient(timeout=FETCH_TIMEOUT_SECONDS) as client:
            resp = await client.get(
                VERCEL_CREDITS_URL,
                headers={"Authorization": f"Bearer {key}"},
            )
        if resp.status_code != 200:
            return {"live": False, "error": f"HTTP {resp.status_code}"}

        data = resp.json()
        if not isinstance(data, dict):
            return {"live": False, "error": "InvalidResponse"}

        balance = _parse_optional_float(
            data.get("balance")
            if data.get("balance") is not None
            else data.get("remaining", data.get("credits"))
        )
        total_used = _parse_optional_float(
            data.get("total_used")
            if data.get("total_used") is not None
            else data.get("used")
        )
        result: dict[str, Any] = {
            "live": True,
            "balance": balance,
            "total_used": total_used,
            "credit_estimate": _format_usd(balance),
            "error": None,
        }
        _remote_cache["vercel"] = (now, result)
        return dict(result)
    except Exception as exc:
        return {"live": False, "error": type(exc).__name__}


async def gather_live_provider_usage(
    *,
    openrouter_key: str,
    vercel_key: str,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Ambil status usage live paralel untuk OpenRouter, Vercel, dan snapshot Groq."""
    openrouter_live, vercel_live = await asyncio.gather(
        fetch_openrouter_usage(openrouter_key, force_refresh=force_refresh),
        fetch_vercel_usage(vercel_key, force_refresh=force_refresh),
    )
    return {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "openrouter": openrouter_live,
        "vercel": vercel_live,
        "groq_limits": get_groq_limits_snapshot(),
    }
