from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data" / "manuals"

CHROMA_DB_DIR = BASE_DIR / "chroma_db"

LLM_MODEL = "qwen2.5:3b"

EMBEDDING_MODEL = "nomic-embed-text"