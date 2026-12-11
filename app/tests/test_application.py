import asyncio
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import docx
import httpx
import numpy as np
import pytest

from app.chunking.chunk_manager import ChunkManager
from app.core.config import settings
from app.core.exceptions import (
    DocumentValidationError,
    EmbeddingGenerationException,
    LLMException,
    PDFNotFoundException,
)
from app.embeddings import embedding_service
from app.loaders import pdf_loader
from app.loaders.document_loader import DocumentLoader
from app.loaders.docx_loader import DocxLoader
from app.loaders.pdf_loader import PDFLoader
from app.models import Chunk, Document, EmbeddedChunk, PageContent, RetrievalResult
from app.prompts.default_prompt import DEFAULT_PROMPT
from app.repositories.chroma_repository import ChromaRepository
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

    class FakeAsyncClient:
        def __init__(self, host=None, timeout=None):
            self.host = host
            self.timeout = timeout

        async def embed(self, **kwargs):
            calls.append(kwargs)
            inp = kwargs["input"]
            if isinstance(inp, list):
                return {"embeddings": [[float(i), 1.0] for i, _ in enumerate(inp)]}
            return {"embeddings": [[1.0, 2.0]]}

    monkeypatch.setattr(embedding_service.ollama, "AsyncClient", FakeAsyncClient)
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
    class FakeAsyncClient:
        def __init__(self, host=None, timeout=None):
            self.host = host
            self.timeout = timeout

        async def chat(self, **kwargs):
            if kwargs.get("stream"):
                async def gen():
                    yield {"message": {"content": "Hello "}}
                    yield {"message": {"content": "world"}}

                return gen()
            return {"message": {"content": "answer"}}

    monkeypatch.setattr(llm_service.ollama, "AsyncClient", FakeAsyncClient)
    service = llm_service.LLMService()
    assert service.generate_response("prompt") == "answer"
    assert list(service.stream_response("prompt")) == ["Hello ", "world"]


def test_async_ollama_timeout_raises_friendly_exception(monkeypatch):
    class TimeoutClient:
        def __init__(self, host=None, timeout=None):
            pass

        async def chat(self, **kwargs):
            raise httpx.ReadTimeout("timed out")

        async def embed(self, **kwargs):
            raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(llm_service.ollama, "AsyncClient", TimeoutClient)
    monkeypatch.setattr(embedding_service.ollama, "AsyncClient", TimeoutClient)

    with pytest.raises(LLMException, match="timed out"):
        asyncio.run(llm_service.LLMService().agenerate_response("prompt"))
    with pytest.raises(EmbeddingGenerationException, match="timed out"):
        asyncio.run(embedding_service.EmbeddingService().agenerate_embedding("hello"))


def test_prompt_service_formats_history_and_sources():
    service = PromptService()
    prompt = service.build_prompt(
        question="What next?",
        context="Context text",
        sources=[{"source": "a.pdf", "file_type": "pdf", "chunk_index": 2, "page": 4}],
        history=[
            {"role": "user", "content": "How do I start?"},
            {"role": "assistant", "content": "Open Student Import."},
        ],
    )
    assert "User: How do I start?" in prompt
    assert "Assistant: Open Student Import." in prompt
    assert "Context text" in prompt
    assert "1. a.pdf (Page 4)" in prompt
    assert (
        service._format_sources(
            [
                {
                    "source": "b.docx",
                    "file_type": "docx",
                    "section": "Grading",
                    "chunk_index": 0,
                    "page": 2,
                }
            ]
        )
        == "1. b.docx (Section: Grading)"
    )
    assert service._format_sources([{"source": "a.pdf", "chunk_index": 0}]) == "1. a.pdf"
    assert service._format_sources([{"source": "b.docx", "section": " 2 ", "page": 2}]) == "1. b.docx"
    assert service._format_sources([None, {}, {"chunk_index": 1}]) == "No source metadata available."


