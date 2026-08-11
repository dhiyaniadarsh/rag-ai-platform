from app.core.config import settings
from app.repositories.chroma_repository import ChromaRepository
from app.utils.file_hash import calculate_file_hash


# -----------------------------------
# Find PDF
# -----------------------------------

pdf_files = list(
    settings.DATA_DIR.glob("*.pdf")
)

if not pdf_files:
    raise FileNotFoundError(
        "No PDF found in data/manuals"
    )


pdf_path = pdf_files[0]


# -----------------------------------
# Calculate file hash
# -----------------------------------

file_hash = calculate_file_hash(
    pdf_path
)


# -----------------------------------
# Initialize repository
# -----------------------------------

repository = ChromaRepository()


# -----------------------------------
# Check duplicate
# -----------------------------------

exists = repository.document_exists(
    file_hash
)


print("\n")
print("=" * 60)
print("CHROMA DUPLICATE CHECK")
print("=" * 60)

print(f"File      : {pdf_path.name}")
print(f"File Hash : {file_hash}")
print(f"Exists    : {exists}")


if exists:

    print("\nResult: DUPLICATE DOCUMENT")

else:

    print("\nResult: NEW DOCUMENT")