"""Document type classification via LLM."""
from app.services.llm_client import llm_client
from app.models.schemas import ClassificationResult, DocumentType

_SYSTEM = """You are a document classification expert.
Analyse the document text and classify it into exactly one of:

  invoice  — a bill requesting payment for goods or services
  receipt  — proof that a payment has already been completed
  contract — a legal agreement between two or more parties
  report   — a report, analysis, or research document
  letter   — a formal letter or correspondence
  form     — a structured form or application
  unknown  — cannot be determined

Return a JSON object matching this schema EXACTLY:
{
  "document_type": "invoice | receipt | contract | report | letter | form | unknown",
  "confidence": 0.95,
  "reasoning": "one-sentence explanation"
}"""


async def classify_document(text: str) -> ClassificationResult:
    data = await llm_client.complete_json(
        system_prompt=_SYSTEM,
        user_prompt=f"Classify this document:\n\n---\n{text}\n---",
    )
    return ClassificationResult(
        document_type=DocumentType(data.get("document_type", "unknown")),
        confidence=float(data.get("confidence", 0.5)),
        reasoning=str(data.get("reasoning", "")),
    )
