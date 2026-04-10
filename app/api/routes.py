"""
API routes — two endpoints, one pipeline.

POST /api/v1/process
  multipart/form-data — upload any mix of .pdf .docx .xlsx .csv .txt files

POST /api/v1/process/text
  application/json — send raw text documents as JSON

GET /api/v1/health
  liveness + library status
"""
from pathlib import Path
from typing import List

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.core.config import settings
from app.core.processor import process_documents
from app.models.schemas import (
    DocumentInput, FileMeta, ProcessingResponse,
    RawTextRequest, SourceType,
)
from app.utils.file_extractor import (
    SUPPORTED_EXTENSIONS, check_dependencies, extract_file,
)

router = APIRouter()

_EXT_TO_SOURCE = {
    ".pdf":  SourceType.pdf,
    ".docx": SourceType.docx,
    ".xlsx": SourceType.xlsx,
    ".csv":  SourceType.csv,
    ".txt":  SourceType.txt,
}

MAX_BYTES = settings.MAX_FILE_SIZE_MB * 1024 * 1024


def _guard(n: int) -> None:
    if n > settings.MAX_DOCUMENTS:
        raise HTTPException(
            400, f"Too many documents. Max allowed: {settings.MAX_DOCUMENTS}."
        )


def _get_ext(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if not ext:
        raise HTTPException(422, f"'{filename}': no file extension.")
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            422,
            f"'{filename}': unsupported type '{ext}'. "
            f"Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}",
        )
    return ext


# ── Endpoint 1: file upload ───────────────────────────────────────────────────

@router.post(
    "/process",
    response_model=ProcessingResponse,
    summary="Upload documents (PDF / DOCX / XLSX / CSV / TXT)",
    description="""
Upload **1–5 files** in any supported format.

| Format | Extraction strategy |
|--------|-------------------|
| `.pdf`  | PyMuPDF → pdfplumber fallback |
| `.docx` | python-docx (paragraphs + tables) |
| `.xlsx` | pandas + openpyxl (all sheets) |
| `.csv`  | pandas |
| `.txt`  | UTF-8 decode |

All files go through the same AI pipeline:
**classify → extract fields → cross-validate → AI summary**

Mix formats freely — upload a PDF invoice alongside a DOCX contract.
""",
)
async def process_upload(
    files: List[UploadFile] = File(..., description="1–5 documents in any supported format"),
) -> ProcessingResponse:
    _guard(len(files))
    docs: List[DocumentInput] = []

    for upload in files:
        filename = upload.filename or "unnamed"
        ext      = _get_ext(filename)
        data     = await upload.read()

        if len(data) > MAX_BYTES:
            raise HTTPException(
                413,
                f"'{filename}' is too large ({len(data)//1024} KB). "
                f"Max: {settings.MAX_FILE_SIZE_MB} MB.",
            )

        try:
            out = extract_file(filename, data)
        except RuntimeError as e:
            raise HTTPException(422, str(e))

        if not out.text.strip():
            raise HTTPException(
                422,
                f"'{filename}': no extractable text found. "
                f"If PDF, it may be image-only — consider adding OCR.",
            )

        docs.append(DocumentInput(
            name=filename,
            content=out.text,
            file_meta=FileMeta(
                source_type=_EXT_TO_SOURCE[ext],
                original_filename=filename,
                size_bytes=len(data),
                page_count=out.page_count,
                sheet_names=out.sheet_names,
                extraction_method=out.extraction_method,
                is_likely_scanned=out.is_likely_scanned,
                extraction_warnings=out.warnings,
            ),
        ))

    try:
        return await process_documents(docs)
    except Exception as e:
        raise HTTPException(500, f"Processing failed: {e}")


# ── Endpoint 2: raw JSON text ─────────────────────────────────────────────────

@router.post(
    "/process/text",
    response_model=ProcessingResponse,
    summary="Process raw text documents (JSON body)",
    description="""
Send **1–5 documents as JSON** — no file upload needed.

```json
{
  "documents": [
    { "name": "invoice.txt",  "content": "INVOICE\\nAcme Corp\\n..." },
    { "name": "contract.txt", "content": "SERVICE AGREEMENT\\n..." }
  ]
}
```

Ideal for:
- Testing without a file system
- When text has already been extracted externally
- CI / integration pipelines
""",
)
async def process_text(request: RawTextRequest) -> ProcessingResponse:
    _guard(len(request.documents))

    docs: List[DocumentInput] = [
        DocumentInput(
            name=d.name,
            content=d.content[: settings.MAX_RAW_TEXT_CHARS],
            file_meta=FileMeta(
                source_type=SourceType.raw,
                original_filename=d.name,
                size_bytes=len(d.content.encode()),
                extraction_method="raw-text",
            ),
        )
        for d in request.documents
    ]

    try:
        return await process_documents(docs)
    except Exception as e:
        raise HTTPException(500, f"Processing failed: {e}")


# ── Health check ──────────────────────────────────────────────────────────────

@router.get("/health", summary="Health check + library status")
async def health() -> dict:
    deps = check_dependencies()
    return {
        "status":    "ok",
        "llm_model": settings.LLM_MODEL,
        "llm_base":  settings.LLM_BASE_URL,
        "limits": {
            "max_documents":   settings.MAX_DOCUMENTS,
            "max_file_size_mb": settings.MAX_FILE_SIZE_MB,
        },
        "supported_formats": sorted(SUPPORTED_EXTENSIONS),
        "library_status":    deps,
        "endpoints": {
            "file_upload": "POST /api/v1/process        (multipart/form-data)",
            "raw_text":    "POST /api/v1/process/text   (application/json)",
        },
    }
