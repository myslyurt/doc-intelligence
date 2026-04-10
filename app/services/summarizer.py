"""AI executive summary generator."""
from typing import List, Optional

from app.models.schemas import SingleDocumentResult, ValidationReport
from app.services.llm_client import llm_client

_SYSTEM = """You are a senior document analyst writing an executive summary.
In 3–5 sentences cover:
  1. What documents were processed, their types, and source formats
  2. Key financial figures, dates, parties, or obligations
  3. Whether the documents are mutually consistent
  4. Any specific inconsistencies and why they matter

Be precise and professional. Use numbers and names from the data."""


async def generate_summary(
    results:    List[SingleDocumentResult],
    validation: Optional[ValidationReport],
) -> str:
    lines: List[str] = []
    for r in results:
        fd  = r.extracted_data.financial_data
        cd  = r.extracted_data.contract_data
        rd  = r.extracted_data.report_data
        raw = r.extracted_data.raw_fields
        src = r.file_meta.source_type.value
        meta = f"[{src}"
        if r.file_meta.page_count:
            meta += f", {r.file_meta.page_count}p"
        if r.file_meta.extraction_method:
            meta += f" via {r.file_meta.extraction_method}"
        meta += "]"

        line = f"• {r.document_name} {meta} → {r.extracted_data.document_type.value}"
        if fd:
            line += (
                f" | {fd.company_name.value or 'n/a'}"
                f" | {fd.total_amount.value or '?'} {fd.currency.value or ''}"
                f" | date: {fd.date.value or 'n/a'}"
                f" | inv#: {fd.invoice_number.value or 'n/a'}"
            )
        if cd:
            line += (
                f" | parties: {cd.parties_involved.value or 'n/a'}"
                f" | effective: {cd.effective_date.value or 'n/a'}"
                f" | value: {cd.contract_value.value or 'n/a'}"
            )
        if rd:
            line += (
                f" | title: {rd.title.value or 'n/a'}"
                f" | author: {rd.author.value or 'n/a'}"
            )
        if raw:
            line += f" | fields: {list(raw.keys())[:4]}"
        lines.append(line)

    val_block = ""
    if validation is None:
        val_block = "\nValidation: skipped (single document)."
    elif validation.is_consistent:
        val_block = "\nValidation: all documents consistent ✓"
    else:
        val_block = "\nValidation — issues found:\n" + "\n".join(
            f"  [{i.severity.upper()}] {i.issue_type}: {i.description}"
            for i in validation.issues
        )

    prompt = "Documents:\n" + "\n".join(lines) + val_block + "\n\nWrite the summary:"
    return await llm_client.complete(_SYSTEM, prompt, temperature=0.2, max_tokens=400)
