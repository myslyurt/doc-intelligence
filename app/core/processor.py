"""
Main orchestration pipeline.
  1. Classify + extract each document (parallel)
  2. Cross-validate (if ≥ 2 documents)
  3. Generate AI executive summary
"""
import asyncio
import time
from typing import List

from app.models.schemas import DocumentInput, ProcessingResponse, SingleDocumentResult
from app.services.classifier import classify_document
from app.services.extractor import extract_data
from app.services.validator import validate_documents
from app.services.summarizer import generate_summary
from app.utils.chunker import prepare_for_llm


async def _process_one(doc: DocumentInput) -> SingleDocumentResult:
    text           = prepare_for_llm(doc.content)
    classification = await classify_document(text)
    extracted      = await extract_data(text, classification.document_type)
    return SingleDocumentResult(
        document_name=doc.name,
        file_meta=doc.file_meta,
        classification=classification,
        extracted_data=extracted,
    )


async def process_documents(documents: List[DocumentInput]) -> ProcessingResponse:
    t0 = time.perf_counter()

    # All documents classified + extracted in parallel
    results: List[SingleDocumentResult] = await asyncio.gather(
        *[_process_one(doc) for doc in documents]
    )

    validation = await validate_documents(results) if len(results) > 1 else None
    summary    = await generate_summary(results, validation)

    return ProcessingResponse(
        documents=results,
        validation_report=validation,
        ai_summary=summary,
        processing_metadata={
            "document_count":          len(documents),
            "processing_time_seconds": round(time.perf_counter() - t0, 2),
            "documents": [
                {
                    "name":             d.name,
                    "source_type":      d.file_meta.source_type.value,
                    "size_bytes":       d.file_meta.size_bytes,
                    "pages":            d.file_meta.page_count,
                    "sheets":           d.file_meta.sheet_names,
                    "method":           d.file_meta.extraction_method,
                    "scanned":          d.file_meta.is_likely_scanned,
                    "warnings":         d.file_meta.extraction_warnings,
                }
                for d in documents
            ],
        },
    )
