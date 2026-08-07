import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(
        encoding="utf-8",
        errors="replace"
    )

from app.loaders.pdf_loader import PDFLoader
from app.chunking.chunk_manager import ChunkManager
from app.core.config import settings

loader = PDFLoader()

pdf_files = list(settings.DATA_DIR.glob("*.pdf"))

document = loader.load(pdf_files[0])

chunk_manager = ChunkManager()

chunks = chunk_manager.split(document)

print("\n" + "=" * 60)
print("FIRST CHUNK")
print("=" * 60)
print(chunks[0].text)

print("\n" + "=" * 60)
print("SOURCE")
print("=" * 60)
print(chunks[0].source)

print("\n" + "=" * 60)
print("CHUNK INDEX")
print("=" * 60)
print(chunks[0].chunk_index)

print(f"\nTotal Chunks: {len(chunks)}")