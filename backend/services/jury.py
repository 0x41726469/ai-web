"""Evaluasi Council/Juri terstruktur (SystemOne, Instructor + Pydantic, Typesafe fallback), anti-bias, & konsensus mekanis."""

import asyncio
import json
import logging
import random
import re
import urllib.request
from typing import Any

logger = logging.getLogger("netcore.jury")

import instructor
import litellm
from pydantic import BaseModel, Field, model_validator
from system_one_adapter import AsyncSystemOneAdapterClient, Choice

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
    REDACT_BEFORE_JURI,
    VERCEL_KEY,
    VERCEL_SYSTEMONE_URL,
    buat_provider_typesafe,
)
from services.redact import RedactionState, deredact_sensitif, redact_sensitif

_CODE_FENCE_RE = re.compile(r"```[\s\S]*?```|```[\s\S]*$", re.MULTILINE)
_TOKEN_RE = re.compile(r"[a-z0-9]+")

# Stopwords ID + EN umum untuk pembersihan token sebelum Jaccard similarity
_STOPWORDS_ID_EN: frozenset[str] = frozenset(
    {
        # Indonesia
        "yang", "dan", "di", "ke", "dari", "untuk", "pada", "dengan", "atau", "adalah",
        "itu", "ini", "ada", "tidak", "akan", "juga", "bisa", "dapat", "agar", "karena",
        "sebagai", "oleh", "dalam", "lebih", "sudah", "belum", "jika", "bila", "saat",
        "ketika", "atau", "nya", "kami", "kita", "anda", "mereka", "ia", "dia", "secara",
        "hal", "seperti", "yaitu", "yakni", "antara", "serta", "hanya", "masih", "harus",
        "perlu", "wajib", "bukan", "tanpa", "melalui", "terhadap", "atas", "bawah", "tiap",
        "setiap", "semua", "seluruh", "para", "tersebut", "lain", "lainnya", "pun", "lah",
        "kah", "maka", "namun", "tetapi", "tapi", "sedangkan", "sementara", "supaya",
        # English
        "the", "a", "an", "and", "or", "but", "if", "then", "else", "when", "while",
        "of", "in", "on", "at", "to", "for", "from", "by", "with", "as", "is", "are",
        "was", "were", "be", "been", "being", "have", "has", "had", "do", "does", "did",
        "will", "would", "should", "could", "can", "may", "might", "must", "shall",
        "this", "that", "these", "those", "it", "its", "they", "them", "their", "we",
        "our", "you", "your", "he", "she", "his", "her", "not", "no", "nor", "so",
        "than", "too", "very", "just", "also", "into", "over", "under", "about",
        "between", "through", "during", "before", "after", "above", "below", "each",
        "all", "both", "few", "more", "most", "other", "some", "such", "only", "own",
    }
)


def _tokenize_for_jaccard(text: str) -> set[str]:
    stripped = _CODE_FENCE_RE.sub(" ", text or "")
    tokens = _TOKEN_RE.findall(stripped.lower())
    return {t for t in tokens if len(t) > 1 and t not in _STOPWORDS_ID_EN}


def hitung_skor_sepakat_mekanis(answers: list[str]) -> float | None:
    """Hitung skor konsensus lintas-analis secara deterministik (rata-rata Jaccard token tanpa stopword/code fence)."""
    if len(answers) < 2:
        return None

    token_sets = [_tokenize_for_jaccard(ans) for ans in answers]
    pair_scores: list[float] = []
    for i in range(len(token_sets)):
        for j in range(i + 1, len(token_sets)):
            a, b = token_sets[i], token_sets[j]
            union = a | b
            if not union:
                pair_scores.append(
                    1.0 if (answers[i] or "").strip() == (answers[j] or "").strip() else 0.0
                )
            else:
                pair_scores.append(len(a & b) / len(union))

    if not pair_scores:
        return 0.0
    return round(sum(pair_scores) / len(pair_scores), 4)


def _index_to_anon_suffix(idx: int) -> str:
    """Ubah index 0, 1, 2, ... menjadi A, B, C, ..., Z, AA, AB, ..."""
    chars: list[str] = []
    n = idx
    while True:
        n, rem = divmod(n, 26)
        chars.append(chr(ord("A") + rem))
        if n == 0:
            break
        n -= 1
    return "".join(reversed(chars))


