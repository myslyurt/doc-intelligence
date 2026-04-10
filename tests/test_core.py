"""
Unit tests — fully mocked, no API key or PDF libraries required at test time.
Run with:  pytest tests/ -v
"""
import pytest
from unittest.mock import AsyncMock, patch

from app.models.schemas import (
    ClassificationResult, ConfidenceField, DocumentInput,
    DocumentType, ExtractionResult, FileMeta, FinancialData,
    SingleDocumentResult, SourceType,
)
from app.services.validator import _rule_issues, validate_documents
from app.utils.chunker import chunk_text, prepare_for_llm


# ══════════════════════════════════════════════════════════
# Chunker
# ══════════════════════════════════════════════════════════

def test_chunk_short_returns_as_is():
    t = "Short text."
    assert chunk_text(t, chunk_size=500) == [t]


def test_chunk_long_splits():
    t = "word " * 2000
    chunks = chunk_text(t, chunk_size=1000, overlap=100)
    assert len(chunks) > 1
    assert all(len(c) <= 1100 for c in chunks)


def test_prepare_short_unchanged():
    t = "Hello world."
    assert prepare_for_llm(t, max_chars=500) == t


def test_prepare_long_has_marker():
    t = "A" * 20_000
    r = prepare_for_llm(t, max_chars=6000)
    assert len(r) <= 6100
    assert "[... document continues ...]" in r


# ══════════════════════════════════════════════════════════
# File extractor dispatch
# ══════════════════════════════════════════════════════════

def test_unsupported_extension_raises():
    from app.utils.file_extractor import extract_file
    with pytest.raises(ValueError, match="Unsupported"):
        extract_file("doc.pptx", b"data")


def test_txt_extraction():
    from app.utils.file_extractor import extract_txt
    result = extract_txt(b"Hello World\nLine 2")
    assert "Hello World" in result.text
    assert result.extraction_method == "utf-8-decode"


def test_csv_extraction():
    from app.utils.file_extractor import extract_csv
    csv_data = b"name,amount\nAcme,1000\nBeta,2000"
    result = extract_csv(csv_data)
    assert "Acme" in result.text
    assert "1000" in result.text


# ══════════════════════════════════════════════════════════
# Rule-based validator
# ══════════════════════════════════════════════════════════

def _make(name, doc_type, company, amount, currency, date):
    return SingleDocumentResult(
        document_name=name,
        file_meta=FileMeta(
            source_type=SourceType.txt,
            original_filename=name,
            size_bytes=100,
            extraction_method="utf-8-decode",
        ),
        classification=ClassificationResult(
            document_type=doc_type, confidence=0.9, reasoning="test"
        ),
        extracted_data=ExtractionResult(
            document_type=doc_type,
            financial_data=FinancialData(
                company_name=ConfidenceField(value=company,  confidence=0.9),
                date=ConfidenceField(value=date,             confidence=0.9),
                due_date=ConfidenceField(value=None,         confidence=0.0),
                invoice_number=ConfidenceField(value=None,   confidence=0.0),
                total_amount=ConfidenceField(value=amount,   confidence=0.9),
                tax_amount=ConfidenceField(value=None,       confidence=0.0),
                currency=ConfidenceField(value=currency,     confidence=0.9),
            ),
        ),
    )


def test_consistent_docs_no_issues():
    r1 = _make("inv.pdf", DocumentType.invoice, "Acme", "1000", "USD", "2024-01-01")
    r2 = _make("rcp.pdf", DocumentType.receipt, "Acme", "1000", "USD", "2024-01-01")
    assert _rule_issues([r1, r2]) == []


def test_amount_mismatch():
    r1 = _make("inv.pdf", DocumentType.invoice, "Acme", "1000", "USD", "2024-01-01")
    r2 = _make("rcp.pdf", DocumentType.receipt, "Acme",  "900", "USD", "2024-01-01")
    types = [i.issue_type for i in _rule_issues([r1, r2])]
    assert "amount_mismatch" in types


