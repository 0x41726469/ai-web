"""Evaluasi Council/Juri terstruktur (SystemOne, Instructor + Pydantic, Typesafe fallback)."""

import asyncio
import json
import urllib.request

import instructor
import litellm
from pydantic import BaseModel, Field, model_validator
from system_one_adapter import AsyncSystemOneAdapterClient, Choice, Noul

from services.config import (
    ALIBABA_KEY,
    ALIBABA_URL,
    GROQ_KEY,
    GROQ_URL,
    MODEL_JURI_JEV,
    MODEL_JURI_PPLX,
    MODEL_JURI_QWEN,
    OPENCODE_ZEN_KEY,
    OPENCODE_ZEN_SYSTEMONE_URL,
    OPENROUTER_URL,
    VERCEL_KEY,
    VERCEL_SYSTEMONE_URL,
    buat_provider_typesafe,
)


def _post_systemone_sync(
    payload_bytes: bytes,
    url: str = VERCEL_SYSTEMONE_URL,
    api_key: str = VERCEL_KEY,
) -> dict:
    req = urllib.request.Request(
        url,
        data=payload_bytes,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as res:
        return json.loads(res.read().decode("utf-8"))


def _post_perplexity_sync(payload_bytes: bytes) -> dict:
    return _post_systemone_sync(payload_bytes, VERCEL_SYSTEMONE_URL, VERCEL_KEY)


async def evaluasi_via_systemone(
    kasus: str,
    gabungan_teks: str,
    model_sukses: list[str],
    model: str = MODEL_JURI_JEV,
    url: str = OPENCODE_ZEN_SYSTEMONE_URL,
    api_key: str = OPENCODE_ZEN_KEY,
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

    raw_json = await asyncio.to_thread(_post_systemone_sync, payload, url, api_key)
    ans = raw_json["answers"]

    prob_model = ans["model_terbaik"]["probabilities"]
    prob_risiko = ans["tingkat_risiko"]["probabilities"]
    skor_sepakat = float(ans["sepakat"]["noul"])
    confidence = float(ans["model_terbaik"].get("confidence", 0.0))
    model_aktual = raw_json.get("model", model)
    return prob_model, prob_risiko, skor_sepakat, confidence, model_aktual


async def evaluasi_via_jev(
    kasus: str,
    gabungan_teks: str,
    model_sukses: list[str],
    model: str = MODEL_JURI_JEV,
) -> tuple[dict, dict, float, float, str]:
    if not OPENCODE_ZEN_KEY:
        raise RuntimeError("OPENCODE_ZEN_API_KEY kosong")
    return await evaluasi_via_systemone(
        kasus,
        gabungan_teks,
        model_sukses,
        model=model,
        url=OPENCODE_ZEN_SYSTEMONE_URL,
        api_key=OPENCODE_ZEN_KEY,
    )


async def evaluasi_via_perplexity(
    kasus: str,
    gabungan_teks: str,
    model_sukses: list[str],
    model: str = MODEL_JURI_PPLX,
) -> tuple[dict, dict, float, float, str]:
    return await evaluasi_via_systemone(
        kasus,
        gabungan_teks,
        model_sukses,
        model=model,
        url=VERCEL_SYSTEMONE_URL,
        api_key=VERCEL_KEY,
    )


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
        f"{MODEL_JURI_QWEN} (Alibaba)",
    )


class RiskDistribution(BaseModel):
    rendah: float = Field(ge=0.0, le=1.0, description="Probabilitas risiko rendah (0-1)")
    sedang: float = Field(ge=0.0, le=1.0, description="Probabilitas risiko sedang (0-1)")
    tinggi: float = Field(ge=0.0, le=1.0, description="Probabilitas risiko tinggi (0-1)")

    @model_validator(mode="after")
    def _normalize(self) -> "RiskDistribution":
        total = self.rendah + self.sedang + self.tinggi
        if total <= 0:
            raise ValueError("Total probabilitas risiko harus lebih besar dari 0.")
        self.rendah = round(self.rendah / total, 4)
        self.sedang = round(self.sedang / total, 4)
        self.tinggi = round(self.tinggi / total, 4)
        return self


class JuryStructuredEvaluation(BaseModel):
    prob_model: dict[str, float] = Field(
        description="Bobot probabilitas tiap analis (nilai 0-1, total ~1.0)"
    )
    prob_risiko: RiskDistribution
    skor_sepakat: float = Field(
        ge=0.0, le=1.0, description="Skor konsensus lintas-vendor (0-1)"
    )
    confidence: float = Field(
        ge=0.0, le=1.0, description="Decision confidence juri (0-1)"
    )
    keputusan_akhir: str = Field(
        min_length=3,
        description="Ringkasan keputusan singkat juri atas solusi terbaik",
    )

    @model_validator(mode="after")
    def _validate_scores(self) -> "JuryStructuredEvaluation":
        cleaned = {
            str(k): max(0.0, float(v))
            for k, v in self.prob_model.items()
            if v is not None
        }
        total = sum(cleaned.values())
        if not cleaned or total <= 0:
            raise ValueError("prob_model wajib memiliki minimal satu bobot > 0.")
        self.prob_model = {k: round(v / total, 4) for k, v in cleaned.items()}
        return self


def _normalize_prob_model_for_analysts(
    raw_scores: dict[str, float], model_sukses: list[str]
) -> dict[str, float]:
    matched: dict[str, float] = {}
    for label in model_sukses:
        val = raw_scores.get(label)
        if val is None:
            for k, v in raw_scores.items():
                if k.lower() == label.lower() or label.lower() in k.lower():
                    val = v
                    break
        matched[label] = max(0.0, float(val or 0.0))
    total = sum(matched.values())
    if total <= 0:
        equal = round(1.0 / max(1, len(model_sukses)), 4)
        return {label: equal for label in model_sukses}
    return {label: round(val / total, 4) for label, val in matched.items()}


async def evaluasi_via_instructor(
    kasus: str,
    gabungan_teks: str,
    model_sukses: list[str],
) -> tuple[dict, dict, float, float, str]:
    """Evaluasi Council/Juri terstruktur menggunakan instructor + Pydantic (auto-retry)."""
    jury_candidates = [
        (MODEL_JURI_QWEN, "Alibaba", ALIBABA_URL, ALIBABA_KEY),
        ("glm-5.4", "Alibaba", ALIBABA_URL, ALIBABA_KEY),
        ("openai/gpt-oss-120b", "Groq", GROQ_URL, GROQ_KEY),
    ]
    client = instructor.from_litellm(litellm.acompletion, mode=instructor.Mode.JSON)
    analysts_list = ", ".join(model_sukses)
    prompt = (
        f"Evaluasi jawaban para analis untuk kasus berikut dan kembalikan JSON terstruktur.\n\n"
        f"Daftar label analis yang valid untuk kunci `prob_model`: [{analysts_list}]\n"
        f"Kunci `prob_risiko` wajib berisi: rendah, sedang, tinggi.\n\n"
        f"Pertanyaan:\n{kasus}\n\n"
        f"Kumpulan Jawaban Analis:\n{gabungan_teks}"
    )

    last_exc: Exception | None = None
    for model_id, provider_name, base_url, api_key in jury_candidates:
        if not (api_key or "").strip():
            continue
        try:
            extra_headers = (
                {"HTTP-Referer": "http://localhost:5173", "X-Title": "NOC Multi-Agent Reasoning"}
                if base_url == OPENROUTER_URL
                else None
            )
            res: JuryStructuredEvaluation = await client.chat.completions.create(
                model=f"openai/{model_id}",
                api_base=base_url,
                api_key=api_key,
                extra_headers=extra_headers,
                response_model=JuryStructuredEvaluation,
                max_retries=2,
                timeout=45,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Kamu adalah Juri Evaluasi objektif. Berikan penilaian probabilitas, "
                            "risiko, konsensus, dan keputusan akhir dalam format JSON valid."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
            )
            prob_model = _normalize_prob_model_for_analysts(res.prob_model, model_sukses)
            prob_risiko = {
                "rendah": res.prob_risiko.rendah,
                "sedang": res.prob_risiko.sedang,
                "tinggi": res.prob_risiko.tinggi,
            }
            return (
                prob_model,
                prob_risiko,
                round(float(res.skor_sepakat), 4),
                round(float(res.confidence), 4),
                f"{model_id} ({provider_name})",
            )
        except Exception as exc:
            last_exc = exc
            continue

    if last_exc is not None:
        return await evaluasi_via_typesafe_fallback(kasus, gabungan_teks, model_sukses)
    raise RuntimeError("Tidak ada API key juri yang tersedia untuk evaluasi terstruktur.")
