import sys

from app.repositories.chat_repository import ChatRepository
from app.services.ingestion_service import IngestionService


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    service = IngestionService(chat_repository=ChatRepository())
    summary = service.ingest()
    print(
        f"\nIngestion Completed Successfully "
        f"(processed={summary['processed']}, skipped={summary['skipped']}, "
        f"deleted={summary['deleted']}, chunks={summary['chunks_indexed']})"
    )
