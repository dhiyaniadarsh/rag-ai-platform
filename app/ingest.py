import sys

from app.services.ingestion_service import IngestionService


if __name__ == "__main__":

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(
            encoding="utf-8",
            errors="replace"
        )

    service = IngestionService()

    service.ingest()

    print("\n🎉 Ingestion Completed Successfully")