import docx
import pytest

from app.chunking.chunk_manager import ChunkManager
from app.core.config import settings
from app.core.exceptions import DocumentValidationError, PDFNotFoundException
from app.embeddings import embedding_service
from app.loaders import pdf_loader
from app.loaders.document_loader import DocumentLoader
from app.loaders.docx_loader import DocxLoader
from app.loaders.pdf_loader import PDFLoader
from app.models import Chunk, Document, PageContent, RetrievalResult
from app.services import chat_service, llm_service, retrieval_service
from app.services.prompt_service import PromptService
from app.utils.file_hash import calculate_file_hash


def test_file_hash_is_stable_and_content_sensitive(tmp_path):
    file_path = tmp_path / "manual.pdf"
    file_path.write_bytes(b"first")
    first = calculate_file_hash(file_path)
    assert first == calculate_file_hash(file_path)
    file_path.write_bytes(b"second")
    assert calculate_file_hash(file_path) != first


def test_pdf_loader_reads_pages_and_rejects_missing_or_empty_file(monkeypatch, tmp_path):
    class Page:
        def __init__(self, text):
            self._text = text

        def get_text(self):
            return self._text

    class FakePDF:
        def __init__(self, texts):
            self._pages = [Page(t) for t in texts]
            self.closed = False

        def __iter__(self):
            return iter(self._pages)

        def close(self):
            self.closed = True

    opened = FakePDF(["page 1 text", "", "page 3 text"])
    monkeypatch.setattr(pdf_loader.fitz, "open", lambda path: opened)

    source = tmp_path / "manual.pdf"
    source.write_bytes(b"%PDF-1.4 placeholder")
    doc = PDFLoader().load(source)

    assert doc == Document("page 1 textpage 3 text", "manual.pdf")
    assert doc.file_type == "pdf"
    assert [p.page for p in doc.pages] == [1, 3]
    assert [p.text for p in doc.pages] == ["page 1 text", "page 3 text"]
    assert opened.closed is True

    with pytest.raises(PDFNotFoundException):
        PDFLoader().load(tmp_path / "missing.pdf")

    empty_pdf = FakePDF(["   ", ""])
    monkeypatch.setattr(pdf_loader.fitz, "open", lambda path: empty_pdf)
    with pytest.raises(DocumentValidationError, match="no extractable text"):
        PDFLoader().load(source)


