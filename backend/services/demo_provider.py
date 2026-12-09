"""Generator mock streaming (0 token) untuk pengujian lokal dan MOCK_MODE=True."""

import asyncio
import re

from services.config import (
    ALIBABA_KEY,
    ALIBABA_URL,
    MODEL_JURI_PPLX,
    SINGLE_MODEL_ROUTING,
)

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


async def mock_peer_review_analysts(
    kasus: str,
    model_sukses: list[str],
) -> dict:
    """Simulasi hasil peer-review silang antar-analis untuk mode Deep Think + MOCK_MODE=True."""
    await asyncio.sleep(0.25)
    n = len(model_sukses)
    if n < 2:
        return {
            "enabled": False,
            "reviewer_count": 0,
            "total_reviewers": n,
            "scores": {},
            "reviews": [],
            "summary_block": "",
        }

    notes = [
        "Perintah konfigurasi utama sudah tepat, namun idempotency/rollback guard perlu ditegaskan sebelum eksekusi produksi.",
        "Analisis struktur bagus, tetapi batas timeout & pool koneksi sebaiknya dituliskan angka konkretnya.",
        "Mitigasi canary rollout solid; pastikan monitoring metrik p95/p99 dipasang sebelum trafik dialihkan penuh.",
        "Penanganan backpressure sudah disinggung, namun skenario fallback saat upstream 429 perlu diperjelas.",
        "Ringkasan langkah prioritas praktis dan aman, tinggal tambahkan validasi smoke test pasca-perubahan.",
    ]

    reviews: list[dict] = []
    borda_totals: dict[str, float] = {m: 0.0 for m in model_sukses}
    max_pts = float(n - 1)
    for i, rev_lbl in enumerate(model_sukses):
        rotated = [model_sukses[(i + offset) % n] for offset in range(n)]
        for pos, cand in enumerate(rotated):
            borda_totals[cand] += max(0.0, max_pts - pos)
        reviews.append(
            {
                "reviewer": rev_lbl,
                "status": "done",
                "ranking": rotated,
                "critique": f"- {notes[i % len(notes)]}",
            }
        )

    denom = len(reviews) * max_pts
    scores = {
        lbl: round(pts / denom, 4)
        for lbl, pts in sorted(borda_totals.items(), key=lambda kv: kv[1], reverse=True)
    }
    summary_lines = [
        f"Skor Peer-Review Silang (Borda · MOCK): "
        + ", ".join(f"{lbl}: {round(v * 100)}%" for lbl, v in scores.items())
    ]
    for rev in reviews:
        summary_lines.append(
            f"- Koreksi oleh {rev['reviewer']}:\n{rev['critique']}"
        )

    return {
        "enabled": True,
        "reviewer_count": len(reviews),
        "total_reviewers": len(model_sukses),
        "scores": scores,
        "reviews": reviews,
        "summary_block": "\n\n".join(summary_lines),
    }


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
