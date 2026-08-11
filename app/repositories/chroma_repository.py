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

    def document_exists(
        self,
        file_hash: str
    ) -> bool:

        results = self.collection.get(
            where={
                "file_hash": file_hash
            },
            limit=1
        )

        exists = len(results["ids"]) > 0

        if exists:
            logger.info(
                f"Duplicate document detected: {file_hash}"
            )

        return exists

    def get_all_documents(self) -> dict[str, str]:
        """
        Return mapping of source filename to file hash
        currently stored in ChromaDB.
        """

        results = self.collection.get(
            include=["metadatas"]
        )

        documents = {}

        for metadata in results["metadatas"]:

            if not metadata:
                continue

            source = metadata.get("source")
            file_hash = metadata.get("file_hash")

            if source and file_hash:
                documents[source] = file_hash

        logger.info(
            f"Found {len(documents)} document(s) "
            f"in ChromaDB."
        )

        return documents

    def delete_document(
        self,
        file_hash: str
    ) -> None:
        """
        Delete all chunks belonging to a document
        identified by its file hash.
        """

        results = self.collection.get(
            where={
                "file_hash": file_hash
            }
        )

        ids = results["ids"]

        if not ids:

            logger.info(
                f"No chunks found for file hash: "
                f"{file_hash}"
            )

            return

        self.collection.delete(
            ids=ids
        )

        logger.info(
            f"Deleted {len(ids)} chunks for "
            f"file hash: {file_hash}"
        )

    def store_documents(
        self,
        embedded_chunks: list[EmbeddedChunk],
        file_hash: str
    ):

        ids = [
            f"{file_hash}_{chunk.chunk_index}"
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
                "chunk_index": chunk.chunk_index,
                "file_hash": file_hash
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
            f"Stored {len(embedded_chunks)} chunks "
            f"in ChromaDB"
        )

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