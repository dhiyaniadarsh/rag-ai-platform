import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")


def _parse_cors_origins(raw: str) -> list[str]:
    items = [item.strip() for item in raw.split(",") if item.strip()]
    return items or ["*"]


class Settings:
    """Central application configuration loaded from environment variables."""

    APP_NAME: str = os.getenv("APP_NAME", "Samarth eGov AI")
    APP_VERSION: str = os.getenv("APP_VERSION", "2.1.0")

    BASE_DIR: Path = BASE_DIR
    DATA_DIR: Path = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data" / "manuals")))
    CHROMA_DIR: Path = Path(os.getenv("CHROMA_DIR", str(BASE_DIR / "chroma_db")))
    KEYWORD_INDEX_PATH: Path = Path(
        os.getenv("KEYWORD_INDEX_PATH", str(BASE_DIR / "data" / "keyword_index.sqlite3"))
    )
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{(BASE_DIR / 'data' / 'samarth_ai.db').as_posix()}",
    )

    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    OLLAMA_TIMEOUT_SECONDS: float = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120"))
    OLLAMA_EMBED_TIMEOUT_SECONDS: float = float(os.getenv("OLLAMA_EMBED_TIMEOUT_SECONDS", "30"))
    OLLAMA_MAX_CONCURRENT: int = int(os.getenv("OLLAMA_MAX_CONCURRENT", "1"))
    OLLAMA_KEEP_ALIVE: str = os.getenv("OLLAMA_KEEP_ALIVE", "24h")
    OLLAMA_QUEUE_WAIT_SECONDS: float = float(os.getenv("OLLAMA_QUEUE_WAIT_SECONDS", "15"))
    RATE_LIMIT_REQUESTS: int = int(os.getenv("RATE_LIMIT_REQUESTS", "20"))
    RATE_LIMIT_WINDOW_SECONDS: int = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
    LLM_MODEL: str = os.getenv("LLM_MODEL", "qwen2.5:3b")
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "nomic-embed-text")
    COLLECTION_NAME: str = os.getenv("COLLECTION_NAME", "samarth_manuals_cosine")

    CHUNK_SIZE: int = int(os.getenv("CHUNK_SIZE", "1000"))
    CHUNK_OVERLAP: int = int(os.getenv("CHUNK_OVERLAP", "200"))
    EMBEDDING_BATCH_SIZE: int = int(os.getenv("EMBEDDING_BATCH_SIZE", "16"))
    DOCX_LOGICAL_PAGE_CHARS: int = int(os.getenv("DOCX_LOGICAL_PAGE_CHARS", "2500"))
    INGESTION_SCHEMA_VERSION: str = os.getenv("INGESTION_SCHEMA_VERSION", "2")

    TOP_K: int = int(os.getenv("TOP_K", "4"))
    FETCH_K: int = int(os.getenv("FETCH_K", "12"))
    MMR_LAMBDA: float = float(os.getenv("MMR_LAMBDA", "0.65"))
    MIN_RELEVANCE_SCORE: float = float(os.getenv("MIN_RELEVANCE_SCORE", "0.60"))
    CONTEXT_SCORE_MARGIN: float = float(os.getenv("CONTEXT_SCORE_MARGIN", "0.0"))
    HYBRID_RETRIEVAL_ENABLED: bool = os.getenv("HYBRID_RETRIEVAL_ENABLED", "false").strip().lower() in {
        "1", "true", "yes", "on"
    }

    MEMORY_WINDOW_TURNS: int = int(os.getenv("MEMORY_WINDOW_TURNS", "6"))
    MAX_HISTORY_CHARS: int = int(os.getenv("MAX_HISTORY_CHARS", "1000"))
    MAX_UPLOAD_SIZE_MB: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "25"))

    CORS_ORIGINS: list[str] = _parse_cors_origins(os.getenv("CORS_ORIGINS", "*"))


settings = Settings()