def test_default_prompt_formats_all_placeholders():
    formatted = DEFAULT_PROMPT.format(
        history="User: Earlier question",
        context="Manual context details",
        sources="1. guide.pdf",
        question="How do I open the menu?",
    )

    assert "Manual context details" in formatted
    assert "How do I open the menu?" in formatted
    assert "User: Earlier question" in formatted
    assert "1. guide.pdf" in formatted


def test_default_prompt_refusal_matches_chat_service():
    refusal_instruction = (
        "reply with exactly this sentence and nothing else:\n"
        f"{chat_service.NO_ANSWER_RESPONSE}\n2."
    )

    assert refusal_instruction in DEFAULT_PROMPT


def test_retrieval_mmr_diversity_and_threshold(monkeypatch):
    class Embeddings:
        def generate_embedding(self, text):
            return [1.0, 0.0]

    class Repo:
        def similarity_search(self, query_embedding, top_k=3, fetch_k=None):
            assert fetch_k == 5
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


def test_context_score_margin_filters_items_below_best_score(monkeypatch):
    service = retrieval_service.RetrievalService.__new__(retrieval_service.RetrievalService)
    selected = [
        {"text": "best", "score": 0.91},
        {"text": "near", "score": 0.87},
        {"text": "far", "score": 0.80},
    ]

    monkeypatch.setattr(settings, "CONTEXT_SCORE_MARGIN", 0.05)
    filtered = service._apply_score_margin(selected)
    assert [item["text"] for item in filtered] == ["best", "near"]

    monkeypatch.setattr(settings, "CONTEXT_SCORE_MARGIN", 0.0)
    assert service._apply_score_margin(selected) is selected

    missing_scores = [{"text": "scored", "score": 0.91}, {"text": "unscored"}]
    monkeypatch.setattr(settings, "CONTEXT_SCORE_MARGIN", 0.05)
    assert service._apply_score_margin(missing_scores) is missing_scores


def test_retrieval_sources_remove_logical_pages_for_docx_only(monkeypatch):
    service = retrieval_service.RetrievalService.__new__(retrieval_service.RetrievalService)
    monkeypatch.setattr(settings, "CONTEXT_SCORE_MARGIN", 0.0)
    results = {
        "documents": [["DOCX text", "PDF text"]],
        "metadatas": [[
            {
                "source": "guide.docx",
                "file_type": "docx",
                "page": 3,
                "page_start": 2,
                "page_end": 4,
            },
            {"source": "manual.pdf", "file_type": "pdf", "page": 7},
        ]],
        "embeddings": [[[1.0, 0.0], [0.9, 0.435889894]]],
    }

    result = service._finalize_results(
        query_embedding=[1.0, 0.0],
        results=results,
        top_k=2,
        lambda_mult=1.0,
        min_score=0.0,
    )

    by_source = {source["source"]: source for source in result.sources}
    assert not {"page", "page_start", "page_end"}.intersection(by_source["guide.docx"])
    assert by_source["manual.pdf"]["page"] == 7


def _naive_mmr(query_embedding, candidates, top_k, lambda_mult, min_score):
    def cos(a, b):
        va = np.asarray(a, dtype=np.float64)
        vb = np.asarray(b, dtype=np.float64)
        na, nb = np.linalg.norm(va), np.linalg.norm(vb)
        if na == 0.0 or nb == 0.0:
            return 0.0
        return float(np.dot(va, vb) / (na * nb))

    scored = [
        {**item, "score": cos(query_embedding, item["embedding"])}
        for item in candidates
        if cos(query_embedding, item["embedding"]) >= min_score
    ]
    if not scored:
        return []
    selected = []
    remaining = list(scored)
    while remaining and len(selected) < top_k:
        if not selected:
            best = max(remaining, key=lambda x: x["score"])
        else:
            best = max(
                remaining,
                key=lambda cand: (
                    lambda_mult * cand["score"]
                    - (1.0 - lambda_mult)
                    * max(cos(cand["embedding"], picked["embedding"]) for picked in selected)
                ),
            )
        selected.append(best)
        remaining.remove(best)
    return selected