def prepare_anonymous_jury_input(
    analyst_outputs: list[dict[str, str]],
    rng: random.Random | None = None,
) -> tuple[str, list[str], dict[str, str]]:
    """
    Acak urutan jawaban analis memakai RNG lokal terisolasi dan ganti nama model
    dengan label anonim ('Analis A', 'Analis B', ...).
    Mengembalikan (gabungan_teks_anonim, daftar_label_anonim, mapping_anon_ke_asli).
    """
    local_rng = rng if rng is not None else random.Random()
    shuffled = list(analyst_outputs)
    local_rng.shuffle(shuffled)

    anon_labels: list[str] = []
    label_map: dict[str, str] = {}
    blocks: list[str] = []
    for i, item in enumerate(shuffled):
        anon_label = f"Analis {_index_to_anon_suffix(i)}"
        real_label = str(item.get("label") or "")
        jawaban = str(item.get("jawaban") or "")
        anon_labels.append(anon_label)
        label_map[anon_label] = real_label
        blocks.append(f"=== Pendapat {anon_label} ===\n{jawaban}")

    return "\n\n".join(blocks), anon_labels, label_map


def deanonymize_prob_model(
    prob_model: dict[str, float],
    label_map: dict[str, str],
) -> dict[str, float]:
    """Kembalikan kunci `prob_model` dari label anonim ('Analis A') ke nama model asli."""
    if not label_map:
        return dict(prob_model)
    lower_map = {k.lower(): v for k, v in label_map.items()}
    mapped: dict[str, float] = {}
    for k, v in prob_model.items():
        real_key = label_map.get(k) or lower_map.get(str(k).lower()) or str(k)
        mapped[real_key] = round(mapped.get(real_key, 0.0) + float(v or 0.0), 4)
    return mapped


def restore_jury_text(
    text: str,
    label_map: dict[str, str] | None = None,
    redaction_state: RedactionState | None = None,
) -> str:
    """De-anonimkan label 'Analis X' dan de-redaksi placeholder ([IP-1], ...) pada teks output juri."""
    if not text:
        return text
    out = text
    if label_map:
        ordered_labels = sorted(label_map.keys(), key=len, reverse=True)
        pattern = re.compile(
            r"\b(?:" + "|".join(re.escape(lbl) for lbl in ordered_labels) + r")\b",
            re.IGNORECASE,
        )
        lower_map = {k.lower(): v for k, v in label_map.items()}
        out = pattern.sub(lambda m: lower_map.get(m.group(0).lower(), m.group(0)), out)
    if redaction_state is not None:
        out = deredact_sensitif(out, redaction_state)
    return out


def restore_jury_outputs(
    value: Any,
    label_map: dict[str, str] | None = None,
    redaction_state: RedactionState | None = None,
) -> Any:
    """Terapkan restore_jury_text secara rekursif pada string, list, dan dict hasil juri."""
    if isinstance(value, str):
        return restore_jury_text(value, label_map=label_map, redaction_state=redaction_state)
    if isinstance(value, list):
        return [
            restore_jury_outputs(item, label_map=label_map, redaction_state=redaction_state)
            for item in value
        ]
    if isinstance(value, dict):
        return {
            (
                restore_jury_text(k, label_map=label_map, redaction_state=redaction_state)
                if isinstance(k, str)
                else k
            ): restore_jury_outputs(v, label_map=label_map, redaction_state=redaction_state)
            for k, v in value.items()
        }
    return value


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


