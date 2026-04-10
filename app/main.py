"""
Document Intelligence API — FastAPI application.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import settings

app = FastAPI(
    title="Document Intelligence API",
    description=(
        "AI-powered multi-format document processing.\n\n"
        "**Supported formats:** PDF · DOCX · XLSX · CSV · TXT · raw text\n\n"
        "**Pipeline:** ingest → classify → extract → cross-validate → summarise\n\n"
        "**Compatible LLM providers:** OpenAI · Groq (free) · Together AI · OpenRouter · Ollama (local)"
    ),
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api/v1")


@app.get("/", include_in_schema=False)
async def root() -> dict:
    return {
        "service":   "Document Intelligence API",
        "version":   "2.0.0",
        "docs":      "/docs",
        "endpoints": {
            "upload_files": "POST /api/v1/process",
            "raw_text":     "POST /api/v1/process/text",
            "health":       "GET  /api/v1/health",
        },
    }
