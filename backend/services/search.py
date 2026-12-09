"""Web search live (Tavily / DuckDuckGo), query rewriting, dan anti-hallucination prompt block."""

import asyncio
import json
import logging
import os
import re
import urllib.request
from datetime import datetime

from services.file_parser import redact_secrets

logger = logging.getLogger("netcore.tools")

_AUTO_SEARCH_PATTERN = re.compile(
    r"\b(terbaru|terkini|hari ini|sekarang|saat ini|berita|rilis terbaru|versi terbaru|"
    r"update terbaru|trending|latest|newest|recent|today|news|current|release notes)\b",
    re.IGNORECASE,
)

_FOLLOWUP_PATTERN = re.compile(
    r"\b(yang|nya|kalau|kalo|gimana|bagaimana|bedanya|bandingin|bandingkan|"
    r"dibanding|harganya|spek|spesifikasi|kameranya|baterainya|chipsetnya|"
    r"itu|tersebut|tadi|lalu|terus|4g|5g|how about|what about|price|specs|"
    r"camera|battery)\b",
    re.IGNORECASE,
)
_SPEC_INTENT_PATTERN = re.compile(
    r"\b(spek|spesifikasi|spec|specs|kamera|camera|baterai|battery|chipset|"
    r"ram|storage|layar|display|bandingin|bandingkan|perbandingan|vs|versus|"
    r"bedanya|compare)\b",
    re.IGNORECASE,
)
_LEADING_FILLER_RE = re.compile(
    r"^(?:tolong|coba|please|bisa|jelaskan|cariin|cari|bandingin|bandingkan|"
    r"perbandingan|compare|tentang|mengenai|apa\s+itu)\s+",
    re.IGNORECASE,
)
_TRAILING_NOISE_RE = re.compile(
    r"\b(?:full\s+specifications?|specifications?|gsmarena|spesifikasi|spek|"
    r"harga|terbaru|bagaimana|gimana|dong|ya|nya)\b",
    re.IGNORECASE,
)
_VARIANT_QUALIFIER_RE = re.compile(
    r"\b(4g|5g|pro|plus|ultra|max|mini|lite|se|fe)\b", re.IGNORECASE
)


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


def _ddgs_search_sync(query: str, max_results: int = 6, news_results: int = 4) -> list[dict]:
    from ddgs import DDGS

    clean_query = " ".join(redact_secrets(query or "").split())[:400]
    if not clean_query:
        return []

    raw_items: list[dict] = []
    with DDGS() as ddgs:
        try:
            raw_items.extend(
                ddgs.text(clean_query, region="wt-wt", max_results=max_results) or []
            )
        except Exception as exc:
            logger.warning("[search] text warning: %s", type(exc).__name__)
        try:
            raw_items.extend(
                ddgs.news(clean_query, max_results=news_results) or []
            )
        except Exception as exc:
            logger.warning("[search] news warning: %s", type(exc).__name__)

    results: list[dict] = []
    seen_urls: set[str] = set()
    for r in raw_items:
        title = str(r.get("title") or "").strip()
        url = str(r.get("href") or r.get("url") or "").strip()
        snippet = " ".join(
            str(r.get("body") or r.get("excerpt") or r.get("snippet") or "").split()
        )[:320]
        if not (title or url or snippet):
            continue
        if url and url in seen_urls:
            continue
        if url:
            seen_urls.add(url)
        results.append({
            "title": title or url,
            "url": url,
            "snippet": snippet,
        })

    logger.info("[search] ddgs results=%d", len(results))
    return results


