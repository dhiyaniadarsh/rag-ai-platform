from pathlib import Path

from app.chunking.chunk_manager import ChunkManager
from app.core.config import settings
from app.core.exceptions import DocumentValidationError, ResourceNotFoundError
from app.core.logger import logger
from app.embeddings.embedding_service import EmbeddingService
from app.loaders.pdf_loader import PDFLoader
from app.repositories.chat_repository import ChatRepository
from app.repositories.chroma_repository import ChromaRepository
from app.utils.file_hash import calculate_file_hash


class IngestionService:
    """Extracts, chunks, embeds, and indexes PDF manuals into ChromaDB."""

    def __init__(
        self,
        chat_repository: ChatRepository | None = None,
    ):
        self.pdf_loader = PDFLoader()
        self.chunk_manager = ChunkManager()
        self.embedding_service = EmbeddingService()
        self.repository = ChromaRepository()
        self.chat_repository = chat_repository

    def _safe_chat_repo(self) -> ChatRepository | None:
        return getattr(self, "chat_repository", None)

    def ingest(self, raise_if_empty: bool = True, job_id: str | None = None) -> dict:
        logger.info("Starting ingestion process...")
        settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
        pdf_files = sorted(settings.DATA_DIR.glob("*.pdf"))

        if not pdf_files:
            if raise_if_empty:
                raise FileNotFoundError("No PDF found in data/manuals")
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

        logger.info(f"Found {len(pdf_files)} PDF(s) for ingestion.")
        self._update_job(
            job_id,
            status="running",
            stage="scanning",
            total_files=len(pdf_files),
            processed_files=0,
        )

        current_documents = {
            pdf_path.name: calculate_file_hash(pdf_path) for pdf_path in pdf_files
        }
        stored_documents = self.repository.get_all_documents()
        deleted = self._cleanup_deleted_documents(set(current_documents.keys()), stored_documents)

        processed = 0
        skipped = 0
        chunks_indexed = 0

        for idx, pdf_path in enumerate(pdf_files, start=1):
            logger.info(f"Processing document: {pdf_path.name}")
            file_hash = current_documents[pdf_path.name]

            if self.repository.document_exists(file_hash):
                logger.info(f"Skipping duplicate document: {pdf_path.name}")
                skipped += 1
                self._sync_existing_record(pdf_path, file_hash)
                self._update_job(job_id, processed_files=idx)
                continue

            old_hash = stored_documents.get(pdf_path.name)
            if old_hash and old_hash != file_hash:
                logger.info(f"Document modified: {pdf_path.name} (removing {old_hash})")
                self.repository.delete_document(old_hash)

            chunk_count = self._index_pdf(pdf_path, file_hash, job_id=job_id)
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
            processed_files=len(pdf_files),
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
        pdf_path: Path,
        force: bool = False,
        job_id: str | None = None,
    ) -> dict:
        if not pdf_path.exists():
            raise ResourceNotFoundError(f"PDF not found: {pdf_path.name}")

        file_hash = calculate_file_hash(pdf_path)
        stored_documents = self.repository.get_all_documents()

        self._update_job(
            job_id,
            status="running",
            stage="checking",
            total_files=1,
            processed_files=0,
        )

        if not force and self.repository.document_exists(file_hash):
            self._sync_existing_record(pdf_path, file_hash)
            self._update_job(
                job_id,
                status="completed",
                stage="completed",
                processed_files=1,
            )
            return {
                "filename": pdf_path.name,
                "file_hash": file_hash,
                "status": "skipped",
                "chunks_indexed": 0,
            }

        old_hash = stored_documents.get(pdf_path.name)
        if old_hash:
            self.repository.delete_document(old_hash)
        if force:
            self.repository.delete_document_by_source(pdf_path.name)

        try:
            chunk_count = self._index_pdf(pdf_path, file_hash, job_id=job_id)
        except Exception as exc:
            chat_repo = self._safe_chat_repo()
            if chat_repo is not None:
                chat_repo.upsert_document(
                    filename=pdf_path.name,
                    file_hash=file_hash,
                    file_size=pdf_path.stat().st_size,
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
            "filename": pdf_path.name,
            "file_hash": file_hash,
            "status": "ready",
            "chunks_indexed": chunk_count,
        }

    def delete_manual(self, filename: str) -> None:
        safe_name = Path(filename).name
        if safe_name != filename or not safe_name.lower().endswith(".pdf"):
            raise DocumentValidationError("Invalid manual filename.")

        pdf_path = settings.DATA_DIR / safe_name
        stored = self.repository.get_all_documents()

        if not pdf_path.exists() and safe_name not in stored:
            raise ResourceNotFoundError(f"Manual not found: {safe_name}")

        if safe_name in stored:
            self.repository.delete_document(stored[safe_name])
        self.repository.delete_document_by_source(safe_name)

        if pdf_path.exists():
            pdf_path.unlink()

        chat_repo = self._safe_chat_repo()
        if chat_repo is not None:
            chat_repo.delete_document_record(safe_name)

    def list_manuals(self) -> list[dict]:
        settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
        chroma_stats = self.repository.get_document_stats()
        chat_repo = self._safe_chat_repo()
        db_records = (
            {row["filename"]: row for row in chat_repo.list_documents()}
            if chat_repo is not None
            else {}
        )

        disk_files = {p.name: p for p in sorted(settings.DATA_DIR.glob("*.pdf"))}
        all_names = sorted(set(disk_files.keys()) | set(chroma_stats.keys()) | set(db_records.keys()))

        manuals = []
        for name in all_names:
            pdf_path = disk_files.get(name)
            chroma_info = chroma_stats.get(name, {})
            db_info = db_records.get(name, {})

            file_size = (
                pdf_path.stat().st_size
                if pdf_path is not None
                else db_info.get("file_size", 0)
            )
            chunk_count = chroma_info.get("chunk_count", db_info.get("chunk_count", 0))
            page_count = chroma_info.get("page_count") or db_info.get("page_count", 0)
            file_hash = chroma_info.get("file_hash") or db_info.get("file_hash", "")
            status = db_info.get("status") or ("ready" if chunk_count > 0 else "pending")

            manuals.append(
                {
                    "filename": name,
                    "file_hash": file_hash,
                    "file_size": file_size,
                    "page_count": page_count,
                    "chunk_count": chunk_count,
                    "status": status,
                    "error_message": db_info.get("error_message"),
                    "indexed_at": db_info.get("indexed_at"),
                    "on_disk": pdf_path is not None,
                }
            )
        return manuals

    def _index_pdf(self, pdf_path: Path, file_hash: str, job_id: str | None = None) -> int:
        self._update_job(job_id, stage="extracting")
        document = self.pdf_loader.load(pdf_path)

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
                filename=pdf_path.name,
                file_hash=file_hash,
                file_size=pdf_path.stat().st_size,
                page_count=page_count,
                chunk_count=len(embedded_chunks),
                status="ready",
                error_message=None,
                indexed=True,
            )

        logger.info(f"Successfully ingested: {pdf_path.name}")
        return len(embedded_chunks)

    def _sync_existing_record(self, pdf_path: Path, file_hash: str) -> None:
        chat_repo = self._safe_chat_repo()
        if chat_repo is None:
            return
        stats = self.repository.get_document_stats().get(pdf_path.name, {})
        chat_repo.upsert_document(
            filename=pdf_path.name,
            file_hash=file_hash,
            file_size=pdf_path.stat().st_size,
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
                logger.info(f"PDF deleted locally: {source}; removing {stored_hash}")
                self.repository.delete_document(stored_hash)
                if chat_repo is not None:
                    chat_repo.delete_document_record(source)
                deleted += 1

        return deleted

    def _update_job(self, job_id: str | None, **fields) -> None:
        chat_repo = self._safe_chat_repo()
        if job_id and chat_repo is not None:
            chat_repo.update_job(job_id, **fields)
