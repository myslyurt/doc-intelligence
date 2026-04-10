"""
Structured data extraction — routes to the right LLM prompt per document type.
"""
from app.services.llm_client import llm_client
from app.models.schemas import (
    DocumentType, ExtractionResult,
    FinancialData, ContractData, ReportData, ConfidenceField,
)

# ── Prompts ───────────────────────────────────────────────────────────────────

_FINANCIAL_SYSTEM = """You are a financial document extraction specialist.
Extract the fields below. For each field set:
  "value": extracted string (null if not found)
  "confidence": 0.0–1.0

Return JSON matching this schema EXACTLY:
{
  "company_name":    {"value": "...", "confidence": 0.0},
  "date":            {"value": "YYYY-MM-DD or original", "confidence": 0.0},
  "due_date":        {"value": "YYYY-MM-DD or original", "confidence": 0.0},
  "invoice_number":  {"value": "...", "confidence": 0.0},
  "total_amount":    {"value": "numeric string only", "confidence": 0.0},
  "tax_amount":      {"value": "numeric string only", "confidence": 0.0},
  "currency":        {"value": "ISO code e.g. USD", "confidence": 0.0},
  "line_items":      ["item description — $amount", "..."]
}"""

_CONTRACT_SYSTEM = """You are a contract analysis specialist.
Extract the fields below. For each field set:
  "value": extracted string (null if not found)
  "confidence": 0.0–1.0

Return JSON matching this schema EXACTLY:
{
  "parties_involved":  {"value": "Party A, Party B", "confidence": 0.0},
  "effective_date":    {"value": "YYYY-MM-DD or original", "confidence": 0.0},
  "expiry_date":       {"value": "YYYY-MM-DD or original", "confidence": 0.0},
  "governing_law":     {"value": "jurisdiction/country", "confidence": 0.0},
  "contract_value":    {"value": "numeric string only", "confidence": 0.0},
  "key_obligations":   [{"value": "obligation text", "confidence": 0.0}]
}"""

_REPORT_SYSTEM = """You are a document analysis specialist.
Extract the fields below. For each field set:
  "value": extracted string (null if not found)
  "confidence": 0.0–1.0

Return JSON matching this schema EXACTLY:
{
  "title":         {"value": "...", "confidence": 0.0},
  "author":        {"value": "...", "confidence": 0.0},
  "date":          {"value": "YYYY-MM-DD or original", "confidence": 0.0},
  "subject":       {"value": "brief subject line", "confidence": 0.0},
  "key_findings":  [{"value": "finding text", "confidence": 0.0}]
}"""

_GENERIC_SYSTEM = """You are a document analysis specialist.
Extract any key fields you can identify from the document.
Return a flat JSON object where each key is a field name and each value is:
  {"value": "extracted string or null", "confidence": 0.0–1.0}
Include at minimum: date, author/sender, subject/title, main_content_summary."""


# ── Helpers ───────────────────────────────────────────────────────────────────

def _cf(raw: object) -> ConfidenceField:
    if not isinstance(raw, dict):
        return ConfidenceField(value=None, confidence=0.0)
    return ConfidenceField(
        value=raw.get("value"),
        confidence=float(raw.get("confidence", 0.0)),
    )


# ── Extraction functions ──────────────────────────────────────────────────────

async def _financial(text: str) -> FinancialData:
    d = await llm_client.complete_json(
        _FINANCIAL_SYSTEM,
        f"Extract from:\n\n---\n{text}\n---",
    )
    return FinancialData(
        company_name=_cf(d.get("company_name", {})),
        date=_cf(d.get("date", {})),
        due_date=_cf(d.get("due_date", {})),
        invoice_number=_cf(d.get("invoice_number", {})),
        total_amount=_cf(d.get("total_amount", {})),
        tax_amount=_cf(d.get("tax_amount", {})),
        currency=_cf(d.get("currency", {})),
        line_items=[str(x) for x in d.get("line_items", []) if x],
    )


async def _contract(text: str) -> ContractData:
    d = await llm_client.complete_json(
        _CONTRACT_SYSTEM,
        f"Extract from:\n\n---\n{text}\n---",
    )
    return ContractData(
        parties_involved=_cf(d.get("parties_involved", {})),
        effective_date=_cf(d.get("effective_date", {})),
        expiry_date=_cf(d.get("expiry_date", {})),
        governing_law=_cf(d.get("governing_law", {})),
        contract_value=_cf(d.get("contract_value", {})),
        key_obligations=[_cf(o) for o in d.get("key_obligations", []) if isinstance(o, dict)],
    )


async def _report(text: str) -> ReportData:
    d = await llm_client.complete_json(
        _REPORT_SYSTEM,
        f"Extract from:\n\n---\n{text}\n---",
    )
    return ReportData(
        title=_cf(d.get("title", {})),
        author=_cf(d.get("author", {})),
        date=_cf(d.get("date", {})),
        subject=_cf(d.get("subject", {})),
        key_findings=[_cf(f) for f in d.get("key_findings", []) if isinstance(f, dict)],
    )


async def _generic(text: str) -> dict:
    d = await llm_client.complete_json(
        _GENERIC_SYSTEM,
        f"Extract from:\n\n---\n{text}\n---",
    )
    return d if isinstance(d, dict) else {}


# ── Router ────────────────────────────────────────────────────────────────────

async def extract_data(text: str, doc_type: DocumentType) -> ExtractionResult:
    if doc_type in (DocumentType.invoice, DocumentType.receipt):
        return ExtractionResult(document_type=doc_type,
                                financial_data=await _financial(text))

    if doc_type == DocumentType.contract:
        return ExtractionResult(document_type=doc_type,
                                contract_data=await _contract(text))

    if doc_type in (DocumentType.report, DocumentType.letter, DocumentType.form):
        return ExtractionResult(document_type=doc_type,
                                report_data=await _report(text))

    # unknown — best-effort generic extraction
    raw = await _generic(text)
    return ExtractionResult(document_type=doc_type, raw_fields=raw)
