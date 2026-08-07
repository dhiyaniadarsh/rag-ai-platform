from app.loaders.pdf_loader import PDFLoader
from app.core.config import settings


loader = PDFLoader()

pdf_files = list(settings.DATA_DIR.glob("*.pdf"))

document = loader.load(pdf_files[0])

print()

print("=" * 60)
print("SOURCE")
print("=" * 60)
print(document.source)

print()

print("=" * 60)
print("FIRST 1000 CHARACTERS")
print("=" * 60)
print(document.text[:1000])

print()

print("=" * 60)
print("TOTAL CHARACTERS")
print("=" * 60)
print(len(document.text))