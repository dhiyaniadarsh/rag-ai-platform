from pathlib import Path

from app.chunking.chunk_manager import ChunkManager
from app.core.config import settings
from app.core.constants import SUPPORTED_DOCUMENT_EXTENSIONS
from app.core.exceptions import DocumentValidationError, ResourceNotFoundError
from app.core.logger import logger
from app.embeddings.embedding_service import EmbeddingService
from app.loaders.document_loader import DocumentLoader
from app.repositories.chat_repository import ChatRepository
from app.repositories.chroma_repository import ChromaRepository
from app.utils.file_hash import calculate_file_hash


class IngestionService:
    """Extracts, chunks, embeds, and indexes PDF and DOCX manuals into ChromaDB."""

    def __init__(
        self,
        chat_repository: ChatRepository | None = None,
        repository: ChromaRepository | None = None,
    ):
        self.document_loader = DocumentLoader()
        self.pdf_loader = self.document_loader.pdf_loader
        self.chunk_manager = ChunkManager()
        self.embedding_service = EmbeddingService()
        self.repository = repository or ChromaRepository()
        self.chat_repository = chat_repository

    def _safe_chat_repo(self) -> ChatRepository | None:
        return getattr(self, "chat_repository", None)

    def _discover_manuals(self) -> list[Path]:
        settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
        return sorted(
            [
                path
                for path in settings.DATA_DIR.iterdir()
                if path.is_file() and path.suffix.lower() in SUPPORTED_DOCUMENT_EXTENSIONS
            ],
            key=lambda p: p.name.lower(),
        )

    def _is_already_indexed(self, file_hash: str, filename: str) -> bool:
        if hasattr(self.repository, "document_is_current"):
            return self.repository.document_is_current(file_hash, source=filename)
        return self.repository.document_exists(file_hash)

    def _get_loader(self):
        return getattr(self, "document_loader", None) or self.pdf_loader

    def ingest(self, raise_if_empty: bool = True, job_id: str | None = None) -> dict:
        logger.info("Starting ingestion process...")
        manual_files = self._discover_manuals()

        if not manual_files:
            if raise_if_empty:
                raise FileNotFoundError("No PDF or DOCX manuals found in data/manuals")
            deleted = self._cleanup_deleted_documents(set())
            self._update_job(
                job_id,
                status="completed",
                stage="completed",
                total_files=0,
                processed_files=0,
                chunks_indexed=0,
            )
            return {
                "processed": 0,
                "skipped": 0,
                "deleted": deleted,
                "chunks_indexed": 0,
            }

        logger.info(f"Found {len(manual_files)} manual(s) for ingestion.")
        self._update_job(
            job_id,
            status="running",
            stage="scanning",
            total_files=len(manual_files),
            processed_files=0,
        )

        current_documents = {
            manual_path.name: calculate_file_hash(manual_path) for manual_path in manual_files
        }
        stored_documents = self.repository.get_all_documents()
        deleted = self._cleanup_deleted_documents(set(current_documents.keys()), stored_documents)

        processed = 0
        skipped = 0
        chunks_indexed = 0

        for idx, manual_path in enumerate(manual_files, start=1):
            logger.info(f"Processing document: {manual_path.name}")
            file_hash = current_documents[manual_path.name]

            if self._is_already_indexed(file_hash, manual_path.name):
                logger.info(f"Skipping duplicate document: {manual_path.name}")
                skipped += 1
                self._sync_existing_record(manual_path, file_hash)
                self._update_job(job_id, processed_files=idx)
                continue

            old_hash = stored_documents.get(manual_path.name)
            if old_hash:
                logger.info(
                    f"Refreshing vectors for '{manual_path.name}' (old hash {old_hash[:12]}...)"
                )
                self.repository.delete_document(old_hash)
            if hasattr(self.repository, "delete_document_by_source"):
                self.repository.delete_document_by_source(manual_path.name)

            chunk_count = self._index_document(manual_path, file_hash, job_id=job_id)
            processed += 1
            chunks_indexed += chunk_count
            self._update_job(
                job_id,
                processed_files=idx,
                chunks_indexed=chunks_indexed,
            )

        self._update_job(
            job_id,
            status="completed",
            stage="completed",
            processed_files=len(manual_files),
            chunks_indexed=chunks_indexed,
        )
        logger.info("Ingestion process completed.")
        return {
            "processed": processed,
            "skipped": skipped,
            "deleted": deleted,
            "chunks_indexed": chunks_indexed,
        }

    def ingest_file(
        self,
        file_path: Path,
        force: bool = False,
        job_id: str | None = None,
    ) -> dict:
        if not file_path.exists():
            raise ResourceNotFoundError(f"Manual not found: {file_path.name}")

        file_hash = calculate_file_hash(file_path)
        stored_documents = self.repository.get_all_documents()

        self._update_job(
            job_id,
            status="running",
            stage="checking",
            total_files=1,
            processed_files=0,
        )

        if not force and self._is_already_indexed(file_hash, file_path.name):
            self._sync_existing_record(file_path, file_hash)
            self._update_job(
                job_id,
                status="completed",
                stage="completed",
                processed_files=1,
            )
            return {
                "filename": file_path.name,
                "file_hash": file_hash,
                "status": "skipped",
                "chunks_indexed": 0,
            }

        old_hash = stored_documents.get(file_path.name)
        if old_hash:
            self.repository.delete_document(old_hash)
        if hasattr(self.repository, "delete_document_by_source"):
            self.repository.delete_document_by_source(file_path.name)

        try:
            chunk_count = self._index_document(file_path, file_hash, job_id=job_id)
        except Exception as exc:
            chat_repo = self._safe_chat_repo()
            if chat_repo is not None:
                chat_repo.upsert_document(
                    filename=file_path.name,
                    file_type=file_path.suffix.lstrip(".").lower(),
                    file_hash=file_hash,
                    file_size=file_path.stat().st_size,
                    page_count=0,
                    chunk_count=0,
                    status="failed",
                    error_message=str(exc),
                )
            self._update_job(
                job_id,
                status="failed",
                stage="failed",
                error_message=str(exc),
            )
            raise

        self._update_job(
            job_id,
            status="completed",
            stage="completed",
            processed_files=1,
            chunks_indexed=chunk_count,
        )
        return {
            "filename": file_path.name,
            "file_hash": file_hash,
            "status": "ready",
            "chunks_indexed": chunk_count,
        }

    def delete_manual(self, filename: str) -> None:
        safe_name = Path(filename).name
        if (
            safe_name != filename
            or Path(safe_name).suffix.lower() not in SUPPORTED_DOCUMENT_EXTENSIONS
        ):
            raise DocumentValidationError("Invalid manual filename.")

        manual_path = settings.DATA_DIR / safe_name
        stored = self.repository.get_all_documents()

        if not manual_path.exists() and safe_name not in stored:
            raise ResourceNotFoundError(f"Manual not found: {safe_name}")

        if safe_name in stored:
            self.repository.delete_document(stored[safe_name])
        if hasattr(self.repository, "delete_document_by_source"):
            self.repository.delete_document_by_source(safe_name)

        if manual_path.exists():
            manual_path.unlink()

        chat_repo = self._safe_chat_repo()
        if chat_repo is not None:
            chat_repo.delete_document_record(safe_name)

    def list_manuals(self) -> list[dict]:
        chroma_stats = self.repository.get_document_stats()
        chat_repo = self._safe_chat_repo()
        db_records = (
            {row["filename"]: row for row in chat_repo.list_documents()}
            if chat_repo is not None
            else {}
        )

        disk_files = {p.name: p for p in self._discover_manuals()}
        all_names = sorted(
            set(disk_files.keys()) | set(chroma_stats.keys()) | set(db_records.keys()),
            key=str.lower,
        )

        manuals = []
        for name in all_names:
            manual_path = disk_files.get(name)
            chroma_info = chroma_stats.get(name, {})
            db_info = db_records.get(name, {})

            file_size = (
                manual_path.stat().st_size
                if manual_path is not None
                else db_info.get("file_size", 0)
            )
            file_type = (
                manual_path.suffix.lstrip(".").lower()
                if manual_path is not None
                else chroma_info.get("file_type")
                or db_info.get("file_type")
                or name.rsplit(".", 1)[-1].lower()
            )
            chunk_count = chroma_info.get("chunk_count", db_info.get("chunk_count", 0))
            page_count = chroma_info.get("page_count") or db_info.get("page_count", 0)
            file_hash = chroma_info.get("file_hash") or db_info.get("file_hash", "")
            status = db_info.get("status") or ("ready" if chunk_count > 0 else "pending")

            manuals.append(
                {
                    "filename": name,
                    "file_type": file_type,
                    "file_hash": file_hash,
                    "file_size": file_size,
                    "page_count": page_count,
                    "chunk_count": chunk_count,
                    "status": status,
                    "error_message": db_info.get("error_message"),
                    "indexed_at": chroma_info.get("indexed_at") or db_info.get("indexed_at"),
                    "on_disk": manual_path is not None,
                }
            )
        return manuals

    def _index_document(
        self,
        file_path: Path,
        file_hash: str,
        job_id: str | None = None,
    ) -> int:
        self._update_job(job_id, stage="extracting")
        document = self._get_loader().load(file_path)

        self._update_job(job_id, stage="chunking")
        chunks = self.chunk_manager.split(document)

        self._update_job(job_id, stage="embedding")
        embedded_chunks = self.embedding_service.generate_embeddings(chunks)

        self._update_job(job_id, stage="indexing")
        self.repository.store_documents(embedded_chunks, file_hash)

        chat_repo = self._safe_chat_repo()
        if chat_repo is not None:
            page_count = len(getattr(document, "pages", []) or [])
            chat_repo.upsert_document(
                filename=file_path.name,
                file_type=getattr(document, "file_type", file_path.suffix.lstrip(".").lower()),
                file_hash=file_hash,
                file_size=file_path.stat().st_size,
                page_count=page_count,
                chunk_count=len(embedded_chunks),
                status="ready",
                error_message=None,
                indexed=True,
            )

        logger.info(f"Successfully ingested: {file_path.name}")
        return len(embedded_chunks)

    def _sync_existing_record(self, file_path: Path, file_hash: str) -> None:
        chat_repo = self._safe_chat_repo()
        if chat_repo is None:
            return
        stats = self.repository.get_document_stats().get(file_path.name, {})
        chat_repo.upsert_document(
            filename=file_path.name,
            file_type=stats.get("file_type") or file_path.suffix.lstrip(".").lower(),
            file_hash=file_hash,
            file_size=file_path.stat().st_size,
            page_count=stats.get("page_count", 0),
            chunk_count=stats.get("chunk_count", 0),
            status="ready",
            error_message=None,
            indexed=True,
        )

    def _cleanup_deleted_documents(
        self,
        current_sources: set[str],
        stored_documents: dict[str, str] | None = None,
    ) -> int:
        stored = (
            stored_documents
            if stored_documents is not None
            else self.repository.get_all_documents()
        )
        chat_repo = self._safe_chat_repo()
        deleted = 0

        for source, stored_hash in stored.items():
            if source not in current_sources:
                logger.info(f"Manual deleted locally: {source}; removing {stored_hash}")
                self.repository.delete_document(stored_hash)
                if chat_repo is not None:
                    chat_repo.delete_document_record(source)
                deleted += 1

        return deleted

    def _update_job(self, job_id: str | None, **fields) -> None:
        chat_repo = self._safe_chat_repo()
        if job_id and chat_repo is not None:
            chat_repo.update_job(job_id, **fields)
