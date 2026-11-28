import chromadb

from app.core.config import settings
from app.core.exceptions import VectorStoreException
from app.core.logger import logger
from app.models import EmbeddedChunk


class ChromaRepository:
    """Persistent ChromaDB vector store repository."""

    def __init__(self):
        try:
            settings.CHROMA_DIR.mkdir(parents=True, exist_ok=True)
            self.client = chromadb.PersistentClient(path=str(settings.CHROMA_DIR))
            self.collection = self.client.get_or_create_collection(
                name=settings.COLLECTION_NAME
            )
        except Exception as exc:
            raise VectorStoreException(f"Failed to initialize ChromaDB: {exc}") from exc

    def ping(self) -> int:
        try:
            return self.collection.count()
        except Exception as exc:
            raise VectorStoreException(f"ChromaDB health check failed: {exc}") from exc

    def count_chunks(self) -> int:
        return self.ping()

    def document_exists(self, file_hash: str) -> bool:
        try:
            results = self.collection.get(where={"file_hash": file_hash}, limit=1)
        except Exception as exc:
            raise VectorStoreException(f"Failed to check document existence: {exc}") from exc

        exists = len(results["ids"]) > 0
        if exists:
            logger.info(f"Duplicate document detected: {file_hash}")
        return exists

    def get_all_documents(self) -> dict[str, str]:
        """Return mapping of source filename to file hash stored in ChromaDB."""
        try:
            results = self.collection.get(include=["metadatas"])
        except Exception as exc:
            raise VectorStoreException(f"Failed to list stored documents: {exc}") from exc

        documents: dict[str, str] = {}
        for metadata in results.get("metadatas") or []:
            if not metadata:
                continue
            source = metadata.get("source")
            file_hash = metadata.get("file_hash")
            if source and file_hash:
                documents[source] = file_hash

        logger.info(f"Found {len(documents)} document(s) in ChromaDB.")
        return documents

    def get_document_stats(self) -> dict[str, dict]:
        """Return per-source file_hash, chunk_count, and page_count from ChromaDB."""
        try:
            results = self.collection.get(include=["metadatas"])
        except Exception as exc:
            raise VectorStoreException(f"Failed to read document stats: {exc}") from exc

        stats: dict[str, dict] = {}
        for metadata in results.get("metadatas") or []:
            if not metadata:
                continue
            source = metadata.get("source")
            if not source:
                continue
            entry = stats.setdefault(
                source,
                {
                    "file_hash": metadata.get("file_hash", ""),
                    "chunk_count": 0,
                    "pages": set(),
                },
            )
            entry["chunk_count"] += 1
            if metadata.get("page") is not None:
                entry["pages"].add(metadata["page"])

        return {
            source: {
                "file_hash": info["file_hash"],
                "chunk_count": info["chunk_count"],
                "page_count": len(info["pages"]),
            }
            for source, info in stats.items()
        }

    def delete_document(self, file_hash: str) -> None:
        """Delete all chunks belonging to a document identified by its file hash."""
        try:
            results = self.collection.get(where={"file_hash": file_hash})
            ids = results.get("ids") or []
            if not ids:
                logger.info(f"No chunks found for file hash: {file_hash}")
                return
            self.collection.delete(ids=ids)
            logger.info(f"Deleted {len(ids)} chunks for file hash: {file_hash}")
        except Exception as exc:
            raise VectorStoreException(f"Failed to delete document vectors: {exc}") from exc

    def delete_document_by_source(self, source: str) -> None:
        """Delete all chunks belonging to a source filename."""
        try:
            results = self.collection.get(where={"source": source})
            ids = results.get("ids") or []
            if not ids:
                return
            self.collection.delete(ids=ids)
            logger.info(f"Deleted {len(ids)} chunks for source: {source}")
        except Exception as exc:
            raise VectorStoreException(f"Failed to delete vectors for '{source}': {exc}") from exc

    def store_documents(self, embedded_chunks: list[EmbeddedChunk], file_hash: str) -> None:
        if not embedded_chunks:
            return

        ids = [f"{file_hash}_{chunk.chunk_index}" for chunk in embedded_chunks]
        documents = [chunk.text for chunk in embedded_chunks]
        embeddings = [chunk.embedding for chunk in embedded_chunks]

        metadatas = []
        for chunk in embedded_chunks:
            metadata = {
                "source": chunk.source,
                "chunk_index": chunk.chunk_index,
                "file_hash": file_hash,
            }
            if chunk.page is not None:
                metadata["page"] = chunk.page
            metadatas.append(metadata)

        try:
            self.collection.upsert(
                ids=ids,
                documents=documents,
                embeddings=embeddings,
                metadatas=metadatas,
            )
        except Exception as exc:
            raise VectorStoreException(f"Failed to store chunks in ChromaDB: {exc}") from exc

        logger.info(f"Stored {len(embedded_chunks)} chunks in ChromaDB")

    def similarity_search(
        self,
        query_embedding: list[float],
        top_k: int = settings.TOP_K,
        fetch_k: int | None = None,
    ) -> dict:
        try:
            total = self.collection.count()
            if total == 0:
                return {
                    "documents": [[]],
                    "metadatas": [[]],
                    "embeddings": [[]],
                    "distances": [[]],
                }

            requested = fetch_k if fetch_k is not None else max(top_k * 2, settings.FETCH_K)
            n_results = min(max(1, requested), total)

            return self.collection.query(
                query_embeddings=[query_embedding],
                n_results=n_results,
                include=["documents", "metadatas", "embeddings", "distances"],
            )
        except Exception as exc:
            raise VectorStoreException(f"ChromaDB similarity search failed: {exc}") from exc
