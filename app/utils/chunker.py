from typing import List
from app.core.config import settings


def chunk_text(text: str, chunk_size: int | None = None, overlap: int | None = None) -> List[str]:
    chunk_size = chunk_size or settings.CHUNK_SIZE
    overlap    = overlap    or settings.CHUNK_OVERLAP

    if len(text) <= chunk_size:
        return [text]

    chunks, start = [], 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            boundary = text.rfind(". ", start + chunk_size // 2, end)
            if boundary != -1:
                end = boundary + 1
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        start = end - overlap

    return chunks


def prepare_for_llm(text: str, max_chars: int | None = None) -> str:
    """
    Prepare document text for LLM:
    - Short docs  → as-is
    - Long docs   → first chunk + last chunk (captures header and footer)
    """
    max_chars = max_chars or settings.LLM_CONTEXT_CHARS
    if len(text) <= max_chars:
        return text
    chunks = chunk_text(text)
    if len(chunks) == 1:
        return chunks[0][:max_chars]
    combined = chunks[0] + "\n\n[... document continues ...]\n\n" + chunks[-1]
    return combined[:max_chars]
