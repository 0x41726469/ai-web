"""Manajemen konfigurasi runtime hybrid (Server Config + Client BYOK) untuk 0xlynnx."""

from __future__ import annotations

from contextvars import ContextVar, Token
import ipaddress
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from services import config

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
RUNTIME_CONFIG_PATH = _DATA_DIR / "runtime_config.json"

_BYOK_KEYS_CTX: ContextVar[dict[str, str]] = ContextVar("byok_keys", default={})

BUILTIN_PROVIDERS: dict[str, dict[str, str]] = {
    "alibaba": {
        "id": "alibaba",
        "label": "Alibaba",
        "base_url": config.ALIBABA_URL,
        "env_key": config.ALIBABA_KEY,
    },
    "groq": {
        "id": "groq",
        "label": "Groq",
        "base_url": config.GROQ_URL,
        "env_key": config.GROQ_KEY,
    },
    "openrouter": {
        "id": "openrouter",
        "label": "OpenRouter",
        "base_url": config.OPENROUTER_URL,
        "env_key": config.OPENROUTER_KEY,
    },
    "vercel": {
        "id": "vercel",
        "label": "Vercel",
        "base_url": config.VERCEL_OPENAI_URL,
        "env_key": config.VERCEL_KEY,
    },
    "opencode_zen": {
        "id": "opencode_zen",
        "label": "OpenCode Zen",
        "base_url": config.OPENCODE_ZEN_SYSTEMONE_URL,
        "env_key": config.OPENCODE_ZEN_KEY,
    },
    "gemini": {
        "id": "gemini",
        "label": "Google Gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "env_key": getattr(config, "GEMINI_KEY", ""),
    },
    "nvidia": {
        "id": "nvidia",
        "label": "NVIDIA NIM",
        "base_url": "https://integrate.api.nvidia.com/v1",
        "env_key": getattr(config, "NVIDIA_KEY", ""),
    },
}

_DEFAULT_SINGLE_MODEL_CATALOG: list[dict[str, Any]] = [
    {
        "id": "deepseek-v4.1-flash-1017",
        "name": "DeepSeek V4.1 Flash",
        "subtitle": "Fast",
        "badge": "809K · Exp 12 Des",
        "group": "fast",
        "providerId": "alibaba",
        "adminOnly": False,
        "supportsVision": False,
    },
    {
        "id": "qwen/qwen3.8-27b",
        "name": "Qwen 3.8 27B",
        "subtitle": "Ultra-fast",
        "badge": "Free",
        "group": "fast",
        "providerId": "groq",
        "adminOnly": False,
        "supportsVision": False,
    },
    {
        "id": "nvidia/nemotron-3.5-lightning-free",
        "name": "Nemotron 3.5 Lightning",
        "subtitle": "Fast",
        "badge": "Free",
        "group": "fast",
        "providerId": "vercel",
        "adminOnly": False,
        "supportsVision": False,
    },
    {
        "id": "openai/gpt-oss-120b",
        "name": "GPT-OSS 120B",
        "subtitle": "Coding",
        "badge": "Free",
        "group": "fast",
        "providerId": "groq",
        "adminOnly": False,
        "supportsVision": False,
    },
    {
        "id": "qwen4-35b-a3b",
        "name": "Qwen 4 35B-A3B",
        "subtitle": "Fast MoE",
        "badge": "988K Free",
        "group": "fast",
        "providerId": "alibaba",
        "adminOnly": False,
        "supportsVision": False,
    },
    {
        "id": "alibaba/qwen3.7-flash",
        "name": "Qwen 3.7 Flash",
        "subtitle": "Fast · Paid",
        "badge": "Admin",
        "group": "fast",
        "providerId": "vercel",
        "adminOnly": True,
        "supportsVision": False,
    },
    {
        "id": "alibaba/qwen3-coder-30b-a3b",
        "name": "Qwen 3 Coder 30B",
        "subtitle": "Coding · Paid",
        "badge": "Admin",
        "group": "fast",
        "providerId": "vercel",
        "adminOnly": True,
        "supportsVision": False,
    },
    {
        "id": "openai/gpt-5.1-codex-mini",
        "name": "GPT-5.1 Codex Mini",
        "subtitle": "Coding · Paid",
        "badge": "Admin",
        "group": "fast",
        "providerId": "vercel",
        "adminOnly": True,
        "supportsVision": False,
    },
    {
        "id": "mistral/codestral",
        "name": "Codestral",
        "subtitle": "Coding · Paid",
        "badge": "Admin",
        "group": "fast",
        "providerId": "vercel",
        "adminOnly": True,
        "supportsVision": False,
    },
    {
        "id": "alibaba/qwen3-coder-next",
        "name": "Qwen 3 Coder Next",
        "subtitle": "Coding · Paid",
        "badge": "Admin",
        "group": "fast",
        "providerId": "vercel",
        "adminOnly": True,
        "supportsVision": False,
    },
    {
        "id": "nvidia/nemotron-3-ultra-550b-a55b:free",
        "name": "Nemotron 3 Ultra 550B",
        "subtitle": "Reasoning",
        "badge": "Free",
        "group": "reasoning",
        "providerId": "openrouter",
        "adminOnly": False,
        "supportsVision": False,
    },
    {
        "id": "qwen4-max",
        "name": "Qwen 4 Max",
        "subtitle": "Flagship",
        "badge": "999K Free",
        "group": "reasoning",
        "providerId": "alibaba",
        "adminOnly": False,
        "supportsVision": False,
    },
    {
        "id": "glm-5.4",
        "name": "GLM-5.4",
        "subtitle": "Reasoning",
        "badge": "999K Free",
        "group": "reasoning",
        "providerId": "alibaba",
        "adminOnly": False,
        "supportsVision": False,
    },
    {
        "id": "kimi-k3.1-pro",
        "name": "Kimi K3.1 Pro",
        "subtitle": "Long context",
        "badge": "962K Free",
        "group": "reasoning",
        "providerId": "alibaba",
        "adminOnly": False,
        "supportsVision": False,
    },
    {
        "id": "qwen3.8-omni-flash",
        "name": "Qwen 3.8 Omni Flash",
        "subtitle": "Multimodal",
        "badge": "999K · Exp 16 Des",
        "group": "vision",
        "providerId": "alibaba",
        "adminOnly": False,
        "supportsVision": True,
    },
    {
        "id": "nvidia/nemotron-3.5-super-vl:free",
        "name": "Nemotron 3.5 Super VL",
        "subtitle": "Vision",
        "badge": "Free",
        "group": "vision",
        "providerId": "openrouter",
        "adminOnly": False,
        "supportsVision": True,
    },
]


