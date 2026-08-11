from app.services.ingestion_service import IngestionService


# -----------------------------------
# Initialize ingestion service
# -----------------------------------

ingestion_service = IngestionService()


# -----------------------------------
# Run ingestion
# -----------------------------------

ingestion_service.ingest()


print("\n")
print("=" * 60)
print("INGESTION SERVICE TEST")
print("=" * 60)

print("Ingestion process executed successfully.")