from dataclasses import dataclass


@dataclass
class Document:
    """
    Represents a complete document.
    """

    text: str
    source: str


@dataclass
class Chunk:
    """
    Represents one chunk of a document.
    """

    text: str
    source: str
    chunk_index: int


@dataclass
class EmbeddedChunk:
    """
    Represents a chunk along with its embedding.
    """

    text: str
    embedding: list[float]
    source: str
    chunk_index: int