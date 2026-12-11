"""Facade & orkestrator LLM (Council multi-agent, single-model router, streaming)."""

import asyncio
import inspect
import logging
import re

import litellm
import openai  # noqa: F401 - kept for backward compatibility
from openai import AsyncOpenAI

from services import config as _config_mod, runtime_config
from services.config import (
    ADMIN_EMAILS,
    ADMIN_KEY,
    ADMIN_ONLY_MODELS,
    ALIBABA_KEY,
    ALIBABA_URL,
    ANALYST_DEEP_SYSTEM_PROMPT,
    ANALYST_DEEP_TIMEOUT_SECONDS,
    ANALYST_SYSTEM_PROMPT,
    ANALYST_TIMEOUT_SECONDS,
    DAFTAR_ANALIS,
    GROQ_KEY,
    GROQ_URL,
    MOCK_MODE,
    MODEL_JURI_CADANGAN,
    MODEL_JURI_JEV,
    MODEL_JURI_PPLX,
    MODEL_JURI_QWEN,
    MODEL_SINTESIS,
    MODEL_TIER_MAP,
    OPENCODE_ZEN_KEY,
    OPENCODE_ZEN_SYSTEMONE_URL,
    OPENROUTER_KEY,
    OPENROUTER_URL,
    REDACT_BEFORE_JURI,
    SENSITIVE_KEYWORDS_EXTRA,
    SINGLE_MODEL_ROUTING,
    SYNTHESIS_DEEP_SYSTEM_PROMPT,
    SYNTHESIS_SYSTEM_PROMPT,
    TIER_FALLBACKS,
    VERCEL_KEY,
    VERCEL_OPENAI_URL,
    VERCEL_SYSTEMONE_URL,
    buat_provider_typesafe,
)
from services.jury import (
    JuryStructuredEvaluation,
    RiskDistribution,
    _normalize_prob_model_for_analysts,
    _post_perplexity_sync,
    _post_systemone_sync,
    deanonymize_prob_model,
    evaluasi_via_instructor,
    evaluasi_via_jev,
    evaluasi_via_perplexity,
    evaluasi_via_systemone,
    evaluasi_via_typesafe_fallback,
    evaluate_council_jury,
    hitung_skor_sepakat_mekanis,
    prepare_anonymous_jury_input,
    restore_jury_outputs,
    restore_jury_text,
)
from services.redact import RedactionState, deredact_sensitif, redact_sensitif
from services.demo_provider import (
    _MOCK_SPEEDS,
    _build_mock_analyst_text,
    mock_evaluasi_juri,
    mock_peer_review_analysts,
    mock_sintesis_stream_chunks,
    mock_stream_analis,
    mock_stream_single_model,
)
from services.peer_review import run_cross_peer_review
from services.reports import simpan_laporan_md
from services.search import (
    _ddgs_search_sync,
    _entity_has_coverage,
    _extract_subject_from_history,
    _tavily_search_sync,
    build_search_system_prompt_block,
    format_search_context,
    mock_web_search,
    rewrite_search_query,
    should_auto_web_search,
    split_comparison_entities,
    web_search_live,
    web_search_with_comparison_fallback,
)
from services.stream_utils import (
    ThinkTagStreamSplitter,
    _format_single_error_reason,
    _is_auth_error,
    _is_bad_request_error,
    _is_rate_limit_or_timeout,
)
from services.usage_tracker import (
    extract_error_headers,
    extract_response_headers,
    record_groq_headers,
)

logger = logging.getLogger("netcore.tools")

litellm.suppress_debug_info = True
litellm.drop_params = True

_DEFAULT_ASYNC_OPENAI = AsyncOpenAI
_ORIGINAL_SINGLE_ROUTING = dict(SINGLE_MODEL_ROUTING)

juri_raw_client = AsyncOpenAI(api_key=ALIBABA_KEY or "mock-key", base_url=ALIBABA_URL)
_DEFAULT_JURI_RAW_CLIENT = juri_raw_client

_CODING_PATTERN = re.compile(
    r"```|\b(code|script|python|routeros|mikrotik|bash|sql)\b",
    re.IGNORECASE,
)


