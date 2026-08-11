from app.models import ChatResult

from app.services.retrieval_service import RetrievalService
from app.services.prompt_service import PromptService
from app.services.llm_service import LLMService

from app.core.logger import logger


class ChatService:

    def __init__(self):

        self.retrieval_service = RetrievalService()

        self.prompt_service = PromptService()

        self.llm_service = LLMService()

    def ask(
        self,
        question: str
    ) -> ChatResult:

        logger.info("Starting chat pipeline...")

        # -----------------------------------
        # Step 1: Retrieve context + sources
        # -----------------------------------

        retrieval_result = (
            self.retrieval_service.retrieve_context(
                question
            )
        )

        # -----------------------------------
        # Step 2: Build prompt
        # -----------------------------------

        prompt = self.prompt_service.build_prompt(
            question=question,
            context=retrieval_result.context,
            sources=retrieval_result.sources
        )

        # -----------------------------------
        # Step 3: Generate answer
        # -----------------------------------

        answer = self.llm_service.generate_response(
            prompt
        )

        # -----------------------------------
        # Step 4: Return answer + sources
        # -----------------------------------

        logger.info(
            "Chat pipeline completed."
        )

        return ChatResult(
            answer=answer,
            sources=retrieval_result.sources
        )