async def _evaluasi_via_systemone_with_meta(
    kasus: str,
    gabungan_teks: str,
    model_sukses: list[str],
    model: str = MODEL_JURI_JEV,
    url: str = OPENCODE_ZEN_SYSTEMONE_URL,
    api_key: str = OPENCODE_ZEN_KEY,
) -> tuple[dict, dict, float, float, str, dict[str, Any]]:
    payload = json.dumps({
        "model": model,
        "state": [
            f"Pertanyaan: {kasus}",
            f"Kumpulan Jawaban Analis:\n{gabungan_teks}",
        ],
        "questions": {
            "model_terbaik": {
                "type": "choice",
                "instructions": "Beri bobot probabilitas analis mana yang analisisnya paling logis, akurat, dan aman.",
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
        },
    }).encode("utf-8")

    raw_json = await asyncio.to_thread(_post_systemone_sync, payload, url, api_key)
    ans = raw_json["answers"]

    prob_model = ans["model_terbaik"]["probabilities"]
    prob_risiko = ans["tingkat_risiko"]["probabilities"]
    confidence = float(ans["model_terbaik"].get("confidence", 0.0))
    model_aktual = raw_json.get("model", model)
    extra_texts = {
        k: v
        for k, v in (
            ("keputusan_akhir", raw_json.get("reasoning") or ans["model_terbaik"].get("reasoning")),
        )
        if isinstance(v, str) and v.strip()
    }
    meta = {
        "mode": "jev",
        "model": str(model_aktual),
        **extra_texts,
    }
    return prob_model, prob_risiko, 0.0, confidence, model_aktual, meta


async def evaluasi_via_systemone(
    kasus: str,
    gabungan_teks: str,
    model_sukses: list[str],
    model: str = MODEL_JURI_JEV,
    url: str = OPENCODE_ZEN_SYSTEMONE_URL,
    api_key: str = OPENCODE_ZEN_KEY,
) -> tuple[dict, dict, float, float, str]:
    prob_model, prob_risiko, skor, conf, model_aktual, _ = await _evaluasi_via_systemone_with_meta(
        kasus, gabungan_teks, model_sukses, model=model, url=url, api_key=api_key
    )
    return prob_model, prob_risiko, skor, conf, model_aktual


async def _evaluasi_via_jev_with_meta(
    kasus: str,
    gabungan_teks: str,
    model_sukses: list[str],
    model: str = MODEL_JURI_JEV,
) -> tuple[dict, dict, float, float, str, dict[str, Any]]:
    if not OPENCODE_ZEN_KEY:
        raise RuntimeError("OPENCODE_ZEN_API_KEY kosong")
    return await _evaluasi_via_systemone_with_meta(
        kasus,
        gabungan_teks,
        model_sukses,
        model=model,
        url=OPENCODE_ZEN_SYSTEMONE_URL,
        api_key=OPENCODE_ZEN_KEY,
    )


async def evaluasi_via_jev(
    kasus: str,
    gabungan_teks: str,
    model_sukses: list[str],
    model: str = MODEL_JURI_JEV,
) -> tuple[dict, dict, float, float, str]:
    prob_model, prob_risiko, skor, conf, model_aktual, _ = await _evaluasi_via_jev_with_meta(
        kasus, gabungan_teks, model_sukses, model=model
    )
    return prob_model, prob_risiko, skor, conf, model_aktual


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


async def _evaluasi_via_typesafe_fallback_with_meta(
    kasus: str,
    gabungan_teks: str,
    model_sukses: list[str],
) -> tuple[dict, dict, float, float, str, dict[str, Any]]:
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
                    instructions="Beri bobot probabilitas analis mana yang analisisnya paling logis, akurat, dan aman.",
                    criteria={m: None for m in model_sukses},
                ),
                "tingkat_risiko": Choice(
                    instructions="Seberapa tinggi tingkat risiko dari solusi yang disarankan para analis?",
                    criteria={"rendah": None, "sedang": None, "tinggi": None},
                ),
            },
            model=buat_provider_typesafe(MODEL_JURI_QWEN, ALIBABA_URL, ALIBABA_KEY),
        )

    prob_model = eval_ts.choices["model_terbaik"].probabilities
    confidence = max(prob_model.values()) if prob_model else 0.0
    meta = {
        "mode": "typesafe_fallback",
        "model": MODEL_JURI_QWEN,
    }
    return (
        prob_model,
        eval_ts.choices["tingkat_risiko"].probabilities,
        0.0,
        confidence,
        f"{MODEL_JURI_QWEN} (Alibaba)",
        meta,
    )


async def evaluasi_via_typesafe_fallback(
    kasus: str,
    gabungan_teks: str,
    model_sukses: list[str],
) -> tuple[dict, dict, float, float, str]:
    prob_model, prob_risiko, skor, conf, label, _ = await _evaluasi_via_typesafe_fallback_with_meta(
        kasus, gabungan_teks, model_sukses
    )
    return prob_model, prob_risiko, skor, conf, label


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


