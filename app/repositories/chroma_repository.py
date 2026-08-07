import chromadb

from app.models import EmbeddedChunk
from app.core.config import settings
from app.core.logger import logger


class ChromaRepository:

    def __init__(self):

        self.client = chromadb.PersistentClient(
            path=str(settings.CHROMA_DIR)
        )

        self.collection = self.client.get_or_create_collection(
            name=settings.COLLECTION_NAME
        )

    def store_documents(
        self,
        embedded_chunks: list[EmbeddedChunk]
    ):

        ids = [
            f"{chunk.source}_{chunk.chunk_index}"
            for chunk in embedded_chunks
        ]

        documents = [
            chunk.text
            for chunk in embedded_chunks
        ]

        embeddings = [
            chunk.embedding
            for chunk in embedded_chunks
        ]

        metadatas = []

        for chunk in embedded_chunks:
            metadata = {
                "source": chunk.source,
                "chunk_index": chunk.chunk_index
            }

            if chunk.page is not None:
                metadata["page"] = chunk.page

            metadatas.append(metadata)

        self.collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas
        )

        logger.info(
            f"Stored {len(embedded_chunks)} chunks in ChromaDB"
        )

    def reset_collection(self):
        """Remove stale vectors before rebuilding the local index."""

        self.client.delete_collection(
            name=settings.COLLECTION_NAME
        )

        self.collection = self.client.get_or_create_collection(
            name=settings.COLLECTION_NAME
        )

        logger.info("Reset ChromaDB collection for re-ingestion")

    def similarity_search(
        self,
        query_embedding,
        top_k=settings.TOP_K
    ):

        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k * 2
        )

        return results
