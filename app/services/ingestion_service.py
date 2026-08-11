from app.core.config import settings
from app.loaders.pdf_loader import PDFLoader
from app.chunking.chunk_manager import ChunkManager
from app.embeddings.embedding_service import EmbeddingService
from app.repositories.chroma_repository import ChromaRepository
from app.core.logger import logger
from app.utils.file_hash import calculate_file_hash


class IngestionService:

    def __init__(self):

        self.pdf_loader = PDFLoader()

        self.chunk_manager = ChunkManager()

        self.embedding_service = EmbeddingService()

        self.repository = ChromaRepository()

    def ingest(self):

        logger.info(
            "Starting ingestion process..."
        )

        # -----------------------------------
        # Find all PDFs
        # -----------------------------------

        pdf_files = list(
            settings.DATA_DIR.glob("*.pdf")
        )

        if not pdf_files:

            raise FileNotFoundError(
                "No PDF found in data/manuals"
            )

        logger.info(
            f"Found {len(pdf_files)} PDF(s) "
            f"for ingestion."
        )

        # -----------------------------------
        # Calculate current PDF hashes
        # -----------------------------------

        current_documents = {}

        for pdf_path in pdf_files:

            file_hash = calculate_file_hash(
                pdf_path
            )

            current_documents[
                pdf_path.name
            ] = file_hash

        # -----------------------------------
        # Get documents already in ChromaDB
        # -----------------------------------

        stored_documents = (
            self.repository.get_all_documents()
        )

        # -----------------------------------
        # Cleanup deleted PDFs
        # -----------------------------------

        current_sources = set(
            current_documents.keys()
        )

        for source, stored_hash in stored_documents.items():

            if source not in current_sources:

                logger.info(
                    f"PDF deleted locally: "
                    f"{source}"
                )

                logger.info(
                    f"Removing old vectors: "
                    f"{stored_hash}"
                )

                self.repository.delete_document(
                    stored_hash
                )

        # -----------------------------------
        # Process current PDFs
        # -----------------------------------

        for pdf_path in pdf_files:

            logger.info(
                f"Processing document: "
                f"{pdf_path.name}"
            )

            file_hash = current_documents[
                pdf_path.name
            ]

            # -----------------------------------
            # Check exact duplicate
            # -----------------------------------

            if self.repository.document_exists(
                file_hash
            ):

                logger.info(
                    f"Skipping duplicate document: "
                    f"{pdf_path.name}"
                )

                continue

            # -----------------------------------
            # Check modified document
            # -----------------------------------

            old_hash = stored_documents.get(
                pdf_path.name
            )

            if old_hash and old_hash != file_hash:

                logger.info(
                    f"Document modified: "
                    f"{pdf_path.name}"
                )

                logger.info(
                    f"Removing old version: "
                    f"{old_hash}"
                )

                self.repository.delete_document(
                    old_hash
                )

            # -----------------------------------
            # Load PDF
            # -----------------------------------

            document = self.pdf_loader.load(
                pdf_path
            )

            # -----------------------------------
            # Split into chunks
            # -----------------------------------

            chunks = self.chunk_manager.split(
                document
            )

            # -----------------------------------
            # Generate embeddings
            # -----------------------------------

            embedded_chunks = (
                self.embedding_service.generate_embeddings(
                    chunks
                )
            )

            # -----------------------------------
            # Store in ChromaDB
            # -----------------------------------

            self.repository.store_documents(
                embedded_chunks,
                file_hash
            )

            logger.info(
                f"Successfully ingested: "
                f"{pdf_path.name}"
            )

        logger.info(
            "Ingestion process completed."
        )