import asyncio
import httpx
import ollama

from app.core.config import settings
from app.core.exceptions import EmbeddingGenerationException
from app.core.logger import logger
from app.models import Chunk, EmbeddedChunk


class EmbeddingService:
    """Generates single and batched vector embeddings via Ollama AsyncClient."""

    def __init__(self):
        self.model = settings.EMBEDDING_MODEL

    def _create_client(self) -> ollama.AsyncClient:
        return ollama.AsyncClient(
            host=settings.OLLAMA_BASE_URL,
            timeout=settings.OLLAMA_EMBED_TIMEOUT_SECONDS,
        )

    async def agenerate_embedding(self, text: str) -> list[float]:
        logger.info("Generating embedding...")
        client = self._create_client()
        try:
            response = await client.embed(
                model=self.model, input=text, keep_alive=settings.OLLAMA_KEEP_ALIVE
            )
            embeddings = response.get("embeddings") or []
            if not embeddings:
                raise EmbeddingGenerationException("Ollama returned an empty embedding response.")
            logger.info("Embedding generated successfully")
            return embeddings[0]
        except EmbeddingGenerationException:
            raise
        except (httpx.TimeoutException, asyncio.TimeoutError, TimeoutError) as exc:
            raise EmbeddingGenerationException(
                f"Embedding request timed out after {settings.OLLAMA_EMBED_TIMEOUT_SECONDS}s for '{self.model}'."
            ) from exc
        except Exception as exc:
            raise EmbeddingGenerationException(
                f"Failed to generate query embedding with model '{self.model}': {exc}"
            ) from exc

    async def agenerate_embeddings(self, chunks: list[Chunk]) -> list[EmbeddedChunk]:
        if not chunks:
            return []

        embedded_chunks: list[EmbeddedChunk] = []
        total = len(chunks)
        batch_size = max(1, settings.EMBEDDING_BATCH_SIZE)
        client = self._create_client()

        logger.info(f"Generating embeddings for {total} chunks (batch_size={batch_size})...")

        for start in range(0, total, batch_size):
            batch = chunks[start : start + batch_size]
            inputs = [chunk.text for chunk in batch]

            try:
                response = await client.embed(
                    model=self.model, input=inputs, keep_alive=settings.OLLAMA_KEEP_ALIVE
                )
                vectors = response.get("embeddings") or []
            except (httpx.TimeoutException, asyncio.TimeoutError, TimeoutError) as exc:
                raise EmbeddingGenerationException(
                    f"Batch embedding timed out after {settings.OLLAMA_EMBED_TIMEOUT_SECONDS}s for '{self.model}'."
                ) from exc
            except Exception as exc:
                raise EmbeddingGenerationException(
                    f"Failed to generate batch embeddings with model '{self.model}': {exc}"
                ) from exc

            if len(vectors) != len(batch):
                vectors = [await self.agenerate_embedding(chunk.text) for chunk in batch]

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

    def generate_embedding(self, text: str) -> list[float]:
        return asyncio.run(self.agenerate_embedding(text))

    def generate_embeddings(self, chunks: list[Chunk]) -> list[EmbeddedChunk]:
        return asyncio.run(self.agenerate_embeddings(chunks))
