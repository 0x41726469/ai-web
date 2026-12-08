import asyncio
import base64
from collections import deque
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import re
import time
from typing import Any, Optional
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

try:
    import jwt
except ImportError:
    jwt = None  # type: ignore[assignment]

try:
    from supabase import Client, create_client
except ImportError:
    Client = Any  # type: ignore[misc,assignment]
    create_client = None  # type: ignore[assignment]

import file_parser
import tools

load_dotenv(Path(__file__).resolve().parent / ".env")

logger = logging.getLogger("noc.api")

SUPABASE_URL = (os.getenv("SUPABASE_URL") or os.getenv("VITE_SUPABASE_URL") or "").strip()
SUPABASE_KEY = (
    os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    or os.getenv("SUPABASE_KEY")
    or os.getenv("SUPABASE_ANON_KEY")
    or ""
).strip()
SUPABASE_JWT_SECRET = (os.getenv("SUPABASE_JWT_SECRET") or "").strip()
SUPABASE_JWT_AUD = (os.getenv("SUPABASE_JWT_AUD") or "authenticated").strip()
REQUIRE_AUTH = os.getenv("REQUIRE_AUTH", "false").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
RATE_LIMIT_MAX_REQUESTS = max(1, int(os.getenv("RATE_LIMIT_MAX_REQUESTS", "60")))
RATE_LIMIT_WINDOW_SECONDS = max(1, int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60")))
_RATE_LIMIT_BUCKETS: dict[str, deque[float]] = {}


def _init_supabase_client() -> Optional[Client]:
    if create_client is None or not SUPABASE_URL or not SUPABASE_KEY:
        return None
    try:
        return create_client(SUPABASE_URL, SUPABASE_KEY)
    except Exception as exc:
        logger.warning("Gagal inisialisasi Supabase client: %s", exc)
        return None


supabase_client: Optional[Client] = _init_supabase_client()


async def verify_optional_supabase_user(request: Optional[Request]) -> Optional[dict]:
    """Verifikasi JWT Supabase secara opsional/non-blocking dari header Authorization."""
    if request is None:
        return None
    auth_header = (request.headers.get("Authorization") or "").strip()
    if not auth_header or not auth_header.lower().startswith("bearer "):
        return None
    token = auth_header.split(" ", 1)[1].strip()
    if not token:
        return None

    if SUPABASE_JWT_SECRET and jwt is not None:
        try:
            decode_kwargs: dict[str, Any] = {
                "algorithms": ["HS256"],
            }
            if SUPABASE_JWT_AUD:
                decode_kwargs["audience"] = SUPABASE_JWT_AUD
            else:
                decode_kwargs["options"] = {"verify_aud": False}
            claims = jwt.decode(
                token,
                SUPABASE_JWT_SECRET,
                **decode_kwargs,
            )
            user_id = claims.get("sub")
            if user_id:
                return {
                    "user_id": str(user_id),
                    "email": claims.get("email"),
                    "authenticated": True,
                }
        except Exception as exc:
            logger.debug("Verifikasi JWT lokal gagal (non-blocking): %s", exc)

    if supabase_client is not None:
        try:
            resp = await asyncio.to_thread(supabase_client.auth.get_user, token)
            user_obj = getattr(resp, "user", None)
            if user_obj is not None and getattr(user_obj, "id", None):
                return {
                    "user_id": str(user_obj.id),
                    "email": getattr(user_obj, "email", None),
                    "authenticated": True,
                }
        except Exception as exc:
            logger.debug("Verifikasi token via Supabase Auth gagal (non-blocking): %s", exc)

    return None


async def _require_authenticated_user(request: Optional[Request]) -> Optional[dict]:
    user_info = await verify_optional_supabase_user(request)
    if REQUIRE_AUTH and not (user_info and user_info.get("authenticated")):
        raise HTTPException(
            status_code=401,
            detail="Autentikasi diperlukan untuk mengakses endpoint ini.",
        )
    return user_info


def _check_rate_limit(request: Optional[Request], user_info: Optional[dict]) -> None:
    if RATE_LIMIT_MAX_REQUESTS <= 0 or request is None:
        return
    client_host = request.client.host if request.client else "unknown"
    key = (user_info or {}).get("user_id") or f"ip:{client_host}"
    now = time.monotonic()
    cutoff = now - RATE_LIMIT_WINDOW_SECONDS
    bucket = _RATE_LIMIT_BUCKETS.setdefault(key, deque())
    while bucket and bucket[0] < cutoff:
        bucket.popleft()
    if len(bucket) >= RATE_LIMIT_MAX_REQUESTS:
        raise HTTPException(
            status_code=429,
            detail="Terlalu banyak permintaan. Silakan tunggu sebentar.",
        )
    bucket.append(now)


async def _log_user_usage(
    user_info: Optional[dict],
    endpoint: str,
    model: str,
    mock_mode: bool,
    char_count: int = 0,
) -> None:
    """Catat log pemakaian token/kuota per user secara non-blocking."""
    user_id = (user_info or {}).get("user_id") or "anonymous-local"
    est_tokens = max(1, char_count // 4) if char_count > 0 else 0
    print(
        f"[usage] user={user_id} endpoint={endpoint} model={model} "
        f"mock={mock_mode} est_tokens={est_tokens}"
    )
    if supabase_client is not None and user_info and user_info.get("authenticated"):
        try:
            payload = {
                "user_id": user_id,
                "endpoint": endpoint,
                "model": model,
                "mock_mode": mock_mode,
                "estimated_tokens": est_tokens,
            }
            await asyncio.to_thread(
                lambda: supabase_client.table("usage_logs").insert(payload).execute()
            )
        except Exception:
            # Non-blocking: jangan ganggu request jika tabel/kebijakan RLS belum tersedia
            pass

app = FastAPI(title="NOC Multi-Agent Reasoning API")

ALLOW_CLIENT_LIVE = os.getenv("ALLOW_CLIENT_LIVE", "false").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
MAX_REQUEST_BODY_BYTES = 40 * 1024 * 1024  # 40 MB (cukup untuk 5 lampiran @ ~7 MB base64 + teks)
MAX_MESSAGES_COUNT = 100
MAX_HISTORY_COUNT = 100
MAX_MESSAGE_CHARS = 100_000
MAX_TOTAL_INPUT_CHARS = 250_000
MAX_SYSTEM_PROMPT_CHARS = 16_000


@app.middleware("http")
async def security_and_body_limit_middleware(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_REQUEST_BODY_BYTES:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "Ukuran body permintaan melebihi batas maksimal."},
                )
        except ValueError:
            return JSONResponse(
                status_code=400,
                content={"detail": "Header Content-Length tidak valid."},
            )
    if request.method in {"POST", "PUT", "PATCH"}:
        chunks: list[bytes] = []
        total_bytes = 0
        async for chunk in request.stream():
            total_bytes += len(chunk)
            if total_bytes > MAX_REQUEST_BODY_BYTES:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "Ukuran body permintaan melebihi batas maksimal."},
                )
            chunks.append(chunk)
        request._body = b"".join(chunks)

    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault(
        "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
    )
    return response