def split_comparison_entities(text: str) -> list[str]:
    """Pisahkan entitas yang dibandingkan (misal 'Redmi 17 vs Redmi Note 8 Pro')."""
    cleaned = re.sub(r"[?!.]+$", "", (text or "").strip())
    has_compare_intent = bool(
        re.search(
            r"\b(vs\.?|versus|dibanding(?:kan)?|bandingin|bandingkan|perbandingan|bedanya|compare)\b",
            cleaned,
            re.IGNORECASE,
        )
    )
    cleaned = _LEADING_FILLER_RE.sub("", cleaned).strip()
    parts = re.split(
        r"\s+(?:vs\.?|versus|dibanding(?:kan)?)\s+", cleaned, flags=re.IGNORECASE
    )
    if len(parts) < 2 and has_compare_intent:
        parts = re.split(
            r"\s+(?:dan|and|sama|dengan)\s+", cleaned, flags=re.IGNORECASE
        )

    entities: list[str] = []
    seen: set[str] = set()
    for part in parts:
        ent = _LEADING_FILLER_RE.sub("", part).strip()
        ent = _TRAILING_NOISE_RE.sub("", ent).strip(" ,:-")
        ent = " ".join(ent.split())
        if len(ent) >= 2 and ent.lower() not in seen:
            seen.add(ent.lower())
            entities.append(ent)
    return entities[:3]


def _extract_subject_from_history(history: list[dict]) -> str:
    """Ambil subjek/entitas utama dari riwayat pesan sebelumnya."""
    for msg in reversed(history):
        if msg.get("role") != "user":
            continue
        raw = str(msg.get("content") or "")
        raw = raw.split("[Isi Dokumen:")[0].strip()
        raw = re.sub(r"[?!.]+$", "", raw)
        cleaned = _LEADING_FILLER_RE.sub("", raw).strip()
        if not cleaned:
            continue
        words = cleaned.split()
        if len(words) >= 2 or not _FOLLOWUP_PATTERN.search(cleaned):
            return " ".join(words[:14])
    return ""


def rewrite_search_query(query: str, history: list[dict] | None = None) -> str:
    """Gabungkan subjek dari riwayat percakapan jika query terbaru bersifat lanjutan/referensial."""
    clean_query = " ".join(redact_secrets(query or "").split())
    if not clean_query or not history:
        return clean_query

    safe_history = [
        {**h, "content": redact_secrets(str(h.get("content") or ""))}
        for h in history
    ]
    words = clean_query.split()
    is_followup = len(words) <= 6 or bool(_FOLLOWUP_PATTERN.search(clean_query))
    if not is_followup:
        return clean_query

    if len(split_comparison_entities(clean_query)) >= 2:
        if _SPEC_INTENT_PATTERN.search(clean_query) and "specifications" not in clean_query.lower():
            return f"{clean_query} full specifications gsmarena"
        return clean_query

    subject = _extract_subject_from_history(safe_history)
    if not subject:
        return clean_query

    entities = split_comparison_entities(subject)
    variant_match = _VARIANT_QUALIFIER_RE.search(clean_query)
    if len(entities) >= 2:
        if variant_match:
            q_tag = variant_match.group(1).upper()
            if q_tag.lower() not in entities[0].lower():
                entities[0] = f"{entities[0]} {q_tag}"
        base_subject = " vs ".join(entities)
    else:
        base_subject = subject
        if variant_match:
            q_tag = variant_match.group(1).upper()
            if q_tag.lower() not in base_subject.lower():
                base_subject = f"{base_subject} {q_tag}"

    has_spec_intent = bool(
        _SPEC_INTENT_PATTERN.search(clean_query)
        or _SPEC_INTENT_PATTERN.search(subject)
        or len(entities) >= 2
    )
    if has_spec_intent:
        rewritten = f"{base_subject} full specifications gsmarena"
    else:
        intent_tail = _LEADING_FILLER_RE.sub("", clean_query).strip(" ?.")
        rewritten = f"{base_subject} {intent_tail}".strip()

    rewritten = redact_secrets(rewritten)
    logger.info("[search] rewrite len=%d -> %d", len(clean_query), len(rewritten))
    return rewritten


def should_auto_web_search(prompt: str) -> bool:
    """Deteksi otomatis apakah prompt meminta informasi terkini/rilis terbaru/berita."""
    text = (prompt or "").strip()
    if len(text) < 8:
        return False
    return bool(_AUTO_SEARCH_PATTERN.search(text))


def format_search_context(sources: list[dict]) -> str:
    """Format hasil pencarian web (judul, URL, cuplikan) menjadi konteks bersih untuk prompt LLM."""
    if not sources:
        return ""
    lines: list[str] = []
    for idx, s in enumerate(sources, start=1):
        title = str(s.get("title") or "Tanpa Judul").strip()
        url = str(s.get("url") or "").strip()
        snippet = " ".join(str(s.get("snippet") or "").split())
        if url:
            lines.append(f"{idx}. **{title}** ({url})\n   {snippet}")
        else:
            lines.append(f"{idx}. **{title}**\n   {snippet}")
    return "\n".join(lines)


