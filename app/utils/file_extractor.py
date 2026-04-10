"""
Multi-format file text extraction.

Supported formats:
  .pdf   — PyMuPDF (strategy 1) → pdfplumber (strategy 2)
  .docx  — python-docx
  .xlsx  — pandas / openpyxl
  .csv   — pandas
  .txt   — UTF-8 decode

All extractors return a common ExtractionOutput dataclass.
"""
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional


# ── Output dataclass ──────────────────────────────────────────────────────────

@dataclass
class ExtractionOutput:
    text:               str
    page_count:         Optional[int]        = None
    sheet_names:        Optional[List[str]]  = None
    extraction_method:  str                  = "unknown"
    is_likely_scanned:  bool                 = False
    warnings:           List[str]            = field(default_factory=list)


# ── Shared helpers ────────────────────────────────────────────────────────────

def _clean(raw: str) -> str:
    text = re.sub(r"\n{3,}", "\n\n", raw)
    text = "\n".join(line.rstrip() for line in text.splitlines())
    return text.strip()


def _scanned(text: str, pages: int) -> bool:
    if pages == 0:
        return True
    return (len(text) / pages) < 80


# ── PDF ───────────────────────────────────────────────────────────────────────

def _pdf_pymupdf(data: bytes) -> ExtractionOutput:
    import fitz
    doc   = fitz.open(stream=io.BytesIO(data), filetype="pdf")
    parts = []
    for i, page in enumerate(doc, 1):
        raw = page.get_text("text", sort=True)
        if not raw.strip():
            blocks = page.get_text("blocks", sort=True)
            raw = "\n".join(b[4] for b in blocks if isinstance(b[4], str))
        if raw.strip():
            parts.append(f"[Page {i}]\n{_clean(raw)}")
    doc.close()
    text    = _clean("\n\n".join(parts))
    n_pages = len(doc) if not doc.is_closed else len(parts)
    scanned = _scanned(text, max(len(parts), 1))
    warns   = ["Low text yield — may be scanned. Consider OCR."] if scanned else []
    return ExtractionOutput(text=text, page_count=len(parts),
                            extraction_method="pymupdf",
                            is_likely_scanned=scanned, warnings=warns)


def _pdf_pdfplumber(data: bytes) -> ExtractionOutput:
    import pdfplumber
    parts = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for i, page in enumerate(pdf.pages, 1):
            rows = []
            raw  = page.extract_text(x_tolerance=3, y_tolerance=3) or ""
            if raw.strip():
                rows.append(raw)
            for tbl in page.extract_tables():
                rows.append("\n".join(
                    " | ".join((c or "").strip() for c in row)
                    for row in tbl
                ))
            combined = _clean("\n\n".join(rows))
            if combined:
                parts.append(f"[Page {i}]\n{combined}")
    text    = _clean("\n\n".join(parts))
    scanned = _scanned(text, max(len(parts), 1))
    warns   = ["Low text yield — may be scanned. Consider OCR."] if scanned else []
    return ExtractionOutput(text=text, page_count=len(parts),
                            extraction_method="pdfplumber",
                            is_likely_scanned=scanned, warnings=warns)


def extract_pdf(data: bytes) -> ExtractionOutput:
    """Try PyMuPDF first; fall back to pdfplumber on low yield or error."""
    err1 = None
    try:
        out = _pdf_pymupdf(data)
        if not out.is_likely_scanned:
            return out
        # Low yield — try pdfplumber
        try:
            alt = _pdf_pdfplumber(data)
            if len(alt.text) > len(out.text):
                alt.warnings.insert(0, "PyMuPDF had low yield; switched to pdfplumber.")
                return alt
        except Exception:
            pass
        return out
    except Exception as e:
        err1 = e

    try:
        return _pdf_pdfplumber(data)
    except Exception as e2:
        raise RuntimeError(
            f"PDF extraction failed.\n  PyMuPDF: {err1}\n  pdfplumber: {e2}"
        )


# ── DOCX ──────────────────────────────────────────────────────────────────────

def extract_docx(data: bytes) -> ExtractionOutput:
    from docx import Document
    doc   = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs if p.text.strip()]
    # Include tables
    for tbl in doc.tables:
        for row in tbl.rows:
            parts.append(" | ".join(c.text.strip() for c in row.cells if c.text.strip()))
    text = _clean("\n".join(parts))
    return ExtractionOutput(text=text, extraction_method="python-docx")


# ── XLSX ──────────────────────────────────────────────────────────────────────

def extract_xlsx(data: bytes) -> ExtractionOutput:
    import pandas as pd
    xl      = pd.ExcelFile(io.BytesIO(data))
    sheets  = xl.sheet_names
    parts   = []
    for name in sheets:
        df = xl.parse(name).fillna("").astype(str)
        parts.append(f"[Sheet: {name}]\n{df.to_string(index=False)}")
    text = _clean("\n\n".join(parts))
    return ExtractionOutput(text=text, sheet_names=sheets,
                            extraction_method="pandas+openpyxl")


# ── CSV ───────────────────────────────────────────────────────────────────────

def extract_csv(data: bytes) -> ExtractionOutput:
    import pandas as pd
    df   = pd.read_csv(io.BytesIO(data)).fillna("").astype(str)
    text = _clean(df.to_string(index=False))
    return ExtractionOutput(text=text, extraction_method="pandas")


# ── TXT ───────────────────────────────────────────────────────────────────────

def extract_txt(data: bytes) -> ExtractionOutput:
    text = data.decode("utf-8", errors="replace")
    return ExtractionOutput(text=_clean(text), extraction_method="utf-8-decode")


# ── Public dispatcher ─────────────────────────────────────────────────────────

EXTENSION_MAP = {
    ".pdf":  extract_pdf,
    ".docx": extract_docx,
    ".xlsx": extract_xlsx,
    ".csv":  extract_csv,
    ".txt":  extract_txt,
}

SUPPORTED_EXTENSIONS = set(EXTENSION_MAP.keys())


def extract_file(filename: str, data: bytes) -> ExtractionOutput:
    """
    Dispatch file extraction based on extension.
    Raises ValueError for unsupported types.
    """
    ext = Path(filename).suffix.lower()
    handler = EXTENSION_MAP.get(ext)
    if not handler:
        raise ValueError(
            f"Unsupported file type '{ext}'. "
            f"Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )
    return handler(data)


def check_dependencies() -> dict:
    """Return installation status of optional extraction libraries."""
    status = {}
    for lib, key in [("fitz", "pymupdf"), ("pdfplumber", "pdfplumber"),
                     ("docx", "python-docx"), ("pandas", "pandas"),
                     ("openpyxl", "openpyxl")]:
        try:
            __import__(lib)
            status[key] = True
        except ImportError:
            status[key] = False
    status["pdf_ready"]  = status.get("pymupdf") or status.get("pdfplumber")
    status["docx_ready"] = status.get("python-docx")
    status["xlsx_ready"] = status.get("pandas") and status.get("openpyxl")
    return status
