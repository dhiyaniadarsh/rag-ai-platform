import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(
        encoding="utf-8",
        errors="replace"
    )

from app.services.retrieval_service import RetrievalService

service = RetrievalService()

context = service.retrieve_context(
    "How do I import students?"
)

print("\n")
print("=" * 60)
print("RETRIEVED CONTEXT")
print("=" * 60)

print(context)