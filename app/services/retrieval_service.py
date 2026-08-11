from app.models import RetrievalResult
from app.embeddings.embedding_service import EmbeddingService
from app.repositories.chroma_repository import ChromaRepository
from app.core.config import settings
from app.core.logger import logger


class RetrievalService:

    def __init__(self):

        self.embedding_service = EmbeddingService()

        self.repository = ChromaRepository()

    def retrieve_context(
        self,
        question: str
    ) -> RetrievalResult:

        logger.info("Generating query embedding...")

        query_embedding = (
            self.embedding_service.generate_embedding(
                question
            )
        )

        logger.info("Searching similar chunks...")

        results = self.repository.similarity_search(
            query_embedding=query_embedding,
            top_k=settings.TOP_K
        )

        documents = results["documents"][0]

        metadata_groups = results.get("metadatas") or []

        metadatas = (
            metadata_groups[0]
            if metadata_groups
            else []
        )

        # ------------------------------------
        # Remove duplicate chunks
        # ------------------------------------

        seen = set()

        unique_documents = []

        unique_sources = []

        for index, document in enumerate(documents):

            if document in seen:
                continue

            seen.add(document)

            unique_documents.append(document)

            metadata = (
                metadatas[index]
                if index < len(metadatas)
                else None
            )

            # Keep only actual Chroma metadata.
            # Do not invent citation information.
            if metadata:
                unique_sources.append(
                    dict(metadata)
                )

            if len(unique_documents) == settings.TOP_K:
                break

        logger.info(
            f"Retrieved {len(unique_documents)} unique chunks."
        )

        context = "\n\n--------------------\n\n".join(
            unique_documents
        )

        return RetrievalResult(
            context=context,
            sources=unique_sources
        )