def test_mmr_matrix_matches_naive_reference_on_random_data():
    rng = np.random.default_rng(42)
    query = rng.normal(size=16).tolist()
    vectors = rng.normal(size=(25, 16)).tolist()
    vectors.append([0.0] * 16)
    candidates = [
        {"text": f"doc-{i}", "metadata": {"source": "m.pdf", "chunk_index": i}, "embedding": vec}
        for i, vec in enumerate(vectors)
    ]

    service = retrieval_service.RetrievalService.__new__(retrieval_service.RetrievalService)
    for lam in (0.3, 0.65, 0.9):
        fast = service._select_mmr(query, candidates, top_k=6, lambda_mult=lam, min_score=-0.2)
        ref = _naive_mmr(query, candidates, top_k=6, lambda_mult=lam, min_score=-0.2)
        assert [item["text"] for item in fast] == [item["text"] for item in ref]
        for a, b in zip(fast, ref):
            assert math.isclose(a["score"], b["score"], rel_tol=1e-9, abs_tol=1e-9)


def test_chroma_repository_cosine_fetch_k_delete_and_cache(monkeypatch):
    with TemporaryDirectory(prefix="samarth-chroma-", ignore_cleanup_errors=True) as tmp_dir:
        monkeypatch.setattr(settings, "CHROMA_DIR", Path(tmp_dir) / "chroma")
        monkeypatch.setattr(settings, "KEYWORD_INDEX_PATH", Path(tmp_dir) / "keywords.sqlite3")
        monkeypatch.setattr(settings, "COLLECTION_NAME", "test_cosine_collection")
        repo = ChromaRepository()
        assert repo.collection.metadata["hnsw:space"] == "cosine"

        chunks = [
            EmbeddedChunk(
                text=f"chunk {i}",
                embedding=[1.0 if i == 0 else 0.2 * i, 0.1 * i, 0.5],
                source="a.pdf" if i < 3 else "b.docx",
                chunk_index=i,
                page=i + 1,
            )
            for i in range(5)
        ]
        repo.store_documents(chunks[:3], "hash-a")
        repo.store_documents(chunks[3:], "hash-b")

        res_exact = repo.similarity_search([1.0, 0.0, 0.5], top_k=2)
        assert len(res_exact["documents"][0]) == 2
        res_fetch = repo.similarity_search([1.0, 0.0, 0.5], top_k=2, fetch_k=4)
        assert len(res_fetch["documents"][0]) == 4

        docs = repo.get_all_documents()
        stats = repo.get_document_stats()
        assert docs == {"a.pdf": "hash-a", "b.docx": "hash-b"}
        assert stats["a.pdf"]["chunk_count"] == 3

        # Ensure cached calls do not hit collection.get again until invalidated
        original_get = repo.collection.get
        get_calls = 0

        def counting_get(*args, **kwargs):
            nonlocal get_calls
            get_calls += 1
            return original_get(*args, **kwargs)

        monkeypatch.setattr(repo.collection, "get", counting_get)
        assert repo.get_all_documents() == docs
        assert repo.get_document_stats()["b.docx"]["chunk_count"] == 2
        assert get_calls == 0

        repo.delete_document("hash-a")
        assert repo.get_all_documents() == {"b.docx": "hash-b"}
        assert get_calls == 1

        repo.delete_document_by_source("b.docx")
        assert repo.get_all_documents() == {}
        assert repo.count_chunks() == 0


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
    assert [e["event"] for e in events] == ["start", "delta", "delta", "sources", "done"]
    assert events[-2]["data"]["sources"] == [{"source": "a.pdf", "page": 2, "chunk_index": 0}]
    assert events[-1]["data"]["answer"] == "part1 part2"


class _SequenceRetrieval:
    def __init__(self, results):
        self.results = list(results)
        self.queries = []

    def retrieve_context(self, question):
        self.queries.append(question)
        return self.results.pop(0)


class _AnswerLLM:
    def __init__(self, answer):
        self.answer = answer

    def generate_response(self, prompt):
        return self.answer

    def stream_response(self, prompt):
        yield self.answer