async def _close_async_resource(resource) -> None:
    """Tutup stream atau HTTP client async secara eksplisit saat selesai/timeout/cancel."""
    if resource is None:
        return
    inner_stream = getattr(resource, "completion_stream", None)
    closed = False
    for method_name in ("aclose", "close"):
        closer = getattr(resource, method_name, None)
        if callable(closer):
            try:
                res = closer()
                if inspect.isawaitable(res):
                    await asyncio.wait_for(asyncio.shield(res), timeout=2.0)
                closed = True
            except BaseException:
                pass
            if closed:
                break
    if inner_stream is not None and getattr(resource, "completion_stream", None) is not None:
        await _close_async_resource(inner_stream)


def _capture_provider_headers(
    base_url: str,
    model_id: str,
    stream_or_exc,
    *,
    is_error: bool = False,
) -> None:
    """Tangkap header rate-limit Groq dari response stream atau error HTTP."""
    if base_url != GROQ_URL:
        return
    if is_error:
        hdrs = extract_error_headers(stream_or_exc)
        status = getattr(stream_or_exc, "status_code", None)
        if status is None and "429" in str(stream_or_exc):
            status = 429
        record_groq_headers(model_id, hdrs, status_code=status)
    else:
        record_groq_headers(model_id, extract_response_headers(stream_or_exc))


async def _create_litellm_stream(
    model_id: str,
    base_url: str,
    api_key: str,
    messages: list[dict],
    headers: dict | None = None,
    timeout: float = 60.0,
    **extra_kwargs,
):
    call_kwargs: dict = {
        "model": f"openai/{model_id}",
        "api_base": base_url,
        "api_key": api_key,
        "messages": messages,
        "stream": True,
        "timeout": timeout,
        **extra_kwargs,
    }
    if headers:
        call_kwargs["extra_headers"] = headers
    return await litellm.acompletion(**call_kwargs)


async def tanya_analis(cfg: dict, kasus: str) -> dict:
    if cfg.get("delay_awal", 0) > 0:
        await asyncio.sleep(cfg["delay_awal"])

    headers = None
    if cfg["base_url"] == OPENROUTER_URL:
        headers = {
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "NOC Multi-Agent Reasoning",
        }

    client = AsyncOpenAI(
        api_key=cfg["api_key"],
        base_url=cfg["base_url"],
        default_headers=headers,
    )

    for percobaan in range(1, 4):
        try:
            resp = await client.chat.completions.create(
                model=cfg["model"],
                messages=[
                    {"role": "system", "content": ANALYST_SYSTEM_PROMPT},
                    {"role": "user", "content": kasus},
                ],
            )
            return {
                "label": cfg["label"],
                "jawaban": (resp.choices[0].message.content or "").strip(),
            }
        except Exception as e:
            if "429" in str(e) and percobaan < 3:
                jeda = percobaan * 3
                print(f"      [RETRY {percobaan}/2] {cfg['label']} kena 429, nunggu {jeda}s...")
                await asyncio.sleep(jeda)
                continue
            raise e


async def sintesis_streaming(kasus: str, gabungan_teks: str) -> str:
    stream = await juri_raw_client.chat.completions.create(
        model=MODEL_SINTESIS,
        messages=[
            {"role": "system", "content": SYNTHESIS_SYSTEM_PROMPT},
            {"role": "user", "content": f"Pertanyaan: {kasus}\n\n{gabungan_teks}"},
        ],
        stream=True,
    )

    potongan_teks = []
    async for chunk in stream:
        if chunk.choices and chunk.choices[0].delta.content:
            kata = chunk.choices[0].delta.content
            print(kata, end="", flush=True)
            potongan_teks.append(kata)

    print()
    return "".join(potongan_teks).strip()


