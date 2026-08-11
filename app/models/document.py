from dataclasses import dataclass


@dataclass
class Document:
    """
    Represents a complete document.
    """

    text: str
    source: str