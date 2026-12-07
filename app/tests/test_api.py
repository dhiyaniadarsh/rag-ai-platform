import io
import docx
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.dependencies import get_container
from app.core.config import settings
from app.core.rate_limit import OllamaConcurrencyLimiter, SlidingWindowRateLimiter
from app.db.database import get_engine
from app.main import create_app
from app.models import PageContent, RetrievalResult
from app.repositories.chat_repository import ChatRepository
from app.services.chat_service import ChatService
from app.services.ingestion_service import IngestionService
from app.services.prompt_service import PromptService


class FakeChromaRepository:
    def __init__(self):
        self.stored = {}

    def ping(self):
        return sum(len(v["chunks"]) for v in self.stored.values())

    def count_chunks(self):
        return self.ping()

    def get_all_documents(self):
        return {src: info["file_hash"] for src, info in self.stored.items()}

    def get_document_stats(self):
        return {
            src: {
                "file_hash": info["file_hash"],
                "chunk_count": len(info["chunks"]),
                "page_count": len({c.page for c in info["chunks"] if c.page is not None}),
            }
            for src, info in self.stored.items()
        }

    def document_exists(self, file_hash):
        return any(info["file_hash"] == file_hash for info in self.stored.values())

    def delete_document(self, file_hash):
        for src in [k for k, v in self.stored.items() if v["file_hash"] == file_hash]:
            del self.stored[src]

    def delete_document_by_source(self, source):
        self.stored.pop(source, None)

    def store_documents(self, embedded_chunks, file_hash):
        if not embedded_chunks:
            return
        src = embedded_chunks[0].source
        self.stored[src] = {"file_hash": file_hash, "chunks": list(embedded_chunks)}


class FakeRetrievalService:
    def retrieve_context(self, question):
        if "unknown" in question.lower():
            return RetrievalResult(context="", sources=[])
        return RetrievalResult(
            context="Go to Student Import -> Download CSV template.",
            sources=[
                {
                    "source": "student_manual.pdf",
                    "page": 4,
                    "chunk_index": 1,
                    "score": 0.91,
                    "snippet": "Go to Student Import -> Download CSV template.",
                }
            ],
        )


class FakeLLMService:
    def generate_response(self, prompt):
        return "1. Open Student Import.\n2. Download the CSV template."

    def stream_response(self, prompt):
        yield "1. Open Student Import.\n"
        yield "2. Upload the filled template."


class FakePDFLoader:
    def load(self, pdf_path):
        from app.models import Document

        return Document(
            text="Page one content",
            source=pdf_path.name,
            pages=[PageContent(page=1, text="Page one content")],
        )


class FakeEmbeddingService:
    def generate_embeddings(self, chunks):
        from app.models import EmbeddedChunk

        return [
            EmbeddedChunk(
                text=c.text,
                embedding=[0.1, 0.2],
                source=c.source,
                chunk_index=c.chunk_index,
                page=c.page,
            )
            for c in chunks
        ]


def _build_test_client(monkeypatch, tmp_path):
    manuals_dir = tmp_path / "manuals"
    manuals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "DATA_DIR", manuals_dir)

    db_url = f"sqlite:///{(tmp_path / 'api_test.db').as_posix()}"
    chat_repo = ChatRepository(database_url=db_url)
    chroma_repo = FakeChromaRepository()

    chat_svc = ChatService.__new__(ChatService)
    chat_svc.retrieval_service = FakeRetrievalService()
    chat_svc.prompt_service = PromptService()
    chat_svc.llm_service = FakeLLMService()
    chat_svc.chat_repository = chat_repo

    ingest_svc = IngestionService.__new__(IngestionService)
    ingest_svc.document_loader = FakePDFLoader()
    ingest_svc.pdf_loader = ingest_svc.document_loader
    ingest_svc.chunk_manager = __import__(
        "app.chunking.chunk_manager", fromlist=["ChunkManager"]
    ).ChunkManager()
    ingest_svc.embedding_service = FakeEmbeddingService()
    ingest_svc.repository = chroma_repo
    ingest_svc.chat_repository = chat_repo

    class FakeContainer:
        chat_repository = chat_repo
        chroma_repository = chroma_repo
        chat_service = chat_svc
        ingestion_service = ingest_svc

    app = create_app()
    container = FakeContainer()
    app.dependency_overrides[get_container] = lambda: container
    return TestClient(app), manuals_dir


