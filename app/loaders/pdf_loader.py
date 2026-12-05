from pathlib import Path
import fitz

from app.core.exceptions import DocumentValidationError, PDFNotFoundException
from app.core.logger import logger
from app.models import Document, PageContent


def _detect_page_section(page_text: str, current_section: str | None) -> str | None:
    for line in page_text.splitlines():
        clean = " ".join(line.split()).strip()
        if 4 <= len(clean) <= 100 and not clean.isdigit():
            # Short title-like heading candidate at top of page
            if clean.isupper() or clean.istitle():
                return clean
            break
    return current_section


class PDFLoader:
    """Extracts page-aware text and metadata from PDF manuals."""

    def load(self, pdf_path: Path) -> Document:
        if not pdf_path.exists():
            raise PDFNotFoundException(f"PDF not found: {pdf_path}")

        logger.info(f"Reading PDF: {pdf_path.name}")

        try:
            document = fitz.open(pdf_path)
        except Exception as exc:
            raise DocumentValidationError(
                f"Failed to open PDF '{pdf_path.name}': {exc}"
            ) from exc

        pages: list[PageContent] = []
        raw_parts: list[str] = []
        active_section: str | None = None
        doc_title: str | None = None

        try:
            metadata = getattr(document, "metadata", None) or {}
            raw_title = (metadata.get("title") or "").strip()
            if raw_title:
                doc_title = raw_title[:200]

            for page_number, page in enumerate(document, start=1):
                page_text = page.get_text() or ""
                raw_parts.append(page_text)
                if page_text.strip():
                    active_section = _detect_page_section(page_text, active_section)
                    pages.append(
                        PageContent(
                            page=page_number,
                            text=page_text,
                            section=active_section,
                        )
                    )
        finally:
            document.close()

        full_text = "".join(raw_parts)

        if not full_text.strip():
            raise DocumentValidationError(
                f"PDF '{pdf_path.name}' contains no extractable text."
            )

        logger.info(
            f"PDF Loaded Successfully ({len(full_text)} characters, {len(pages)} non-empty pages)"
        )

        return Document(
            text=full_text,
            source=pdf_path.name,
            pages=pages,
            file_type="pdf",
            title=doc_title or pdf_path.stem,
        )