async def tanya_analis_stream(
    cfg: dict,
    kasus: str,
    on_chunk,
    deep_think: bool = False,
    on_reasoning=None,
    stream_timeout: float | None = None,
    system_prompt: str = "",
) -> dict:
    """Versi streaming dari tanya_analis untuk panel paralel UI (production)."""
    if cfg.get("delay_awal", 0) > 0:
        await asyncio.sleep(cfg["delay_awal"])

    headers = None
    if cfg["base_url"] == OPENROUTER_URL:
        headers = {
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "NOC Multi-Agent Reasoning",
        }

    use_litellm = AsyncOpenAI is _DEFAULT_ASYNC_OPENAI
    resolved_api_key = runtime_config.resolve_provider_by_base_url(
        cfg["base_url"], cfg["api_key"]
    )
    client = None if use_litellm else AsyncOpenAI(
        api_key=resolved_api_key,
        base_url=cfg["base_url"],
        default_headers=headers,
    )

    system_msg = ANALYST_DEEP_SYSTEM_PROMPT if deep_think else ANALYST_SYSTEM_PROMPT
    if system_prompt.strip():
        system_msg = (
            f"{system_msg}\n\n[Personalisasi & Gaya Komunikasi User]\n{system_prompt.strip()}"
        )

    base_extra_kwargs: dict = {}
    if deep_think:
        if cfg["base_url"] == ALIBABA_URL:
            base_extra_kwargs["extra_body"] = {"enable_thinking": True}
        elif cfg["base_url"] in {GROQ_URL, OPENROUTER_URL}:
            base_extra_kwargs["reasoning_effort"] = "high"
    elif cfg["base_url"] == ALIBABA_URL:
        base_extra_kwargs["extra_body"] = {"enable_thinking": False}

    effective_stream_timeout = max(
        60.0,
        float(
            stream_timeout
            if stream_timeout is not None
            else (ANALYST_DEEP_TIMEOUT_SECONDS if deep_think else ANALYST_TIMEOUT_SECONDS)
        ),
    )

    try:
        for percobaan in range(1, 4):
            attempt_kwargs = dict(base_extra_kwargs)
            req_messages = [
                {"role": "system", "content": system_msg},
                {"role": "user", "content": kasus},
            ]
            stream = None
            has_emitted = False
            try:
                try:
                    if use_litellm:
                        stream = await _create_litellm_stream(
                            cfg["model"],
                            cfg["base_url"],
                            resolved_api_key,
                            req_messages,
                            headers=headers,
                            timeout=effective_stream_timeout,
                            **attempt_kwargs,
                        )
                    else:
                        stream = await client.chat.completions.create(
                            model=cfg["model"],
                            messages=req_messages,
                            stream=True,
                            **attempt_kwargs,
                        )
                except Exception as err:
                    if _is_auth_error(err):
                        raise
                    if _is_bad_request_error(err) and attempt_kwargs:
                        if use_litellm:
                            stream = await _create_litellm_stream(
                                cfg["model"],
                                cfg["base_url"],
                                resolved_api_key,
                                req_messages,
                                headers=headers,
                                timeout=effective_stream_timeout,
                            )
                        else:
                            stream = await client.chat.completions.create(
                                model=cfg["model"],
                                messages=req_messages,
                                stream=True,
                            )
                    else:
                        raise

                _capture_provider_headers(cfg["base_url"], cfg["model"], stream)
                potongan = []
                splitter = ThinkTagStreamSplitter()
                async for chunk in stream:
                    if not chunk.choices:
                        continue
                    delta_obj = chunk.choices[0].delta
                    reasoning_delta = getattr(delta_obj, "reasoning_content", None) or getattr(delta_obj, "reasoning", None)
                    if deep_think and reasoning_delta and on_reasoning:
                        has_emitted = True
                        await on_reasoning(reasoning_delta)
                    if delta_obj.content:
                        for kind, piece in splitter.feed(delta_obj.content):
                            if kind == "reasoning":
                                if deep_think and on_reasoning:
                                    has_emitted = True
                                    await on_reasoning(piece)
                            else:
                                has_emitted = True
                                potongan.append(piece)
                                await on_chunk(piece)
                for kind, piece in splitter.flush():
                    if kind == "reasoning":
                        if deep_think and on_reasoning:
                            await on_reasoning(piece)
                    else:
                        potongan.append(piece)
                        await on_chunk(piece)
                return {
                    "label": cfg["label"],
                    "jawaban": "".join(potongan).strip(),
                }
            except Exception as e:
                _capture_provider_headers(cfg["base_url"], cfg["model"], e, is_error=True)
                if _is_auth_error(e):
                    raise e
                if _is_rate_limit_or_timeout(e) and not has_emitted and percobaan < 3:
                    await asyncio.sleep(percobaan * 3)
                    continue
                raise e
            finally:
                await _close_async_resource(stream)
    finally:
        await _close_async_resource(client)


