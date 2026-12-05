from dataclasses import dataclass


@dataclass
class Chunk:
    """Represents one chunk of a document with citation metadata."""

    text: str
    chunk_index: int
    source: str
    page: int | None = None
    section: str | None = None
    file_type: str | None = None
    page_start: int | None = None
    page_end: int | None = None
