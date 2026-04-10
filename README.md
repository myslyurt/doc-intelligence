# 🧠 Document Intelligence API

> AI-powered multi-format document processing — classify, extract, cross-validate, and summarise invoices, receipts, contracts, reports, and more.

[![CI](https://github.com/myslyurt/doc-intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/myslyurt/doc-intelligence/actions)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-green.svg)](https://fastapi.tiangolo.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## ✨ What it does

Send any mix of documents — PDFs, Word files, spreadsheets, plain text — and get back structured JSON with:

- **Document classification** (invoice / receipt / contract / report / letter / form / unknown)
- **Structured field extraction** with per-field confidence scores
- **Cross-document validation** — detects amount mismatches, company mismatches, duplicate documents, and semantic inconsistencies
- **AI executive summary** describing all documents and highlighting issues

### Supported input formats

| Format | Extension | Extraction engine |
|--------|-----------|------------------|
| PDF (native/digital) | `.pdf` | PyMuPDF → pdfplumber fallback |
| Word Document | `.docx` | python-docx |
| Excel Spreadsheet | `.xlsx` | pandas + openpyxl |
| CSV | `.csv` | pandas |
| Plain text | `.txt` | UTF-8 decode |
| Raw text (API) | JSON body | direct |

---

## 🏗️ Architecture

```
POST /api/v1/process          POST /api/v1/process/text
 (multipart file upload)        (JSON body — raw text)
        │                               │
        ▼                               ▼
┌───────────────────────────────────────────────┐
│              File Extractor                   │
│   .pdf → PyMuPDF/pdfplumber                   │
│   .docx → python-docx                         │
│   .xlsx → pandas + openpyxl                   │
│   .csv  → pandas                              │
│   .txt  → UTF-8 decode                        │
└────────────────────┬──────────────────────────┘
                     │  plain text per document
          ┌──────────▼──────────┐
          │  Chunker / Trimmer  │  (long doc → representative window)
          └──────────┬──────────┘
                     │
          ┌──────────▼──────────────────────────────────┐
          │   Parallel LLM Processing (asyncio.gather)   │
          │                                              │
          │   doc 1 ──► Classifier ──► Extractor        │
          │   doc 2 ──► Classifier ──► Extractor        │
          │   doc N ──► Classifier ──► Extractor        │
          └──────────┬──────────────────────────────────┘
                     │
          ┌──────────▼──────────┐
          │     Validator        │
          │  Layer 1: rule-based │  (amount/company/currency/date/duplicate)
          │  Layer 2: AI-assisted│  (semantic inconsistencies)
          └──────────┬──────────┘
                     │
          ┌──────────▼──────────┐
          │     Summariser       │  (3–5 line executive summary)
          └──────────┬──────────┘
                     │
                     ▼
              JSON Response
```

### Project structure

```
doc-intelligence/
├── app/
│   ├── main.py                   FastAPI app + CORS
│   ├── api/
│   │   └── routes.py             POST /process, POST /process/text, GET /health
│   ├── core/
│   │   ├── config.py             Pydantic settings (.env)
│   │   └── processor.py          Pipeline orchestrator
│   ├── models/
│   │   └── schemas.py            All Pydantic models
│   ├── services/
│   │   ├── llm_client.py         OpenAI-compatible async LLM wrapper
│   │   ├── classifier.py         Document type classification
│   │   ├── extractor.py          Per-type field extraction
│   │   ├── validator.py          Rule-based + AI cross-doc validation
│   │   └── summarizer.py         Executive summary generation
│   └── utils/
│       ├── file_extractor.py     Multi-format text extraction
│       └── chunker.py            Text chunking for long documents
├── tests/
│   └── test_core.py              Unit tests (fully mocked)
├── scripts/
│   └── demo.py                   End-to-end demo (creates real files)
├── .github/workflows/ci.yml      GitHub Actions CI
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

---

## 🚀 Quick start

### 1 — Clone & install

```bash
git clone https://github.com/myslyurt/doc-intelligence.git
cd doc-intelligence

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

### 2 — Configure LLM

```bash
cp .env.example .env
```

Edit `.env` — pick **one** provider (see [Free LLM Options](#-free-llm-options) below):

```env
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_API_KEY=gsk_your-groq-key-here
LLM_MODEL=llama-3.1-8b-instant
```

### 3 — Run

```bash
uvicorn app.main:app --reload
```

API is live at **http://localhost:8000**
Interactive docs at **http://localhost:8000/docs**

### 4 — Test it

```bash
# File upload (PDF + DOCX + XLSX + TXT)
python scripts/demo.py

# Raw JSON text (no files needed)
python scripts/demo.py --text-only

# Or with curl:
curl -X POST http://localhost:8000/api/v1/process/text \
  -H "Content-Type: application/json" \
  -d '{
    "documents": [
      {"name": "invoice.txt", "content": "INVOICE #001\nAcme Corp\nTotal: $8,800 USD\nDate: 2024-01-15"},
      {"name": "receipt.txt", "content": "RECEIPT\nAcme Corp\nAmount paid: $7,500 USD\nDate: 2024-01-15"}
    ]
  }'
```

---

## 💸 Free LLM Options

The API is built on the OpenAI SDK — it works with **any OpenAI-compatible endpoint**. All options below work by changing 3 lines in `.env`.

### Option A — Groq ⭐ Recommended for free tier

**Free forever.** Fast inference on Llama 3 and Mixtral.

1. Sign up at [console.groq.com](https://console.groq.com) — no credit card needed
2. Create a free API key
3. Set in `.env`:

```env
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_API_KEY=gsk_your-groq-key-here
LLM_MODEL=llama-3.1-8b-instant
```

**Free limits:** 14,400 requests/day · 6,000 tokens/min · No expiry

**Good models on Groq (free):**
| Model | Best for |
|-------|----------|
| `llama-3.1-8b-instant` | Fast, good quality |
| `llama-3.1-70b-versatile` | Higher quality |
| `mixtral-8x7b-32768` | Long documents |

---

### Option B — OpenRouter

**Free tier** with access to dozens of models including free ones.

1. Sign up at [openrouter.ai](https://openrouter.ai)
2. Set in `.env`:

```env
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_API_KEY=sk-or-your-openrouter-key-here
LLM_MODEL=meta-llama/llama-3.1-8b-instruct:free
```

**Free models on OpenRouter:**
- `meta-llama/llama-3.1-8b-instruct:free`
- `mistralai/mistral-7b-instruct:free`
- `google/gemma-2-9b-it:free`

---

### Option C — Together AI

**$25 free credit** on signup (no expiry).

1. Sign up at [api.together.xyz](https://api.together.xyz)
2. Set in `.env`:

```env
LLM_BASE_URL=https://api.together.xyz/v1
LLM_API_KEY=your-together-key-here
LLM_MODEL=mistralai/Mixtral-8x7B-Instruct-v0.1
```

---

### Option D — Ollama (100% local, completely free)

Run models on your own machine — no internet required after setup.

```bash
# Install Ollama
curl -fsSL https://ollama.ai/install.sh | sh

# Pull a model
ollama pull llama3.1          # 4.7GB
# or smaller:
ollama pull llama3.2:3b       # 2.0GB
```

Set in `.env`:

```env
LLM_BASE_URL=http://localhost:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=llama3.1
```

> **Note:** Local models are slower and less accurate than cloud APIs for structured JSON extraction. Use `llama3.1` or larger for best results.

---

### Option E — OpenAI (paid, best quality)

```env
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=sk-your-openai-key-here
LLM_MODEL=gpt-4o-mini
```

---

## 📡 API Reference

### `POST /api/v1/process` — File upload

Upload 1–5 files in any supported format.

```bash
# Mix formats freely:
curl -X POST http://localhost:8000/api/v1/process \
  -F "files=@invoice.pdf" \
  -F "files=@contract.docx" \
  -F "files=@line_items.xlsx" \
  -F "files=@receipt.txt"
```

### `POST /api/v1/process/text` — Raw text (JSON)

```bash
curl -X POST http://localhost:8000/api/v1/process/text \
  -H "Content-Type: application/json" \
  -d '{
    "documents": [
      {"name": "invoice.txt",  "content": "..."},
      {"name": "receipt.txt",  "content": "..."},
      {"name": "contract.txt", "content": "..."}
    ]
  }'
```

### Response structure

```jsonc
{
  "documents": [
    {
      "document_name": "invoice.pdf",
      "file_meta": {
        "source_type": "pdf",
        "page_count": 2,
        "extraction_method": "pymupdf",
        "is_likely_scanned": false,
        "extraction_warnings": []
      },
      "classification": {
        "document_type": "invoice",    // invoice|receipt|contract|report|letter|form|unknown
        "confidence": 0.97,
        "reasoning": "Contains invoice number, line items, and payment due date."
      },
      "extracted_data": {
        "document_type": "invoice",
        "financial_data": {
          "company_name":   {"value": "Acme Corp",      "confidence": 0.95},
          "date":           {"value": "2024-01-15",      "confidence": 0.92},
          "due_date":       {"value": "2024-02-15",      "confidence": 0.88},
          "invoice_number": {"value": "INV-2024-0042",   "confidence": 0.98},
          "total_amount":   {"value": "8800.00",         "confidence": 0.97},
          "tax_amount":     {"value": "800.00",          "confidence": 0.90},
          "currency":       {"value": "USD",             "confidence": 0.99},
          "line_items":     ["Software Dev — $6,000", "Infrastructure — $1,200"]
        }
      }
    }
  ],
  "validation_report": {
    "is_consistent": false,
    "issues": [
      {
        "issue_type": "amount_mismatch",
        "severity": "high",
        "description": "Total amounts differ: invoice=8800.0, receipt=7500.0",
        "affected_documents": ["invoice.pdf", "receipt.txt"]
      }
    ],
    "summary": "Found 1 inconsistency (1 high-severity)."
  },
  "ai_summary": "Three documents from Acme Corp were analysed...",
  "processing_metadata": {
    "document_count": 3,
    "processing_time_seconds": 3.21
  }
}
```

### Validation issue types

| `issue_type` | `severity` | Detected by |
|---|---|---|
| `amount_mismatch` | high | Rule |
| `currency_mismatch` | high | Rule |
| `duplicate_document` | high | Rule |
| `company_mismatch` | medium | Rule |
| `party_mismatch` | medium | Rule |
| `date_mismatch` | low | Rule |
| `other` | any | AI |

---

## 🌐 Free Deployment Options

### Deploy to Render (free tier)

1. Push this repo to GitHub
2. Go to [render.com](https://render.com) → New → Web Service
3. Connect your GitHub repo
4. Settings:
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
5. Add environment variables (your `.env` values) in the Render dashboard
6. Deploy — your API will be live at `https://your-app.onrender.com`

> **Free tier:** 512 MB RAM, spins down after 15 min inactivity (cold start ~30s)

---

### Deploy to Railway (free tier)

```bash
# Install Railway CLI
npm i -g @railway/cli

railway login
railway init
railway up
```

Add env vars:
```bash
railway variables set LLM_API_KEY=your-key LLM_BASE_URL=https://api.groq.com/openai/v1 LLM_MODEL=llama-3.1-8b-instant
```

> **Free tier:** $5/month credit — enough for a small demo

---

### Deploy to Fly.io (free tier)

```bash
# Install flyctl
curl -L https://fly.io/install.sh | sh

fly auth login
fly launch            # auto-detects Dockerfile
fly secrets set LLM_API_KEY=your-key
fly deploy
```

> **Free tier:** 3 shared-cpu VMs, 256 MB RAM each

---

### Deploy to Hugging Face Spaces (free)

1. Create a new Space at [huggingface.co/spaces](https://huggingface.co/spaces)
2. Choose **Docker** as the SDK
3. Push this repo
4. Add secrets in Space settings

---

### Self-hosted with Docker

```bash
# Build and run
docker compose up --build

# Or without compose:
docker build -t doc-intelligence .
docker run -p 8000:8000 --env-file .env doc-intelligence
```

---

## 🧪 Running tests

```bash
# Unit tests (no API key needed — all LLM calls are mocked)
pytest tests/ -v

# With coverage
pip install pytest-cov
pytest tests/ -v --cov=app --cov-report=html
open htmlcov/index.html
```

---

## 🔧 Configuration reference

All settings can be set via `.env` or environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `LLM_BASE_URL` | `https://api.openai.com/v1` | Any OpenAI-compatible endpoint |
| `LLM_API_KEY` | *(required)* | API key for the LLM provider |
| `LLM_MODEL` | `gpt-4o-mini` | Model name |
| `MAX_DOCUMENTS` | `5` | Max files per request |
| `MAX_FILE_SIZE_MB` | `20` | Max file size |
| `MAX_RAW_TEXT_CHARS` | `100000` | Safety cap for JSON text input |
| `LLM_CONTEXT_CHARS` | `8000` | Max chars sent to LLM per doc |
| `CHUNK_SIZE` | `3000` | Chunk size for long docs |
| `CHUNK_OVERLAP` | `200` | Overlap between chunks |

---

## 🗺️ Roadmap

- [ ] OCR support for scanned PDFs (pytesseract / AWS Textract)
- [ ] Async job queue for large batches (Celery / ARQ)
- [ ] Vector similarity search across document history
- [ ] Webhook callbacks for async processing
- [ ] Simple web UI (Streamlit / Gradio)
- [ ] Export to Excel / CSV

---

## 📄 License

MIT — see [LICENSE](LICENSE)