async def sintesis_stream_chunks(
    kasus: str,
    gabungan_teks: str,
    deep_think: bool = False,
    system_prompt: str = "",
):
    """Async generator untuk streaming sintesis Ketua Sidang ke SSE (production)."""
    system_msg = SYNTHESIS_DEEP_SYSTEM_PROMPT if deep_think else SYNTHESIS_SYSTEM_PROMPT
    if system_prompt.strip():
        system_msg = (
            f"{system_msg}\n\n[Personalisasi & Gaya Komunikasi User]\n{system_prompt.strip()}"
        )

    synthesis_messages = [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": f"Pertanyaan: {kasus}\n\n{gabungan_teks}"},
    ]
    extra_kwargs: dict = {
        "extra_body": {"enable_thinking": deep_think},
    }

    use_litellm = juri_raw_client is _DEFAULT_JURI_RAW_CLIENT
    effective_alibaba_key = runtime_config.resolve_provider_key("alibaba", ALIBABA_KEY)
    effective_groq_key = runtime_config.resolve_provider_key("groq", GROQ_KEY)
    stream = None
    try:
        if use_litellm:
            stream = await _create_litellm_stream(
                MODEL_SINTESIS,
                ALIBABA_URL,
                effective_alibaba_key,
                synthesis_messages,
                **extra_kwargs,
            )
        else:
            stream = await juri_raw_client.chat.completions.create(
                model=MODEL_SINTESIS,
                messages=synthesis_messages,
                stream=True,
                **extra_kwargs,
            )
    except Exception as err:
        if _is_auth_error(err):
            raise
        if _is_bad_request_error(err):
            try:
                if use_litellm:
                    stream = await _create_litellm_stream(
                        MODEL_SINTESIS,
                        ALIBABA_URL,
                        effective_alibaba_key,
                        synthesis_messages,
                    )
                else:
                    stream = await juri_raw_client.chat.completions.create(
                        model=MODEL_SINTESIS,
                        messages=synthesis_messages,
                        stream=True,
                    )
            except Exception as retry_err:
                if _is_auth_error(retry_err):
                    raise
                logger.warning("[sintesis] Retry %s gagal: %s", MODEL_SINTESIS, type(retry_err).__name__)
        else:
            logger.warning("[sintesis] %s gagal (%s), mencoba fallback", MODEL_SINTESIS, type(err).__name__)

        if stream is None:
            fallback_targets = [("qwen4-max", ALIBABA_URL, effective_alibaba_key)]
            if effective_groq_key:
                fallback_targets.append(("openai/gpt-oss-120b", GROQ_URL, effective_groq_key))
            last_fb_err: Exception | None = None
            for fb_model, fb_url, fb_key in fallback_targets:
                fb_extra = (
                    {"extra_body": {"enable_thinking": deep_think}}
                    if fb_url == ALIBABA_URL
                    else {}
                )
                try:
                    if use_litellm:
                        stream = await _create_litellm_stream(
                            fb_model,
                            fb_url,
                            fb_key,
                            synthesis_messages,
                            **fb_extra,
                        )
                    else:
                        stream = await juri_raw_client.chat.completions.create(
                            model=fb_model,
                            messages=synthesis_messages,
                            stream=True,
                            **fb_extra,
                        )
                    break
                except Exception as fb_err:
                    last_fb_err = fb_err
                    logger.warning("[sintesis] Fallback %s gagal: %s", fb_model, type(fb_err).__name__)
            if stream is None and last_fb_err is not None:
                raise last_fb_err

    splitter = ThinkTagStreamSplitter()
    async for chunk in stream:
        if not chunk.choices:
            continue
        delta_obj = chunk.choices[0].delta
        reasoning_delta = getattr(delta_obj, "reasoning_content", None)
        if deep_think and reasoning_delta:
            yield ("reasoning", reasoning_delta)
        if delta_obj.content:
            for kind, piece in splitter.feed(delta_obj.content):
                if kind == "reasoning":
                    if deep_think:
                        yield ("reasoning", piece)
                else:
                    yield ("content", piece)
    for kind, piece in splitter.flush():
        if kind == "reasoning":
            if deep_think:
                yield ("reasoning", piece)
        else:
            yield ("content", piece)


def _build_same_tier_candidates(primary_model: str, sensitive: bool = False) -> list[str]:
    tier = MODEL_TIER_MAP.get(primary_model, "fast")
    candidates: list[str] = []
    if not (sensitive and ":free" in primary_model):
        candidates.append(primary_model)
    for m in TIER_FALLBACKS.get(tier, []):
        if m == primary_model:
            continue
        if sensitive and ":free" in m:
            continue
        candidates.append(m)
    if sensitive and not candidates:
        return ["qwen4-max", "openai/gpt-oss-120b"]
    return candidates