def _resolve_use_mock(client_mock_mode: Optional[bool]) -> bool:
    """Pastikan mock_mode klien tidak dapat memaksa server ke LIVE saat MOCK_MODE=True (kecuali ALLOW_CLIENT_LIVE=true)."""
    if client_mock_mode is True:
        return True
    if tools.MOCK_MODE and not ALLOW_CLIENT_LIVE:
        return True
    return tools.MOCK_MODE if client_mock_mode is None else bool(client_mock_mode)


ALLOWED_MESSAGE_ROLES = {"user", "assistant"}
_IMAGE_DATA_URL_RE = re.compile(
    r"^data:image/(?:png|jpeg|jpg|webp);base64,[A-Za-z0-9+/=]+$",
    re.IGNORECASE,
)


def _validate_message_list(items: list[dict], field_name: str, max_count: int) -> None:
    if len(items) > max_count:
        raise HTTPException(
            status_code=400,
            detail=f"Jumlah {field_name} melebihi batas maksimal ({max_count}).",
        )
    total_chars = 0
    for item in items:
        role = item.get("role")
        if role is not None and role not in ALLOWED_MESSAGE_ROLES:
            raise HTTPException(
                status_code=400,
                detail=f"Role tidak diizinkan pada {field_name}: hanya 'user' atau 'assistant'.",
            )
        img_urls = item.get("image_urls")
        if img_urls is not None:
            if not isinstance(img_urls, list) or len(img_urls) > MAX_FILES_PER_REQUEST:
                raise HTTPException(
                    status_code=400,
                    detail=f"Daftar image_urls pada {field_name} tidak valid atau melebihi batas ({MAX_FILES_PER_REQUEST}).",
                )
            for url in img_urls:
                if (
                    not isinstance(url, str)
                    or len(url) > MAX_FILE_BASE64_LEN + 64
                    or not _IMAGE_DATA_URL_RE.match(url.strip())
                ):
                    raise HTTPException(
                        status_code=400,
                        detail=f"Format image_urls pada {field_name} harus berupa data URI gambar base64 yang valid.",
                    )
        content = item.get("content")
        if content is None:
            continue
        text = str(content)
        if len(text) > MAX_MESSAGE_CHARS:
            raise HTTPException(
                status_code=400,
                detail=f"Isi {field_name} melebihi batas maksimal ({MAX_MESSAGE_CHARS} karakter per pesan).",
            )
        total_chars += len(text)
    if total_chars > MAX_TOTAL_INPUT_CHARS:
        raise HTTPException(
            status_code=400,
            detail=f"Total karakter {field_name} melebihi batas maksimal ({MAX_TOTAL_INPUT_CHARS}).",
        )


