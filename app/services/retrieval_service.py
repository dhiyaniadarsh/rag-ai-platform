import asyncio
import numpy as np

from app.core.config import settings
from app.core.logger import logger
from app.embeddings.embedding_service import EmbeddingService
from app.models import RetrievalResult
from app.repositories.chroma_repository import ChromaRepository
from app.repositories.keyword_index import identifier_tokens, rrf_fuse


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
        if settings.HYBRID_RETRIEVAL_ENABLED:
            results = self._hybrid_search(
                question,
                query_embedding,
                resolved_top_k,
                resolved_fetch_k,
            )
        else:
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
        if settings.HYBRID_RETRIEVAL_ENABLED:
            results = await asyncio.to_thread(
                self._hybrid_search,
                question,
                query_embedding,
                resolved_top_k,
                resolved_fetch_k,
            )
        else:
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

    def _hybrid_search(
        self,
        question: str,
        query_embedding: list[float],
        top_k: int,
        fetch_k: int,
    ) -> dict:
        vector_results = self.repository.similarity_search(
            query_embedding=query_embedding,
            top_k=top_k,
            fetch_k=fetch_k,
        )
        keyword_index = self.repository.keyword_index
        keyword_hits = keyword_index.search(question, k=fetch_k)
        keyword_ids = [chunk_id for chunk_id, _score in keyword_hits]

        identifiers = identifier_tokens(question)
        bypass_hits = (
            keyword_index.search(question, k=fetch_k, tokens=identifiers)
            if identifiers
            else []
        )
        identifier_bypass_ids = {chunk_id for chunk_id, _score in bypass_hits}

        id_groups = vector_results.get("ids") or []
        vector_ids = id_groups[0] if id_groups else []
        fused_scores = rrf_fuse([vector_ids, keyword_ids], k=60)
        ranked_ids = sorted(fused_scores, key=fused_scores.__getitem__, reverse=True)

        documents_group = vector_results.get("documents") or []
        documents = documents_group[0] if documents_group else []
        metadatas_group = vector_results.get("metadatas") or []
        metadatas = metadatas_group[0] if metadatas_group else []
        embeddings_group = vector_results.get("embeddings") or []
        embeddings = embeddings_group[0] if embeddings_group else []

        records = {}
        for index, chunk_id in enumerate(vector_ids):
            if chunk_id is None or index >= len(documents):
                continue
            records[chunk_id] = {
                "document": documents[index],
                "metadata": metadatas[index] if index < len(metadatas) else None,
                "embedding": embeddings[index] if index < len(embeddings) else None,
            }

        missing_ids = [chunk_id for chunk_id in ranked_ids if chunk_id not in records]
        if missing_ids:
            fetched = self.repository.collection.get(
                ids=missing_ids,
                include=["documents", "metadatas", "embeddings"],
            )
            fetched_ids = fetched.get("ids") or []
            fetched_documents = fetched.get("documents") or []
            fetched_metadatas = fetched.get("metadatas") or []
            fetched_embeddings = fetched.get("embeddings")
            if fetched_embeddings is None:
                fetched_embeddings = []
            for index, chunk_id in enumerate(fetched_ids):
                if index >= len(fetched_documents):
                    continue
                records[chunk_id] = {
                    "document": fetched_documents[index],
                    "metadata": fetched_metadatas[index]
                    if index < len(fetched_metadatas)
                    else None,
                    "embedding": fetched_embeddings[index]
                    if index < len(fetched_embeddings)
                    else None,
                }

        ordered_ids = [chunk_id for chunk_id in ranked_ids if chunk_id in records]
        return {
            "ids": [ordered_ids],
            "documents": [[records[chunk_id]["document"] for chunk_id in ordered_ids]],
            "metadatas": [[records[chunk_id]["metadata"] for chunk_id in ordered_ids]],
            "embeddings": [[records[chunk_id]["embedding"] for chunk_id in ordered_ids]],
            "identifier_bypass_ids": identifier_bypass_ids,
        }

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

        ids_groups = results.get("ids") or []
        chunk_ids = ids_groups[0] if ids_groups else []
        identifier_bypass_ids = set(results.get("identifier_bypass_ids") or [])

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
                    "identifier_bypass": index < len(chunk_ids)
                    and chunk_ids[index] in identifier_bypass_ids,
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
        keep_mask = relevances >= min_score
        keep_mask |= np.asarray(
            [bool(item.get("identifier_bypass")) for item in candidates],
            dtype=bool,
        )
        keep_indices = np.flatnonzero(keep_mask)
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