def resolve_auto_route(
    requested_model: str,
    prompt: str,
    has_attachments: bool = False,
    web_search: bool = False,
    file_categories: list[str] | None = None,
    extracted_char_count: int = 0,
    sensitive: bool = False,
) -> tuple[list[str], str]:
    """Kembalikan (daftar_kandidat_model_dan_fallback, prefix_label) sesuai aturan routing."""
    cats = set(file_categories or [])
    if has_attachments or "image" in cats:
        candidates = (
            ["qwen3.8-omni-flash"]
            if sensitive
            else ["qwen3.8-omni-flash", "nvidia/nemotron-3.5-super-vl:free"]
        )
        return (
            candidates,
            "Auto" if requested_model == "auto" else "Clip",
        )
    if web_search:
        return (
            ["qwen4-max", "glm-5.4", "kimi-k3.1-pro"],
            "Auto" if requested_model == "auto" else "Search",
        )
    if requested_model != "auto":
        return (_build_same_tier_candidates(requested_model, sensitive=sensitive), "")

    if sensitive:
        return (["qwen4-max", "openai/gpt-oss-120b"], "Auto")

    if "document" in cats:
        total_chars = extracted_char_count if extracted_char_count > 0 else len(prompt)
        if total_chars > 15000:
            return (["kimi-k3.1-pro", "qwen4-max"], "Auto")
        return (["qwen4-max", "kimi-k3.1-pro"], "Auto")
    if "code" in cats or _CODING_PATTERN.search(prompt):
        return (["qwen4-max", "openai/gpt-oss-120b"], "Auto")
    if len(prompt) > 3000:
        return (["kimi-k3.1-pro", "qwen4-max"], "Auto")
    return (
        [
            "deepseek-v4.1-flash-1017",
            "qwen/qwen3.8-27b",
            "nvidia/nemotron-3.5-lightning-free",
            "qwen4-35b-a3b",
        ],
        "Auto",
    )


def _resolve_single_routing() -> dict[str, tuple[str, str, str, str]]:
    """Gabungkan runtime_config dengan patch tes pada SINGLE_MODEL_ROUTING."""
    routing = runtime_config.get_effective_single_routing()
    for mid, entry in SINGLE_MODEL_ROUTING.items():
        orig_entry = _ORIGINAL_SINGLE_ROUTING.get(mid)
        if mid not in routing or entry != orig_entry:
            dname, pname, burl, bkey = entry
            if orig_entry is None or bkey != orig_entry[3]:
                routing[mid] = entry
            else:
                routing[mid] = (
                    dname,
                    pname,
                    burl,
                    runtime_config.resolve_provider_by_base_url(burl, bkey),
                )
    return routing


def format_model_badge(model_id: str, prefix: str = "") -> tuple[str, str]:
    routing = _resolve_single_routing()
    display_name, provider_name, _, _ = routing.get(
        model_id, (model_id, "Alibaba", ALIBABA_URL, ALIBABA_KEY)
    )
    if prefix:
        return (f"{prefix} → {display_name} ({provider_name})", provider_name)
    return (f"{display_name} ({provider_name})", provider_name)


def _make_fallback_event(
    from_id: str,
    from_label: str,
    from_provider: str,
    to_id: str,
    reason: str,
) -> tuple[str, dict]:
    routing = _resolve_single_routing()
    next_name, next_provider, _, _ = routing.get(
        to_id, (to_id, "Alibaba", ALIBABA_URL, ALIBABA_KEY)
    )
    return (
        "fallback",
        {
            "from_model": from_id,
            "from_label": from_label,
            "from_provider": from_provider,
            "to_model": to_id,
            "to_label": next_name,
            "to_provider": next_provider,
            "reason": reason,
        },
    )


_IMAGE_DATA_URL_RE = re.compile(
    r"^data:image/(?:png|jpeg|jpg|webp);base64,[A-Za-z0-9+/=]+$",
    re.IGNORECASE,
)


def _is_safe_image_data_url(url: str) -> bool:
    return bool(_IMAGE_DATA_URL_RE.match((url or "").strip()))


