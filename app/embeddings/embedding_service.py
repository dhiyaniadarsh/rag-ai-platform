import ollama

from app.core.config import settings
from app.core.exceptions import EmbeddingGenerationException
from app.core.logger import logger
from app.models import Chunk, EmbeddedChunk


class EmbeddingService:
    """Generates single and batched vector embeddings via Ollama."""

    def __init__(self):
        self.model = settings.EMBEDDING_MODEL

    def generate_embedding(self, text: str) -> list[float]:
        logger.info("Generating embedding...")
        try:
            response = ollama.embed(model=self.model, input=text)
            embeddings = response.get("embeddings") or []
            if not embeddings:
                raise EmbeddingGenerationException("Ollama returned an empty embedding response.")
            logger.info("Embedding generated successfully")
            return embeddings[0]
        except EmbeddingGenerationException:
            raise
        except Exception as exc:
            raise EmbeddingGenerationException(
                f"Failed to generate query embedding with model '{self.model}': {exc}"
            ) from exc

    def generate_embeddings(self, chunks: list[Chunk]) -> list[EmbeddedChunk]:
        if not chunks:
            return []

        embedded_chunks: list[EmbeddedChunk] = []
        total = len(chunks)
        batch_size = max(1, settings.EMBEDDING_BATCH_SIZE)

        logger.info(f"Generating embeddings for {total} chunks (batch_size={batch_size})...")

        for start in range(0, total, batch_size):
            batch = chunks[start : start + batch_size]
            inputs = [chunk.text for chunk in batch]

            try:
                response = ollama.embed(model=self.model, input=inputs)
                vectors = response.get("embeddings") or []
            except Exception as exc:
                raise EmbeddingGenerationException(
                    f"Failed to generate batch embeddings with model '{self.model}': {exc}"
                ) from exc

            # Fallback if a mock/provider returns one embedding per call
            if len(vectors) != len(batch):
                vectors = [self.generate_embedding(chunk.text) for chunk in batch]

            for chunk, embedding in zip(batch, vectors):
                embedded_chunks.append(
                    EmbeddedChunk(
                        text=chunk.text,
                        embedding=embedding,
                        source=chunk.source,
                        chunk_index=chunk.chunk_index,
                        page=chunk.page,
                        section=getattr(chunk, "section", None),
                        file_type=getattr(chunk, "file_type", None),
                        page_start=getattr(chunk, "page_start", chunk.page),
                        page_end=getattr(chunk, "page_end", chunk.page),
                    )
                )

            logger.info(f"Chunks {start + 1}-{min(start + len(batch), total)}/{total} completed")

        logger.info("All embeddings generated successfully")
        return embedded_chunks