class EvaluateRequest(BaseModel):
    kasus: str
    mock_mode: Optional[bool] = None
    deep_think: bool = False
    web_search: bool = False
    search: Optional[bool] = None
    attachments: list[dict] = []
    history: list[dict] = []


class SingleChatRequest(BaseModel):
    model: str
    messages: list[dict]
    system_prompt: str = ""
    mock_mode: Optional[bool] = None
    has_attachments: bool = False
    web_search: bool = False
    search: Optional[bool] = None
    deep_think: bool = False
    file_categories: list[str] = []
    attachments: list[dict] = []
    binary_files: list[dict] = []


MAX_FILES_PER_REQUEST = 5
MAX_FILE_BASE64_LEN = 7 * 1024 * 1024  # ~7 MB base64 (setara 5 MB file)
MAX_TOTAL_EXTRACTED_CHARS = 60_000
TRUNCATED_SUFFIX = "\n\n[dipotong]"
SENSITIVE_CONFIG_EXTS = {".rsc", ".conf", ".ini", ".cfg"}


def _parse_uploaded_attachments(items: list[dict]):
    """Decode base64 file_base64 dan ekstrak konten lewat file_parser.extract_file_content."""
    if len(items) > MAX_FILES_PER_REQUEST:
        return (
            [],
            [],
            [],
            0,
            [],
            f"Maksimal {MAX_FILES_PER_REQUEST} file per permintaan (diterima {len(items)} file).",
        )

    extracted_blocks: list[str] = []
    extracted_images: list[str] = []
    parsed_categories: list[str] = []
    extracted_items: list[dict] = []
    extracted_char_count = 0
    remaining_chars = MAX_TOTAL_EXTRACTED_CHARS

    for item in items:
        fname = str(item.get("file_name") or item.get("name") or "file")
        b64 = str(item.get("file_base64") or item.get("base64") or "")
        if not b64:
            continue
        if len(b64) > MAX_FILE_BASE64_LEN:
            return (
                [],
                [],
                [],
                0,
                [],
                f"File '{fname}' melebihi batas ukuran base64 maksimal (~7 MB / 5 MB).",
            )
        try:
            clean_b64 = "".join(b64.split())
            raw_bytes = base64.b64decode(clean_b64, validate=True)
            parsed = file_parser.extract_file_content(fname, raw_bytes)
            if parsed["type"] == "image":
                parsed_categories.append("image")
                extracted_images.append(parsed["data_url"])
            else:
                cat = parsed.get("category", "document")
                parsed_categories.append(cat)
                txt = parsed.get("text", "")
                extracted_char_count += len(txt)
                if remaining_chars > 0:
                    if len(txt) > remaining_chars:
                        txt = txt[:remaining_chars] + TRUNCATED_SUFFIX
                        remaining_chars = 0
                    else:
                        remaining_chars -= len(txt)
                    extracted_items.append(
                        {"file_name": fname, "text": txt, "category": cat}
                    )
                    extracted_blocks.append(
                        f"\n\n[Isi Dokumen: {fname}]\n```\n{txt}\n```"
                    )
                elif extracted_blocks and not extracted_blocks[-1].endswith(f"{TRUNCATED_SUFFIX}\n```"):
                    extracted_blocks.append(
                        f"\n\n[Isi Dokumen: {fname}]\n```\n[dipotong]\n```"
                    )
        except file_parser.FileParseError as exc:
            return [], [], [], 0, [], str(exc)
        except Exception:
            logger.exception("[upload] Gagal memproses file '%s'", fname)
            return [], [], [], 0, [], f"Gagal memproses file '{fname}'."

    return (
        extracted_blocks,
        extracted_images,
        parsed_categories,
        extracted_char_count,
        extracted_items,
        None,
    )


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "mock_mode": tools.MOCK_MODE,
        "analysts": [
            {"index": i, "label": cfg["label"], "model": cfg["model"]}
            for i, cfg in enumerate(tools.DAFTAR_ANALIS)
        ],
        "jury_model": tools.MODEL_JURI_JEV if tools.OPENCODE_ZEN_KEY else tools.MODEL_JURI_QWEN,
        "synthesis_model": tools.MODEL_SINTESIS,
    }


