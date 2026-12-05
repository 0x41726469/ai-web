import base64
import io
import os
import re
from typing import Literal

from docx import Document
from openpyxl import load_workbook
from pypdf import PdfReader

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
TEXT_EXTS = {
    ".txt",
    ".csv",
    ".log",
    ".conf",
    ".rsc",
    ".json",
    ".yaml",
    ".yml",
    ".xml",
    ".md",
    ".py",
    ".js",
    ".ts",
    ".html",
    ".css",
    ".sh",
    ".sql",
    ".ini",
    ".0",
    ".1",
    ".2",
    ".3",
    ".4",
    ".5",
    ".6",
    ".7",
    ".8",
    ".9",
}
CODE_EXTS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".mjs", ".html", ".css", ".sh",
    ".sql", ".json", ".yaml", ".yml", ".xml", ".rsc", ".conf", ".cfg",
    ".ini", ".toml", ".ps1", ".bat", ".cmd",
}
REJECTED_BINARY_EXTS = {".zip", ".rar", ".7z", ".exe", ".bin", ".backup", ".doc", ".dll", ".so"}

# Daftar pola redaksi rahasia yang mudah ditambah/diedit sebelum konten masuk ke prompt model.
# Format setiap entri: (regex_pattern, replacement)
SECRET_REDACTION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
            re.IGNORECASE,
        ),
        "[REDACTED:PRIVATE_KEY]",
    ),
    (
        re.compile(
            r"(?i)\b(authorization\s*[:=]\s*bearer\s+|bearer\s+)[A-Za-z0-9._\-+/=]{8,}"
        ),
        r"\1[REDACTED]",
    ),
    (
        re.compile(
            r'(?i)(["\']?(?:password|passwd|pwd|secret|client_secret|community|api[_-]?key|access[_-]?token|auth[_-]?token|refresh[_-]?token|token)["\']?\s*[:=]\s*)"[^"\r\n]+"'
        ),
        r'\1"[REDACTED]"',
    ),
    (
        re.compile(
            r"(?i)([\"']?(?:password|passwd|pwd|secret|client_secret|community|api[_-]?key|access[_-]?token|auth[_-]?token|refresh[_-]?token|token)[\"']?\s*[:=]\s*)'[^'\r\n]+'"
        ),
        r"\1'[REDACTED]'",
    ),
    (
        re.compile(
            r"(?i)(?<![A-Za-z0-9_])((?:password|passwd|pwd|secret|client_secret|community|api[_-]?key|access[_-]?token|auth[_-]?token|refresh[_-]?token|token)\s*[:=]\s*)([^\s,;\]\}'\"#]+)"
        ),
        r"\1[REDACTED]",
    ),
]


def redact_secrets(text: str) -> str:
    """Menyamarkan kredensial/rahasia (password, token, api_key, private key, community) dari teks."""
    redacted = text
    for pattern, replacement in SECRET_REDACTION_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


class FileParseError(ValueError):
    """Error yang dilempar saat file tidak didukung, kosong, atau berupa biner terlarang."""


def _mime_for_image(ext: str) -> str:
    if ext == ".jpg":
        return "image/jpeg"
    return f"image/{ext.lstrip('.')}"


