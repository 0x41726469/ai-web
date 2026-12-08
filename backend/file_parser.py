import base64
import io
import os
import re
import zipfile
from typing import Any, Literal

from docx import Document
from openpyxl import load_workbook
from pypdf import PdfReader

_MARKITDOWN_CONVERTER: Any = None


def _get_markitdown() -> Any:
    global _MARKITDOWN_CONVERTER
    if _MARKITDOWN_CONVERTER is None:
        try:
            from markitdown import MarkItDown

            _MARKITDOWN_CONVERTER = MarkItDown()
        except ImportError:
            return None
    return _MARKITDOWN_CONVERTER


def _convert_with_markitdown(filename: str, ext: str, file_bytes: bytes) -> str:
    """Konversi dokumen ke Markdown menggunakan Microsoft MarkItDown."""
    converter = _get_markitdown()
    if converter is None:
        return ""
    from markitdown import StreamInfo

    stream_info = StreamInfo(extension=ext or None, filename=filename)
    result = converter.convert_stream(io.BytesIO(file_bytes), stream_info=stream_info)
    return (getattr(result, "text_content", None) or "").strip()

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
_SECRET_KEY_NAMES = (
    r"(?:password|passwd|pwd|secret(?:[_-]?key)?|client_secret|community|"
    r"api[_-]?key|access[_-]?token|auth[_-]?token|refresh[_-]?token|"
    r"private[_-]?key|preshared[_-]?key|wpa2[_-]?pre[_-]?shared[_-]?key|"
    r"encrypted[_-]?password|token)"
)
_PREFIXED_SECRET_KEY = rf"(?:[A-Za-z0-9_-]*?{_SECRET_KEY_NAMES})(?![A-Za-z0-9_])"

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
    # URL berkredensial: scheme://user:pass@host
    (
        re.compile(
            r"(?i)([a-z][a-z0-9+.-]*://[^:\s/@]*:)([^@\s/]+)(@)"
        ),
        r"\1[REDACTED]\3",
    ),
    # Nilai rahasia bertanda kutip ganda (key= / key: / encrypted-password "...")
    (
        re.compile(
            rf'(?i)(?<![A-Za-z0-9_])(["\']?{_PREFIXED_SECRET_KEY}["\']?(?:\s*[:=]\s*|\s+))"[^"\r\n]+"'
        ),
        r'\1"[REDACTED]"',
    ),
    # Nilai rahasia bertanda kutip tunggal
    (
        re.compile(
            rf"(?i)(?<![A-Za-z0-9_])([\"']?{_PREFIXED_SECRET_KEY}[\"']?(?:\s*[:=]\s*|\s+))'[^'\r\n]+'"
        ),
        r"\1'[REDACTED]'",
    ),
    # Nilai rahasia tanpa kutip (termasuk .env seperti DB_PASSWORD=..., SECRET_KEY=..., DASHSCOPE_API_KEY=...)
    (
        re.compile(
            rf"(?i)(?<![A-Za-z0-9_])({_PREFIXED_SECRET_KEY}\s*[:=]\s*)([^\s,;\]\}}'\"#]+)"
        ),
        r"\1[REDACTED]",
    ),
    # MikroTik: /snmp community add ... name=...
    (
        re.compile(
            r'(?i)(/snmp\s+community\s+add\b[^\r\n]*?\bname=)(?:"[^"\r\n]+"|\'[^\'\r\n]+\'|[^\s,;]+)'
        ),
        r"\1[REDACTED]",
    ),
    # Cisco/Huawei/Juniper gaya spasi:
    # - enable secret [0|5|7|8|9] <hash> / enable password [0|7] <hash>
    (
        re.compile(
            r"(?i)(\benable\s+(?:secret|password)\s+(?:[0-9]\s+)?)([^\s\r\n]+)"
        ),
        r"\1[REDACTED]",
    ),
    # - username <user> [privilege N] (password|secret) [0|5|7|8|9] <hash>
    (
        re.compile(
            r"(?i)(\busername\s+\S+(?:\s+privilege\s+\d+)?\s+(?:password|secret)\s+(?:[0-9]\s+)?)([^\s\r\n]+)"
        ),
        r"\1[REDACTED]",
    ),
    # - snmp-server community <comm> [RO|RW]
    (
        re.compile(
            r"(?i)(\bsnmp-server\s+community\s+)([^\s\r\n]+)"
        ),
        r"\1[REDACTED]",
    ),
    # - key-string [0|7] <hash>
    (
        re.compile(
            r"(?i)(\bkey-string\s+(?:[0-9]\s+)?)([^\s\r\n]+)"
        ),
        r"\1[REDACTED]",
    ),
    # - encrypted-password <hash> (tanpa kutip; yang berkutip sudah tertangani di atas)
    (
        re.compile(
            r"(?i)(\bencrypted-password\s+)([^\s;\"'\r\n]+)"
        ),
        r"\1[REDACTED]",
    ),
    # Token mentah umum: sk-..., AKIA..., ghp_...
    (
        re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b"),
        "[REDACTED]",
    ),
    (
        re.compile(r"\bAKIA[0-9A-Z]{12,}\b"),
        "[REDACTED]",
    ),
    (
        re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{12,}\b"),
        "[REDACTED]",
    ),
]