def test_company_mismatch():
    r1 = _make("inv.pdf", DocumentType.invoice, "Acme Corp", "500", "EUR", "2024-06-01")
    r2 = _make("rcp.pdf", DocumentType.receipt, "Beta LLC",  "500", "EUR", "2024-06-01")
    types = [i.issue_type for i in _rule_issues([r1, r2])]
    assert "company_mismatch" in types


def test_currency_mismatch():
    r1 = _make("inv.pdf", DocumentType.invoice, "Acme", "500", "USD", "2024-01-01")
    r2 = _make("rcp.pdf", DocumentType.receipt, "Acme", "500", "EUR", "2024-01-01")
    types = [i.issue_type for i in _rule_issues([r1, r2])]
    assert "currency_mismatch" in types


def test_duplicate_detection():
    r1 = _make("inv1.pdf", DocumentType.invoice, "Acme", "1000", "USD", "2024-01-15")
    r2 = _make("inv2.pdf", DocumentType.invoice, "Acme", "1000", "USD", "2024-01-15")
    types = [i.issue_type for i in _rule_issues([r1, r2])]
    assert "duplicate_document" in types


# ══════════════════════════════════════════════════════════
# Async validator
# ══════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_single_doc_skips_validation():
    r = _make("inv.pdf", DocumentType.invoice, "Acme", "500", "USD", "2024-01-01")
    report = await validate_documents([r])
    assert report.is_consistent is True
    assert "skipped" in report.summary.lower()


# ══════════════════════════════════════════════════════════
# Full pipeline with mocked LLM
# ══════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_full_pipeline_pdf_and_txt():
    classify_rv = {"document_type": "invoice", "confidence": 0.96, "reasoning": "mock"}
    extract_rv  = {
        "company_name":   {"value": "Acme Corp",  "confidence": 0.95},
        "date":           {"value": "2024-01-15",  "confidence": 0.90},
        "due_date":       {"value": "2024-02-15",  "confidence": 0.85},
        "invoice_number": {"value": "INV-001",     "confidence": 0.98},
        "total_amount":   {"value": "8800.00",     "confidence": 0.97},
        "tax_amount":     {"value": "800.00",      "confidence": 0.88},
        "currency":       {"value": "USD",          "confidence": 0.99},
        "line_items":     ["Dev services — $8000", "Tax — $800"],
    }

    with (
        patch("app.services.classifier.llm_client.complete_json", new_callable=AsyncMock) as mc,
        patch("app.services.extractor.llm_client.complete_json",  new_callable=AsyncMock) as me,
        patch("app.services.validator.llm_client.complete_json",  new_callable=AsyncMock) as mv,
        patch("app.services.summarizer.llm_client.complete",      new_callable=AsyncMock) as ms,
    ):
        mc.return_value = classify_rv
        me.return_value = extract_rv
        mv.return_value = []
        ms.return_value = "Mock summary of processed documents."

        from app.core.processor import process_documents

        docs = [
            DocumentInput(
                name="invoice.pdf", content="Invoice content",
                file_meta=FileMeta(
                    source_type=SourceType.pdf, original_filename="invoice.pdf",
                    size_bytes=4096, page_count=2, extraction_method="pymupdf",
                ),
            ),
            DocumentInput(
                name="receipt.txt", content="Receipt content",
                file_meta=FileMeta(
                    source_type=SourceType.txt, original_filename="receipt.txt",
                    size_bytes=512, extraction_method="utf-8-decode",
                ),
            ),
        ]

        result = await process_documents(docs)

    assert len(result.documents) == 2
    assert result.documents[0].classification.document_type == DocumentType.invoice
    assert result.documents[0].file_meta.source_type == SourceType.pdf
    assert result.documents[0].file_meta.page_count  == 2
    fd = result.documents[0].extracted_data.financial_data
    assert fd.company_name.value  == "Acme Corp"
    assert fd.total_amount.value  == "8800.00"
    assert fd.invoice_number.value == "INV-001"
    assert len(fd.line_items) == 2
    assert result.validation_report is not None
    assert result.ai_summary != ""
