from collections.abc import Iterator
import ollama

from app.core.config import settings
from app.core.exceptions import LLMException
from app.core.logger import logger


class LLMService:
    """Generates synchronous and streamed responses via Ollama."""

    def __init__(self):
        self.model = settings.LLM_MODEL

    def generate_response(self, prompt: str) -> str:
        logger.info(f"Generating response using {self.model}...")
        try:
            response = ollama.chat(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
            )
        except Exception as exc:
            raise LLMException(
                f"LLM generation failed for model '{self.model}': {exc}"
            ) from exc

        logger.info("LLM response generated successfully.")
        return response["message"]["content"]

    def stream_response(self, prompt: str) -> Iterator[str]:
        logger.info(f"Streaming response using {self.model}...")
        try:
            stream = ollama.chat(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                stream=True,
            )
            for chunk in stream:
                content = (chunk.get("message") or {}).get("content", "")
                if content:
                    yield content
        except Exception as exc:
            raise LLMException(
                f"LLM streaming failed for model '{self.model}': {exc}"
            ) from exc
