import fitz

from pathlib import Path

from app.models import Document
from app.core.logger import logger
from app.core.exceptions import PDFNotFoundException


class PDFLoader:

    def load(self, pdf_path: Path) -> Document:

        if not pdf_path.exists():
            raise PDFNotFoundException(
                f"PDF not found: {pdf_path}"
            )

        logger.info(
            f"Reading PDF: {pdf_path.name}"
        )

        document = fitz.open(pdf_path)

        text = ""

        for page in document:
            text += page.get_text()

        document.close()

        logger.info(
            f"PDF Loaded Successfully ({len(text)} characters)"
        )

        return Document(
            text=text,
            source=pdf_path.name
        )