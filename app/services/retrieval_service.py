import numpy as np

from app.core.config import settings
from app.core.logger import logger
from app.embeddings.embedding_service import EmbeddingService
from app.models import RetrievalResult
from app.repositories.chroma_repository import ChromaRepository


def _cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    norm_a = np.linalg.norm(vec_a)
    norm_b = np.linalg.norm(vec_b)
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return float(np.dot(vec_a, vec_b) / (norm_a * norm_b))


class RetrievalService:
    """Retrieves diverse, relevance-filtered context chunks using MMR."""

    def __init__(self):
        self.embedding_service = EmbeddingService()
        self.repository = ChromaRepository()

    def retrieve_context(
        self,
        question: str,
        top_k: int | None = None,
        fetch_k: int | None = None,
        lambda_mult: float | None = None,
        min_score: float | None = None,
    ) -> RetrievalResult:
        resolved_top_k = top_k if top_k is not None else settings.TOP_K
        resolved_fetch_k = fetch_k if fetch_k is not None else max(resolved_top_k, settings.FETCH_K)
        resolved_lambda = lambda_mult if lambda_mult is not None else settings.MMR_LAMBDA
        resolved_min_score = min_score if min_score is not None else settings.MIN_RELEVANCE_SCORE

        logger.info("Generating query embedding...")
        query_embedding = self.embedding_service.generate_embedding(question)

        logger.info("Searching similar chunks...")
        results = self.repository.similarity_search(
            query_embedding=query_embedding,
            top_k=resolved_fetch_k,
        )

        doc_groups = results.get("documents") or []
        documents = doc_groups[0] if doc_groups else []
        if not documents:
            return RetrievalResult(context="", sources=[])

        metadata_groups = results.get("metadatas") or []
        metadatas = metadata_groups[0] if metadata_groups else []

        embedding_groups = results.get("embeddings") or []
        embeddings = embedding_groups[0] if embedding_groups else []

        candidates = []
        seen_texts = set()

        for index, document in enumerate(documents):
            if not document or document in seen_texts:
                continue
            seen_texts.add(document)

            metadata = metadatas[index] if index < len(metadatas) else None
            embedding = embeddings[index] if index < len(embeddings) else None
            candidates.append(
                {
                    "text": document,
                    "metadata": dict(metadata) if metadata else None,
                    "embedding": embedding,
                }
            )

        selected = self._select_mmr(
            query_embedding=query_embedding,
            candidates=candidates,
            top_k=resolved_top_k,
            lambda_mult=resolved_lambda,
            min_score=resolved_min_score,
        )

        unique_documents = [item["text"] for item in selected]
        unique_sources = []
        for item in selected:
            metadata = item["metadata"]
            if metadata:
                source_entry = dict(metadata)
                if item.get("score") is not None:
                    source_entry["score"] = round(item["score"], 4)
                snippet = " ".join(item["text"].split())[:220]
                if len(" ".join(item["text"].split())) > 220:
                    snippet += "..."
                source_entry["snippet"] = snippet
                unique_sources.append(source_entry)

        logger.info(f"Retrieved {len(unique_documents)} unique chunks via MMR.")
        context = "\n\n--------------------\n\n".join(unique_documents)
        return RetrievalResult(context=context, sources=unique_sources)

    def _select_mmr(
        self,
        query_embedding: list[float],
        candidates: list[dict],
        top_k: int,
        lambda_mult: float,
        min_score: float,
    ) -> list[dict]:
        has_embeddings = all(item["embedding"] is not None for item in candidates)
        if not has_embeddings:
            return candidates[:top_k]

        query_vec = np.asarray(query_embedding, dtype=np.float32)
        scored = []
        for item in candidates:
            doc_vec = np.asarray(item["embedding"], dtype=np.float32)
            score = _cosine_similarity(query_vec, doc_vec)
            if score >= min_score:
                scored.append({**item, "vec": doc_vec, "score": score})

        if not scored:
            logger.info("No chunks exceeded minimum relevance threshold.")
            return []

        selected: list[dict] = []
        remaining = list(scored)

        while remaining and len(selected) < top_k:
            if not selected:
                best = max(remaining, key=lambda x: x["score"])
            else:
                best = max(
                    remaining,
                    key=lambda candidate: (
                        lambda_mult * candidate["score"]
                        - (1.0 - lambda_mult)
                        * max(
                            _cosine_similarity(candidate["vec"], picked["vec"])
                            for picked in selected
                        )
                    ),
                )
            selected.append(best)
            remaining.remove(best)

        return selected
