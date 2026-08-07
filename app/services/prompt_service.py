from app.prompts.default_prompt import DEFAULT_PROMPT

from app.core.logger import logger


class PromptService:

    def build_prompt(
        self,
        question: str,
        context: str
    ) -> str:

        logger.info("Building prompt...")

        prompt = DEFAULT_PROMPT.format(
            context=context,
            question=question
        )

        logger.info("Prompt generated successfully.")

        return prompt