import chromadb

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

    def store_documents(self, chunks, embeddings):

        ids = [
            f"doc_{i}"
            for i in range(len(chunks))
        ]

        self.collection.add(
            ids=ids,
            documents=chunks,
            embeddings=embeddings
        )

        logger.info(
            f"Stored {len(chunks)} chunks in ChromaDB"
        )

    def similarity_search(
        self,
        query_embedding,
        top_k=settings.TOP_K
    ):

        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k
        )

        return results