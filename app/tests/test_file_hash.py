from app.core.config import settings
from app.utils.file_hash import calculate_file_hash


pdf_files = list(
    settings.DATA_DIR.glob("*.pdf")
)


if not pdf_files:
    raise FileNotFoundError(
        "No PDF found in data/manuals"
    )


pdf_path = pdf_files[0]


file_hash = calculate_file_hash(
    pdf_path
)


print("\n")
print("=" * 60)
print("FILE HASH")
print("=" * 60)

print(f"File : {pdf_path.name}")
print(f"Hash : {file_hash}")