async def _evaluasi_via_instructor_with_meta(
    kasus: str,
    gabungan_teks: str,
    model_sukses: list[str],
) -> tuple[dict, dict, float, float, str, dict[str, Any]]:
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
                            "Kamu adalah Juri Evaluasi objektif. Berikan penilaian probabilitas "
                            "analis terbaik, distribusi risiko, confidence, dan keputusan akhir dalam format JSON valid."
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
            meta = {
                "mode": "instructor",
                "model": model_id,
                "keputusan_akhir": res.keputusan_akhir,
            }
            return (
                prob_model,
                prob_risiko,
                0.0,
                round(float(res.confidence), 4),
                f"{model_id} ({provider_name})",
                meta,
            )
        except Exception as exc:
            last_exc = exc
            continue

    if last_exc is not None:
        return await _evaluasi_via_typesafe_fallback_with_meta(
            kasus, gabungan_teks, model_sukses
        )
    raise RuntimeError("Tidak ada API key juri yang tersedia untuk evaluasi terstruktur.")


async def evaluasi_via_instructor(
    kasus: str,
    gabungan_teks: str,
    model_sukses: list[str],
) -> tuple[dict, dict, float, float, str]:
    prob_model, prob_risiko, skor, conf, label, _ = await _evaluasi_via_instructor_with_meta(
        kasus, gabungan_teks, model_sukses
    )
    return prob_model, prob_risiko, skor, conf, label


def _unpack_jury_call_result(
    raw_res: tuple[Any, ...], default_mode: str
) -> tuple[dict, dict, float, float, str, dict[str, Any]]:
    if len(raw_res) >= 6 and isinstance(raw_res[5], dict):
        prob_model, prob_risiko, skor, conf, juri_aktif, meta = raw_res[:6]
        return prob_model, prob_risiko, skor, conf, juri_aktif, dict(meta)
    prob_model, prob_risiko, skor, conf, juri_aktif = raw_res[:5]
    return (
        prob_model,
        prob_risiko,
        skor,
        conf,
        juri_aktif,
        {"mode": default_mode, "model": str(juri_aktif)},
    )


def _prepare_single_jury_payload(
    kasus: str,
    analyst_results: list[dict[str, str]],
    *,
    should_redact: bool,
    extra_keywords: list[str] | None,
    rng: random.Random,
) -> tuple[str, str, list[str], dict[str, str], RedactionState | None]:
    gabungan_anon, anon_labels, label_map = prepare_anonymous_jury_input(
        analyst_results, rng=rng
    )
    redaction_state: RedactionState | None = None
    kasus_for_jury = kasus
    gabungan_for_jury = gabungan_anon
    if should_redact:
        redaction_state = RedactionState()
        kasus_for_jury = redact_sensitif(
            kasus, extra_keywords=extra_keywords, state=redaction_state
        )
        gabungan_for_jury = redact_sensitif(
            gabungan_anon, extra_keywords=extra_keywords, state=redaction_state
        )
    return kasus_for_jury, gabungan_for_jury, anon_labels, label_map, redaction_state


def _build_distinct_shuffles(
    analyst_results: list[dict[str, str]],
    n_runs: int,
    base_rng: random.Random,
) -> list[list[dict[str, str]]]:
    """Hasilkan N permutasi berbeda (bila memungkinkan) secara deterministik dari base_rng."""
    orders: list[list[dict[str, str]]] = []
    seen_sigs: set[tuple[str, ...]] = set()
    for _ in range(n_runs):
        child_rng = random.Random(base_rng.randrange(2**63))
        candidate = list(analyst_results)
        for _attempt in range(16):
            child_rng.shuffle(candidate)
            sig = tuple(str(item.get("label") or "") for item in candidate)
            if sig not in seen_sigs or len(analyst_results) < 3:
                seen_sigs.add(sig)
                break
        orders.append(list(candidate))
    return orders


