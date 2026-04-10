#!/usr/bin/env python3
"""
Demo script — creates sample documents in all supported formats and
sends them to both API endpoints.

Usage:
  pip install httpx fpdf2 python-docx openpyxl
  python scripts/demo.py                   # PDF + DOCX + TXT upload
  python scripts/demo.py --text-only       # raw JSON text (no files)
  python scripts/demo.py --url http://...  # custom server URL
"""
import argparse
import asyncio
import io
import json
import os
import tempfile

import httpx

BASE_URL = "http://localhost:8000/api/v1"

# ── Sample content ────────────────────────────────────────────────────────────

INVOICE_TEXT = """\
INVOICE #INV-2024-0042
Date: January 15, 2024
Due Date: February 15, 2024

From: Acme Corp  |  123 Business Ave, New York, NY 10001
To:   Beta Solutions Ltd  |  456 Client Rd, San Francisco, CA 94105

Services:
  Software Development (40 hrs @ $150/hr)   $6,000.00
  Cloud Infrastructure Setup                $1,200.00
  Project Management                          $800.00

Subtotal:    $8,000.00
Tax (10%):     $800.00
TOTAL DUE:  $8,800.00 USD

Payment terms: Net 30
"""

RECEIPT_TEXT = """\
PAYMENT RECEIPT  —  TXN-20240115-9981
Date: January 15, 2024

Received from: Beta Solutions Ltd
Received by:   Acme Corp
For Invoice:   INV-2024-0042

Amount Received: $7,500.00 USD    (Wire Transfer  WIRE-2024-0115)

NOTE: Partial payment. Remaining balance: $1,300.00
"""

CONTRACT_TEXT = """\
SERVICE AGREEMENT

Entered into as of January 1, 2024

BETWEEN:
  Acme Corp, a New York corporation ("Service Provider")
AND
  Beta Solutions Ltd, a California corporation ("Client")

1. SERVICES — Software development and infrastructure per SOW #SOW-2024-01.
2. PAYMENT  — Client shall pay $8,800 USD upon milestone completion.
3. OBLIGATIONS
   • Service Provider shall deliver work on schedule.
   • Client shall provide feedback within 5 business days.
   • Both parties shall maintain strict confidentiality.
   • Service Provider shall maintain professional liability insurance.
4. GOVERNING LAW — State of New York.
5. TERM — Effective January 1, 2024. Expires December 31, 2024.
"""

REPORT_TEXT = """\
QUARTERLY FINANCIAL REVIEW — Q4 2023
Prepared by: Finance Team, Acme Corp
Date: January 10, 2024

EXECUTIVE SUMMARY
Revenue exceeded forecast by 12% in Q4 2023, driven by strong enterprise
deal closures and expanded cloud contracts.

KEY FINDINGS
1. Total Q4 revenue: $2.4M (forecast: $2.1M)
2. Operating costs decreased 8% YoY due to infrastructure optimisations.
3. New contract pipeline for Q1 2024 stands at $3.8M.
4. Beta Solutions Ltd remains the top client by revenue contribution.

RECOMMENDATIONS
• Expand cloud services offering in H1 2024.
• Hire 3 additional engineers to support pipeline growth.
"""


# ── File creators ─────────────────────────────────────────────────────────────

def make_pdf(text: str, path: str) -> None:
    from fpdf import FPDF
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    pdf.set_auto_page_break(auto=True, margin=15)
    for line in text.splitlines():
        pdf.multi_cell(0, 6, line)
    pdf.output(path)


def make_docx(text: str, path: str) -> None:
    from docx import Document
    doc = Document()
    for line in text.splitlines():
        doc.add_paragraph(line)
    doc.save(path)


def make_xlsx(path: str) -> None:
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Invoice Items"
    ws.append(["Description", "Hours", "Rate", "Amount"])
    ws.append(["Software Development", 40, 150.00, 6000.00])
    ws.append(["Cloud Infrastructure", "", "", 1200.00])
    ws.append(["Project Management", "", "", 800.00])
    ws.append(["Subtotal", "", "", 8000.00])
    ws.append(["Tax (10%)", "", "", 800.00])
    ws.append(["TOTAL", "", "", 8800.00])
    ws2 = wb.create_sheet("Summary")
    ws2.append(["Invoice", "INV-2024-0042"])
    ws2.append(["Client",  "Beta Solutions Ltd"])
    ws2.append(["Vendor",  "Acme Corp"])
    ws2.append(["Date",    "2024-01-15"])
    wb.save(path)


# ── Printers ──────────────────────────────────────────────────────────────────

SEP = "─" * 64