QUOTA_CONFIG_PATH = Path(__file__).resolve().parent / "quota.json"
QUOTA_EXAMPLE_PATH = Path(__file__).resolve().parent / "quota.example.json"


def _load_quota_config() -> dict:
    for path in (QUOTA_CONFIG_PATH, QUOTA_EXAMPLE_PATH):
        try:
            if path.exists():
                return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


@app.get("/api/usage")
async def get_usage(request: Request = None):
    user_info = await _require_authenticated_user(request)
    cfg = _load_quota_config()
    alibaba_cfg = cfg.get("alibaba", {})
    vercel_cfg = cfg.get("vercel", {})
    groq_cfg = cfg.get("groq", {})
    openrouter_cfg = cfg.get("openrouter", {})

    return {
        "source": cfg.get("source", "manual"),
        "mock_mode": tools.MOCK_MODE,
        "supabase": {
            "configured": bool(supabase_client),
            "authenticated": bool(user_info),
            "user_id": (user_info or {}).get("user_id"),
        },
        "alibaba": {
            "configured": bool(tools.ALIBABA_KEY),
            "endpoint": alibaba_cfg.get(
                "endpoint", "ap-southeast-1.maas.aliyuncs.com"
            ),
            "models": alibaba_cfg.get("models", []),
        },
        "vercel": {
            "configured": bool(tools.VERCEL_KEY),
            "credit_estimate": vercel_cfg.get("credit_estimate", "$0.00"),
            "models": vercel_cfg.get("models", []),
        },
        "groq": {
            "configured": bool(tools.GROQ_KEY),
            "status": "Active" if tools.GROQ_KEY else "Missing GROQ_API_KEY",
            "model": groq_cfg.get(
                "model", "qwen/qwen3.8-27b, openai/gpt-oss-120b"
            ),
        },
        "openrouter": {
            "configured": bool(tools.OPENROUTER_KEY),
            "status": (
                "Active"
                if tools.OPENROUTER_KEY
                else "Missing OPENROUTER_API_KEY"
            ),
            "models": openrouter_cfg.get("models", []),
        },
    }


