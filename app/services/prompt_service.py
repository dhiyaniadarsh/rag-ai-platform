from app.prompts.default_prompt import DEFAULT_PROMPT
from app.core.logger import logger


class PromptService:

    def build_prompt(
        self,
        question: str,
        context: str,
        sources: list[dict]
    ) -> str:

        logger.info("Building prompt...")

        source_text = self._format_sources(
            sources
        )

        prompt = DEFAULT_PROMPT.format(
            context=context,
            sources=source_text,
            question=question
        )

        logger.info(
            "Prompt generated successfully."
        )

        return prompt

    def _format_sources(
        self,
        sources: list[dict]
    ) -> str:

        formatted_sources = []

        for index, source in enumerate(
            sources,
            start=1
        ):

            if not source:
                continue

            source_name = source.get(
                "source"
            )

            chunk_index = source.get(
                "chunk_index"
            )

            page = source.get(
                "page"
            )

            if not source_name:
                continue

            if page is not None:

                formatted_sources.append(
                    f"{index}. {source_name} "
                    f"(Chunk {chunk_index}, Page {page})"
                )

            else:

                formatted_sources.append(
                    f"{index}. {source_name} "
                    f"(Chunk {chunk_index})"
                )

        if not formatted_sources:
            return "No source metadata available."

        return "\n".join(
            formatted_sources
        )