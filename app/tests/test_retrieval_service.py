import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(
        encoding="utf-8",
        errors="replace"
    )

from app.services.retrieval_service import RetrievalService


service = RetrievalService()

result = service.retrieve_context(
    "How do I import students?"
)

print("\n")
print("=" * 60)
print("RETRIEVED CONTEXT")
print("=" * 60)

print(result.context)

print("\n")
print("=" * 60)
print("SOURCES")
print("=" * 60)

for source in result.sources:

    print(f"Source      : {source.get('source', 'Unknown source')}")
    print(f"Chunk Index : {source.get('chunk_index', 'Unknown')}")

    if "page" in source:
        print(f"Page        : {source['page']}")

    print("-" * 60)