def _build_api_messages(messages: list[dict], system_prompt: str) -> list[dict]:
    api_messages: list[dict] = []
    if system_prompt.strip():
        api_messages.append({"role": "system", "content": system_prompt.strip()})
    for m in messages:
        raw_role = m.get("role", "user")
        safe_role = "assistant" if raw_role == "assistant" else "user"
        raw_img_urls = m.get("image_urls") or []
        img_urls = [
            str(url).strip()
            for url in raw_img_urls
            if isinstance(url, str) and _is_safe_image_data_url(url)
        ]
        if img_urls:
            parts: list[dict] = [{"type": "text", "text": str(m.get("content", ""))}]
            for url in img_urls:
                parts.append({"type": "image_url", "image_url": {"url": url}})
            api_messages.append({"role": safe_role, "content": parts})
        else:
            api_messages.append({
                "role": safe_role,
                "content": str(m.get("content", "")),
            })
    return api_messages


async def stream_single_model(
    candidates: list[str],
    messages: list[dict],
    system_prompt: str = "",
    deep_think: bool = False,
    web_search: bool = False,
):
    """Streaming single-model production dengan fallback otomatis antar vendor."""
    started = False
    failure_reasons: list[str] = []
    api_messages = _build_api_messages(messages, system_prompt)

    routing = _resolve_single_routing()
    for idx, model_id in enumerate(candidates):
        display_name, provider_name, base_url, api_key = routing.get(
            model_id, (model_id, "Alibaba", ALIBABA_URL, ALIBABA_KEY)
        )
        if not (api_key or "").strip():
            reason = "API key kosong"
            failure_reasons.append(f"{display_name} ({provider_name}): {reason}")
            print(f"[single_chat] {display_name} ({provider_name}) dilewati: {reason}")
            if idx < len(candidates) - 1:
                yield _make_fallback_event(
                    model_id, display_name, provider_name, candidates[idx + 1], reason
                )
                continue
            break

        headers = (
            {"HTTP-Referer": "http://localhost:5173", "X-Title": "NetCore AI Workspace"}
            if base_url == OPENROUTER_URL
            else None
        )

        use_litellm = AsyncOpenAI is _DEFAULT_ASYNC_OPENAI
        client = None if use_litellm else AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
            default_headers=headers,
        )

        extra_kwargs: dict = {}
        if base_url == ALIBABA_URL:
            extra_body: dict = {"enable_thinking": deep_think}
            if web_search and model_id == "qwen4-max":
                extra_body["enable_search"] = True
            extra_kwargs["extra_body"] = extra_body
        elif deep_think and base_url in {GROQ_URL, OPENROUTER_URL}:
            extra_kwargs["reasoning_effort"] = "high"

        try:
            try:
                if use_litellm:
                    stream = await _create_litellm_stream(
                        model_id,
                        base_url,
                        api_key,
                        api_messages,
                        headers=headers,
                        **extra_kwargs,
                    )
                else:
                    stream = await client.chat.completions.create(
                        model=model_id,
                        messages=api_messages,
                        stream=True,
                        **extra_kwargs,
                    )
            except Exception as err:
                if (
                    _is_bad_request_error(err)
                    and extra_kwargs
                    and base_url != ALIBABA_URL
                ):
                    if use_litellm:
                        stream = await _create_litellm_stream(
                            model_id,
                            base_url,
                            api_key,
                            api_messages,
                            headers=headers,
                        )
                    else:
                        stream = await client.chat.completions.create(
                            model=model_id,
                            messages=api_messages,
                            stream=True,
                        )
                else:
                    raise

            _capture_provider_headers(base_url, model_id, stream)
            yield ("active_model", model_id)
            splitter = ThinkTagStreamSplitter()
            async for chunk in stream:
                if not chunk.choices:
                    continue
                delta_obj = chunk.choices[0].delta
                reasoning_delta = getattr(delta_obj, "reasoning_content", None) or getattr(delta_obj, "reasoning", None)
                if deep_think and reasoning_delta:
                    started = True
                    yield ("reasoning", reasoning_delta)
                if delta_obj.content:
                    for kind, piece in splitter.feed(delta_obj.content):
                        if kind == "reasoning":
                            if deep_think:
                                started = True
                                yield ("reasoning", piece)
                        else:
                            started = True
                            yield ("content", piece)
            for kind, piece in splitter.flush():
                if kind == "reasoning":
                    if deep_think:
                        started = True
                        yield ("reasoning", piece)
                else:
                    started = True
                    yield ("content", piece)
            return
        except Exception as exc:
            _capture_provider_headers(base_url, model_id, exc, is_error=True)
            if started:
                raise exc
            reason = _format_single_error_reason(exc)
            failure_reasons.append(f"{display_name} ({provider_name}): {reason}")
            print(f"[single_chat] {display_name} ({provider_name}) gagal ({reason})")
            if idx < len(candidates) - 1:
                yield _make_fallback_event(
                    model_id, display_name, provider_name, candidates[idx + 1], reason
                )
                continue

    if failure_reasons:
        raise RuntimeError(
            "Semua model kandidat gagal: " + "; ".join(failure_reasons)
        )


