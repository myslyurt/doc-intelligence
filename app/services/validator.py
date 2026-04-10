"""
Cross-document consistency validation.

Layer 1 — rule-based: deterministic checks (amounts, companies, currencies, dates)
Layer 2 — AI-assisted: semantic checks that rules cannot catch
"""
import re
from typing import Dict, List, Optional

from app.models.schemas import (
    SingleDocumentResult, ValidationReport, ValidationIssue, DocumentType,
)
from app.services.llm_client import llm_client


# ── Normalisation ─────────────────────────────────────────────────────────────

def _norm_amount(v: Optional[str]) -> Optional[float]:
    if not v:
        return None
    try:
        return float(re.sub(r"[^\d.]", "", v))
    except ValueError:
        return None


def _norm_company(v: Optional[str]) -> Optional[str]:
    if not v:
        return None
    return re.sub(r"\s+", " ", v.lower().strip())


def _norm_currency(v: Optional[str]) -> Optional[str]:
    return (v or "").upper().strip() or None


# ── Layer 1: Rule-based ───────────────────────────────────────────────────────

def _rule_issues(results: List[SingleDocumentResult]) -> List[ValidationIssue]:
    issues: List[ValidationIssue] = []

    fin = [r for r in results if r.extracted_data.financial_data]
    con = [r for r in results if r.extracted_data.contract_data]

    # ── Amount mismatch (across financial docs) ───────────────────────────────
    amounts: Dict[str, float] = {
        r.document_name: v
        for r in fin
        if (v := _norm_amount(r.extracted_data.financial_data.total_amount.value)) is not None
    }
    if len(set(amounts.values())) > 1:
        issues.append(ValidationIssue(
            issue_type="amount_mismatch", severity="high",
            description=f"Total amounts differ: { {k: v for k, v in amounts.items()} }",
            affected_documents=list(amounts.keys()),
        ))

    # ── Company mismatch ──────────────────────────────────────────────────────
    companies: Dict[str, str] = {
        r.document_name: v
        for r in fin
        if (v := _norm_company(r.extracted_data.financial_data.company_name.value))
    }
    if len(set(companies.values())) > 1:
        issues.append(ValidationIssue(
            issue_type="company_mismatch", severity="medium",
            description=f"Company names differ: { {k: v for k, v in companies.items()} }",
            affected_documents=list(companies.keys()),
        ))

    # ── Currency mismatch ─────────────────────────────────────────────────────
    currencies: Dict[str, str] = {
        r.document_name: v
        for r in fin
        if (v := _norm_currency(r.extracted_data.financial_data.currency.value))
    }
    if len(set(currencies.values())) > 1:
        issues.append(ValidationIssue(
            issue_type="currency_mismatch", severity="high",
            description=f"Currencies differ: { {k: v for k, v in currencies.items()} }",
            affected_documents=list(currencies.keys()),
        ))

    # ── Date mismatch (soft) ──────────────────────────────────────────────────
    dates: Dict[str, str] = {
        r.document_name: r.extracted_data.financial_data.date.value
        for r in fin
        if r.extracted_data.financial_data.date.value
    }
    if len(set(dates.values())) > 1:
        issues.append(ValidationIssue(
            issue_type="date_mismatch", severity="low",
            description=f"Document dates differ: { {k: v for k, v in dates.items()} }",
            affected_documents=list(dates.keys()),
        ))

    # ── Contract vs financial party mismatch ──────────────────────────────────
    if fin and con:
        fin_companies = set(filter(None, [
            _norm_company(r.extracted_data.financial_data.company_name.value) for r in fin
        ]))
        for r in con:
            parties_raw = r.extracted_data.contract_data.parties_involved.value or ""
            parties = {_norm_company(p.strip()) for p in parties_raw.split(",") if p.strip()}
            overlap = fin_companies & parties
            if fin_companies and not overlap:
                issues.append(ValidationIssue(
                    issue_type="party_mismatch", severity="medium",
                    description=(
                        f"Companies in financial docs {fin_companies} "
                        f"do not appear in contract parties: {parties_raw!r}"
                    ),
                    affected_documents=[r.document_name] + [d.document_name for d in fin],
                ))

    # ── Duplicate detection (same amount + same company) ─────────────────────
    seen = {}
    for r in fin:
        fd  = r.extracted_data.financial_data
        key = (
            _norm_amount(fd.total_amount.value),
            _norm_company(fd.company_name.value),
            fd.date.value,
        )
        if all(k is not None for k in key):
            if key in seen:
                issues.append(ValidationIssue(
                    issue_type="duplicate_document", severity="high",
                    description=f"Possible duplicate: same amount, company, and date.",
                    affected_documents=[seen[key], r.document_name],
                ))
            else:
                seen[key] = r.document_name

    return issues