def print_result(result: dict) -> None:
    print(f"\n{SEP}")
    print("CLASSIFICATION + EXTRACTION")
    print(SEP)
    for doc in result["documents"]:
        fm  = doc["file_meta"]
        cls = doc["classification"]
        ed  = doc["extracted_data"]
        print(f"\n  [{doc['document_name']}]")
        print(f"  source     : {fm['source_type']}", end="")
        if fm.get("page_count"):
            print(f"  ({fm['page_count']} pages via {fm['extraction_method']})", end="")
        print()
        print(f"  type       : {cls['document_type']}  (conf {cls['confidence']:.0%})")
        print(f"  reasoning  : {cls['reasoning']}")

        fd = ed.get("financial_data")
        cd = ed.get("contract_data")
        rd = ed.get("report_data")
        rf = ed.get("raw_fields")

        if fd:
            print(f"  company    : {fd['company_name']['value']}  ({fd['company_name']['confidence']:.0%})")
            print(f"  invoice#   : {fd['invoice_number']['value']}  ({fd['invoice_number']['confidence']:.0%})")
            print(f"  date       : {fd['date']['value']}  due: {fd['due_date']['value']}")
            print(f"  amount     : {fd['total_amount']['value']} {fd['currency']['value']}  tax: {fd['tax_amount']['value']}")
            for li in fd.get("line_items", []):
                print(f"               • {li}")
        if cd:
            print(f"  parties    : {cd['parties_involved']['value']}")
            print(f"  effective  : {cd['effective_date']['value']}  expires: {cd['expiry_date']['value']}")
            print(f"  value      : {cd['contract_value']['value']}")
            print(f"  law        : {cd['governing_law']['value']}")
            for ob in cd.get("key_obligations", []):
                print(f"               • {ob['value']}  ({ob['confidence']:.0%})")
        if rd:
            print(f"  title      : {rd['title']['value']}")
            print(f"  author     : {rd['author']['value']}  date: {rd['date']['value']}")
            for kf in rd.get("key_findings", []):
                print(f"               • {kf['value']}")
        if rf:
            for k, v in list(rf.items())[:5]:
                val = v.get("value") if isinstance(v, dict) else v
                print(f"  {k:<12}: {val}")

    print(f"\n{SEP}")
    print("VALIDATION REPORT")
    print(SEP)
    vr = result.get("validation_report")
    if vr:
        status = "CONSISTENT ✓" if vr["is_consistent"] else "INCONSISTENT ✗"
        print(f"  status : {status}")
        for iss in vr["issues"]:
            print(f"\n  [{iss['severity'].upper()}] {iss['issue_type']}")
            print(f"  {iss['description']}")
            print(f"  docs: {', '.join(iss['affected_documents'])}")
    else:
        print("  (single document — skipped)")

    print(f"\n{SEP}")
    print("AI SUMMARY")
    print(SEP)
    print(result["ai_summary"])

    meta = result["processing_metadata"]
    print(f"\n  {meta['document_count']} docs · {meta['processing_time_seconds']}s")
    for d in meta.get("documents", []):
        warns = d.get("warnings") or []
        if warns:
            for w in warns:
                print(f"  [WARN] {d['name']}: {w}")


# ── Test runners ──────────────────────────────────────────────────────────────

async def run_file_upload(base_url: str) -> None:
    print("\n=== FILE UPLOAD TEST (PDF + DOCX + XLSX + TXT) ===\n")
    with tempfile.TemporaryDirectory() as tmp:
        paths = {
            "invoice.pdf":  ("pdf",  INVOICE_TEXT),
            "receipt.txt":  ("txt",  RECEIPT_TEXT),
            "contract.docx":("docx", CONTRACT_TEXT),
            "report.txt":   ("txt",  REPORT_TEXT),
        }
        xlsx_path = os.path.join(tmp, "line_items.xlsx")
        make_xlsx(xlsx_path)

        upload_files = []
        for name, (fmt, text) in paths.items():
            path = os.path.join(tmp, name)
            if fmt == "pdf":
                make_pdf(text, path)
            elif fmt == "docx":
                make_docx(text, path)
            else:
                Path(path).write_text(text)
            print(f"  created: {path}")
            upload_files.append(("files", (name, open(path, "rb"), _mime(fmt))))

        upload_files.append(("files", ("line_items.xlsx", open(xlsx_path, "rb"),
                             "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")))

        async with httpx.AsyncClient(timeout=120.0) as client:
            print(f"\n  → POST {base_url}/process\n")
            resp = await client.post(f"{base_url}/process", files=upload_files)

        resp.raise_for_status()
        print_result(resp.json())


async def run_text_only(base_url: str) -> None:
    print("\n=== RAW TEXT TEST ===\n")
    payload = {
        "documents": [
            {"name": "invoice.txt",  "content": INVOICE_TEXT},
            {"name": "receipt.txt",  "content": RECEIPT_TEXT},
            {"name": "contract.txt", "content": CONTRACT_TEXT},
            {"name": "report.txt",   "content": REPORT_TEXT},
        ]
    }
    async with httpx.AsyncClient(timeout=120.0) as client:
        print(f"  → POST {base_url}/process/text\n")
        resp = await client.post(f"{base_url}/process/text", json=payload)
    resp.raise_for_status()
    print_result(resp.json())


def _mime(fmt: str) -> str:
    return {
        "pdf":  "application/pdf",
        "txt":  "text/plain",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }.get(fmt, "application/octet-stream")


# ── Main ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("--text-only", action="store_true")
    parser.add_argument("--url", default=BASE_URL)
    args = parser.parse_args()

    if args.text_only:
        asyncio.run(run_text_only(args.url))
    else:
        asyncio.run(run_file_upload(args.url))