@app.post("/api/chat/stream")
async def chat_stream(req: SingleChatRequest, request: Request = None):
    allowed_models = set(tools.SINGLE_MODEL_ROUTING.keys()) | {"auto", "council-multi-agent"}
    if req.model not in allowed_models:
        raise HTTPException(
            status_code=400,
            detail="Model tidak dikenal atau tidak diizinkan.",
        )
    if len(req.system_prompt) > MAX_SYSTEM_PROMPT_CHARS:
        raise HTTPException(
            status_code=400,
            detail=f"system_prompt melebihi batas maksimal ({MAX_SYSTEM_PROMPT_CHARS} karakter).",
        )
    _validate_message_list(req.messages, "messages", MAX_MESSAGES_COUNT)

    user_info = await _require_authenticated_user(request)
    _check_rate_limit(request, user_info)
    use_mock = _resolve_use_mock(req.mock_mode)
    web_search_enabled = bool(req.web_search or req.search)

    messages = [dict(m) for m in req.messages]
    parsed_categories = list(req.file_categories)
    has_images = req.has_attachments or any(bool(m.get("image_urls")) for m in messages)
    extracted_char_count = 0
    parse_error: str | None = None

    raw_user_query = ""
    prior_messages: list[dict] = []
    for idx in range(len(messages) - 1, -1, -1):
        if messages[idx].get("role") == "user":
            raw_user_query = str(messages[idx].get("content", "")).strip()
            prior_messages = messages[:idx]
            break

    raw_attachments = req.attachments or req.binary_files
    sensitive = any(
        Path(str(item.get("file_name") or item.get("name") or "")).suffix.lower()
        in SENSITIVE_CONFIG_EXTS
        for item in raw_attachments
    ) or any(
        file_parser.is_sensitive_text(str(m.get("content", "")))
        for m in messages
    ) or file_parser.is_sensitive_text(req.system_prompt)

    for m in messages:
        if isinstance(m.get("content"), str):
            m["content"] = file_parser.redact_secrets(m["content"])
    raw_user_query = file_parser.redact_secrets(raw_user_query)
    prior_messages = [
        {**m, "content": file_parser.redact_secrets(str(m.get("content", "")))}
        for m in prior_messages
    ]

    extracted_items: list[dict] = []
    if raw_attachments and messages:
        (
            extracted_blocks,
            extracted_images,
            new_cats,
            extracted_char_count,
            extracted_items,
            parse_error,
        ) = await asyncio.to_thread(_parse_uploaded_attachments, raw_attachments)
        if not sensitive and any(
            file_parser.is_sensitive_text(block) for block in extracted_blocks
        ):
            sensitive = True
        parsed_categories.extend(new_cats)
        if extracted_images:
            has_images = True

        if not parse_error:
            for idx in range(len(messages) - 1, -1, -1):
                if messages[idx].get("role") == "user":
                    if extracted_blocks:
                        messages[idx]["content"] = (
                            str(messages[idx].get("content", ""))
                            + "".join(extracted_blocks)
                        )
                    if extracted_images:
                        existing_imgs = list(messages[idx].get("image_urls") or [])
                        messages[idx]["image_urls"] = existing_imgs + extracted_images
                    break

    last_user_text = ""
    for msg in reversed(messages):
        if msg.get("role") == "user":
            last_user_text = str(msg.get("content", ""))
            break

    if extracted_char_count == 0 and "document" in parsed_categories:
        extracted_char_count = len(last_user_text)

    candidates, prefix = tools.resolve_auto_route(
        req.model,
        last_user_text,
        has_attachments=has_images,
        web_search=web_search_enabled,
        file_categories=parsed_categories,
        extracted_char_count=extracted_char_count,
        sensitive=sensitive,
    )
    primary_model = candidates[0]
    routed_label, provider_name = tools.format_model_badge(primary_model, prefix)

    async def event_generator():
        if parse_error:
            yield _sse("error", {"message": parse_error})
            yield _sse("done", {})
            return

        yield _sse(
            "init",
            {
                "mock_mode": use_mock,
                "routed_model": primary_model,
                "routed_label": routed_label,
                "provider": provider_name,
            },
        )
        if extracted_items:
            yield _sse("attachment_text", {"attachments": extracted_items})

        effective_system_prompt = file_parser.redact_secrets(req.system_prompt.strip())
        auto_search = (
            not web_search_enabled
            and not sensitive
            and bool(raw_user_query)
            and tools.should_auto_web_search(raw_user_query)
        )
        effective_web_search = (web_search_enabled or auto_search) and not sensitive
        if effective_web_search and not use_mock and raw_user_query:
            try:
                rewritten_query = tools.rewrite_search_query(
                    raw_user_query, prior_messages
                )
                sources = await tools.web_search_with_comparison_fallback(
                    rewritten_query,
                    max_results=3 if auto_search else 6,
                    news_results=2 if auto_search else 4,
                )
                today_str = datetime.now().strftime("%Y-%m-%d")
                search_block = tools.build_search_system_prompt_block(
                    sources, today_str=today_str
                )
                if search_block:
                    effective_system_prompt = (
                        f"{effective_system_prompt}\n\n{search_block}".strip()
                        if effective_system_prompt
                        else search_block
                    )
            except Exception as exc:
                logger.warning("[single_chat] Web search gagal: %s", type(exc).__name__)

        try:
            iterator = (
                tools.mock_stream_single_model(
                    primary_model,
                    last_user_text,
                    has_attachments=has_images,
                    web_search=effective_web_search,
                    deep_think=req.deep_think,
                )
                if use_mock
                else tools.stream_single_model(
                    candidates,
                    messages,
                    system_prompt=effective_system_prompt,
                    deep_think=req.deep_think,
                    web_search=effective_web_search,
                )
            )
            async for kind, delta in iterator:
                if kind == "fallback":
                    yield _sse("fallback", delta)
                elif kind == "active_model":
                    fb_label, fb_provider = tools.format_model_badge(delta, prefix)
                    yield _sse(
                        "init",
                        {
                            "mock_mode": use_mock,
                            "routed_model": delta,
                            "routed_label": fb_label,
                            "provider": fb_provider,
                        },
                    )
                elif kind == "reasoning":
                    yield _sse("reasoning", {"delta": delta})
                else:
                    yield _sse("chunk", {"delta": delta})
        except Exception:
            logger.exception("[single_chat] Streaming gagal")
            yield _sse("error", {"message": "Terjadi kesalahan saat memproses permintaan."})

        await _log_user_usage(
            user_info,
            "/api/chat/stream",
            primary_model,
            use_mock,
            char_count=len(last_user_text),
        )
        yield _sse("done", {})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/evaluate/stream")
