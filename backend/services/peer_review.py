"""Peer-review silang antar-analis (aktif khusus mode Deep Think di NetCore Engine)."""

from __future__ import annotations

import asyncio
import json
import logging
import random
import re
from typing import Any, Awaitable, Callable

import litellm

from services.config import (
    GROQ_URL,
    OPENROUTER_URL,
    REDACT_BEFORE_JURI,
    SENSITIVE_KEYWORDS_EXTRA,
)
from services.jury import (
    _index_to_anon_suffix,
    restore_jury_text,
)
from services.redact import RedactionState, redact_sensitif
from services.usage_tracker import (
    extract_error_headers,
    extract_response_headers,
    record_groq_headers,
)

logger = logging.getLogger("netcore.peer_review")

_JSON_BLOCK_RE = re.compile(r"\{[\s\S]*?\}", re.MULTILINE)

PEER_REVIEW_SYSTEM_PROMPT = (
    "Kamu adalah peninjau teknis independen. Di bawah ini ada jawaban dari beberapa analis "
    "dengan label anonim (Analis A, B, ...). Jangan menyebut identitas asli model. "
    "Tugasmu: (1) tulis maksimal 3 poin kritik/koreksi teknis paling penting (kesalahan fakta, "
    "celah konfigurasi, atau risiko operasional), lalu (2) di baris paling akhir sertakan JSON valid "
    'berformat persis {"ranking": ["Analis X", "Analis Y", ...]} dari yang paling akurat hingga paling lemah.'
)


def _extract_json_ranking(raw_text: str, valid_anon_labels: list[str]) -> list[str]:
    """Ambil urutan ranking label anonim dari JSON atau fallback kemunculan label."""
    valid_set = set(valid_anon_labels)
    for match in reversed(list(_JSON_BLOCK_RE.finditer(raw_text or ""))):
        try:
            parsed = json.loads(match.group(0))
        except Exception:
            continue
        raw_rank = parsed.get("ranking") if isinstance(parsed, dict) else None
        if isinstance(raw_rank, list):
            cleaned: list[str] = []
            seen: set[str] = set()
            for item in raw_rank:
                tok = str(item).strip()
                if tok in valid_set and tok not in seen:
                    cleaned.append(tok)
                    seen.add(tok)
            if cleaned:
                for lbl in valid_anon_labels:
                    if lbl not in seen:
                        cleaned.append(lbl)
                return cleaned
    return list(valid_anon_labels)


def _strip_ranking_json(raw_text: str) -> str:
    cleaned = _JSON_BLOCK_RE.sub("", raw_text or "").strip()
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def _truncate_for_reviewer(text: str, *, is_groq: bool) -> str:
    limit = 1300 if is_groq else 2200
    txt = (text or "").strip()
    if len(txt) <= limit:
        return txt
    return txt[:limit].rstrip() + "\n...[dipotong agar muat TPM]"


async def _call_reviewer_llm(
    cfg: dict,
    prompt_user: str,
    *,
    timeout_seconds: float = 35.0,
) -> str:
    """Panggil model reviewer secara non-streaming dengan batas token ringkas."""
    headers = (
        {"HTTP-Referer": "http://localhost:8000", "X-Title": "NOC Peer Review"}
        if cfg["base_url"] == OPENROUTER_URL
        else None
    )
    messages = [
        {"role": "system", "content": PEER_REVIEW_SYSTEM_PROMPT},
        {"role": "user", "content": prompt_user},
    ]

    call_kwargs: dict[str, Any] = {
        "model": f"openai/{cfg['model']}",
        "api_base": cfg["base_url"],
        "api_key": cfg["api_key"],
        "messages": messages,
        "max_tokens": 450,
        "timeout": timeout_seconds,
    }
    if "kimi-k3" not in cfg["model"].lower():
        call_kwargs["temperature"] = 0.2
    if headers:
        call_kwargs["extra_headers"] = headers

    try:
        try:
            resp = await litellm.acompletion(**call_kwargs)
        except Exception as err:
            if (
                "temperature" in call_kwargs
                and (
                    isinstance(err, litellm.BadRequestError)
                    or getattr(err, "status_code", None) == 400
                )
            ):
                call_kwargs.pop("temperature", None)
                resp = await litellm.acompletion(**call_kwargs)
            else:
                raise
        if cfg["base_url"] == GROQ_URL:
            record_groq_headers(cfg["model"], extract_response_headers(resp))
        choices = getattr(resp, "choices", None) or []
        if not choices:
            return ""
        msg = getattr(choices[0], "message", None)
        return str(getattr(msg, "content", "") or "").strip()
    except Exception as exc:
        if cfg["base_url"] == GROQ_URL:
            status = getattr(exc, "status_code", None)
            if status is None and "429" in str(exc):
                status = 429
            record_groq_headers(cfg["model"], extract_error_headers(exc), status_code=status)
        raise


