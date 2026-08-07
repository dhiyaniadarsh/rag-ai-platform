from app.embeddings.embedding_service import EmbeddingService
from app.repositories.chroma_repository import ChromaRepository
from app.core.config import settings
from app.core.logger import logger


class RetrievalService:

    def __init__(self):

        self.embedding_service = EmbeddingService()

        self.repository = ChromaRepository()

    def retrieve_context(self, question: str) -> str:

        logger.info("Generating query embedding...")

        query_embedding = self.embedding_service.generate_embedding(
            question
        )

        logger.info("Searching similar chunks...")

        results = self.repository.similarity_search(
            query_embedding=query_embedding,
            top_k=settings.TOP_K
        )

        documents = results["documents"][0]

        logger.info(
            f"Retrieved {len(documents)} chunks."
        )

        context = "\n\n--------------------\n\n".join(
            documents
        )

        return context