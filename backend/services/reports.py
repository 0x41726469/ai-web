"""Penyimpanan laporan evaluasi Markdown ke direktori backend/reports dengan retensi aman."""

import re
from datetime import datetime
from pathlib import Path

MAX_SAVED_REPORTS = 100


def _prune_old_reports(hasil_dir: Path, max_files: int = MAX_SAVED_REPORTS) -> None:
    if max_files <= 0:
        return
    try:
        md_files = sorted(
            hasil_dir.glob("*.md"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old_file in md_files[max_files:]:
            old_file.unlink(missing_ok=True)
    except Exception:
        pass


def simpan_laporan_md(
    kasus: str,
    juri_aktif: str,
    prob_model: dict,
    prob_risiko: dict,
    skor_sepakat: float | None,
    confidence: float,
    jawaban_final: str,
    attachment_names: list[str] | None = None,
    juri_dipakai: str | None = None,
    juri_mode: str | None = None,
    sepakat_metode: str | None = None,
) -> str:
    reports_dir = Path(__file__).resolve().parent.parent / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    waktu = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", kasus.lower()).strip("_")[:40]
    nama_file = f"reports/{waktu}_{slug}.md"
    file_path = reports_dir / f"{waktu}_{slug}.md"

    safe_title = " ".join(str(kasus or "").splitlines()).strip()[:200]
    safe_attachments = [
        " ".join(str(name).splitlines()).strip()[:120]
        for name in (attachment_names or [])
        if str(name).strip()
    ]

    baris_bobot = "\n".join(
        f"- **{nama}**: {nilai * 100:.1f}%"
        for nama, nilai in sorted(prob_model.items(), key=lambda x: x[1], reverse=True)
    )
    baris_risiko = "\n".join(
        f"- **{level.capitalize()}**: {nilai * 100:.1f}%"
        for level, nilai in prob_risiko.items()
    )
    baris_lampiran = (
        f"**Lampiran:** {', '.join(safe_attachments)}\n\n"
        if safe_attachments
        else ""
    )

    meta_lines = []
    if juri_dipakai or juri_mode:
        meta_lines.append(
            f"**Metadata Juri:** model=`{juri_dipakai or juri_aktif}` · mode=`{juri_mode or 'unknown'}`"
        )
    if sepakat_metode:
        meta_lines.append(f"**Metode Skor Konsensus:** `{sepakat_metode}`")
    meta_block = ("\n".join(meta_lines) + "\n\n") if meta_lines else ""

    baris_konsensus = (
        f"**Skor Konsensus Lintas-Vendor:** {skor_sepakat * 100:.1f}%\n"
        if skor_sepakat is not None
        else "**Skor Konsensus Lintas-Vendor:** N/A\n"
    )

    konten = (
        f"# Kasus: {safe_title}\n\n"
        f"{baris_lampiran}"
        f"**Waktu Evaluasi:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
        f"## Evaluasi Probabilitas ({juri_aktif})\n"
        f"{meta_block}"
        f"**Bobot Keyakinan Model Terbaik:**\n{baris_bobot}\n\n"
        f"**Distribusi Risiko Solusi:**\n{baris_risiko}\n\n"
        f"{baris_konsensus}"
        f"**Decision Confidence Juri:** {confidence * 100:.1f}%\n\n"
        f"---\n\n"
        f"## Jawaban Final Gabungan\n\n{jawaban_final}\n"
    )

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(konten)
    _prune_old_reports(reports_dir)
    return nama_file