def redact_secrets(text: str) -> str:
    """Menyamarkan kredensial/rahasia (password, token, api_key, private key, community) dari teks."""
    redacted = text
    for pattern, replacement in SECRET_REDACTION_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


_SENSITIVE_CONTENT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?im)(?:^|\n)\s*/(?:ip|interface|routing|ppp|system|tool|snmp|radius|user)\s+"
    ),
    re.compile(
        r"(?i)\b(?:enable\s+(?:secret|password)|snmp-server\s+community|"
        r"crypto\s+isakmp|ipsec\s+transform-set|router\s+(?:bgp|ospf|eigrp)|"
        r"encrypted-password)\b"
    ),
)


def is_sensitive_text(text: str) -> bool:
    """Deteksi apakah teks berisi kredensial atau konfigurasi jaringan sensitif."""
    if not text:
        return False
    if "[REDACTED]" in text or "[REDACTED:PRIVATE_KEY]" in text:
        return True
    if redact_secrets(text) != text:
        return True
    return any(p.search(text) for p in _SENSITIVE_CONTENT_PATTERNS)


class FileParseError(ValueError):
    """Error yang dilempar saat file tidak didukung, kosong, atau berupa biner terlarang."""


MAX_DECOMPRESSED_OFFICE_BYTES = 50 * 1024 * 1024  # 50 MB total uncompressed limit
MAX_ZIP_ENTRIES = 2000
MAX_ZIP_COMPRESSION_RATIO = 100
MAX_PDF_PAGES = 300


def _validate_zip_archive(file_bytes: bytes, filename: str) -> None:
    """Lindungi parser DOCX/XLSX dari zip bomb / decompression bomb."""
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
            infos = zf.infolist()
            if len(infos) > MAX_ZIP_ENTRIES:
                raise FileParseError(
                    f"File '{filename}' ditolak: jumlah entri arsip melebihi batas aman ({MAX_ZIP_ENTRIES})."
                )
            total_uncompressed = sum(max(0, info.file_size) for info in infos)
            if total_uncompressed > MAX_DECOMPRESSED_OFFICE_BYTES:
                raise FileParseError(
                    f"File '{filename}' ditolak: ukuran hasil dekompresi melebihi batas aman (50 MB)."
                )
            compressed_size = max(1, len(file_bytes))
            if total_uncompressed / compressed_size > MAX_ZIP_COMPRESSION_RATIO:
                raise FileParseError(
                    f"File '{filename}' ditolak: rasio kompresi tidak wajar (terindikasi zip bomb)."
                )
    except FileParseError:
        raise
    except zipfile.BadZipFile as exc:
        raise FileParseError(f"File '{filename}' bukan arsip Office yang valid.") from exc
    except Exception as exc:
        raise FileParseError(f"Gagal memvalidasi struktur arsip '{filename}'.") from exc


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

    # 3. PDF (.pdf) — utama: MarkItDown, fallback: pypdf
    if ext == ".pdf":
        try:
            page_count = len(PdfReader(io.BytesIO(file_bytes)).pages)
            if page_count > MAX_PDF_PAGES:
                raise FileParseError(
                    f"PDF '{filename}' melebihi batas maksimal {MAX_PDF_PAGES} halaman."
                )
        except FileParseError:
            raise
        except Exception:
            pass

        full_text = ""
        try:
            full_text = _convert_with_markitdown(filename, ext, file_bytes)
        except Exception:
            full_text = ""

        if not full_text:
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

    # 4. Word (.docx) — utama: MarkItDown, fallback: python-docx
    if ext == ".docx":
        _validate_zip_archive(file_bytes, filename)
        full_text = ""
        try:
            full_text = _convert_with_markitdown(filename, ext, file_bytes)
        except Exception:
            full_text = ""

        if not full_text:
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

    # 5. Excel (.xlsx) — utama: MarkItDown, fallback: openpyxl
    if ext == ".xlsx":
        _validate_zip_archive(file_bytes, filename)
        full_text = ""
        try:
            full_text = _convert_with_markitdown(filename, ext, file_bytes)
        except Exception:
            full_text = ""

        if not full_text:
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

    # 6. CSV, Teks, Kode, Konfigurasi, Log — utama: MarkItDown, fallback: UTF-8 decode
    if ext in TEXT_EXTS or ext in CODE_EXTS or b"\x00" not in file_bytes[:4096]:
        decoded = ""
        try:
            decoded = _convert_with_markitdown(filename, ext, file_bytes)
        except Exception:
            decoded = ""

        if not decoded:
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
