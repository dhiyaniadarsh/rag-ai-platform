from dataclasses import dataclass


@dataclass
class RetrievalResult:
    """
    Represents retrieved context along with source metadata.
    """

    context: str

    sources: list[dict]