def test_frontend_and_health_endpoints(monkeypatch, tmp_path):
    client, _ = _build_test_client(monkeypatch, tmp_path)

    home = client.get("/")
    assert home.status_code == 200
    assert "Samarth eGov AI" in home.text

    live = client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "live"

    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["checks"]["database"]["status"] == "ok"
    assert ready.json()["checks"]["vector_store"]["status"] == "ok"


def test_chat_conversations_streaming_and_feedback(monkeypatch, tmp_path):
    client, _ = _build_test_client(monkeypatch, tmp_path)

    # Sync chat creates a conversation and saves messages
    res = client.post("/api/v1/chat", json={"question": "How do I import students?"})
    assert res.status_code == 200
    payload = res.json()
    conv_id = payload["conversation_id"]
    msg_id = payload["message_id"]
    assert conv_id and msg_id
    assert payload["sources"][0]["page"] == 4

    # Follow-up stream in the same conversation
    stream_res = client.post(
        "/api/v1/chat/stream",
        json={"question": "What is the next step?", "conversation_id": conv_id},
    )
    assert stream_res.status_code == 200
    assert "event: start" in stream_res.text
    assert "event: sources" in stream_res.text
    assert "event: delta" in stream_res.text
    assert "event: done" in stream_res.text

    # No-answer fallback when retrieval returns empty context
    fallback_res = client.post("/chat", json={"question": "unknown topic"})
    assert fallback_res.status_code == 200
    assert fallback_res.json()["answer"] == "I couldn't find this information in the manual."
    assert fallback_res.json()["sources"] == []

    # Feedback & conversation CRUD
    fb = client.post(
        f"/api/v1/messages/{msg_id}/feedback",
        json={"feedback": 1, "comment": "Accurate steps"},
    )
    assert fb.status_code == 200
    assert fb.json()["feedback"] == 1

    renamed = client.patch(
        f"/api/v1/conversations/{conv_id}",
        json={"title": "Student Import Guide"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Student Import Guide"

    detail = client.get(f"/api/v1/conversations/{conv_id}")
    assert detail.status_code == 200
    assert len(detail.json()["messages"]) == 4

    deleted = client.delete(f"/api/v1/conversations/{conv_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/conversations/{conv_id}").status_code == 404


def test_document_upload_preview_reingest_and_delete(monkeypatch, tmp_path):
    client, _ = _build_test_client(monkeypatch, tmp_path)

    bad = client.post(
        "/api/v1/documents/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad.status_code == 400

    upload = client.post(
        "/api/v1/documents/upload?sync=true",
        files={"file": ("student_manual.pdf", b"%PDF-1.4 sample content", "application/pdf")},
    )
    assert upload.status_code == 202
    assert upload.json()["status"] == "completed"
    job_id = upload.json()["job_id"]

    job = client.get(f"/api/v1/jobs/{job_id}")
    assert job.status_code == 200
    assert job.json()["chunks_indexed"] == 1

    docs = client.get("/api/v1/documents")
    assert docs.status_code == 200
    assert len(docs.json()["documents"]) == 1
    assert docs.json()["documents"][0]["filename"] == "student_manual.pdf"

    pdf_file = client.get("/api/v1/documents/student_manual.pdf/file")
    assert pdf_file.status_code == 200
    assert pdf_file.headers["content-type"] == "application/pdf"

    reingest = client.post("/api/v1/documents/student_manual.pdf/reingest?sync=true")
    assert reingest.status_code == 202
    assert reingest.json()["status"] == "completed"

    delete = client.delete("/api/v1/documents/student_manual.pdf")
    assert delete.status_code == 204
    assert client.get("/api/v1/documents").json()["documents"] == []


def test_docx_upload_preview_and_delete(monkeypatch, tmp_path):
    client, _ = _build_test_client(monkeypatch, tmp_path)

    buf = io.BytesIO()
    doc = docx.Document()
    doc.add_heading("Role Permissions", level=1)
    doc.add_paragraph("Assign permission to role from admin panel.")
    doc.save(buf)

    upload = client.post(
        "/api/v1/documents/upload?sync=true",
        files={
            "file": (
                "roles.docx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert upload.status_code == 202
    assert upload.json()["status"] == "completed"

    preview = client.get("/api/v1/documents/roles.docx/preview")
    assert preview.status_code == 200
    preview_data = preview.json()
    assert preview_data["file_type"] == "docx"
    assert preview_data["pages"][0]["section"] == "Role Permissions"
    assert "Assign permission" in preview_data["pages"][0]["text"]

    served = client.get("/api/v1/documents/roles.docx/file")
    assert served.status_code == 200
    assert (
        served.headers["content-type"]
        == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )

    delete = client.delete("/api/v1/documents/roles.docx")
    assert delete.status_code == 204


def test_sqlite_wal_pragmas_enabled(tmp_path):
    db_url = f"sqlite:///{(tmp_path / 'wal_check.db').as_posix()}"
    ChatRepository(database_url=db_url)
    engine = get_engine(db_url)
    with engine.connect() as conn:
        journal = conn.execute(text("PRAGMA journal_mode;")).scalar()
        busy = conn.execute(text("PRAGMA busy_timeout;")).scalar()
        sync = conn.execute(text("PRAGMA synchronous;")).scalar()
        fk = conn.execute(text("PRAGMA foreign_keys;")).scalar()

    assert str(journal).lower() == "wal"
    assert int(busy) == 5000
    assert int(sync) == 1  # NORMAL
    assert int(fk) == 1


def test_rate_limit_and_queue_saturation_responses(monkeypatch, tmp_path):
    client, _ = _build_test_client(monkeypatch, tmp_path)
    container = client.app.dependency_overrides[get_container]()

    container.rate_limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    assert client.post("/api/v1/chat", json={"question": "q1"}).status_code == 200
    assert client.post("/api/v1/chat", json={"question": "q2"}).status_code == 200

    limited = client.post("/api/v1/chat", json={"question": "q3"})
    assert limited.status_code == 429
    assert limited.json()["error_code"] == "rate_limit_exceeded"
    assert "Retry-After" in limited.headers

    stream_limited = client.post("/api/v1/chat/stream", json={"question": "q4"})
    assert stream_limited.status_code == 200
    assert "event: error" in stream_limited.text
    assert "rate_limit_exceeded" in stream_limited.text

    # Simulate saturated concurrency limiter
    container.rate_limiter = SlidingWindowRateLimiter(max_requests=50, window_seconds=60)
    monkeypatch.setattr(settings, "OLLAMA_QUEUE_WAIT_SECONDS", 0.02)

    class AlwaysBusyLimiter(OllamaConcurrencyLimiter):
        def is_saturated(self) -> bool:
            return True

        def get_semaphore(self):
            import asyncio
            sem = asyncio.Semaphore(1)
            # Pre-acquire in running loop not needed if we override acquire below
            return sem

        def slot(self, wait_seconds=None):
            from contextlib import asynccontextmanager
            from app.core.exceptions import QueueBusyError

            @asynccontextmanager
            async def _cm():
                raise QueueBusyError("Queue busy, please try again shortly.")
                yield

            return _cm()

    container.ollama_limiter = AlwaysBusyLimiter()

    busy_sync = client.post("/api/v1/chat", json={"question": "q5"})
    assert busy_sync.status_code == 429
    assert busy_sync.json()["error_code"] == "queue_busy"

    busy_stream = client.post("/api/v1/chat/stream", json={"question": "q6"})
    assert busy_stream.status_code == 200
    assert "Queue busy, retrying..." in busy_stream.text
    assert "queue_busy" in busy_stream.text
