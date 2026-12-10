import asyncio
import numpy as np

from app.core.config import settings
from app.core.logger import logger
from app.embeddings.embedding_service import EmbeddingService
from app.models import RetrievalResult
from app.repositories.chroma_repository import ChromaRepository


class RetrievalService:
    """Retrieves diverse, relevance-filtered context chunks using MMR."""

    def __init__(self, repository: ChromaRepository | None = None):
        self.embedding_service = EmbeddingService()
        self.repository = repository or ChromaRepository()

    def retrieve_context(
        self,
        question: str,
        top_k: int | None = None,
        fetch_k: int | None = None,
        lambda_mult: float | None = None,
        min_score: float | None = None,
    ) -> RetrievalResult:
        resolved_top_k, resolved_fetch_k, resolved_lambda, resolved_min_score = (
            self._resolve_params(top_k, fetch_k, lambda_mult, min_score)
        )

        logger.info("Generating query embedding...")
        query_embedding = self.embedding_service.generate_embedding(question)

        logger.info("Searching similar chunks...")
        results = self.repository.similarity_search(
            query_embedding=query_embedding,
            top_k=resolved_top_k,
            fetch_k=resolved_fetch_k,
        )

        return self._finalize_results(
            query_embedding=query_embedding,
            results=results,
            top_k=resolved_top_k,
            lambda_mult=resolved_lambda,
            min_score=resolved_min_score,
        )

    async def aretrieve_context(
        self,
        question: str,
        top_k: int | None = None,
        fetch_k: int | None = None,
        lambda_mult: float | None = None,
        min_score: float | None = None,
    ) -> RetrievalResult:
        resolved_top_k, resolved_fetch_k, resolved_lambda, resolved_min_score = (
            self._resolve_params(top_k, fetch_k, lambda_mult, min_score)
        )

        logger.info("Generating query embedding...")
        if hasattr(self.embedding_service, "agenerate_embedding"):
            query_embedding = await self.embedding_service.agenerate_embedding(question)
        else:
            query_embedding = await asyncio.to_thread(
                self.embedding_service.generate_embedding,
                question,
            )

        logger.info("Searching similar chunks...")
        results = await asyncio.to_thread(
            self.repository.similarity_search,
            query_embedding=query_embedding,
            top_k=resolved_top_k,
            fetch_k=resolved_fetch_k,
        )

        return await asyncio.to_thread(
            self._finalize_results,
            query_embedding,
            results,
            resolved_top_k,
            resolved_lambda,
            resolved_min_score,
        )

    def _resolve_params(
        self,
        top_k: int | None,
        fetch_k: int | None,
        lambda_mult: float | None,
        min_score: float | None,
    ) -> tuple[int, int, float, float]:
        resolved_top_k = top_k if top_k is not None else settings.TOP_K
        resolved_fetch_k = fetch_k if fetch_k is not None else max(resolved_top_k, settings.FETCH_K)
        resolved_lambda = lambda_mult if lambda_mult is not None else settings.MMR_LAMBDA
        resolved_min_score = min_score if min_score is not None else settings.MIN_RELEVANCE_SCORE
        return resolved_top_k, resolved_fetch_k, resolved_lambda, resolved_min_score

    def _finalize_results(
        self,
        query_embedding: list[float],
        results: dict,
        top_k: int,
        lambda_mult: float,
        min_score: float,
    ) -> RetrievalResult:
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
            top_k=top_k,
            lambda_mult=lambda_mult,
            min_score=min_score,
        )
        selected = self._apply_score_margin(selected)

        unique_documents = [item["text"] for item in selected]
        unique_sources = []
        for item in selected:
            metadata = item["metadata"]
            if metadata:
                source_entry = dict(metadata)
                if str(source_entry.get("file_type") or "").lower() == "docx":
                    for key in ("page", "page_start", "page_end"):
                        source_entry.pop(key, None)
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

    @staticmethod
    def _apply_score_margin(selected: list[dict]) -> list[dict]:
        margin = settings.CONTEXT_SCORE_MARGIN
        if margin <= 0.0 or not selected or any(item.get("score") is None for item in selected):
            return selected

        max_score = max(item["score"] for item in selected)
        cutoff = max_score - margin
        return [item for item in selected if item["score"] >= cutoff]

    def _select_mmr(
        self,
        query_embedding: list[float],
        candidates: list[dict],
        top_k: int,
        lambda_mult: float,
        min_score: float,
    ) -> list[dict]:
        if not candidates or top_k <= 0:
            return []

        has_embeddings = all(item["embedding"] is not None for item in candidates)
        if not has_embeddings:
            return candidates[:top_k]

        query_vec = np.asarray(query_embedding, dtype=np.float64)
        q_norm = np.linalg.norm(query_vec)
        if q_norm > 0.0:
            query_vec = query_vec / q_norm
        else:
            query_vec = np.zeros_like(query_vec)

        mat = np.asarray([item["embedding"] for item in candidates], dtype=np.float64)
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        safe_norms = np.where(norms == 0.0, 1.0, norms)
        norm_mat = np.where(norms == 0.0, 0.0, mat / safe_norms)

        relevances = norm_mat @ query_vec
        keep_indices = np.flatnonzero(relevances >= min_score)
        if keep_indices.size == 0:
            logger.info("No chunks exceeded minimum relevance threshold.")
            return []

        kept_mat = norm_mat[keep_indices]
        kept_rel = relevances[keep_indices]
        pairwise_sim = kept_mat @ kept_mat.T

        count = min(top_k, len(keep_indices))
        selected_positions: list[int] = []
        selected_mask = np.zeros(len(keep_indices), dtype=bool)

        first_pos = int(np.argmax(kept_rel))
        selected_positions.append(first_pos)
        selected_mask[first_pos] = True
        max_sim_to_selected = pairwise_sim[:, first_pos].copy()

        while len(selected_positions) < count:
            mmr_scores = lambda_mult * kept_rel - (1.0 - lambda_mult) * max_sim_to_selected
            mmr_scores = np.where(selected_mask, -np.inf, mmr_scores)
            best_pos = int(np.argmax(mmr_scores))
            selected_positions.append(best_pos)
            selected_mask[best_pos] = True
            max_sim_to_selected = np.maximum(max_sim_to_selected, pairwise_sim[:, best_pos])

        return [
            {
                **candidates[int(keep_indices[pos])],
                "score": float(kept_rel[pos]),
            }
            for pos in selected_positions
        ]
