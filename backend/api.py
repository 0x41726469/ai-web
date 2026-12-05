import asyncio
import base64
import json
from pathlib import Path
from typing import Optional
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

import file_parser
import tools

app = FastAPI(title="NOC Multi-Agent Reasoning API")


class EvaluateRequest(BaseModel):
    kasus: str
    mock_mode: Optional[bool] = None
    deep_think: bool = False
    web_search: bool = False
    attachments: list[dict] = []
    history: list[dict] = []


class SingleChatRequest(BaseModel):
    model: str
    messages: list[dict]
    system_prompt: str = ""
    mock_mode: Optional[bool] = None
    has_attachments: bool = False
    web_search: bool = False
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
            raw_bytes = base64.b64decode(b64)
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
        except Exception as exc:
            return [], [], [], 0, [], f"Gagal memproses file '{fname}': {exc}"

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
        "jury_model": tools.MODEL_JURI_PPLX,
        "synthesis_model": tools.MODEL_SINTESIS,
    }


QUOTA_CONFIG_PATH = Path(__file__).resolve().parent / "quota.json"


def _load_quota_config() -> dict:
    try:
        return json.loads(QUOTA_CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


@app.get("/api/usage")
async def get_usage():
    cfg = _load_quota_config()
    alibaba_cfg = cfg.get("alibaba", {})
    vercel_cfg = cfg.get("vercel", {})
    groq_cfg = cfg.get("groq", {})
    openrouter_cfg = cfg.get("openrouter", {})

    return {
        "source": cfg.get("source", "manual"),
        "mock_mode": tools.MOCK_MODE,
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
async def chat_stream(req: SingleChatRequest):
    use_mock = tools.MOCK_MODE if req.mock_mode is None else req.mock_mode

    messages = [dict(m) for m in req.messages]
    parsed_categories = list(req.file_categories)
    has_images = req.has_attachments
    extracted_char_count = 0
    parse_error: str | None = None

    raw_attachments = req.attachments or req.binary_files
    sensitive = any(
        Path(str(item.get("file_name") or item.get("name") or "")).suffix.lower()
        in SENSITIVE_CONFIG_EXTS
        for item in raw_attachments
    )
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
        web_search=req.web_search,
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
        try:
            iterator = (
                tools.mock_stream_single_model(
                    primary_model,
                    last_user_text,
                    has_attachments=has_images,
                    web_search=req.web_search,
                    deep_think=req.deep_think,
                )
                if use_mock
                else tools.stream_single_model(
                    candidates,
                    messages,
                    system_prompt=req.system_prompt,
                    deep_think=req.deep_think,
                    web_search=req.web_search,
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
        except Exception as exc:
            yield _sse("error", {"message": str(exc)})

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
async def evaluate_stream(req: EvaluateRequest):
    kasus_asli = req.kasus.strip()
    kasus = kasus_asli
    use_mock = tools.MOCK_MODE if req.mock_mode is None else req.mock_mode
    deep_think = bool(req.deep_think)
    web_search = bool(req.web_search)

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
        if not eval_parse_error and extracted_blocks:
            kasus = f"{kasus_asli}{''.join(extracted_blocks)}".strip()

    async def event_generator():
        if eval_parse_error:
            yield _sse("error", {"message": eval_parse_error})
            yield _sse("done", {})
            return
        analysts_meta = [
            {"index": i, "label": cfg["label"], "model": cfg["model"]}
            for i, cfg in enumerate(tools.DAFTAR_ANALIS)
        ]
        yield _sse(
            "init",
            {
                "mock_mode": use_mock,
                "deep_think": deep_think,
                "web_search": web_search,
                "analysts": analysts_meta,
                "jury_model": tools.MODEL_JURI_PPLX,
                "synthesis_model": tools.MODEL_SINTESIS,
            },
        )
        if eval_extracted_items:
            yield _sse("attachment_text", {"attachments": eval_extracted_items})

        if not kasus:
            yield _sse("error", {"message": "Pertanyaan tidak boleh kosong."})
            yield _sse("done", {})
            return

        # Tahap 0 (Opsional): Web Search
        kasus_dengan_konteks = kasus
        if web_search:
            yield _sse("search_start", {"query": kasus})
            try:
                sources = (
                    await tools.mock_web_search(kasus)
                    if use_mock
                    else await tools.web_search_live(kasus)
                )
                yield _sse(
                    "search_result",
                    {
                        "sources": sources,
                        "mode": "mock" if use_mock else "live",
                    },
                )
                if sources:
                    konteks_lines = "\n".join(
                        f"- {s['title']} ({s['url']}): {s['snippet']}"
                        for s in sources
                    )
                    kasus_dengan_konteks = (
                        f"{kasus}\n\n"
                        f"[Konteks Web Search Terbaru]\n{konteks_lines}"
                    )
            except Exception as exc:
                yield _sse(
                    "search_result",
                    {
                        "sources": [],
                        "mode": "error",
                        "error": str(exc),
                    },
                )

        # K-2: sertakan maksimal 2 turn terakhir (maks 3.000 karakter) untuk para analis saja
        kasus_untuk_analis = kasus_dengan_konteks
        if req.history:
            history_lines: list[str] = []
            for h in req.history[-4:]:
                role_label = "User" if h.get("role") == "user" else "Assistant"
                content_txt = str(h.get("content") or "").strip()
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
        active_tasks = len(tools.DAFTAR_ANALIS)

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
            except Exception as exc:
                await queue.put(
                    (
                        "analyst_done",
                        {
                            "index": idx,
                            "label": cfg["label"],
                            "status": "error",
                            "error": str(exc),
                        },
                    )
                )

        tasks = [
            asyncio.create_task(run_one(i, cfg))
            for i, cfg in enumerate(tools.DAFTAR_ANALIS)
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
        for i in range(len(tools.DAFTAR_ANALIS)):
            if i in results:
                h = results[i]
                model_sukses.append(h["label"])
                laporan_debat.append(f"=== Pendapat {h['label']} ===\n{h['jawaban']}")

        if not laporan_debat:
            yield _sse("error", {"message": "Semua analis gagal merespons."})
            yield _sse("done", {})
            return

        gabungan_teks = "\n\n".join(laporan_debat)

        # Tahap 2: Evaluasi Probabilitas Juri
        yield _sse("jury_start", {"model": tools.MODEL_JURI_PPLX})
        try:
            if use_mock:
                (
                    prob_model,
                    prob_risiko,
                    skor_sepakat,
                    confidence,
                    juri_aktif,
                ) = await tools.mock_evaluasi_juri(kasus, model_sukses)
            else:
                try:
                    (
                        prob_model,
                        prob_risiko,
                        skor_sepakat,
                        confidence,
                        juri_aktif,
                    ) = await tools.evaluasi_via_perplexity(
                        kasus, gabungan_teks, model_sukses
                    )
                except Exception:
                    try:
                        (
                            prob_model,
                            prob_risiko,
                            skor_sepakat,
                            confidence,
                            juri_aktif,
                        ) = await tools.evaluasi_via_perplexity(
                            kasus,
                            gabungan_teks,
                            model_sukses,
                            tools.MODEL_JURI_CADANGAN,
                        )
                    except Exception:
                        (
                            prob_model,
                            prob_risiko,
                            skor_sepakat,
                            confidence,
                            juri_aktif,
                        ) = await tools.evaluasi_via_typesafe_fallback(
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
        except Exception as exc:
            yield _sse("error", {"message": f"Evaluasi juri gagal: {exc}"})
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
        except Exception as exc:
            yield _sse("error", {"message": f"Sintesis gagal: {exc}"})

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