def build_search_system_prompt_block(
    sources: list[dict], today_str: str | None = None
) -> str:
    """Bentuk blok [WEB SEARCH RESULTS] dengan tanggal hari ini & aturan anti-halusinasi."""
    konteks = format_search_context(sources)
    if not konteks:
        return ""
    tanggal = today_str or datetime.now().strftime("%Y-%m-%d")
    return (
        f"[WEB SEARCH RESULTS | Tanggal Hari Ini: {tanggal}]\n"
        f"INSTRUKSI TEGAS ANTI-HALUSINASI:\n"
        f"1. Tanggal aktual hari ini adalah {tanggal}. Prioritaskan fakta, angka, dan rilis terbaru "
        f"dari hasil pencarian web di bawah ini dibandingkan pengetahuan bawaan Anda.\n"
        f"2. DILARANG KERAS menebak, mengira-ngira, atau mengarang angka spesifikasi "
        f"(seperti kapasitas baterai, kamera, chipset, RAM, atau harga) jika tidak tertulis "
        f"secara eksplisit pada hasil pencarian web di bawah ini.\n"
        f"3. Jika informasi atau spesifikasi tidak ditemukan secara eksplisit di sumber, "
        f'WAJIB tulis "Data belum tersedia" atau minta user memverifikasi langsung ke sumber resmi.\n\n'
        f"{konteks}"
    )


def _entity_has_coverage(entity: str, results: list[dict]) -> bool:
    tokens = [t.lower() for t in re.findall(r"[A-Za-z0-9]+", entity) if len(t) >= 2]
    if not tokens:
        return True
    required_hits = max(1, min(2, len(tokens)))
    for item in results:
        haystack = f"{item.get('title', '')} {item.get('snippet', '')}".lower()
        hits = sum(1 for tok in tokens if tok in haystack)
        if hits >= required_hits and len(str(item.get("snippet") or "")) >= 20:
            return True
    return False


async def web_search_live(
    query: str, max_results: int = 6, news_results: int = 4
) -> list[dict]:
    """Cari konteks web terbaru via DuckDuckGo (ddgs) atau Tavily jika dikonfigurasi."""
    safe_query = redact_secrets(query or "")
    tavily_key = os.getenv("TAVILY_API_KEY", "").strip()
    if tavily_key:
        try:
            results = await asyncio.to_thread(_tavily_search_sync, safe_query, tavily_key)
            logger.info("[search] tavily results=%d", len(results))
            return results
        except Exception:
            pass
    return await asyncio.to_thread(_ddgs_search_sync, safe_query, max_results, news_results)


async def web_search_with_comparison_fallback(
    query: str, max_results: int = 6, news_results: int = 4
) -> list[dict]:
    """Jalankan web search, dan lakukan pencarian terpisah per entitas jika perbandingan belum lengkap."""
    safe_query = redact_secrets(query or "")
    results = await web_search_live(
        safe_query, max_results=max_results, news_results=news_results
    )
    entities = split_comparison_entities(safe_query)
    if len(entities) < 2:
        return results

    missing = [ent for ent in entities if not _entity_has_coverage(ent, results)]
    if not missing:
        return results

    extra_batches = await asyncio.gather(
        *[
            web_search_live(
                f"{ent} full specifications gsmarena",
                max_results=4,
                news_results=0,
            )
            for ent in missing
        ],
        return_exceptions=True,
    )

    merged: list[dict] = list(results)
    seen_urls = {str(r.get("url") or "").strip() for r in merged if r.get("url")}
    for batch in extra_batches:
        if isinstance(batch, Exception) or not batch:
            continue
        for item in batch:
            url = str(item.get("url") or "").strip()
            if url and url in seen_urls:
                continue
            if url:
                seen_urls.add(url)
            merged.append(item)

    logger.info("[search] comparison_fallback missing_count=%d total_results=%d", len(missing), len(merged))
    return merged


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
