from app.services.retrieval_service import RetrievalService
from app.services.prompt_service import PromptService
from app.services.llm_service import LLMService

from app.core.logger import logger


class ChatService:

    def __init__(self):

        self.retrieval_service = RetrievalService()

        self.prompt_service = PromptService()

        self.llm_service = LLMService()

    def ask(self, question: str) -> str:

        logger.info("Starting chat pipeline...")

        # Step 1
        retrieval_result = self.retrieval_service.retrieve_context(
            question
        )

        # Step 2
        prompt = self.prompt_service.build_prompt(
            question,
            retrieval_result.context
        )

        # Step 3
        answer = self.llm_service.generate_response(
            prompt
        )

        logger.info("Chat pipeline completed.")

        return answer
