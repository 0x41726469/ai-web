import os
import re
import io
import json
import zlib
import base64
import random
import zipfile
import asyncio
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
import openai
from openai import AsyncOpenAI
from system_one_adapter import AsyncSystemOneAdapterClient, Choice, Noul
from system_one_adapter.providers.openai import AsyncOpenAIProvider

load_dotenv()

MOCK_MODE = os.getenv("MOCK_MODE", "True").strip().lower() in {"1", "true", "yes", "on"}

# --- KONFIGURASI ENDPOINT & API KEY ---
ALIBABA_URL = "https://llm-18uya18w2pnfy908.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1"
ALIBABA_KEY = os.getenv("DASHSCOPE_API_KEY", "")

GROQ_URL = "https://api.groq.com/openai/v1"
GROQ_KEY = os.getenv("GROQ_API_KEY", "")

OPENROUTER_URL = "https://openrouter.ai/api/v1"
OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY", "")

VERCEL_SYSTEMONE_URL = "https://ai-gateway.vercel.sh/typesafe/v1/systemone"
VERCEL_OPENAI_URL = "https://ai-gateway.vercel.sh/v1"
VERCEL_KEY = os.getenv("AI_GATEWAY_API_KEY", "")

# --- 5 MODEL ANALIS LINTAS-VENDOR (NETCORE ENGINE) ---
DAFTAR_ANALIS = [
    {
        "label": "qwen4-max (Alibaba)",
        "model": "qwen4-max",
        "base_url": ALIBABA_URL,
        "api_key": ALIBABA_KEY,
        "delay_awal": 0.0,
    },
    {
        "label": "glm-5.4 (Alibaba)",
        "model": "glm-5.4",
        "base_url": ALIBABA_URL,
        "api_key": ALIBABA_KEY,
        "delay_awal": 0.0,
    },
    {
        "label": "nemotron-3-ultra-550b (OpenRouter)",
        "model": "nvidia/nemotron-3-ultra-550b-a55b:free",
        "base_url": OPENROUTER_URL,
        "api_key": OPENROUTER_KEY,
        "delay_awal": 0.0,
    },
    {
        "label": "gpt-oss-120b (Groq)",
        "model": "openai/gpt-oss-120b",
        "base_url": GROQ_URL,
        "api_key": GROQ_KEY,
        "delay_awal": 0.0,
    },
    {
        "label": "particle-1 (OpenRouter)",
        "model": "particle-ai/particle-1:free",
        "base_url": OPENROUTER_URL,
        "api_key": OPENROUTER_KEY,
        "delay_awal": 0.0,
    },
]

# --- KONFIGURASI JURI & KETUA SIDANG ---
MODEL_JURI_PPLX = "perplexity/pplx-decider-flash-v1.3"
MODEL_JURI_CADANGAN = "perplexity/pplx-decider-v1.3"
MODEL_JURI_QWEN = "qwen4-max"
MODEL_SINTESIS = "deepseek-v4.1-flash-1017"

juri_raw_client = AsyncOpenAI(api_key=ALIBABA_KEY or "mock-key", base_url=ALIBABA_URL)


def buat_provider_typesafe(nama_model: str, base_url: str, api_key: str) -> AsyncOpenAIProvider:
    return AsyncOpenAIProvider(
        nama_model,
        api_key=api_key,
        base_url=base_url,
        api="chat_completions",
    )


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
                    {
                        "role": "system",
                        "content": (
                            "Kamu adalah engineer & analis tajam. Berikan analisis akar masalah, "
                            "langkah solusi konkret, dan potensi risikonya secara padat (maksimal 3 poin utama)."
                        ),
                    },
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


