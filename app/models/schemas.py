"""
All Pydantic models used across the application.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


# ── Enums ─────────────────────────────────────────────────────────────────────

class DocumentType(str, Enum):
    invoice  = "invoice"
    receipt  = "receipt"
    contract = "contract"
    report   = "report"
    letter   = "letter"
    form     = "form"
    unknown  = "unknown"


class SourceType(str, Enum):
    pdf  = "pdf"
    docx = "docx"
    xlsx = "xlsx"
    csv  = "csv"
    txt  = "txt"
    raw  = "raw"   # sent as JSON text, not uploaded


# ── Shared building blocks ────────────────────────────────────────────────────

class ConfidenceField(BaseModel):
    """An extracted value with an LLM confidence score (0–1)."""
    value:      Optional[str] = None
    confidence: float = Field(ge=0.0, le=1.0)


# ── Extracted content per document type ──────────────────────────────────────

class FinancialData(BaseModel):
    """Fields for invoice / receipt documents."""
    company_name: ConfidenceField
    date:         ConfidenceField
    due_date:     ConfidenceField
    total_amount: ConfidenceField
    currency:     ConfidenceField
    invoice_number: ConfidenceField
    tax_amount:   ConfidenceField
    line_items:   List[str] = []          # human-readable summary lines


class ContractData(BaseModel):
    """Fields for contract / agreement documents."""
    parties_involved:  ConfidenceField
    effective_date:    ConfidenceField
    expiry_date:       ConfidenceField
    governing_law:     ConfidenceField
    contract_value:    ConfidenceField
    key_obligations:   List[ConfidenceField] = []


class ReportData(BaseModel):
    """Fields for reports, letters, forms."""
    title:          ConfidenceField
    author:         ConfidenceField
    date:           ConfidenceField
    subject:        ConfidenceField
    key_findings:   List[ConfidenceField] = []


# ── Classification ────────────────────────────────────────────────────────────

class ClassificationResult(BaseModel):
    document_type: DocumentType
    confidence:    float = Field(ge=0.0, le=1.0)
    reasoning:     str


class ExtractionResult(BaseModel):
    document_type:  DocumentType
    financial_data: Optional[FinancialData] = None
    contract_data:  Optional[ContractData]  = None
    report_data:    Optional[ReportData]    = None
    raw_fields:     Dict[str, Any] = {}    # fallback for unknown types


# ── File / extraction metadata ────────────────────────────────────────────────

class FileMeta(BaseModel):
    """Metadata about how a file was ingested."""
    source_type:          SourceType
    original_filename:    str
    size_bytes:           int
    page_count:           Optional[int]   = None   # PDF / DOCX
    sheet_names:          Optional[List[str]] = None  # XLSX
    extraction_method:    Optional[str]   = None   # pymupdf / pdfplumber / python-docx / pandas
    is_likely_scanned:    bool = False
    extraction_warnings:  List[str] = []


# ── Internal pipeline model ───────────────────────────────────────────────────

class DocumentInput(BaseModel):
    """Unified internal representation — created by the route layer."""
    name:      str
    content:   str        # extracted plain text
    file_meta: FileMeta


# ── JSON body for raw-text endpoint ──────────────────────────────────────────

class RawTextDocument(BaseModel):
    name:    str = Field(..., description="Identifier, e.g. 'invoice_jan.txt'")
    content: str = Field(..., description="Full raw text of the document")


class RawTextRequest(BaseModel):
    documents: List[RawTextDocument] = Field(..., min_length=1, max_length=5)


# ── Output models ─────────────────────────────────────────────────────────────

class ValidationIssue(BaseModel):
    issue_type: Literal[
        "amount_mismatch",
        "company_mismatch",
        "date_mismatch",
        "currency_mismatch",
        "party_mismatch",
        "duplicate_document",
        "other",
    ]
    severity:           Literal["high", "medium", "low"]
    description:        str
    affected_documents: List[str]


class ValidationReport(BaseModel):
    is_consistent: bool
    issues:        List[ValidationIssue] = []
    summary:       str


class SingleDocumentResult(BaseModel):
    document_name:  str
    file_meta:      FileMeta
    classification: ClassificationResult
    extracted_data: ExtractionResult


class ProcessingResponse(BaseModel):
    documents:           List[SingleDocumentResult]
    validation_report:   Optional[ValidationReport] = None
    ai_summary:          str
    processing_metadata: Dict[str, Any]