async def evaluate_stream(req: EvaluateRequest, request: Request = None):
    if len(req.kasus) > MAX_MESSAGE_CHARS:
        raise HTTPException(
            status_code=400,
            detail=f"Teks kasus melebihi batas maksimal ({MAX_MESSAGE_CHARS} karakter).",
        )
    _validate_message_list(req.history, "history", MAX_HISTORY_COUNT)

    user_info = await _require_authenticated_user(request)
    _check_rate_limit(request, user_info)
    kasus_raw = req.kasus.strip()
    history_sensitive = any(
        file_parser.is_sensitive_text(str(h.get("content") or ""))
        for h in (req.history or [])
    )
    sensitive = (
        any(
            Path(str(item.get("file_name") or item.get("name") or "")).suffix.lower()
            in SENSITIVE_CONFIG_EXTS
            for item in (req.attachments or [])
        )
        or file_parser.is_sensitive_text(kasus_raw)
        or history_sensitive
    )
    kasus_asli = file_parser.redact_secrets(kasus_raw)
    kasus = kasus_asli
    use_mock = _resolve_use_mock(req.mock_mode)
    deep_think = bool(req.deep_think)
    web_search = bool(req.web_search or req.search)

    eval_parse_error: str | None = None
    attachment_names: list[str] = []
    eval_extracted_items: list[dict] = []
    if req.attachments:
        attachment_names = [
            str(item.get("file_name") or item.get("name") or "file")
            for item in req.attachments
            if str(item.get("file_base64") or item.get("base64") or "")
        ]
        extracted_blocks, _, _, _, eval_extracted_items, eval_parse_error = await asyncio.to_thread(
            _parse_uploaded_attachments, req.attachments
        )
        if not sensitive and any(
            file_parser.is_sensitive_text(block) for block in extracted_blocks
        ):
            sensitive = True
        if not eval_parse_error and extracted_blocks:
            kasus = f"{kasus_asli}{''.join(extracted_blocks)}".strip()

    active_analysts = [
        cfg for cfg in tools.DAFTAR_ANALIS
        if not (sensitive and ":free" in cfg["model"])
    ]

    async def event_generator():
        if eval_parse_error:
            yield _sse("error", {"message": eval_parse_error})
            yield _sse("done", {})
            return
        analysts_meta = [
            {"index": i, "label": cfg["label"], "model": cfg["model"]}
            for i, cfg in enumerate(active_analysts)
        ]
        yield _sse(
            "init",
            {
                "mock_mode": use_mock,
                "deep_think": deep_think,
                "web_search": web_search,
                "analysts": analysts_meta,
                "jury_model": tools.MODEL_JURI_JEV if tools.OPENCODE_ZEN_KEY else tools.MODEL_JURI_QWEN,
                "synthesis_model": tools.MODEL_SINTESIS,
            },
        )
        if eval_extracted_items:
            yield _sse("attachment_text", {"attachments": eval_extracted_items})

        if not kasus:
            yield _sse("error", {"message": "Pertanyaan tidak boleh kosong."})
            yield _sse("done", {})
            return

        # Tahap 0 (Opsional / Auto): Web Search
        kasus_dengan_konteks = kasus
        auto_eval_search = (
            not web_search
            and not sensitive
            and bool(kasus_asli)
            and tools.should_auto_web_search(kasus_asli)
        )
        effective_eval_search = (web_search or auto_eval_search) and not sensitive
        if web_search and sensitive:
            yield _sse(
                "search_result",
                {
                    "sources": [],
                    "mode": "blocked",
                    "error": "Pencarian web dinonaktifkan otomatis untuk melindungi konten sensitif.",
                },
            )
        if effective_eval_search:
            base_query = (kasus_asli or kasus)[:400]
            search_query = tools.rewrite_search_query(base_query, req.history)
            yield _sse("search_start", {"query": search_query})
            try:
                sources = (
                    await tools.mock_web_search(search_query)
                    if use_mock
                    else await tools.web_search_with_comparison_fallback(
                        search_query,
                        max_results=3 if auto_eval_search else 6,
                        news_results=2 if auto_eval_search else 4,
                    )
                )
                yield _sse(
                    "search_result",
                    {
                        "sources": sources,
                        "mode": "mock" if use_mock else "live",
                    },
                )
                today_str = datetime.now().strftime("%Y-%m-%d")
                konteks_block = tools.build_search_system_prompt_block(
                    sources, today_str=today_str
                )
                if konteks_block:
                    kasus_dengan_konteks = f"{kasus}\n\n{konteks_block}"
            except Exception as exc:
                logger.warning("[evaluate] Web search gagal: %s", type(exc).__name__)
                yield _sse(
                    "search_result",
                    {
                        "sources": [],
                        "mode": "error",
                        "error": "Pencarian web gagal.",
                    },
                )

        # K-2: sertakan maksimal 2 turn terakhir (maks 3.000 karakter) untuk para analis saja
        kasus_untuk_analis = kasus_dengan_konteks
        if req.history:
            history_lines: list[str] = []
            for h in req.history[-4:]:
                role_label = "User" if h.get("role") == "user" else "Assistant"
                content_txt = file_parser.redact_secrets(str(h.get("content") or "").strip())
                if content_txt:
                    history_lines.append(f"{role_label}: {content_txt}")
            if history_lines:
                joined_history = "\n".join(history_lines)
                if len(joined_history) > 3000:
                    joined_history = joined_history[-3000:]
                kasus_untuk_analis = (
                    f"[Riwayat Percakapan Sebelumnya]\n{joined_history}\n\n"
                    f"[Pertanyaan Saat Ini]\n{kasus_dengan_konteks}"
                )

        queue: asyncio.Queue = asyncio.Queue()
        results: dict[int, dict] = {}
        active_tasks = len(active_analysts)

        async def run_one(idx: int, cfg: dict):
            async def on_chunk(delta: str):
                await queue.put(
                    (
                        "analyst_chunk",
                        {
                            "index": idx,
                            "label": cfg["label"],
                            "model": cfg["model"],
                            "delta": delta,
                        },
                    )
                )

            async def on_reasoning(delta: str):
                await queue.put(
                    (
                        "analyst_reasoning",
                        {
                            "index": idx,
                            "label": cfg["label"],
                            "delta": delta,
                        },
                    )
                )

            try:
                if use_mock:
                    res = await tools.mock_stream_analis(
                        cfg,
                        idx,
                        kasus_untuk_analis,
                        on_chunk,
                        deep_think=deep_think,
                        on_reasoning=on_reasoning,
                    )
                else:
                    res = await tools.tanya_analis_stream(
                        cfg,
                        kasus_untuk_analis,
                        on_chunk,
                        deep_think=deep_think,
                        on_reasoning=on_reasoning,
                    )
                results[idx] = res
                await queue.put(
                    (
                        "analyst_done",
                        {
                            "index": idx,
                            "label": cfg["label"],
                            "status": "done",
                        },
                    )
                )
            except Exception:
                logger.exception("[evaluate] Analis %s gagal", cfg["label"])
                await queue.put(
                    (
                        "analyst_done",
                        {
                            "index": idx,
                            "label": cfg["label"],
                            "status": "error",
                            "error": "Analis gagal merespons.",
                        },
                    )
                )

        tasks = [
            asyncio.create_task(run_one(i, cfg))
            for i, cfg in enumerate(active_analysts)
        ]

        try:
            finished_count = 0
            while finished_count < active_tasks:
                ev_name, payload = await queue.get()
                if ev_name == "analyst_done":
                    finished_count += 1
                yield _sse(ev_name, payload)
        finally:
            for t in tasks:
                if not t.done():
                    t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

        laporan_debat = []
        model_sukses = []
        for i in range(len(active_analysts)):
            if i in results:
                h = results[i]
                model_sukses.append(h["label"])
                laporan_debat.append(f"=== Pendapat {h['label']} ===\n{h['jawaban']}")

        if not laporan_debat:
            yield _sse("error", {"message": "Semua analis gagal merespons."})
            yield _sse("done", {})
            return

        gabungan_teks = "\n\n".join(laporan_debat)

        # Tahap 2: Evaluasi Probabilitas Juri (Jev 1.13 Free OpenCode Zen -> fallback instructor + Pydantic)
        primary_jury = tools.MODEL_JURI_JEV if tools.OPENCODE_ZEN_KEY else tools.MODEL_JURI_QWEN
        yield _sse("jury_start", {"model": primary_jury})
        try:
            if use_mock:
                (
                    prob_model,
                    prob_risiko,
                    skor_sepakat,
                    confidence,
                    juri_aktif,
                ) = await tools.mock_evaluasi_juri(kasus, model_sukses)
            elif tools.OPENCODE_ZEN_KEY:
                try:
                    (
                        prob_model,
                        prob_risiko,
                        skor_sepakat,
                        confidence,
                        juri_aktif,
                    ) = await tools.evaluasi_via_jev(
                        kasus, gabungan_teks, model_sukses
                    )
                except Exception:
                    (
                        prob_model,
                        prob_risiko,
                        skor_sepakat,
                        confidence,
                        juri_aktif,
                    ) = await tools.evaluasi_via_instructor(
                        kasus, gabungan_teks, model_sukses
                    )
            else:
                (
                    prob_model,
                    prob_risiko,
                    skor_sepakat,
                    confidence,
                    juri_aktif,
                ) = await tools.evaluasi_via_instructor(
                    kasus, gabungan_teks, model_sukses
                )

            yield _sse(
                "jury_result",
                {
                    "juri_aktif": juri_aktif,
                    "prob_model": prob_model,
                    "prob_risiko": prob_risiko,
                    "skor_sepakat": skor_sepakat,
                    "confidence": confidence,
                },
            )
        except Exception:
            logger.exception("[evaluate] Evaluasi juri gagal")
            yield _sse("error", {"message": "Evaluasi juri gagal."})
            yield _sse("done", {})
            return

        # Tahap 3: Streaming Jawaban Final Ketua Sidang + Simpan Laporan MD
        yield _sse("synthesis_start", {"model": tools.MODEL_SINTESIS})
        potongan_final = []
        try:
            chunk_iter = (
                tools.mock_sintesis_stream_chunks(
                    kasus_dengan_konteks, gabungan_teks, deep_think=deep_think
                )
                if use_mock
                else tools.sintesis_stream_chunks(
                    kasus_dengan_konteks, gabungan_teks, deep_think=deep_think
                )
            )
            async for kind, delta in chunk_iter:
                if kind == "reasoning":
                    yield _sse("synthesis_reasoning", {"delta": delta})
                else:
                    potongan_final.append(delta)
                    yield _sse("synthesis_chunk", {"delta": delta})

            jawaban_final = "".join(potongan_final).strip()
            report_title = (
                kasus_asli
                or (", ".join(attachment_names) if attachment_names else "Lampiran")
            )
            saved_file = tools.simpan_laporan_md(
                report_title,
                juri_aktif,
                prob_model,
                prob_risiko,
                skor_sepakat,
                confidence,
                jawaban_final,
                attachment_names=attachment_names,
            )
            yield _sse("synthesis_done", {"saved_file": saved_file})
        except Exception:
            logger.exception("[evaluate] Sintesis gagal")
            yield _sse("error", {"message": "Sintesis gagal."})

        await _log_user_usage(
            user_info,
            "/api/evaluate/stream",
            "council-multi-agent",
            use_mock,
            char_count=len(kasus),
        )
        yield _sse("done", {})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
