from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # LLM — OpenAI-compatible (works with Groq, Together, OpenRouter, Ollama)
    LLM_BASE_URL: str = "https://api.openai.com/v1"
    LLM_API_KEY:  str = "your-api-key-here"
    LLM_MODEL:    str = "gpt-4o-mini"

    # Request limits
    MAX_DOCUMENTS:      int = 5
    MAX_FILE_SIZE_MB:   int = 20
    MAX_RAW_TEXT_CHARS: int = 100_000

    # Chunking / LLM context
    CHUNK_SIZE:        int = 3000
    CHUNK_OVERLAP:     int = 200
    LLM_CONTEXT_CHARS: int = 8000

    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    class Config:
        env_file = ".env"
        extra    = "ignore"


settings = Settings()
