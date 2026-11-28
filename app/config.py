"""Compatibility shim delegating to ``app.core.config.settings``."""

from app.core.config import settings

BASE_DIR = settings.BASE_DIR
DATA_DIR = settings.DATA_DIR
CHROMA_DB_DIR = settings.CHROMA_DIR
LLM_MODEL = settings.LLM_MODEL
EMBEDDING_MODEL = settings.EMBEDDING_MODEL