def _post_perplexity_sync(payload_bytes: bytes) -> dict:
    req = urllib.request.Request(
        VERCEL_SYSTEMONE_URL,
        data=payload_bytes,
        headers={
            "Authorization": f"Bearer {VERCEL_KEY}",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as res:
        return json.loads(res.read().decode("utf-8"))


async def evaluasi_via_perplexity(
    kasus: str,
    gabungan_teks: str,
    model_sukses: list[str],
    model: str = MODEL_JURI_PPLX,
) -> tuple[dict, dict, float, float, str]:
    payload = json.dumps({
        "model": model,
        "state": [
            f"Pertanyaan: {kasus}",
            f"Kumpulan Jawaban Analis:\n{gabungan_teks}",
        ],
        "questions": {
            "model_terbaik": {
                "type": "choice",
                "instructions": "Beri bobot probabilitas model mana yang analisisnya paling logis, akurat, dan aman.",
                "criteria": {m: f"Analisis dari {m}" for m in model_sukses},
            },
            "tingkat_risiko": {
                "type": "choice",
                "instructions": "Seberapa tinggi tingkat risiko dari solusi yang disarankan para analis?",
                "criteria": {
                    "rendah": "Risiko teknis & operasional rendah",
                    "sedang": "Risiko moderat, perlu kehati-hatian",
                    "tinggi": "Risiko tinggi atau rawan gangguan",
                },
            },
            "sepakat": {
                "type": "noul",
                "instructions": "Apakah inti solusi dari semua model lintas-vendor ini saling selaras?",
                "criteria": {
                    "true": "Inti solusi selaras",
                    "false": "Ada kontradiksi besar antar analis",
                },
            },
        },
    }).encode("utf-8")

    raw_json = await asyncio.to_thread(_post_perplexity_sync, payload)
    ans = raw_json["answers"]

    prob_model = ans["model_terbaik"]["probabilities"]
    prob_risiko = ans["tingkat_risiko"]["probabilities"]
    skor_sepakat = float(ans["sepakat"]["noul"])
    confidence = float(ans["model_terbaik"].get("confidence", 0.0))
    model_aktual = raw_json.get("model", model)
    return prob_model, prob_risiko, skor_sepakat, confidence, model_aktual


async def evaluasi_via_typesafe_fallback(
    kasus: str,
    gabungan_teks: str,
    model_sukses: list[str],
) -> tuple[dict, dict, float, float, str]:
    async with AsyncSystemOneAdapterClient(
        structured_outputs=True,
        llm_answer_mode="probabilities",
        normalize_probabilities=True,
        n_retry_malformed_structure=2,
    ) as juri:
        eval_ts = await juri.system_one(
            state={
                "pertanyaan": kasus,
                "kumpulan_jawaban": gabungan_teks,
            },
            questions={
                "model_terbaik": Choice(
                    instructions="Beri bobot probabilitas model mana yang analisisnya paling logis, akurat, dan aman.",
                    criteria={m: None for m in model_sukses},
                ),
                "tingkat_risiko": Choice(
                    instructions="Seberapa tinggi tingkat risiko dari solusi yang disarankan para analis?",
                    criteria={"rendah": None, "sedang": None, "tinggi": None},
                ),
                "sepakat": Noul(
                    instructions="Apakah inti solusi dari semua model lintas-provider ini saling selaras?"
                ),
            },
            model=buat_provider_typesafe(MODEL_JURI_QWEN, ALIBABA_URL, ALIBABA_KEY),
        )

    prob_model = eval_ts.choices["model_terbaik"].probabilities
    confidence = max(prob_model.values()) if prob_model else 0.0
    return (
        prob_model,
        eval_ts.choices["tingkat_risiko"].probabilities,
        eval_ts.nouls["sepakat"].noul,
        confidence,
        f"{MODEL_JURI_QWEN} (TypeSafe Fallback)",
    )


async def sintesis_streaming(kasus: str, gabungan_teks: str) -> str:
    stream = await juri_raw_client.chat.completions.create(
        model=MODEL_SINTESIS,
        messages=[
            {
                "role": "system",
                "content": (
                    "Kamu adalah Ketua Sidang. Gabungkan poin terbaik dari pendapat para model lintas-vendor "
                    "di bawah ini menjadi satu jawaban final yang terstruktur, praktis, dan langsung bisa dieksekusi."
                ),
            },
            {
                "role": "user",
                "content": f"Pertanyaan: {kasus}\n\n{gabungan_teks}",
            },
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


def simpan_laporan_md(
    kasus: str,
    juri_aktif: str,
    prob_model: dict,
    prob_risiko: dict,
    skor_sepakat: float,
    confidence: float,
    jawaban_final: str,
    attachment_names: list[str] | None = None,
) -> str:
    hasil_dir = Path(__file__).resolve().parent / "hasil"
    hasil_dir.mkdir(parents=True, exist_ok=True)
    waktu = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", kasus.lower()).strip("_")[:40]
    nama_file = f"hasil/{waktu}_{slug}.md"
    file_path = hasil_dir / f"{waktu}_{slug}.md"

    baris_bobot = "\n".join(
        f"- **{nama}**: {nilai * 100:.1f}%"
        for nama, nilai in sorted(prob_model.items(), key=lambda x: x[1], reverse=True)
    )
    baris_risiko = "\n".join(
        f"- **{level.capitalize()}**: {nilai * 100:.1f}%"
        for level, nilai in prob_risiko.items()
    )
    baris_lampiran = (
        f"**Lampiran:** {', '.join(attachment_names)}\n\n"
        if attachment_names
        else ""
    )

    konten = (
        f"# Kasus: {kasus}\n\n"
        f"{baris_lampiran}"
        f"**Waktu Evaluasi:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
        f"## Evaluasi Probabilitas ({juri_aktif})\n"
        f"**Bobot Keyakinan Model Terbaik:**\n{baris_bobot}\n\n"
        f"**Distribusi Risiko Solusi:**\n{baris_risiko}\n\n"
        f"**Skor Konsensus Lintas-Vendor:** {skor_sepakat * 100:.1f}%\n"
        f"**Decision Confidence Juri:** {confidence * 100:.1f}%\n\n"
        f"---\n\n"
        f"## Jawaban Final Gabungan\n\n{jawaban_final}\n"
    )

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(konten)
    return nama_file


# --- STREAMING PRODUKSI, WEB SEARCH & DEEP THINK ---


def _tavily_search_sync(query: str, api_key: str) -> list[dict]:
    payload = json.dumps({
        "api_key": api_key,
        "query": query,
        "max_results": 4,
        "search_depth": "basic",
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.tavily.com/search",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as res:
        data = json.loads(res.read().decode("utf-8"))
    return [
        {
            "title": str(r.get("title", "")),
            "url": str(r.get("url", "")),
            "snippet": str(r.get("content", ""))[:260],
        }
        for r in data.get("results", [])[:4]
    ]


def _ddgs_search_sync(query: str) -> list[dict]:
    from ddgs import DDGS

    results = []
    with DDGS() as ddgs:
        for r in ddgs.text(query, max_results=4):
            results.append({
                "title": str(r.get("title", "")),
                "url": str(r.get("href", "")),
                "snippet": str(r.get("body", ""))[:260],
            })
    return results


async def web_search_live(query: str) -> list[dict]:
    """Cari konteks web terbaru via Tavily (jika ada TAVILY_API_KEY) atau DuckDuckGo (ddgs)."""
    tavily_key = os.getenv("TAVILY_API_KEY", "").strip()
    if tavily_key:
        return await asyncio.to_thread(_tavily_search_sync, query, tavily_key)
    return await asyncio.to_thread(_ddgs_search_sync, query)


async def mock_web_search(query: str) -> list[dict]:
    """Simulasi hasil pencarian web saat MOCK_MODE=True (0 token)."""
    await asyncio.sleep(0.28)
    ringkas = query.strip()[:70]
    return [
        {
            "title": f"Referensi Arsitektur & Praktik Terbaik: {ringkas}",
            "url": "https://docs.example.dev/architecture/best-practices",
            "snippet": "Gunakan timeout eksplisit, circuit breaker, dan observabilitas p95/p99 untuk menjaga stabilitas layanan produksi.",
        },
        {
            "title": "Panduan Optimasi Latensi & Concurrency",
            "url": "https://engineering.example.dev/latency-tuning",
            "snippet": "Pemisahan jalur sinkron dan asinkron dengan worker queue menurunkan tail latency secara signifikan.",
        },
        {
            "title": "Checklist Keandalan Sistem Terdistribusi",
            "url": "https://sre.example.dev/reliability-checklist",
            "snippet": "Terapkan idempotency key, canary deployment, dan rate limiting bertingkat sebelum traffic spike.",
        },
    ]


class ThinkTagStreamSplitter:
    """Pisahkan blok <think>...</think> dari content stream secara stateful (aman lintas-chunk)."""

    _OPEN = "<think>"
    _CLOSE = "</think>"

    def __init__(self):
        self._buf = ""
        self._in_think = False

    def feed(self, delta: str) -> list[tuple[str, str]]:
        self._buf += delta
        out: list[tuple[str, str]] = []
        while self._buf:
            tag = self._CLOSE if self._in_think else self._OPEN
            lower = self._buf.lower()
            idx = lower.find(tag)
            if idx != -1:
                before = self._buf[:idx]
                if before:
                    out.append(("reasoning" if self._in_think else "content", before))
                self._buf = self._buf[idx + len(tag):]
                self._in_think = not self._in_think
                continue

            # Simpan kemungkinan prefix tag yang terpotong di akhir chunk
            keep = 0
            max_prefix = min(len(tag) - 1, len(self._buf))
            for k in range(max_prefix, 0, -1):
                if lower.endswith(tag[:k]):
                    keep = k
                    break
            emit_len = len(self._buf) - keep
            if emit_len > 0:
                chunk = self._buf[:emit_len]
                self._buf = self._buf[emit_len:]
                out.append(("reasoning" if self._in_think else "content", chunk))
            break
        return out

    def flush(self) -> list[tuple[str, str]]:
        if not self._buf:
            return []
        rem = self._buf
        self._buf = ""
        return [("reasoning" if self._in_think else "content", rem)]


def _is_auth_error(exc: Exception) -> bool:
    return isinstance(
        exc, (openai.AuthenticationError, openai.PermissionDeniedError)
    ) or getattr(exc, "status_code", None) in (401, 403)


def _is_bad_request_error(exc: Exception) -> bool:
    return isinstance(exc, openai.BadRequestError) or getattr(exc, "status_code", None) == 400


async def tanya_analis_stream(
    cfg: dict,
    kasus: str,
    on_chunk,
    deep_think: bool = False,
    on_reasoning=None,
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

    client = AsyncOpenAI(
        api_key=cfg["api_key"],
        base_url=cfg["base_url"],
        default_headers=headers,
    )

    system_msg = (
        "Kamu adalah engineer & analis tajam. Berikan analisis akar masalah mendalam, "
        "langkah solusi konkret, trade-off teknis, dan potensi risikonya secara terstruktur."
        if deep_think
        else "Kamu adalah engineer & analis tajam. Berikan analisis akar masalah, "
        "langkah solusi konkret, dan potensi risikonya secara padat (maksimal 3 poin utama)."
    )

    base_extra_kwargs: dict = {}
    if deep_think:
        if cfg["base_url"] == ALIBABA_URL:
            base_extra_kwargs["extra_body"] = {"enable_thinking": True}
        elif cfg["base_url"] in {GROQ_URL, OPENROUTER_URL}:
            base_extra_kwargs["reasoning_effort"] = "high"
    else:
        if cfg["base_url"] == ALIBABA_URL:
            base_extra_kwargs["extra_body"] = {"enable_thinking": False}

    for percobaan in range(1, 4):
        attempt_kwargs = dict(base_extra_kwargs)
        try:
            try:
                stream = await client.chat.completions.create(
                    model=cfg["model"],
                    messages=[
                        {"role": "system", "content": system_msg},
                        {"role": "user", "content": kasus},
                    ],
                    stream=True,
                    **attempt_kwargs,
                )
            except Exception as err:
                if _is_auth_error(err):
                    raise
                if _is_bad_request_error(err) and attempt_kwargs:
                    stream = await client.chat.completions.create(
                        model=cfg["model"],
                        messages=[
                            {"role": "system", "content": system_msg},
                            {"role": "user", "content": kasus},
                        ],
                        stream=True,
                    )
                else:
                    raise

            potongan = []
            splitter = ThinkTagStreamSplitter()
            async for chunk in stream:
                if not chunk.choices:
                    continue
                delta_obj = chunk.choices[0].delta
                reasoning_delta = getattr(delta_obj, "reasoning_content", None)
                if deep_think and reasoning_delta and on_reasoning:
                    await on_reasoning(reasoning_delta)
                if delta_obj.content:
                    for kind, piece in splitter.feed(delta_obj.content):
                        if kind == "reasoning":
                            if deep_think and on_reasoning:
                                await on_reasoning(piece)
                        else:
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
            if _is_auth_error(e):
                raise e
            if ("429" in str(e) or getattr(e, "status_code", None) == 429) and percobaan < 3:
                jeda = percobaan * 3
                await asyncio.sleep(jeda)
                continue
            raise e


async def sintesis_stream_chunks(
    kasus: str,
    gabungan_teks: str,
    deep_think: bool = False,
):
    """Async generator untuk streaming sintesis Ketua Sidang ke SSE (production)."""
    system_msg = (
        "Kamu adalah Ketua Sidang. Lakukan penalaran mendalam atas seluruh argumen analis, "
        "timbang trade-off & risikonya, lalu gabungkan menjadi satu jawaban final yang terstruktur, "
        "praktis, dan langsung bisa dieksekusi."
        if deep_think
        else "Kamu adalah Ketua Sidang. Gabungkan poin terbaik dari pendapat para model lintas-vendor "
        "di bawah ini menjadi satu jawaban final yang terstruktur, praktis, dan langsung bisa dieksekusi."
    )

    synthesis_messages = [
        {"role": "system", "content": system_msg},
        {
            "role": "user",
            "content": f"Pertanyaan: {kasus}\n\n{gabungan_teks}",
        },
    ]
    extra_kwargs: dict = {
        "extra_body": {"enable_thinking": deep_think},
    }

    stream = None
    try:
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
                stream = await juri_raw_client.chat.completions.create(
                    model=MODEL_SINTESIS,
                    messages=synthesis_messages,
                    stream=True,
                )
            except Exception as retry_err:
                if _is_auth_error(retry_err):
                    raise
        if stream is None:
            # Fallback Ketua Sidang ke qwen4-max
            stream = await juri_raw_client.chat.completions.create(
                model="qwen4-max",
                messages=synthesis_messages,
                stream=True,
                extra_body={"enable_thinking": deep_think},
            )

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


_MOCK_SPEEDS = [0.022, 0.036, 0.028, 0.048, 0.032]


def _build_mock_analyst_text(label: str, kasus: str, idx: int) -> str:
    ringkas = kasus.strip()[:90]
    perspektif = [
        (
            f"**1. Akar Masalah ({label})**\n"
            f"Bottleneck utama pada kasus *\"{ringkas}\"* biasanya berasal dari dependensi sinkron dan kurangnya isolasi state.\n\n"
            f"**2. Solusi Konkret**\n"
            f"- Terapkan antrean asinkron + circuit breaker pada jalur kritis.\n"
            f"- Tambahkan observabilitas latency per hop (p95/p99).\n\n"
            f"**3. Potensi Risiko**\n"
            f"Kompleksitas retry dapat memicu duplicate event jika idempotency key belum aktif."
        ),
        (
            f"**1. Analisis Struktural**\n"
            f"Evaluasi terhadap *\"{ringkas}\"* menunjukkan perlunya pemisahan jalur baca/tulis agar beban puncak tidak menjatuhkan layanan inti.\n\n"
            f"**2. Langkah Eksekusi**\n"
            f"- Gunakan caching bertingkat dengan TTL pendek + stale-while-revalidate.\n"
            f"- Batasi koneksi database memakai pooler terukur.\n\n"
            f"**3. Risiko**\n"
            f"Inkonsistensi cache sesaat saat terjadi invalidasi massal."
        ),
        (
            f"**1. Diagnosis Teknis**\n"
            f"Fokus utama untuk *\"{ringkas}\"* adalah memastikan degradasi terkendali (*graceful degradation*) saat trafik melonjak.\n\n"
            f"**2. Rekomendasi Praktis**\n"
            f"- Terapkan rate-limiting per tenant dan timeout eksplisit.\n"
            f"- Jalankan canary rollout 10% sebelum rilis penuh.\n\n"
            f"**3. Mitigasi Risiko**\n"
            f"Siapkan feature flag untuk rollback instan tanpa redeploy."
        ),
        (
            f"**1. Tinjauan Arsitektur**\n"
            f"Dalam skenario *\"{ringkas}\"*, latensi ekor (*tail latency*) sering muncul akibat lock contention atau I/O blocking.\n\n"
            f"**2. Rencana Aksi**\n"
            f"- Pindahkan proses berat ke worker background.\n"
            f"- Gunakan streaming/batching untuk payload besar.\n\n"
            f"**3. Risiko Operasional**\n"
            f"Backpressure perlu dipantau agar memori queue tidak meluap."
        ),
        (
            f"**1. Ringkasan Eksekutif**\n"
            f"Masalah pada *\"{ringkas}\"* paling efektif diselesaikan dengan penyederhanaan jalur eksekusi dan validasi kontrak data.\n\n"
            f"**2. Langkah Prioritas**\n"
            f"- Audit query/endpoint paling lambat lalu optimalkan indeks.\n"
            f"- Otomatiskan smoke test setelah deploy.\n\n"
            f"**3. Risiko**\n"
            f"Perubahan skema tanpa migrasi bertahap dapat memutus klien lama."
        ),
    ]
    return perspektif[idx % len(perspektif)]


async def mock_stream_analis(
    cfg: dict,
    idx: int,
    kasus: str,
    on_chunk,
    deep_think: bool = False,
    on_reasoning=None,
) -> dict:
    """Generator asyncio dummy untuk simulasi streaming paralel 0 token."""
    delay = _MOCK_SPEEDS[idx % len(_MOCK_SPEEDS)]
    await asyncio.sleep(0.06 * (idx % 3))

    if deep_think and on_reasoning:
        reasoning_text = (
            f"1. Mengidentifikasi variabel kritis pada: \"{kasus.strip()[:60]}\"\n"
            f"2. Mengevaluasi trade-off antara latensi, konsistensi, dan kompleksitas operasional.\n"
            f"3. Menyusun mitigasi risiko yang paling aman untuk lingkungan produksi."
        )
        for r_tok in re.findall(r"\S+\s*", reasoning_text):
            await on_reasoning(r_tok)
            await asyncio.sleep(delay * 0.6)

    teks = _build_mock_analyst_text(cfg["label"], kasus, idx)
    tokens = re.findall(r"\S+\s*", teks)
    for token in tokens:
        await on_chunk(token)
        await asyncio.sleep(delay)
    return {
        "label": cfg["label"],
        "jawaban": teks,
    }


async def mock_evaluasi_juri(kasus: str, model_sukses: list[str]) -> tuple[dict, dict, float, float, str]:
    """Mengembalikan data probabilitas dummy untuk Juri (0 token)."""
    await asyncio.sleep(0.35)
    bobot_dasar = [0.29, 0.23, 0.21, 0.15, 0.12]
    prob_model = {}
    total = 0.0
    for i, nama in enumerate(model_sukses):
        w = bobot_dasar[i] if i < len(bobot_dasar) else 0.1
        prob_model[nama] = w
        total += w
    if total > 0:
        prob_model = {k: round(v / total, 4) for k, v in prob_model.items()}

    prob_risiko = {"rendah": 0.62, "sedang": 0.28, "tinggi": 0.10}
    skor_sepakat = 0.86
    confidence = 0.89
    juri_aktif = f"{MODEL_JURI_PPLX} (MOCK)"
    return prob_model, prob_risiko, skor_sepakat, confidence, juri_aktif


async def mock_sintesis_stream_chunks(
    kasus: str,
    gabungan_teks: str,
    deep_think: bool = False,
):
    """Async generator dummy untuk streaming sintesis Ketua Sidang (0 token)."""
    ringkas = kasus.strip()[:100]

    if deep_think:
        reasoning_text = (
            f"1. Membandingkan kesamaan solusi dari 5 analis untuk \"{ringkas}\".\n"
            f"2. Memverifikasi konsistensi antara skor konsensus dan profil risiko.\n"
            f"3. Memprioritaskan langkah eksekusi berdampak tinggi dengan risiko rollback minimal."
        )
        for r_tok in re.findall(r"\S+\s*", reasoning_text):
            yield ("reasoning", r_tok)
            await asyncio.sleep(0.015)

    teks = (
        f"### Keputusan Final Ketua Sidang (Mode Mock · 0 Token)\n\n"
        f"Berdasarkan konsensus 5 analis lintas-vendor untuk kasus **\"{ringkas}\"**, "
        f"berikut rencana aksi yang terstruktur dan siap dieksekusi:\n\n"
        f"1. **Isolasi & Stabilitas Jalur Kritis**: Pisahkan proses sinkron yang berat ke worker asinkron dengan timeout eksplisit dan *circuit breaker*.\n"
        f"2. **Optimasi Performa & Caching**: Terapkan caching bertingkat serta audit bottleneck I/O atau query sebelum melakukan scaling horizontal.\n"
        f"3. **Rilis Aman & Observabilitas**: Gunakan *canary rollout* dengan feature flag, pantau latensi p95/p99, dan aktifkan *idempotency key* untuk mencegah duplikasi.\n\n"
        f"> **Catatan:** Seluruh respons di atas dihasilkan oleh `MOCK_MODE=True` tanpa memanggil API LLM berbayar."
    )
    tokens = re.findall(r"\S+\s*", teks)
    for token in tokens:
        yield ("content", token)
        await asyncio.sleep(0.022)


# --- SINGLE-MODEL ROUTING & AUTO SMART ROUTER (100% FREE) ---

SINGLE_MODEL_ROUTING = {
    "qwen/qwen3.8-27b": ("Qwen 3.8 27B", "Groq", GROQ_URL, GROQ_KEY),
    "nvidia/nemotron-3.5-lightning-free": ("Nemotron 3.5 Lightning", "Vercel", VERCEL_OPENAI_URL, VERCEL_KEY),
    "particle-ai/particle-1:free": ("Particle-1", "OpenRouter", OPENROUTER_URL, OPENROUTER_KEY),
    "openai/gpt-oss-120b": ("GPT-OSS 120B", "Groq", GROQ_URL, GROQ_KEY),
    "qwen4-35b-a3b": ("Qwen 4 35B-A3B", "Alibaba", ALIBABA_URL, ALIBABA_KEY),
    "nvidia/nemotron-3-ultra-550b-a55b:free": ("Nemotron 3 Ultra 550B", "OpenRouter", OPENROUTER_URL, OPENROUTER_KEY),
    "qwen4-max": ("Qwen 4 Max", "Alibaba", ALIBABA_URL, ALIBABA_KEY),
    "glm-5.4": ("GLM-5.4", "Alibaba", ALIBABA_URL, ALIBABA_KEY),
    "kimi-k3.1-pro": ("Kimi K3.1 Pro", "Alibaba", ALIBABA_URL, ALIBABA_KEY),
    "qwen3.8-omni-flash": ("Qwen 3.8 Omni Flash", "Alibaba", ALIBABA_URL, ALIBABA_KEY),
    "nvidia/nemotron-3.5-super-vl:free": ("Nemotron 3.5 Super VL", "OpenRouter", OPENROUTER_URL, OPENROUTER_KEY),
    "deepseek-v4.1-flash": ("DeepSeek V4.1 Flash", "Alibaba", ALIBABA_URL, ALIBABA_KEY),
}

_CODING_PATTERN = re.compile(
    r"```|\b(code|script|python|routeros|mikrotik|bash|sql|html|css|js|error)\b",
    re.IGNORECASE,
)


def extract_binary_file_text(name: str, b64_data: str, max_chars: int = 40000) -> str:
    """Ekstrak teks terbaca dari file biner/dokumen (DOCX/XLSX/PDF/umum) menggunakan stdlib."""
    try:
        raw = base64.b64decode(b64_data)
    except Exception:
        return ""

    lower = name.lower()
    # DOCX / XLSX / PPTX (Office XML dalam ZIP)
    if raw[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                texts: list[str] = []
                for fname in zf.namelist():
                    if fname.endswith(".xml") and (
                        "document" in fname or "sharedStrings" in fname or "slide" in fname
                    ):
                        xml_bytes = zf.read(fname)
                        root = ET.fromstring(xml_bytes)
                        parts = [t.strip() for t in root.itertext() if t and t.strip()]
                        if parts:
                            texts.append(" ".join(parts))
                if texts:
                    return "\n".join(texts)[:max_chars]
        except Exception:
            pass

    # PDF: gunakan pypdf (mendukung ASCII85Decode, FlateDecode, CMap, multi-halaman)
    if lower.endswith(".pdf") or raw[:4] == b"%PDF":
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(raw))
            pages_text: list[str] = []
            for i, page in enumerate(reader.pages):
                txt = (page.extract_text() or "").strip()
                if txt:
                    pages_text.append(f"--- Halaman {i + 1} ---\n{txt}")
            if pages_text:
                return "\n\n".join(pages_text)[:max_chars]
        except Exception:
            pass

        extracted: list[str] = []
        for match in re.finditer(rb"stream[\r\n]+(.*?)[\r\n]+endstream", raw, re.DOTALL):
            chunk = match.group(1).strip()
            for decoder in (
                lambda b: zlib.decompress(base64.a85decode(b, adobe=True)),
                lambda b: zlib.decompress(base64.a85decode(b, adobe=False)),
                lambda b: zlib.decompress(b),
                lambda b: b,
            ):
                try:
                    chunk = decoder(chunk)
                    break
                except Exception:
                    continue
            for txt in re.findall(rb"\(([^()]{2,})\)", chunk):
                decoded = txt.decode("latin-1", errors="ignore").strip()
                if decoded and any(c.isalnum() for c in decoded):
                    extracted.append(decoded)
        if extracted:
            return " ".join(extracted)[:max_chars]

    # Fallback umum: ambil baris/string UTF-8 atau ASCII yang terbaca
    try:
        utf8_text = raw.decode("utf-8")
        if "\x00" not in utf8_text:
            return utf8_text[:max_chars]
    except Exception:
        pass

    printable = re.findall(rb"[\x20-\x7e\n\r\t]{4,}", raw)
    return "\n".join(p.decode("ascii", errors="ignore") for p in printable)[:max_chars]


def resolve_auto_route(
    requested_model: str,
    prompt: str,
    has_attachments: bool = False,
    web_search: bool = False,
    file_categories: list[str] | None = None,
    extracted_char_count: int = 0,
) -> tuple[list[str], str]:
    """Kembalikan (daftar_kandidat_model_dan_fallback, prefix_label) sesuai aturan routing."""
    cats = set(file_categories or [])
    if has_attachments or "image" in cats:
        return (
            ["qwen3.8-omni-flash", "nvidia/nemotron-3.5-super-vl:free"],
            "Auto" if requested_model == "auto" else "Clip",
        )
    if web_search:
        return (
            ["qwen4-max"],
            "Auto" if requested_model == "auto" else "Search",
        )
    if requested_model != "auto":
        return ([requested_model], "")

    if "document" in cats:
        total_chars = extracted_char_count if extracted_char_count > 0 else len(prompt)
        if total_chars > 15000:
            return (["kimi-k3.1-pro", "qwen4-max"], "Auto")
        return (["qwen4-max", "kimi-k3.1-pro"], "Auto")
    if "code" in cats or _CODING_PATTERN.search(prompt):
        return (["particle-ai/particle-1:free", "openai/gpt-oss-120b"], "Auto")
    if len(prompt) > 3000:
        return (["kimi-k3.1-pro", "particle-ai/particle-1:free"], "Auto")
    return (
        ["qwen/qwen3.8-27b", "nvidia/nemotron-3.5-lightning-free", "qwen4-35b-a3b"],
        "Auto",
    )


def format_model_badge(model_id: str, prefix: str = "") -> tuple[str, str]:
    display_name, provider_name, _, _ = SINGLE_MODEL_ROUTING.get(
        model_id, (model_id, "Alibaba", ALIBABA_URL, ALIBABA_KEY)
    )
    if prefix:
        return (f"{prefix} → {display_name} ({provider_name})", provider_name)
    return (f"{display_name} ({provider_name})", provider_name)


async def stream_single_model(
    candidates: list[str],
    messages: list[dict],
    system_prompt: str = "",
    deep_think: bool = False,
    web_search: bool = False,
):
    """Streaming single-model production dengan fallback otomatis antar vendor."""
    last_exc: Exception | None = None
    started = False
    for idx, model_id in enumerate(candidates):
        display_name, provider_name, base_url, api_key = SINGLE_MODEL_ROUTING.get(
            model_id, (model_id, "Alibaba", ALIBABA_URL, ALIBABA_KEY)
        )
        headers = None
        if base_url == OPENROUTER_URL:
            headers = {
                "HTTP-Referer": "http://localhost:5173",
                "X-Title": "NetCore AI Workspace",
            }

        client = AsyncOpenAI(
            api_key=api_key or "missing-key",
            base_url=base_url,
            default_headers=headers,
        )
        api_messages = []
        if system_prompt.strip():
            api_messages.append({"role": "system", "content": system_prompt.strip()})
        for m in messages:
            img_urls = m.get("image_urls") or []
            if img_urls:
                parts: list[dict] = [{"type": "text", "text": str(m.get("content", ""))}]
                for url in img_urls:
                    parts.append({"type": "image_url", "image_url": {"url": str(url)}})
                api_messages.append({"role": m.get("role", "user"), "content": parts})
            else:
                api_messages.append({
                    "role": m.get("role", "user"),
                    "content": str(m.get("content", "")),
                })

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
                stream = await client.chat.completions.create(
                    model=model_id,
                    messages=api_messages,
                    stream=True,
                    **extra_kwargs,
                )
            except Exception:
                if extra_kwargs and base_url != ALIBABA_URL:
                    stream = await client.chat.completions.create(
                        model=model_id,
                        messages=api_messages,
                        stream=True,
                    )
                else:
                    raise

            yield ("active_model", model_id)
            splitter = ThinkTagStreamSplitter()
            async for chunk in stream:
                if not chunk.choices:
                    continue
                delta_obj = chunk.choices[0].delta
                reasoning_delta = getattr(delta_obj, "reasoning_content", None)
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
            last_exc = exc
            if not started and idx < len(candidates) - 1:
                continue
            raise exc

    if last_exc:
        raise last_exc


async def mock_stream_single_model(
    model_id: str,
    prompt: str,
    has_attachments: bool = False,
    web_search: bool = False,
    deep_think: bool = False,
):
    """Simulasi streaming single-model & auto-routing dalam MOCK_MODE=True (0 token)."""
    display_name, provider_name, _, _ = SINGLE_MODEL_ROUTING.get(
        model_id, (model_id, "Alibaba", ALIBABA_URL, ALIBABA_KEY)
    )
    ringkas = prompt.strip()[:90]

    if deep_think:
        reasoning_text = (
            f"1. Memahami konteks permintaan untuk `{display_name}` ({provider_name}).\n"
            f"2. Menyusun langkah analisis dan memeriksa batasan teknis.\n"
            f"3. Memformat jawaban akhir agar ringkas dan akurat."
        )
        for r_tok in re.findall(r"\S+\s*", reasoning_text):
            yield ("reasoning", r_tok)
            await asyncio.sleep(0.015)

    if model_id == "qwen3.8-omni-flash" or has_attachments:
        teks = (
            f"### Analisis Multimodal (`{display_name}` · {provider_name})\n\n"
            f"Lampiran Anda otomatis diarahkan ke **`qwen3.8-omni-flash`** (`enable_thinking={deep_think}`).\n\n"
            f"- **Prompt**: *\"{ringkas or 'Analisis lampiran'}\"* \n"
            f"- **Mode**: `MOCK_MODE=True` (0 token)\n\n"
            f"Pada mode produksi (`MOCK_MODE=False`), gambar/dokumen akan diproses oleh `{model_id}` (fallback: `nvidia/nemotron-3.5-super-vl:free`)."
        )
    elif web_search and model_id == "qwen4-max":
        teks = (
            f"### Hasil Pencarian Web Gratis (`{display_name}` · {provider_name})\n\n"
            f"Toggle **Search** mengarahkan kueri *\"{ringkas}\"* ke **`qwen4-max`** dengan `enable_search=True, enable_thinking={deep_think}`.\n\n"
            f"**Ringkasan Referensi (Mock):**\n"
            f"1. **Dokumentasi Resmi**: Rekomendasi konfigurasi terbaru untuk stabilitas sistem.\n"
            f"2. **Praktik Terbaik**: Optimasi performa dan keamanan 100% gratis tanpa kuota Vercel berbayar.\n\n"
            f"> *Mode `MOCK_MODE=True` aktif — tidak memanggil API Alibaba MaaS.*"
        )
    else:
        teks = (
            f"### Respons `{display_name}` (`{model_id}` · {provider_name})\n\n"
            f"Pertanyaan diterima: *\"{ringkas}\"*\n\n"
            f"- **Provider tujuan**: `{provider_name}`\n"
            f"- **Thinking**: `enable_thinking={deep_think}`\n"
            f"- **Status**: `MOCK_MODE=True` (simulasi streaming 0 token)\n\n"
            f"Matikan `MOCK_MODE` di header atau `.env` untuk mengirim prompt ini langsung ke endpoint `{provider_name}`."
        )

    for token in re.findall(r"\S+\s*", teks):
        yield ("content", token)
        await asyncio.sleep(0.018)