async def evaluate_council_jury(
    kasus: str,
    analyst_results: list[dict[str, str]],
    *,
    jev_fn=None,
    instructor_fn=None,
    use_jev: bool = False,
    redact_before_juri: bool | None = None,
    extra_keywords: list[str] | None = None,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """
    Orkestrasi Tahap 2 Juri secara anti-bias & terlindungi:
    1. Hitung skor_sepakat mekanis (Jaccard tanpa stopword & code fence).
    2. Acak urutan & anonimkan label analis (Analis A, B, ...).
    3. Redaksi data sensitif sekali di awal per panggilan (jika REDACT_BEFORE_JURI=True).
    4. Jika use_jev=True dan analis >= 3, jalankan N=3 panggilan Jev paralel dengan urutan acak berbeda,
       de-anonimkan per run lalu rata-ratakan; fallback ke instructor -> typesafe_fallback jika semua gagal.
    5. De-anonimkan & de-redaksi seluruh output juri (prob_model & field teks).
    """
    skor_sepakat = hitung_skor_sepakat_mekanis(
        [str(r.get("jawaban") or "") for r in analyst_results]
    )
    sepakat_metode = "n/a" if skor_sepakat is None else "jaccard"
    should_redact = REDACT_BEFORE_JURI if redact_before_juri is None else redact_before_juri
    base_rng = rng if rng is not None else random.Random()

    use_default_jev = jev_fn is None or jev_fn is evaluasi_via_jev
    use_default_instructor = instructor_fn is None or instructor_fn is evaluasi_via_instructor
    call_jev = _evaluasi_via_jev_with_meta if use_default_jev else jev_fn
    call_instructor = (
        _evaluasi_via_instructor_with_meta if use_default_instructor else instructor_fn
    )

    # Jalur N=3 paralel untuk Jev bila analis >= 3
    if use_jev and len(analyst_results) >= 3:
        n_jev_runs = 3
        orders = _build_distinct_shuffles(analyst_results, n_jev_runs, base_rng)

        async def _run_single_jev(ordered_analysts: list[dict[str, str]]) -> dict[str, Any]:
            # Buat teks anonim persis sesuai urutan permutasi ini
            anon_labels: list[str] = []
            label_map: dict[str, str] = {}
            blocks: list[str] = []
            for i, item in enumerate(ordered_analysts):
                anon_label = f"Analis {_index_to_anon_suffix(i)}"
                anon_labels.append(anon_label)
                label_map[anon_label] = str(item.get("label") or "")
                blocks.append(f"=== Pendapat {anon_label} ===\n{str(item.get('jawaban') or '')}")
            gabungan_anon = "\n\n".join(blocks)

            redaction_state: RedactionState | None = None
            kasus_in = kasus
            gabungan_in = gabungan_anon
            if should_redact:
                redaction_state = RedactionState()
                kasus_in = redact_sensitif(kasus, extra_keywords=extra_keywords, state=redaction_state)
                gabungan_in = redact_sensitif(gabungan_anon, extra_keywords=extra_keywords, state=redaction_state)

            raw_res = await call_jev(kasus_in, gabungan_in, anon_labels)
            prob_raw, prob_risk, _, conf, juri_aktif_r, meta_r = _unpack_jury_call_result(
                raw_res, "jev"
            )
            deanon_prob = deanonymize_prob_model(prob_raw, label_map)
            restored_r = restore_jury_outputs(
                {
                    "juri_aktif": juri_aktif_r,
                    "juri_dipakai": str(meta_r.get("model") or juri_aktif_r),
                    **(
                        {"keputusan_akhir": meta_r["keputusan_akhir"]}
                        if meta_r.get("keputusan_akhir")
                        else {}
                    ),
                },
                label_map=label_map,
                redaction_state=redaction_state,
            )
            return {
                "prob_model": deanon_prob,
                "prob_risiko": prob_risk,
                "confidence": float(conf),
                "juri_aktif": restored_r["juri_aktif"],
                "juri_dipakai": restored_r["juri_dipakai"],
                "juri_mode": str(meta_r.get("mode") or "jev"),
                **({"keputusan_akhir": restored_r["keputusan_akhir"]} if "keputusan_akhir" in restored_r else {}),
            }

        raw_outcomes = await asyncio.gather(
            *[_run_single_jev(order) for order in orders],
            return_exceptions=True,
        )
        success_runs = [o for o in raw_outcomes if not isinstance(o, BaseException)]
        failed_excs = [o for o in raw_outcomes if isinstance(o, BaseException)]

        if success_runs:
            if failed_excs:
                logger.warning(
                    "[jury] %d/%d panggilan Jev gagal (%s), memakai %d hasil sukses",
                    len(failed_excs),
                    n_jev_runs,
                    type(failed_excs[0]).__name__,
                    len(success_runs),
                )
            n_ok = len(success_runs)
            real_labels = [str(r.get("label") or "") for r in analyst_results]
            avg_prob_model = {
                lbl: round(
                    sum(float(run["prob_model"].get(lbl, 0.0)) for run in success_runs) / n_ok,
                    4,
                )
                for lbl in real_labels
            }
            risk_keys = list(
                dict.fromkeys(
                    k for run in success_runs for k in (run.get("prob_risiko") or {}).keys()
                )
            )
            avg_prob_risiko = {
                k: round(
                    sum(float(run["prob_risiko"].get(k, 0.0)) for run in success_runs) / n_ok,
                    4,
                )
                for k in risk_keys
            }
            avg_confidence = round(
                sum(float(run["confidence"]) for run in success_runs) / n_ok, 4
            )
            winner_label = max(avg_prob_model, key=lambda k: avg_prob_model[k])
            winner_scores = [float(run["prob_model"].get(winner_label, 0.0)) for run in success_runs]
            prob_model_spread = round(max(winner_scores) - min(winner_scores), 4)

            first_ok = success_runs[0]
            result: dict[str, Any] = {
                "prob_model": avg_prob_model,
                "prob_risiko": avg_prob_risiko,
                "skor_sepakat": skor_sepakat,
                "sepakat_metode": sepakat_metode,
                "confidence": avg_confidence,
                "juri_aktif": first_ok["juri_aktif"],
                "juri_dipakai": first_ok["juri_dipakai"],
                "juri_mode": first_ok["juri_mode"],
                "juri_runs": n_ok,
                "prob_model_spread": prob_model_spread,
            }
            if "keputusan_akhir" in first_ok:
                result["keputusan_akhir"] = first_ok["keputusan_akhir"]
            return result

        logger.warning(
            "[jury] Jev gagal (%s), beralih ke fallback",
            type(failed_excs[0]).__name__,
        )

    # Jalur tunggal (fallback dari Jev, use_jev=False, atau analis < 3)
    (
        kasus_for_jury,
        gabungan_for_jury,
        anon_labels,
        label_map,
        redaction_state,
    ) = _prepare_single_jury_payload(
        kasus,
        analyst_results,
        should_redact=should_redact,
        extra_keywords=extra_keywords,
        rng=base_rng,
    )

    if use_jev and len(analyst_results) < 3:
        try:
            raw_res = await call_jev(kasus_for_jury, gabungan_for_jury, anon_labels)
            default_mode = "jev"
        except Exception as exc:
            logger.warning(
                "[jury] Jev gagal (%s), beralih ke fallback",
                type(exc).__name__,
            )
            raw_res = await call_instructor(kasus_for_jury, gabungan_for_jury, anon_labels)
            default_mode = "instructor"
    else:
        raw_res = await call_instructor(kasus_for_jury, gabungan_for_jury, anon_labels)
        default_mode = "instructor"

    prob_model_raw, prob_risiko, _, confidence, juri_aktif, meta = _unpack_jury_call_result(
        raw_res, default_mode
    )
    juri_mode = str(meta.get("mode") or default_mode)
    juri_dipakai = str(meta.get("model") or juri_aktif)

    prob_model = deanonymize_prob_model(prob_model_raw, label_map)
    restored = restore_jury_outputs(
        {
            "juri_aktif": juri_aktif,
            "juri_dipakai": juri_dipakai,
            **(
                {"keputusan_akhir": meta["keputusan_akhir"]}
                if meta.get("keputusan_akhir")
                else {}
            ),
        },
        label_map=label_map,
        redaction_state=redaction_state,
    )

    result = {
        "prob_model": prob_model,
        "prob_risiko": prob_risiko,
        "skor_sepakat": skor_sepakat,
        "sepakat_metode": sepakat_metode,
        "confidence": confidence,
        "juri_aktif": restored["juri_aktif"],
        "juri_dipakai": restored["juri_dipakai"],
        "juri_mode": juri_mode,
        "juri_runs": 1,
        "prob_model_spread": 0.0,
    }
    if "keputusan_akhir" in restored:
        result["keputusan_akhir"] = restored["keputusan_akhir"]
    return result
