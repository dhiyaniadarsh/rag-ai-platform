import pytest

from app.core.config import settings
from app.repositories.chat_repository import ChatRepository
from app.services.ingestion_service import IngestionService


def test_ingestion_rejects_an_empty_manual_directory(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    service = IngestionService.__new__(IngestionService)
    with pytest.raises(FileNotFoundError, match="No PDF found"):
        service.ingest()


def test_ingestion_cleans_deleted_documents_and_skips_duplicates(monkeypatch, tmp_path):
    current = tmp_path / "current.pdf"
    current.write_bytes(b"current")
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    service = IngestionService.__new__(IngestionService)
    deleted = []

    class Repository:
        def get_all_documents(self):
            return {"gone.pdf": "gone-hash", "current.pdf": "current-hash"}

        def delete_document(self, file_hash):
            deleted.append(file_hash)

        def document_exists(self, file_hash):
            return file_hash == "current-hash"

    service.repository = Repository()
    service.pdf_loader = service.chunk_manager = service.embedding_service = object()
    monkeypatch.setattr("app.services.ingestion_service.calculate_file_hash", lambda path: "current-hash")

    summary = service.ingest()
    assert deleted == ["gone-hash"]
    assert summary["skipped"] == 1
    assert summary["deleted"] == 1


def test_ingestion_replaces_modified_document_and_updates_db(monkeypatch, tmp_path):
    current = tmp_path / "current.pdf"
    current.write_bytes(b"current")
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)

    db_url = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    chat_repo = ChatRepository(database_url=db_url)

    service = IngestionService.__new__(IngestionService)
    calls = {"deleted": []}

    class Repository:
        def get_all_documents(self):
            return {"current.pdf": "old-hash"}

        def document_exists(self, file_hash):
            return False

        def delete_document(self, file_hash):
            calls["deleted"].append(file_hash)

        def store_documents(self, chunks, file_hash):
            calls["stored"] = (chunks, file_hash)

    class Loader:
        def load(self, path):
            calls["loaded"] = path.name
            return type("Doc", (), {"pages": [object(), object()]})()

    class Chunker:
        def split(self, document):
            calls["split"] = True
            return ["chunk1", "chunk2"]

    class Embeddings:
        def generate_embeddings(self, chunks):
            calls["embedded"] = chunks
            return ["emb1", "emb2"]

    service.repository = Repository()
    service.chat_repository = chat_repo
    service.pdf_loader = Loader()
    service.chunk_manager = Chunker()
    service.embedding_service = Embeddings()
    monkeypatch.setattr("app.services.ingestion_service.calculate_file_hash", lambda path: "new-hash")

    summary = service.ingest()
    assert summary == {"processed": 1, "skipped": 0, "deleted": 0, "chunks_indexed": 2}
    assert calls["deleted"] == ["old-hash"]
    assert calls["loaded"] == "current.pdf"
    assert calls["stored"] == (["emb1", "emb2"], "new-hash")

    manuals = chat_repo.list_documents()
    assert len(manuals) == 1
    assert manuals[0]["filename"] == "current.pdf"
    assert manuals[0]["page_count"] == 2
    assert manuals[0]["chunk_count"] == 2
    assert manuals[0]["status"] == "ready"
