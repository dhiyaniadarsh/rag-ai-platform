import asyncio
from collections.abc import AsyncIterator, Iterator
import httpx
import ollama

from app.core.config import settings
from app.core.exceptions import LLMException
from app.core.logger import logger


class LLMService:
    """Generates synchronous and streamed responses via Ollama AsyncClient."""

    def __init__(self):
        self.model = settings.LLM_MODEL

    def _create_client(self) -> ollama.AsyncClient:
        return ollama.AsyncClient(
            host=settings.OLLAMA_BASE_URL,
            timeout=settings.OLLAMA_TIMEOUT_SECONDS,
        )

    async def agenerate_response(self, prompt: str) -> str:
        logger.info(f"Generating response using {self.model}...")
        client = self._create_client()
        try:
            response = await client.chat(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                keep_alive=settings.OLLAMA_KEEP_ALIVE,
            )
        except (httpx.TimeoutException, asyncio.TimeoutError, TimeoutError) as exc:
            raise LLMException(
                f"LLM generation timed out after {settings.OLLAMA_TIMEOUT_SECONDS}s for '{self.model}'."
            ) from exc
        except Exception as exc:
            raise LLMException(
                f"LLM generation failed for model '{self.model}': {exc}"
            ) from exc

        logger.info("LLM response generated successfully.")
        return response["message"]["content"]

    async def astream_response(self, prompt: str) -> AsyncIterator[str]:
        logger.info(f"Streaming response using {self.model}...")
        client = self._create_client()
        try:
            stream = await client.chat(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                stream=True,
                keep_alive=settings.OLLAMA_KEEP_ALIVE,
            )
            async for chunk in stream:
                content = (chunk.get("message") or {}).get("content", "")
                if content:
                    yield content
        except (httpx.TimeoutException, asyncio.TimeoutError, TimeoutError) as exc:
            raise LLMException(
                f"LLM streaming timed out after {settings.OLLAMA_TIMEOUT_SECONDS}s for '{self.model}'."
            ) from exc
        except Exception as exc:
            raise LLMException(
                f"LLM streaming failed for model '{self.model}': {exc}"
            ) from exc

    def generate_response(self, prompt: str) -> str:
        return asyncio.run(self.agenerate_response(prompt))

    def stream_response(self, prompt: str) -> Iterator[str]:
        async def _collect() -> list[str]:
            return [token async for token in self.astream_response(prompt)]

        yield from asyncio.run(_collect())