# ── Layer 2: AI-assisted semantic check ──────────────────────────────────────

_AI_SYSTEM = """You are a document consistency analyst.
You will receive a structured summary of extracted fields from multiple documents.
Identify any semantic inconsistencies that rule-based checks would miss, for example:
  - A payment receipt pre-dates the invoice it references
  - Contract value does not match invoice total
  - Signatory names in a contract differ from company names in invoices
  - Conflicting terms between documents

Return a JSON array of issues (empty array [] if none found):
[
  {
    "issue_type": "other",
    "severity": "high | medium | low",
    "description": "Clear, specific explanation of the inconsistency",
    "affected_documents": ["filename1.pdf", "filename2.pdf"]
  }
]"""


async def _ai_issues(results: List[SingleDocumentResult]) -> List[ValidationIssue]:
    lines: List[str] = []
    for r in results:
        fd = r.extracted_data.financial_data
        cd = r.extracted_data.contract_data
        rd = r.extracted_data.report_data
        line = f"[{r.document_name}] type={r.extracted_data.document_type.value}"
        if fd:
            line += (
                f" | company={fd.company_name.value!r}"
                f" | date={fd.date.value!r}"
                f" | due={fd.due_date.value!r}"
                f" | invoice#={fd.invoice_number.value!r}"
                f" | amount={fd.total_amount.value} {fd.currency.value}"
            )
        if cd:
            line += (
                f" | parties={cd.parties_involved.value!r}"
                f" | effective={cd.effective_date.value!r}"
                f" | expires={cd.expiry_date.value!r}"
                f" | value={cd.contract_value.value}"
            )
        if rd:
            line += (
                f" | title={rd.title.value!r}"
                f" | author={rd.author.value!r}"
                f" | date={rd.date.value!r}"
            )
        lines.append(line)

    raw = await llm_client.complete_json(
        system_prompt=_AI_SYSTEM,
        user_prompt="Analyse these documents for inconsistencies:\n" + "\n".join(lines),
    )

    issues: List[ValidationIssue] = []
    for item in (raw if isinstance(raw, list) else []):
        try:
            issues.append(ValidationIssue(**item))
        except Exception:
            pass
    return issues


# ── Public entry point ────────────────────────────────────────────────────────

async def validate_documents(results: List[SingleDocumentResult]) -> ValidationReport:
    """Run both validation layers; return a consolidated report."""
    if len(results) < 2:
        return ValidationReport(
            is_consistent=True, issues=[],
            summary="Single document — cross-document validation skipped.",
        )

    rule   = _rule_issues(results)
    ai     = await _ai_issues(results)
    all_i  = rule + ai
    ok     = len(all_i) == 0
    high_n = sum(1 for i in all_i if i.severity == "high")
    noun   = "inconsistency" if len(all_i) == 1 else "inconsistencies"

    summary = (
        "All documents are consistent. No issues detected." if ok
        else f"Found {len(all_i)} {noun} ({high_n} high-severity)."
    )

    return ValidationReport(is_consistent=ok, issues=all_i, summary=summary)