def _chat_service_with_history(retrieval, answer, history):
    service = chat_service.ChatService.__new__(chat_service.ChatService)
    service.retrieval_service = retrieval
    service.prompt_service = PromptService()
    service.llm_service = _AnswerLLM(answer)
    service.chat_repository = None
    service._prepare_sync_chat_state = lambda question, conversation_id: (
        "conversation-1",
        history,
        "user-message-1",
    )
    saved = []
    service._save_assistant_message = lambda conversation_id, text, sources, latency_ms: (
        saved.append((conversation_id, text, sources)) or "assistant-message-1"
    )
    return service, saved


@pytest.mark.parametrize("async_path", [False, True])
def test_followup_retrieves_standalone_question_first(async_path):
    retrieval = _SequenceRetrieval(
        [RetrievalResult("attendance instructions", [{"source": "attendance.pdf"}])]
    )
    history = [{"role": "user", "content": "How do I configure payroll?"}]
    service, _ = _chat_service_with_history(retrieval, "Open Attendance.", history)

    if async_path:
        asyncio.run(service.aask("How about attendance?"))
    else:
        service.ask("How about attendance?")

    assert retrieval.queries == ["How about attendance?"]


@pytest.mark.parametrize("async_path", [False, True])
def test_followup_retries_combined_query_only_after_empty_standalone(async_path):
    retrieval = _SequenceRetrieval(
        [
            RetrievalResult("", []),
            RetrievalResult("attendance instructions", [{"source": "attendance.pdf"}]),
        ]
    )
    history = [{"role": "user", "content": "How do I configure payroll?"}]
    service, _ = _chat_service_with_history(retrieval, "Open Attendance.", history)

    if async_path:
        asyncio.run(service.aask("How about attendance?"))
    else:
        service.ask("How about attendance?")

    assert retrieval.queries == [
        "How about attendance?",
        "How do I configure payroll?\nHow about attendance?",
    ]


@pytest.mark.parametrize("method", ["ask", "stream_ask", "aask", "astream_ask"])
@pytest.mark.parametrize(
    "answer",
    [
        "I COULDN'T FIND THIS INFORMATION IN THE MANUAL",
        "Sorry, I couldn't find this information in the manual. Please try another question.",
    ],
)
def test_refusal_answers_have_no_sources_in_results_and_persistence(method, answer):
    retrieval = _SequenceRetrieval(
        [RetrievalResult("manual context", [{"source": "guide.pdf", "page": 2}])]
    )
    service, saved = _chat_service_with_history(retrieval, answer, [])

    if method == "ask":
        result = service.ask("Question?")
        assert result.sources == []
    elif method == "stream_ask":
        events = list(service.stream_ask("Question?"))
        assert [event["event"] for event in events] == ["start", "delta", "sources", "done"]
        assert events[-2]["data"]["sources"] == []
        assert events[-1]["data"]["sources"] == []
    elif method == "aask":
        result = asyncio.run(service.aask("Question?"))
        assert result.sources == []
    else:
        events = asyncio.run(_collect_async_events(service.astream_ask("Question?")))
        assert [event["event"] for event in events] == ["start", "delta", "sources", "done"]
        assert events[-2]["data"]["sources"] == []
        assert events[-1]["data"]["sources"] == []

    assert saved[0][1] == answer
    assert saved[0][2] == []


def test_normal_streaming_answer_keeps_sources():
    sources = [{"source": "guide.pdf", "page": 2}]
    retrieval = _SequenceRetrieval([RetrievalResult("manual context", sources)])
    service, saved = _chat_service_with_history(retrieval, "Open the setup page.", [])

    events = list(service.stream_ask("Question?"))

    assert [event["event"] for event in events] == ["start", "delta", "sources", "done"]
    assert events[-2]["data"]["sources"] == sources
    assert events[-1]["data"]["sources"] == sources
    assert saved[0][2] == sources


async def _collect_async_events(events):
    return [event async for event in events]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
