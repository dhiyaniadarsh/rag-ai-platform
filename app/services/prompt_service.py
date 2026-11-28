from app.core.config import settings
from app.core.logger import logger
from app.prompts.default_prompt import DEFAULT_PROMPT


class PromptService:
    """Formats grounded RAG prompts with conversation memory and source metadata."""

    def build_prompt(
        self,
        question: str,
        context: str,
        sources: list[dict],
        history: list[dict] | None = None,
    ) -> str:
        logger.info("Building prompt...")

        source_text = self._format_sources(sources)
        history_text = self._format_history(history or [])

        prompt = DEFAULT_PROMPT.format(
            history=history_text,
            context=context,
            sources=source_text,
            question=question,
        )

        logger.info("Prompt generated successfully.")
        return prompt

    def _format_history(self, history: list[dict]) -> str:
        if not history:
            return "No prior conversation history."

        lines: list[str] = []
        total_chars = 0
        budget = max(200, settings.MAX_HISTORY_CHARS)

        # Keep the newest turns within budget
        for turn in reversed(history):
            role = "User" if turn.get("role") == "user" else "Assistant"
            content = " ".join((turn.get("content") or "").split())
            if not content:
                continue
            line = f"{role}: {content}"
            if total_chars + len(line) > budget and lines:
                break
            lines.append(line)
            total_chars += len(line) + 1

        if not lines:
            return "No prior conversation history."

        lines.reverse()
        return "\n".join(lines)

    def _format_sources(self, sources: list[dict]) -> str:
        formatted_sources = []

        for index, source in enumerate(sources, start=1):
            if not source:
                continue

            source_name = source.get("source")
            chunk_index = source.get("chunk_index")
            page = source.get("page")

            if not source_name:
                continue

            if page is not None:
                formatted_sources.append(
                    f"{index}. {source_name} (Chunk {chunk_index}, Page {page})"
                )
            else:
                formatted_sources.append(
                    f"{index}. {source_name} (Chunk {chunk_index})"
                )

        if not formatted_sources:
            return "No source metadata available."

        return "\n".join(formatted_sources)
