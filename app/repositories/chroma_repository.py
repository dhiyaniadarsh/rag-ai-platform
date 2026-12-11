from datetime import datetime, timezone
import hashlib
import chromadb

from app.core.config import settings
from app.core.exceptions import VectorStoreException
from app.core.logger import logger
from app.models import EmbeddedChunk
from app.repositories.keyword_index import KeywordIndex


class ChromaRepository:
    """Persistent ChromaDB vector store repository."""

    def __init__(self):
        try:
            settings.CHROMA_DIR.mkdir(parents=True, exist_ok=True)
            self.client = chromadb.PersistentClient(path=str(settings.CHROMA_DIR))
            self.collection = self.client.get_or_create_collection(
                name=settings.COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"},
            )
            self.keyword_index = KeywordIndex(settings.KEYWORD_INDEX_PATH)
            self._documents_cache: dict[str, str] | None = None
            self._stats_cache: dict[str, dict] | None = None
        except Exception as exc:
            raise VectorStoreException(f"Failed to initialize ChromaDB: {exc}") from exc

    def invalidate_cache(self) -> None:
        self._documents_cache = None
        self._stats_cache = None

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

    def document_is_current(self, file_hash: str, source: str | None = None) -> bool:
        """Return True only when the document hash is indexed with the current schema version."""
        try:
            where = (
                {"$and": [{"file_hash": file_hash}, {"source": source}]}
                if source
                else {"file_hash": file_hash}
            )
            results = self.collection.get(where=where, include=["metadatas"], limit=1)
        except Exception as exc:
            raise VectorStoreException(f"Failed to verify document schema: {exc}") from exc

        metadatas = results.get("metadatas") or []
        if not metadatas or not metadatas[0]:
            return False

        metadata = metadatas[0]
        return metadata.get("schema_version") == settings.INGESTION_SCHEMA_VERSION

    def get_all_documents(self) -> dict[str, str]:
        """Return mapping of source filename to file hash stored in ChromaDB."""
        if self._documents_cache is not None:
            return dict(self._documents_cache)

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

        self._documents_cache = documents
        logger.info(f"Found {len(documents)} document(s) in ChromaDB.")
        return dict(documents)

    def get_document_stats(self) -> dict[str, dict]:
        """Return per-source hash, file_type, chunk_count, page_count, and schema metadata."""
        if self._stats_cache is not None:
            return {k: dict(v) for k, v in self._stats_cache.items()}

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
                    "file_type": metadata.get("file_type") or source.rsplit(".", 1)[-1].lower(),
                    "chunk_count": 0,
                    "pages": set(),
                    "indexed_at": metadata.get("indexed_at"),
                    "schema_version": metadata.get("schema_version"),
                },
            )
            entry["chunk_count"] += 1
            if metadata.get("page") is not None:
                entry["pages"].add(metadata["page"])

        computed = {
            source: {
                "file_hash": info["file_hash"],
                "file_type": info["file_type"],
                "chunk_count": info["chunk_count"],
                "page_count": len(info["pages"]),
                "indexed_at": info["indexed_at"],
                "schema_version": info["schema_version"],
            }
            for source, info in stats.items()
        }
        self._stats_cache = computed
        return {k: dict(v) for k, v in computed.items()}

    def delete_document(self, file_hash: str) -> None:
        """Delete all chunks belonging to a document identified by its file hash."""
        try:
            self.collection.delete(where={"file_hash": file_hash})
            self.keyword_index.delete_file_hash(file_hash)
            self.invalidate_cache()
            logger.info(f"Deleted chunks for file hash: {file_hash}")
        except Exception as exc:
            raise VectorStoreException(f"Failed to delete document vectors: {exc}") from exc

    def delete_document_by_source(self, source: str) -> None:
        """Delete all chunks belonging to a source filename."""
        try:
            self.collection.delete(where={"source": source})
            self.keyword_index.delete_source(source)
            self.invalidate_cache()
            logger.info(f"Deleted chunks for source: {source}")
        except Exception as exc:
            raise VectorStoreException(f"Failed to delete vectors for '{source}': {exc}") from exc

    def store_documents(self, embedded_chunks: list[EmbeddedChunk], file_hash: str) -> None:
        if not embedded_chunks:
            return

        indexed_at = datetime.now(timezone.utc).isoformat()
        ids = []
        documents = []
        embeddings = []
        metadatas = []
        keyword_rows = []

        for chunk in embedded_chunks:
            source_tag = hashlib.sha1(chunk.source.encode("utf-8")).hexdigest()[:10]
            ids.append(f"{source_tag}_{file_hash[:16]}_{chunk.chunk_index}")
            documents.append(chunk.text)
            embeddings.append(chunk.embedding)

            file_type = chunk.file_type or chunk.source.rsplit(".", 1)[-1].lower()
            metadata = {
                "source": chunk.source,
                "file_type": file_type,
                "chunk_index": chunk.chunk_index,
                "file_hash": file_hash,
                "indexed_at": indexed_at,
                "schema_version": settings.INGESTION_SCHEMA_VERSION,
            }
            if chunk.page is not None:
                metadata["page"] = chunk.page
            if chunk.page_start is not None:
                metadata["page_start"] = chunk.page_start
            if chunk.page_end is not None:
                metadata["page_end"] = chunk.page_end
            if chunk.section:
                metadata["section"] = chunk.section
            metadatas.append(metadata)
            keyword_rows.append(
                {
                    "chunk_id": ids[-1],
                    "source": chunk.source,
                    "file_hash": file_hash,
                    "section": chunk.section,
                    "text": chunk.text,
                }
            )

        try:
            self.collection.upsert(
                ids=ids,
                documents=documents,
                embeddings=embeddings,
                metadatas=metadatas,
            )
            self.keyword_index.upsert(keyword_rows)
            self.invalidate_cache()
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

            requested = fetch_k if fetch_k is not None else top_k
            n_results = min(max(1, requested), total)

            return self.collection.query(
                query_embeddings=[query_embedding],
                n_results=n_results,
                include=["documents", "metadatas", "embeddings", "distances"],
            )
        except Exception as exc:
            raise VectorStoreException(f"ChromaDB similarity search failed: {exc}") from exc
