from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from app.core.config import settings
from app.models import EmbeddedChunk
from app.repositories.chroma_repository import ChromaRepository
from app.repositories.keyword_index import rrf_fuse
from app.services.retrieval_service import RetrievalService


class _KeywordIndex:
    def __init__(self, hits, identifier_hits=None):
        self.hits = hits
        self.identifier_hits = identifier_hits or []
        self.search_calls = []

    def search(self, query, k=30, tokens=None):
        self.search_calls.append((query, k, tokens))
        return self.identifier_hits if tokens else self.hits


class _Collection:
    def __init__(self, rows):
        self.rows = rows
        self.get_calls = []

    def get(self, ids, include):
        self.get_calls.append((ids, include))
        selected = [(chunk_id, self.rows[chunk_id]) for chunk_id in ids if chunk_id in self.rows]
        return {
            "ids": [chunk_id for chunk_id, _ in selected],
            "documents": [row["document"] for _, row in selected],
            "metadatas": [row["metadata"] for _, row in selected],
            "embeddings": [row["embedding"] for _, row in selected],
        }


class _VectorRepository:
    def __init__(self, keyword_index, vector_results, rows):
        self.keyword_index = keyword_index
        self.vector_results = vector_results
        self.collection = _Collection(rows)

    def similarity_search(self, query_embedding, top_k, fetch_k):
        return self.vector_results


class _Embeddings:
    def generate_embedding(self, question):
        return [1.0, 0.0]


def _empty_vector_results():
    return {"ids": [[]], "documents": [[]], "metadatas": [[]], "embeddings": [[]]}


def test_hybrid_rrf_fusion_order_and_keyword_only_embedding():
    keyword_index = _KeywordIndex([("keyword-only", 3.0), ("shared", 2.0)])
    rows = {
        "keyword-only": {
            "document": "keyword-only text",
            "metadata": {"source": "keyword.docx", "file_type": "docx"},
            "embedding": [0.8, 0.6],
        }
    }
    vector_results = {
        "ids": [["shared", "vector-only"]],
        "documents": [["shared text", "vector-only text"]],
        "metadatas": [[{"source": "shared.pdf"}, {"source": "vector.pdf"}]],
        "embeddings": [[[1.0, 0.0], [0.9, 0.435889894]]],
    }
    repository = _VectorRepository(keyword_index, vector_results, rows)
    service = RetrievalService.__new__(RetrievalService)
    service.repository = repository

    results = service._hybrid_search("queue status", [1.0, 0.0], top_k=3, fetch_k=3)

    assert results["ids"][0] == ["shared", "keyword-only", "vector-only"]
    assert results["embeddings"][0][1] == [0.8, 0.6]
    assert repository.collection.get_calls == [
        (["keyword-only"], ["documents", "metadatas", "embeddings"])
    ]
    assert rrf_fuse([["shared", "vector-only"], ["keyword-only", "shared"]])["shared"] > rrf_fuse(
        [["shared", "vector-only"], ["keyword-only", "shared"]]
    )["keyword-only"]


@pytest.mark.parametrize(
    ("query", "identifier_hits", "expect_context"),
    [
        ("E-4021", [("candidate", 1.0)], True),
        ("How do I issue a book from the library?", [], False),
    ],
)
def test_min_score_bypass_applies_only_to_identifier_queries(
    monkeypatch,
    query,
    identifier_hits,
    expect_context,
):
    monkeypatch.setattr(settings, "HYBRID_RETRIEVAL_ENABLED", True)
    keyword_index = _KeywordIndex(
        [("candidate", 2.0)],
        identifier_hits=identifier_hits,
    )
    rows = {
        "candidate": {
            "document": "E-4021 means the term is unmapped.",
            "metadata": {"source": "errors.docx", "file_type": "docx"},
            "embedding": [0.6, 0.8],
        }
    }
    repository = _VectorRepository(keyword_index, _empty_vector_results(), rows)
    service = RetrievalService.__new__(RetrievalService)
    service.repository = repository
    service.embedding_service = _Embeddings()

    result = service.retrieve_context(
        query,
        top_k=2,
        fetch_k=5,
        lambda_mult=0.65,
        min_score=0.95,
    )

    assert bool(result.context) is expect_context
    if expect_context:
        assert result.sources[0]["source"] == "errors.docx"
    else:
        assert result.sources == []
    assert all(
        not tokens or tokens == ["e-4021"]
        for _searched_query, _k, tokens in keyword_index.search_calls
    )


def test_deleting_source_removes_chunks_from_keyword_index(monkeypatch):
    with TemporaryDirectory(prefix="samarth-hybrid-", ignore_cleanup_errors=True) as temp_dir:
        root = Path(temp_dir)
        monkeypatch.setattr(settings, "CHROMA_DIR", root / "chroma")
        monkeypatch.setattr(settings, "KEYWORD_INDEX_PATH", root / "keywords.sqlite3")
        monkeypatch.setattr(settings, "COLLECTION_NAME", "keyword_delete_test")
        repository = ChromaRepository()
        repository.store_documents(
            [
                EmbeddedChunk(
                    text="Click Queue Status to monitor processing.",
                    embedding=[1.0, 0.0],
                    source="queue_manual.docx",
                    chunk_index=0,
                    section="Step 6",
                    file_type="docx",
                )
            ],
            file_hash="queue-hash",
        )
        assert repository.keyword_index.search("queue status")

        repository.delete_document_by_source("queue_manual.docx")

        assert repository.keyword_index.count() == 0
        assert repository.keyword_index.search("queue status") == []
