from dataclasses import dataclass


@dataclass
class EmbeddedChunk:
    """
    Represents a chunk along with its embedding.
    """

    text: str
    embedding: list[float]
    source: str
    chunk_index: int
    page: int | None = None