async def run_cross_peer_review(
    kasus: str,
    analyst_results: list[dict[str, str]],
    reviewer_configs: list[dict],
    *,
    reviewer_fn: Callable[[dict, str], Awaitable[str]] | None = None,
    redact_enabled: bool = REDACT_BEFORE_JURI,
    extra_keywords: list[str] | None = None,
    seed: int | None = None,
    timeout_seconds: float = 35.0,
) -> dict[str, Any]:
    """Jalankan 1 ronde peer-review anonim teracak antar analis yang berhasil."""
    if len(analyst_results) < 2 or not reviewer_configs:
        return {
            "enabled": False,
            "reviewer_count": 0,
            "scores": {},
            "reviews": [],
            "summary_block": "",
        }

    keywords = list(extra_keywords) if extra_keywords is not None else list(SENSITIVE_KEYWORDS_EXTRA)
    redaction_state = RedactionState() if redact_enabled else None

    redacted_kasus = (
        redact_sensitif(kasus, extra_keywords=keywords, state=redaction_state)
        if redaction_state is not None
        else kasus
    )
    redacted_answers: list[dict[str, str]] = []
    for item in analyst_results:
        ans = item.get("jawaban", "")
        red_ans = (
            redact_sensitif(ans, extra_keywords=keywords, state=redaction_state)
            if redaction_state is not None
            else ans
        )
        redacted_answers.append({"label": item["label"], "jawaban": red_ans})

    base_seed = seed if seed is not None else random.SystemRandom().randrange(0, 2**31)

    async def review_one(rev_idx: int, rev_cfg: dict) -> dict[str, Any]:
        rng = random.Random(base_seed + rev_idx * 9973)
        indices = list(range(len(redacted_answers)))
        rng.shuffle(indices)

        is_groq = rev_cfg.get("base_url") == GROQ_URL
        label_map: dict[str, str] = {}
        anon_labels: list[str] = []
        blocks: list[str] = []
        for pos, orig_idx in enumerate(indices):
            anon_lbl = f"Analis {_index_to_anon_suffix(pos)}"
            orig_label = redacted_answers[orig_idx]["label"]
            label_map[anon_lbl] = orig_label
            anon_labels.append(anon_lbl)
            excerpt = _truncate_for_reviewer(
                redacted_answers[orig_idx]["jawaban"],
                is_groq=is_groq,
            )
            blocks.append(f"=== {anon_lbl} ===\n{excerpt}")

        user_prompt = (
            f"Pertanyaan:\n{redacted_kasus[:1000]}\n\n"
            f"Kumpulan Jawaban Anonim:\n" + "\n\n".join(blocks)
        )

        try:
            coro = (
                reviewer_fn(rev_cfg, user_prompt)
                if reviewer_fn is not None
                else _call_reviewer_llm(rev_cfg, user_prompt, timeout_seconds=timeout_seconds)
            )
            raw_reply = await asyncio.wait_for(coro, timeout=timeout_seconds)
            anon_ranking = _extract_json_ranking(raw_reply, anon_labels)
            real_ranking = [label_map.get(lbl, lbl) for lbl in anon_ranking]
            critique_anon = _strip_ranking_json(raw_reply)
            critique_restored = restore_jury_text(
                critique_anon,
                label_map=label_map,
                redaction_state=redaction_state,
            )
            return {
                "reviewer": rev_cfg["label"],
                "status": "done",
                "ranking": real_ranking,
                "critique": critique_restored,
            }
        except Exception as exc:
            logger.warning(
                "[peer_review] Reviewer %s gagal (%s)",
                rev_cfg.get("label", "?"),
                type(exc).__name__,
            )
            return {
                "reviewer": rev_cfg["label"],
                "status": "error",
                "ranking": [],
                "critique": "",
                "error": f"Reviewer gagal ({type(exc).__name__}).",
            }

    reviews = await asyncio.gather(
        *(review_one(i, cfg) for i, cfg in enumerate(reviewer_configs))
    )

    # Hitung skor Borda ternormalisasi (0..1) dari reviewer yang sukses
    borda_totals: dict[str, float] = {item["label"]: 0.0 for item in analyst_results}
    successful_reviews = [r for r in reviews if r["status"] == "done" and r["ranking"]]
    n_candidates = len(analyst_results)

    if successful_reviews and n_candidates > 1:
        max_pts_per_reviewer = float(n_candidates - 1)
        for rev in successful_reviews:
            for pos, model_lbl in enumerate(rev["ranking"]):
                if model_lbl in borda_totals:
                    borda_totals[model_lbl] += max(0.0, max_pts_per_reviewer - pos)
        denom = len(successful_reviews) * max_pts_per_reviewer
        scores = {
            lbl: round(pts / denom, 4)
            for lbl, pts in sorted(borda_totals.items(), key=lambda kv: kv[1], reverse=True)
        }
    else:
        scores = {}

    summary_lines: list[str] = []
    if scores:
        score_str = ", ".join(f"{lbl}: {round(val * 100)}%" for lbl, val in scores.items())
        summary_lines.append(f"Skor Peer-Review Silang (Borda): {score_str}")
    for rev in successful_reviews:
        if rev["critique"]:
            summary_lines.append(
                f"- Koreksi oleh {rev['reviewer']} (urutan terbaik: {', '.join(rev['ranking'][:3])}):\n{rev['critique']}"
            )

    return {
        "enabled": True,
        "reviewer_count": len(successful_reviews),
        "total_reviewers": len(reviewer_configs),
        "scores": scores,
        "reviews": reviews,
        "summary_block": "\n\n".join(summary_lines),
    }