def test_docx_loader_and_document_loader_extract_sections_and_tables(tmp_path):
    docx_path = tmp_path / "guide.docx"
    doc = docx.Document()
    doc.add_heading("Evaluation Settings", level=1)
    doc.add_paragraph("Navigate to Academic -> Evaluation.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Field"
    table.cell(0, 1).text = "Value"
    table.cell(1, 0).text = "Passing Marks"
    table.cell(1, 1).text = "40"
    doc.save(docx_path)

    loaded = DocumentLoader().load(docx_path)
    assert loaded.file_type == "docx"
    assert loaded.source == "guide.docx"
    assert len(loaded.pages) >= 1
    assert loaded.pages[0].section == "Evaluation Settings"
    assert "Passing Marks | 40" in loaded.text

    bad_ext = tmp_path / "notes.txt"
    bad_ext.write_text("hello", encoding="utf-8")
    with pytest.raises(DocumentValidationError, match="Unsupported manual format"):
        DocumentLoader().load(bad_ext)


def test_chunk_manager_preserves_page_numbers_and_fallback():
    doc = Document(
        text="unused",
        source="manual.docx",
        file_type="docx",
        pages=[
            PageContent(page=1, text="alpha " * 250, section="Intro"),
            PageContent(page=2, text="beta " * 250, section="Setup"),
        ],
    )
    chunks = ChunkManager(chunk_size=500, chunk_overlap=50).split(doc)
    assert len(chunks) >= 4
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert any(c.page == 1 and c.section == "Intro" for c in chunks)
    assert any(c.page == 2 and c.section == "Setup" for c in chunks)
    assert all(c.source == "manual.docx" and c.file_type == "docx" and c.text for c in chunks)

    plain_chunks = ChunkManager(chunk_size=500, chunk_overlap=50).split(
        Document("word " * 400, "plain.pdf")
    )
    assert len(plain_chunks) > 1
    assert all(c.page is None for c in plain_chunks)


def test_embedding_service_single_and_batched_generation(monkeypatch):
    calls = []

    def fake_embed(**kwargs):
        calls.append(kwargs)
        inp = kwargs["input"]
        if isinstance(inp, list):
            return {"embeddings": [[float(i), 1.0] for i, _ in enumerate(inp)]}
        return {"embeddings": [[1.0, 2.0]]}

    monkeypatch.setattr(embedding_service.ollama, "embed", fake_embed)
    monkeypatch.setattr(settings, "EMBEDDING_BATCH_SIZE", 2)

    service = embedding_service.EmbeddingService()
    assert service.generate_embedding("hello") == [1.0, 2.0]

    embedded = service.generate_embeddings(
        [
            Chunk("one", 0, "a.pdf", 1),
            Chunk("two", 1, "a.pdf", 2),
            Chunk("three", 2, "a.pdf", None),
        ]
    )
    assert [(x.text, x.embedding, x.source, x.chunk_index, x.page) for x in embedded] == [
        ("one", [0.0, 1.0], "a.pdf", 0, 1),
        ("two", [1.0, 1.0], "a.pdf", 1, 2),
        ("three", [0.0, 1.0], "a.pdf", 2, None),
    ]
    assert len(calls) == 3  # 1 single + 2 batches (size 2 and size 1)


def test_llm_service_sync_and_stream(monkeypatch):
    monkeypatch.setattr(
        llm_service.ollama,
        "chat",
        lambda **kwargs: (
            iter([{"message": {"content": "Hello "}}, {"message": {"content": "world"}}])
            if kwargs.get("stream")
            else {"message": {"content": "answer"}}
        ),
    )
    service = llm_service.LLMService()
    assert service.generate_response("prompt") == "answer"
    assert list(service.stream_response("prompt")) == ["Hello ", "world"]


def test_prompt_service_formats_history_and_sources():
    service = PromptService()
    prompt = service.build_prompt(
        question="What next?",
        context="Context text",
        sources=[{"source": "a.pdf", "chunk_index": 2, "page": 4}],
        history=[
            {"role": "user", "content": "How do I start?"},
            {"role": "assistant", "content": "Open Student Import."},
        ],
    )
    assert "User: How do I start?" in prompt
    assert "Assistant: Open Student Import." in prompt
    assert "Context text" in prompt
    assert "1. a.pdf (Chunk 2, Page 4)" in prompt
    assert (
        service._format_sources(
            [{"source": "b.docx", "section": "Grading", "chunk_index": 0, "page": 2}]
        )
        == "1. b.docx (Section: Grading, Chunk 0, Page 2)"
    )
    assert service._format_sources([{"source": "a.pdf", "chunk_index": 0}]) == "1. a.pdf (Chunk 0)"
    assert service._format_sources([None, {}, {"chunk_index": 1}]) == "No source metadata available."


def test_retrieval_mmr_diversity_and_threshold(monkeypatch):
    class Embeddings:
        def generate_embedding(self, text):
            return [1.0, 0.0]

    class Repo:
        def similarity_search(self, query_embedding, top_k):
            return {
                "documents": [["dup text", "dup text", "near duplicate", "diverse match", "irrelevant"]],
                "metadatas": [[
                    {"source": "a.pdf", "chunk_index": 0, "page": 1},
                    {"source": "a.pdf", "chunk_index": 0, "page": 1},
                    {"source": "a.pdf", "chunk_index": 1, "page": 1},
                    {"source": "b.pdf", "chunk_index": 0, "page": 3},
                    {"source": "c.pdf", "chunk_index": 0, "page": 9},
                ]],
                "embeddings": [[
                    [0.98, 0.20],
                    [0.98, 0.20],
                    [0.97, 0.24],
                    [0.60, -0.80],
                    [0.05, 0.99],
                ]],
            }

    monkeypatch.setattr(retrieval_service, "EmbeddingService", Embeddings)
    monkeypatch.setattr(retrieval_service, "ChromaRepository", Repo)

    result = retrieval_service.RetrievalService().retrieve_context(
        "question",
        top_k=2,
        fetch_k=5,
        lambda_mult=0.5,
        min_score=0.3,
    )
    assert "dup text" in result.context
    assert "diverse match" in result.context
    assert "irrelevant" not in result.context
    assert [s["source"] for s in result.sources] == ["a.pdf", "b.pdf"]
    assert all("score" in s and "snippet" in s for s in result.sources)


def test_chat_service_orchestrates_memory_and_streaming(monkeypatch):
    calls = {}

    class Retrieval:
        def retrieve_context(self, question):
            calls["question"] = question
            return RetrievalResult("manual", [{"source": "a.pdf", "page": 2, "chunk_index": 0}])

    class Prompt:
        def build_prompt(self, **kwargs):
            calls["prompt_args"] = kwargs
            return "prompt"

    class LLM:
        def generate_response(self, prompt):
            calls["prompt"] = prompt
            return "answer"

        def stream_response(self, prompt):
            yield "part1 "
            yield "part2"

    monkeypatch.setattr(chat_service, "RetrievalService", Retrieval)
    monkeypatch.setattr(chat_service, "PromptService", Prompt)
    monkeypatch.setattr(chat_service, "LLMService", LLM)

    service = chat_service.ChatService.__new__(chat_service.ChatService)
    service.retrieval_service = Retrieval()
    service.prompt_service = Prompt()
    service.llm_service = LLM()
    service.chat_repository = None

    result = service.ask("question")
    assert result.answer == "answer"
    assert result.sources == [{"source": "a.pdf", "page": 2, "chunk_index": 0}]
    assert calls["prompt_args"]["question"] == "question"

    events = list(service.stream_ask("question"))
    assert [e["event"] for e in events] == ["start", "sources", "delta", "delta", "done"]
    assert events[-1]["data"]["answer"] == "part1 part2"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
