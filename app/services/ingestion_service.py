from app.core.config import settings
from app.loaders.pdf_loader import PDFLoader
from app.chunking.chunk_manager import ChunkManager
from app.embeddings.embedding_service import EmbeddingService
from app.repositories.chroma_repository import ChromaRepository
from app.core.logger import logger


class IngestionService:

    def __init__(self):

        self.pdf_loader = PDFLoader()

        self.chunk_manager = ChunkManager()

        self.embedding_service = EmbeddingService()

        self.repository = ChromaRepository()

    def ingest(self):

        logger.info("Starting ingestion process...")

        # -----------------------------------
        # Find PDF
        # -----------------------------------

        pdf_files = list(settings.DATA_DIR.glob("*.pdf"))

        if not pdf_files:
            raise FileNotFoundError(
                "No PDF found in data/manuals"
            )

        pdf_path = pdf_files[0]

        # -----------------------------------
        # Load PDF
        # -----------------------------------

        document = self.pdf_loader.load(
            pdf_path
        )

        # -----------------------------------
        # Split into Chunks
        # -----------------------------------

        chunks = self.chunk_manager.split(
            document
        )

        # -----------------------------------
        # Generate Embeddings
        # -----------------------------------

        embedded_chunks = (
            self.embedding_service.generate_embeddings(
                chunks
            )
        )

        # -----------------------------------
        # Store into ChromaDB
        # -----------------------------------

        # Existing vectors may predate source metadata. Reset only after all
        # embeddings are ready, then rebuild the local collection consistently.
        self.repository.reset_collection()

        self.repository.store_documents(
            embedded_chunks
        )

        logger.info(
            "Ingestion completed successfully."
        )
