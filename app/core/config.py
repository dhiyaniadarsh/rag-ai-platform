from pathlib import Path


class Settings:

    BASE_DIR = Path(__file__).resolve().parent.parent.parent

    DATA_DIR = BASE_DIR / "data" / "manuals"

    CHROMA_DIR = BASE_DIR / "chroma_db"

    LLM_MODEL = "qwen2.5:3b"

    EMBEDDING_MODEL = "nomic-embed-text"

    COLLECTION_NAME = "samarth_manuals"

    CHUNK_SIZE = 1000

    CHUNK_OVERLAP = 200

    TOP_K = 3


settings = Settings()