__all__ = [
    "ADMIN_EMAILS",
    "ADMIN_KEY",
    "ADMIN_ONLY_MODELS",
    "ALIBABA_KEY",
    "ALIBABA_URL",
    "ANALYST_DEEP_SYSTEM_PROMPT",
    "ANALYST_DEEP_TIMEOUT_SECONDS",
    "ANALYST_SYSTEM_PROMPT",
    "ANALYST_TIMEOUT_SECONDS",
    "AsyncOpenAI",
    "DAFTAR_ANALIS",
    "GROQ_KEY",
    "GROQ_URL",
    "JuryStructuredEvaluation",
    "MOCK_MODE",
    "MODEL_JURI_CADANGAN",
    "MODEL_JURI_JEV",
    "MODEL_JURI_PPLX",
    "MODEL_JURI_QWEN",
    "MODEL_SINTESIS",
    "MODEL_TIER_MAP",
    "OPENCODE_ZEN_KEY",
    "OPENCODE_ZEN_SYSTEMONE_URL",
    "OPENROUTER_KEY",
    "OPENROUTER_URL",
    "REDACT_BEFORE_JURI",
    "RedactionState",
    "RiskDistribution",
    "SENSITIVE_KEYWORDS_EXTRA",
    "SINGLE_MODEL_ROUTING",
    "SYNTHESIS_DEEP_SYSTEM_PROMPT",
    "SYNTHESIS_SYSTEM_PROMPT",
    "TIER_FALLBACKS",
    "ThinkTagStreamSplitter",
    "VERCEL_KEY",
    "VERCEL_OPENAI_URL",
    "VERCEL_SYSTEMONE_URL",
    "_DEFAULT_ASYNC_OPENAI",
    "_DEFAULT_JURI_RAW_CLIENT",
    "_MOCK_SPEEDS",
    "_build_mock_analyst_text",
    "_build_same_tier_candidates",
    "_close_async_resource",
    "_create_litellm_stream",
    "_ddgs_search_sync",
    "_entity_has_coverage",
    "_extract_subject_from_history",
    "_format_single_error_reason",
    "_is_auth_error",
    "_is_bad_request_error",
    "_is_rate_limit_or_timeout",
    "_normalize_prob_model_for_analysts",
    "_post_perplexity_sync",
    "_post_systemone_sync",
    "_tavily_search_sync",
    "buat_provider_typesafe",
    "build_search_system_prompt_block",
    "deanonymize_prob_model",
    "deredact_sensitif",
    "evaluasi_via_instructor",
    "evaluasi_via_jev",
    "evaluasi_via_perplexity",
    "evaluasi_via_systemone",
    "evaluasi_via_typesafe_fallback",
    "evaluate_council_jury",
    "format_model_badge",
    "format_search_context",
    "hitung_skor_sepakat_mekanis",
    "juri_raw_client",
    "mock_evaluasi_juri",
    "mock_peer_review_analysts",
    "mock_sintesis_stream_chunks",
    "mock_stream_analis",
    "mock_stream_single_model",
    "mock_web_search",
    "prepare_anonymous_jury_input",
    "redact_sensitif",
    "resolve_auto_route",
    "restore_jury_outputs",
    "restore_jury_text",
    "rewrite_search_query",
    "run_cross_peer_review",
    "should_auto_web_search",
    "simpan_laporan_md",
    "sintesis_stream_chunks",
    "sintesis_streaming",
    "split_comparison_entities",
    "stream_single_model",
    "tanya_analis",
    "tanya_analis_stream",
    "web_search_live",
    "web_search_with_comparison_fallback",
]