def _default_council_analysts() -> list[dict[str, str]]:
    url_to_provider = {
        config.ALIBABA_URL: "alibaba",
        config.GROQ_URL: "groq",
        config.OPENROUTER_URL: "openrouter",
        config.VERCEL_OPENAI_URL: "vercel",
    }
    return [
        {
            "label": item["label"],
            "model": item["model"],
            "providerId": url_to_provider.get(item["base_url"], "alibaba"),
        }
        for item in config.DAFTAR_ANALIS
    ]


def validate_custom_provider_url(raw_url: str) -> str:
    """Validasi URL provider custom agar hanya mengizinkan HTTPS publik (anti-SSRF)."""
    cleaned = (raw_url or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("URL provider custom wajib menggunakan skema https:// yang valid.")
    host = parsed.hostname.lower()
    if host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local"):
        raise ValueError("URL provider custom tidak boleh mengarah ke localhost atau jaringan lokal.")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError("URL provider custom tidak boleh mengarah ke alamat IP privat/internal.")
    except ValueError as exc:
        if "tidak boleh" in str(exc):
            raise
    return cleaned.rstrip("/")


def load_runtime_config() -> dict[str, Any]:
    """Baca file runtime_config.json jika ada; kembalikan dict aman."""
    if not RUNTIME_CONFIG_PATH.exists():
        return {}
    try:
        raw = json.loads(RUNTIME_CONFIG_PATH.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def save_runtime_config(data: dict[str, Any]) -> None:
    """Simpan konfigurasi runtime ke backend/data/runtime_config.json."""
    RUNTIME_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    RUNTIME_CONFIG_PATH.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def parse_byok_header(raw_header: str | None) -> dict[str, str]:
    """Parse header JSON X-BYOK-Keys dengan batas jumlah dan panjang aman."""
    if not raw_header:
        return {}
    try:
        parsed = json.loads(raw_header)
    except Exception:
        return {}
    if not isinstance(parsed, dict):
        return {}
    out: dict[str, str] = {}
    for k, v in list(parsed.items())[:16]:
        pid = str(k or "").strip().lower()
        val = str(v or "").strip()
        if pid and val and len(val) <= 512:
            out[pid] = val
    return out


def set_byok_keys(keys: dict[str, str]) -> Token:
    return _BYOK_KEYS_CTX.set(dict(keys or {}))


def reset_byok_keys(token: Token) -> None:
    try:
        _BYOK_KEYS_CTX.reset(token)
    except ValueError:
        _BYOK_KEYS_CTX.set({})


def get_byok_keys() -> dict[str, str]:
    return _BYOK_KEYS_CTX.get({})


def has_byok_key_for_provider(provider_id: str) -> bool:
    pid = (provider_id or "").strip().lower()
    return bool(pid and _BYOK_KEYS_CTX.get({}).get(pid))


def get_effective_admin_key() -> str:
    env_key = (config.ADMIN_KEY or "").strip()
    if env_key:
        return env_key
    rc = load_runtime_config()
    return str(rc.get("admin_key") or "").strip()


def _all_providers(rc: dict[str, Any] | None = None) -> dict[str, dict[str, str]]:
    rc = rc if rc is not None else load_runtime_config()
    server_keys = rc.get("provider_keys") if isinstance(rc.get("provider_keys"), dict) else {}
    providers: dict[str, dict[str, str]] = {}
    for pid, meta in BUILTIN_PROVIDERS.items():
        override_key = str(server_keys.get(pid) or "").strip()
        providers[pid] = {
            "id": pid,
            "label": meta["label"],
            "base_url": meta["base_url"],
            "server_key": override_key or meta["env_key"],
            "custom": False,
        }
    custom_list = rc.get("custom_providers") if isinstance(rc.get("custom_providers"), list) else []
    for item in custom_list:
        if not isinstance(item, dict):
            continue
        pid = str(item.get("id") or "").strip().lower()
        label = str(item.get("label") or pid).strip()
        base_url = str(item.get("base_url") or "").strip()
        skey = str(item.get("api_key") or "").strip()
        if pid and base_url and pid not in providers:
            providers[pid] = {
                "id": pid,
                "label": label or pid,
                "base_url": base_url,
                "server_key": skey,
                "custom": True,
            }
    return providers


def resolve_provider_key(provider_id: str, fallback_key: str = "") -> str:
    """Ambil API key efektif: prioritas BYOK request > runtime_config > env/fallback."""
    pid = (provider_id or "").strip().lower()
    byok = _BYOK_KEYS_CTX.get({})
    if pid and byok.get(pid):
        return byok[pid]
    providers = _all_providers()
    if pid in providers and providers[pid]["server_key"]:
        return providers[pid]["server_key"]
    return fallback_key


def resolve_provider_by_base_url(base_url: str, fallback_key: str = "") -> str:
    """Resolve API key dari base_url agar fungsi lama tetap otomatis mendukung BYOK & runtime_config."""
    norm = (base_url or "").strip().rstrip("/")
    for pid, meta in _all_providers().items():
        if meta["base_url"].strip().rstrip("/") == norm:
            return resolve_provider_key(pid, fallback_key)
    return fallback_key


def get_effective_single_models() -> list[dict[str, Any]]:
    rc = load_runtime_config()
    custom_models = rc.get("single_models")
    if isinstance(custom_models, list) and custom_models:
        valid: list[dict[str, Any]] = []
        for item in custom_models:
            if not isinstance(item, dict):
                continue
            mid = str(item.get("id") or "").strip()
            if not mid:
                continue
            valid.append(
                {
                    "id": mid,
                    "name": str(item.get("name") or mid).strip(),
                    "subtitle": str(item.get("subtitle") or "Custom").strip(),
                    "badge": str(item.get("badge") or ("Admin" if item.get("adminOnly") else "Custom")).strip(),
                    "group": str(item.get("group") or "fast").strip(),
                    "providerId": str(item.get("providerId") or "openrouter").strip().lower(),
                    "adminOnly": bool(item.get("adminOnly", False)),
                    "supportsVision": bool(item.get("supportsVision", False)),
                }
            )
        if valid:
            return valid
    return [dict(m) for m in _DEFAULT_SINGLE_MODEL_CATALOG]


def get_effective_single_routing() -> dict[str, tuple[str, str, str, str]]:
    """Kembalikan mapping model_id -> (name, provider_label, base_url, resolved_api_key)."""
    rc = load_runtime_config()
    providers = _all_providers(rc)
    models = get_effective_single_models()
    routing: dict[str, tuple[str, str, str, str]] = {}
    for m in models:
        pid = m["providerId"]
        pmeta = providers.get(pid)
        if pmeta:
            routing[m["id"]] = (
                m["name"],
                pmeta["label"],
                pmeta["base_url"],
                resolve_provider_key(pid, pmeta["server_key"]),
            )
    # Pertahankan entri bawaan config.py yang mungkin belum ada di katalog default UI
    for mid, (mname, plabel, burl, bkey) in config.SINGLE_MODEL_ROUTING.items():
        if mid not in routing:
            routing[mid] = (mname, plabel, burl, resolve_provider_by_base_url(burl, bkey))
    return routing


def get_effective_admin_only_models() -> frozenset[str]:
    rc = load_runtime_config()
    if isinstance(rc.get("single_models"), list) and rc["single_models"]:
        return frozenset(
            m["id"] for m in get_effective_single_models() if m.get("adminOnly")
        )
    return config.ADMIN_ONLY_MODELS


def get_model_provider_id(model_id: str) -> str:
    for m in get_effective_single_models():
        if m["id"] == model_id:
            return m["providerId"]
    info = config.SINGLE_MODEL_ROUTING.get(model_id)
    if info:
        burl = info[2].strip().rstrip("/")
        for pid, meta in _all_providers().items():
            if meta["base_url"].strip().rstrip("/") == burl:
                return pid
    return ""


def get_effective_council_analysts() -> list[dict[str, Any]]:
    rc = load_runtime_config()
    providers = _all_providers(rc)
    raw_list = rc.get("council_analysts")
    if isinstance(raw_list, list) and raw_list:
        out: list[dict[str, Any]] = []
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            model_id = str(item.get("model") or "").strip()
            pid = str(item.get("providerId") or "alibaba").strip().lower()
            pmeta = providers.get(pid)
            if not model_id or not pmeta:
                continue
            label = str(item.get("label") or f"{model_id} ({pmeta['label']})").strip()
            out.append(
                {
                    "label": label,
                    "model": model_id,
                    "base_url": pmeta["base_url"],
                    "api_key": resolve_provider_key(pid, pmeta["server_key"]),
                    "delay_awal": 0.0,
                    "providerId": pid,
                }
            )
        if out:
            return out

    # Fallback ke config.DAFTAR_ANALIS + resolve BYOK/runtime key
    out = []
    for item in config.DAFTAR_ANALIS:
        burl = item["base_url"]
        pid = "alibaba"
        for cand_pid, pmeta in providers.items():
            if pmeta["base_url"].strip().rstrip("/") == burl.strip().rstrip("/"):
                pid = cand_pid
                break
        out.append(
            {
                **item,
                "api_key": resolve_provider_key(pid, item["api_key"]),
                "providerId": pid,
            }
        )
    return out


def get_public_models_payload() -> dict[str, Any]:
    """Metadata publik untuk dropdown & BYOK UI (tanpa membocorkan API key server)."""
    rc = load_runtime_config()
    providers = _all_providers(rc)
    models = get_effective_single_models()
    analysts = get_effective_council_analysts()
    return {
        "models": [
            {
                **m,
                "providerLabel": providers.get(m["providerId"], {}).get("label", m["providerId"]),
                "provider": "single",
                "hasServerKey": bool(providers.get(m["providerId"], {}).get("server_key")),
            }
            for m in models
        ],
        "councilAnalysts": [
            {
                "label": a["label"],
                "model": a["model"],
                "providerId": a.get("providerId", ""),
            }
            for a in analysts
        ],
        "providers": [
            {
                "id": p["id"],
                "label": p["label"],
                "hasServerKey": bool(p["server_key"]),
                "custom": bool(p["custom"]),
            }
            for p in providers.values()
            if p["id"] != "opencode_zen"
        ],
        "adminOnlyModels": sorted(get_effective_admin_only_models()),
    }


def _mask_secret(val: str) -> str:
    s = (val or "").strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "****"
    return f"{s[:4]}...{s[-4:]}"


def get_admin_config_payload() -> dict[str, Any]:
    """Konfigurasi lengkap untuk Admin UI (key disamarkan)."""
    rc = load_runtime_config()
    providers = _all_providers(rc)
    analysts = get_effective_council_analysts()
    return {
        "providers": [
            {
                "id": p["id"],
                "label": p["label"],
                "baseUrl": p["base_url"],
                "hasKey": bool(p["server_key"]),
                "maskedKey": _mask_secret(p["server_key"]),
                "custom": bool(p["custom"]),
            }
            for p in providers.values()
        ],
        "singleModels": get_effective_single_models(),
        "councilAnalysts": [
            {
                "label": a["label"],
                "model": a["model"],
                "providerId": a.get("providerId", "alibaba"),
            }
            for a in analysts
        ],
    }


def update_admin_config(payload: dict[str, Any]) -> dict[str, Any]:
    """Validasi dan simpan perubahan konfigurasi dari Admin UI."""
    rc = load_runtime_config()

    if isinstance(payload.get("providerKeys"), dict):
        cur_keys = rc.get("provider_keys") if isinstance(rc.get("provider_keys"), dict) else {}
        for pid, raw_val in payload["providerKeys"].items():
            clean_pid = str(pid or "").strip().lower()
            if not clean_pid:
                continue
            if raw_val is None:
                continue
            val = str(raw_val).strip()
            if val == "__CLEAR__":
                cur_keys.pop(clean_pid, None)
            elif val:
                cur_keys[clean_pid] = val
        rc["provider_keys"] = cur_keys

    if isinstance(payload.get("customProviders"), list):
        cleaned_custom: list[dict[str, str]] = []
        existing_custom = {
            str(c.get("id") or "").strip().lower(): str(c.get("api_key") or "")
            for c in (rc.get("custom_providers") or [])
            if isinstance(c, dict)
        }
        for item in payload["customProviders"][:10]:
            if not isinstance(item, dict):
                continue
            pid = str(item.get("id") or "").strip().lower()
            if not pid or pid in BUILTIN_PROVIDERS:
                continue
            label = str(item.get("label") or pid).strip()
            base_url = validate_custom_provider_url(str(item.get("baseUrl") or item.get("base_url") or ""))
            api_key = str(item.get("apiKey") or item.get("api_key") or "").strip() or existing_custom.get(pid, "")
            cleaned_custom.append(
                {"id": pid, "label": label, "base_url": base_url, "api_key": api_key}
            )
        rc["custom_providers"] = cleaned_custom

    if isinstance(payload.get("singleModels"), list):
        cleaned_models: list[dict[str, Any]] = []
        for item in payload["singleModels"][:50]:
            if not isinstance(item, dict):
                continue
            mid = str(item.get("id") or "").strip()
            if not mid:
                continue
            cleaned_models.append(
                {
                    "id": mid,
                    "name": str(item.get("name") or mid).strip(),
                    "subtitle": str(item.get("subtitle") or "Custom").strip(),
                    "badge": str(item.get("badge") or ("Admin" if item.get("adminOnly") else "Custom")).strip(),
                    "group": str(item.get("group") or "fast").strip(),
                    "providerId": str(item.get("providerId") or "openrouter").strip().lower(),
                    "adminOnly": bool(item.get("adminOnly", False)),
                    "supportsVision": bool(item.get("supportsVision", False)),
                }
            )
        rc["single_models"] = cleaned_models

    if isinstance(payload.get("councilAnalysts"), list):
        cleaned_analysts: list[dict[str, str]] = []
        for item in payload["councilAnalysts"][:7]:
            if not isinstance(item, dict):
                continue
            model_id = str(item.get("model") or "").strip()
            pid = str(item.get("providerId") or "alibaba").strip().lower()
            if not model_id:
                continue
            label = str(item.get("label") or model_id).strip()
            cleaned_analysts.append({"label": label, "model": model_id, "providerId": pid})
        if cleaned_analysts:
            rc["council_analysts"] = cleaned_analysts

    save_runtime_config(rc)
    return get_admin_config_payload()


def bootstrap_admin_key(new_key: str) -> None:
    """Set ADMIN_KEY pertama kali lewat UI jika belum dikonfigurasi di .env atau runtime_config."""
    if get_effective_admin_key():
        raise ValueError("Admin Key sudah dikonfigurasi.")
    cleaned = (new_key or "").strip()
    if len(cleaned) < 8:
        raise ValueError("Admin Key minimal 8 karakter.")
    rc = load_runtime_config()
    rc["admin_key"] = cleaned
    save_runtime_config(rc)
