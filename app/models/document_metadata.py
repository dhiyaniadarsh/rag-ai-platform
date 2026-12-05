from dataclasses import dataclass
from datetime import datetime


@dataclass
class DocumentMetadata:
    """Represents document-level ingestion metadata."""

    source: str
    file_hash: str
    indexed_at: datetime
    file_type: str = "pdf"
    page_count: int = 0
    chunk_count: int = 0
    file_size: int = 0
    title: str | None = None
