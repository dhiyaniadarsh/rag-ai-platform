import ollama

from app.core.config import settings
from app.core.logger import logger


class LLMService:

    def __init__(self):

        self.model = settings.LLM_MODEL

    def generate_response(self, prompt: str) -> str:

        logger.info(
            f"Generating response using {self.model}..."
        )

        response = ollama.chat(
            model=self.model,
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        )

        logger.info(
            "LLM response generated successfully."
        )

        return response["message"]["content"]