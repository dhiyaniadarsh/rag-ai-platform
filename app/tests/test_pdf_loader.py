from app.loaders.pdf_loader import PDFLoader

from app.core.config import settings


loader = PDFLoader()

pdf_files = list(settings.DATA_DIR.glob("*.pdf"))

text = loader.load(pdf_files[0])

print()

print("=" * 60)

print(text[:1000])

print()

print("=" * 60)

print()

print(len(text))