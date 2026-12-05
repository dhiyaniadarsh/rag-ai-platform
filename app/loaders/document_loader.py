from pathlib import Path

from app.core.constants import SUPPORTED_DOCUMENT_EXTENSIONS
from app.core.exceptions import DocumentValidationError
from app.loaders.docx_loader import DocxLoader
from app.loaders.pdf_loader import PDFLoader
from app.models import Document


class DocumentLoader:
    """Unified manual loader supporting PDF and DOCX files."""

    def __init__(self):
        self.pdf_loader = PDFLoader()
        self.docx_loader = DocxLoader()

    def load(self, file_path: Path) -> Document:
        ext = file_path.suffix.lower()
        if ext == ".pdf":
            return self.pdf_loader.load(file_path)
        if ext == ".docx":
            return self.docx_loader.load(file_path)
        supported = ", ".join(SUPPORTED_DOCUMENT_EXTENSIONS)
        raise DocumentValidationError(
            f"Unsupported manual format '{ext}' for '{file_path.name}'. Supported: {supported}."
        )
