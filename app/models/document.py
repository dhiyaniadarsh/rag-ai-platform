from dataclasses import dataclass, field


@dataclass
class PageContent:
    """Represents extracted text for a single 1-indexed PDF page."""

    page: int
    text: str


@dataclass
class Document:
    """Represents a complete document with optional per-page breakdown."""

    text: str
    source: str
    pages: list[PageContent] = field(default_factory=list, compare=False)
