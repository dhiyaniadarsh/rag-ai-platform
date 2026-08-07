from dataclasses import dataclass


@dataclass
class Chunk:
    """
    Represents one chunk of a document.
    """

    text: str

    chunk_index: int

    source: str

    page: int | None = None