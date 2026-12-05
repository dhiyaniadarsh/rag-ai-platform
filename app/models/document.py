from dataclasses import dataclass, field


@dataclass
class PageContent:
    """Represents extracted text for a single 1-indexed page or logical section."""

    page: int
    text: str
    section: str | None = None


@dataclass
class Document:
    """Represents a complete document with optional per-page/section breakdown."""

    text: str
    source: str
    pages: list[PageContent] = field(default_factory=list, compare=False)
    file_type: str = field(default="pdf", compare=False)
    title: str | None = field(default=None, compare=False)