def extract_file_content(filename: str, file_bytes: bytes) -> dict:
    """
    Ekstrak konten dari berbagai format file secara universal.

    Returns dict:
      - {"type": "image", "category": "image", "filename": str, "data_url": str}
      - {"type": "document", "category": "document" | "code", "filename": str, "text": str, "char_count": int}
    """
    if not file_bytes:
        raise FileParseError(f"File '{filename}' kosong (0 byte). Minimal ukuran file adalah 1 byte.")

    basename = os.path.basename(filename.lower())
    ext = os.path.splitext(basename)[1]

    if basename == ".env" or basename.startswith(".env.") or ext == ".env":
        raise FileParseError(
            f"File environment '{filename}' tidak diizinkan untuk diunggah demi keamanan kredensial."
        )

    # 1. Tolak ekstensi biner terlarang secara eksplisit
    if ext in REJECTED_BINARY_EXTS:
        raise FileParseError(
            f"Format file '{ext}' ({filename}) tidak didukung untuk dibaca langsung. "
            "Harap ekstrak atau kirim file dalam format PDF, DOCX, XLSX, teks/log, atau gambar."
        )

    # 2. Gambar (.png, .jpg, .jpeg, .webp)
    if ext in IMAGE_EXTS:
        b64 = base64.b64encode(file_bytes).decode("ascii")
        mime = _mime_for_image(ext)
        return {
            "type": "image",
            "category": "image",
            "filename": filename,
            "data_url": f"data:{mime};base64,{b64}",
        }

    # 3. PDF (.pdf)
    if ext == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(file_bytes))
            pages: list[str] = []
            for idx, page in enumerate(reader.pages):
                txt = (page.extract_text() or "").strip()
                if txt:
                    pages.append(f"--- Halaman {idx + 1} ---\n{txt}")
            full_text = "\n\n".join(pages).strip()
        except Exception as exc:
            raise FileParseError(
                f"Gagal membaca PDF '{filename}': {exc}. Pastikan file PDF tidak rusak atau terenkripsi."
            ) from exc

        if not full_text:
            raise FileParseError(
                f"Teks pada PDF '{filename}' kosong atau berupa gambar/scan. "
                "Harap kirim PDF berbasis teks atau screenshot halaman tersebut."
            )

        redacted_text = redact_secrets(full_text)
        return {
            "type": "document",
            "category": "document",
            "filename": filename,
            "text": redacted_text,
            "char_count": len(redacted_text),
        }

    # 4. Word (.docx)
    if ext == ".docx":
        try:
            doc = Document(io.BytesIO(file_bytes))
            parts: list[str] = []
            for para in doc.paragraphs:
                if para.text.strip():
                    parts.append(para.text.strip())
            for t_idx, table in enumerate(doc.tables):
                rows_txt: list[str] = []
                for row in table.rows:
                    cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                    if any(cells):
                        rows_txt.append(" | ".join(cells))
                if rows_txt:
                    parts.append(f"[Tabel {t_idx + 1}]\n" + "\n".join(rows_txt))
            full_text = "\n\n".join(parts).strip()
        except Exception as exc:
            raise FileParseError(f"Gagal membaca DOCX '{filename}': {exc}") from exc

        if not full_text:
            raise FileParseError(f"Dokumen DOCX '{filename}' tidak berisi teks yang terbaca.")

        redacted_text = redact_secrets(full_text)
        return {
            "type": "document",
            "category": "document",
            "filename": filename,
            "text": redacted_text,
            "char_count": len(redacted_text),
        }

    # 5. Excel (.xlsx)
    if ext == ".xlsx":
        try:
            wb = load_workbook(io.BytesIO(file_bytes), data_only=True, read_only=True)
            sheets_out: list[str] = []
            for sheet_name in wb.sheetnames:
                ws = wb[sheet_name]
                rows_out: list[str] = []
                for row in ws.iter_rows(values_only=True):
                    if any(cell is not None and str(cell).strip() != "" for cell in row):
                        cells_str = [
                            "" if cell is None else str(cell).strip() for cell in row
                        ]
                        rows_out.append(" | ".join(cells_str))
                if rows_out:
                    sheets_out.append(f"[Sheet: {sheet_name}]\n" + "\n".join(rows_out))
            wb.close()
            full_text = "\n\n".join(sheets_out).strip()
        except Exception as exc:
            raise FileParseError(f"Gagal membaca XLSX '{filename}': {exc}") from exc

        if not full_text:
            raise FileParseError(f"Spreadsheet XLSX '{filename}' kosong atau tidak memiliki sel berisi data.")

        redacted_text = redact_secrets(full_text)
        return {
            "type": "document",
            "category": "document",
            "filename": filename,
            "text": redacted_text,
            "char_count": len(redacted_text),
        }

    # 6. Teks, Kode, Konfigurasi, Log (.txt, .csv, .log, .conf, .rsc, .json, .yaml, .py, .0-.9, dll.)
    if ext in TEXT_EXTS or b"\x00" not in file_bytes[:4096]:
        decoded = file_bytes.decode("utf-8", errors="replace").strip()
        if not decoded:
            raise FileParseError(f"File '{filename}' tidak memiliki konten teks yang terbaca.")
        cat: Literal["code", "document"] = "code" if ext in CODE_EXTS else "document"
        redacted_text = redact_secrets(decoded)
        return {
            "type": "document",
            "category": cat,
            "filename": filename,
            "text": redacted_text,
            "char_count": len(redacted_text),
        }

    # 7. File biner tak dikenal lainnya
    raise FileParseError(
        f"File '{filename}' terdeteksi sebagai file biner dan tidak dapat dibaca. "
        "Harap kirim file teks, kode, log, PDF, DOCX, XLSX, atau gambar (.png/.jpg/.webp)."
    )
