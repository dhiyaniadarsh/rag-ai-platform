from pathlib import Path
import fitz

from app.core.exceptions import DocumentValidationError, PDFNotFoundException
from app.core.logger import logger
from app.models import Document, PageContent


class PDFLoader:
    """Extracts page-aware text from PDF manuals."""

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

        try:
            for page_number, page in enumerate(document, start=1):
                page_text = page.get_text() or ""
                raw_parts.append(page_text)
                if page_text.strip():
                    pages.append(PageContent(page=page_number, text=page_text))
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
        )
