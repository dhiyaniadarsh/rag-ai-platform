from dataclasses import dataclass


@dataclass
class EmbeddedChunk:
    """Represents a chunk along with its embedding and citation metadata."""

    text: str
    embedding: list[float]
    source: str
    chunk_index: int
    page: int | None = None
    section: str | None = None
    file_type: str | None = None
    page_start: int | None = None
    page_end: int | None = None
