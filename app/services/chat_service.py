from collections.abc import Iterator
import time

from app.core.config import settings
from app.core.logger import logger
from app.models import ChatResult
from app.repositories.chat_repository import ChatRepository
from app.services.llm_service import LLMService
from app.services.prompt_service import PromptService
from app.services.retrieval_service import RetrievalService

NO_ANSWER_RESPONSE = "I couldn't find this information in the manual."


class ChatService:
    """Orchestrates grounded retrieval, conversation memory, and LLM generation."""

    def __init__(self, chat_repository: ChatRepository | None = None):
        self.retrieval_service = RetrievalService()
        self.prompt_service = PromptService()
        self.llm_service = LLMService()
        self.chat_repository = chat_repository or ChatRepository()

    def _build_retrieval_query(self, question: str, history: list[dict]) -> str:
        if not history:
            return question
        # Append recent user question for short follow-up resolution without diluting keywords
        recent_user = [
            item["content"] for item in history if item.get("role") == "user" and item.get("content")
        ]
        if not recent_user or len(question.split()) > 10:
            return question
        return f"{recent_user[-1]}\n{question}"

    def ask(
        self,
        question: str,
        conversation_id: str | None = None,
    ) -> ChatResult:
        started = time.perf_counter()
        logger.info("Starting chat pipeline...")

        chat_repo = getattr(self, "chat_repository", None)
        resolved_conversation_id = conversation_id
        history: list[dict] = []

        if chat_repo is not None:
            conversation = chat_repo.ensure_conversation(conversation_id, question)
            resolved_conversation_id = conversation["id"]
            history = chat_repo.get_recent_messages(
                resolved_conversation_id,
                limit_messages=settings.MEMORY_WINDOW_TURNS * 2,
            )
            chat_repo.add_message(
                conversation_id=resolved_conversation_id,
                role="user",
                content=question,
            )

        retrieval_query = self._build_retrieval_query(question, history)
        retrieval_result = self.retrieval_service.retrieve_context(retrieval_query)

        if not retrieval_result.context.strip():
            answer = NO_ANSWER_RESPONSE
            sources: list[dict] = []
        else:
            prompt = self._build_prompt_with_optional_history(
                question=question,
                context=retrieval_result.context,
                sources=retrieval_result.sources,
                history=history,
            )
            answer = self.llm_service.generate_response(prompt)
            sources = retrieval_result.sources

        latency_ms = int((time.perf_counter() - started) * 1000)
        message_id = None
        if chat_repo is not None and resolved_conversation_id is not None:
            saved = chat_repo.add_message(
                conversation_id=resolved_conversation_id,
                role="assistant",
                content=answer,
                sources=sources,
                model=settings.LLM_MODEL,
                latency_ms=latency_ms,
            )
            message_id = saved["id"]

        logger.info("Chat pipeline completed.")
        return ChatResult(
            answer=answer,
            sources=sources,
            conversation_id=resolved_conversation_id,
            message_id=message_id,
            model=settings.LLM_MODEL,
            latency_ms=latency_ms,
        )

    def stream_ask(
        self,
        question: str,
        conversation_id: str | None = None,
    ) -> Iterator[dict]:
        started = time.perf_counter()
        chat_repo = getattr(self, "chat_repository", None)
        resolved_conversation_id = conversation_id
        history: list[dict] = []
        user_message_id = None

        if chat_repo is not None:
            conversation = chat_repo.ensure_conversation(conversation_id, question)
            resolved_conversation_id = conversation["id"]
            history = chat_repo.get_recent_messages(
                resolved_conversation_id,
                limit_messages=settings.MEMORY_WINDOW_TURNS * 2,
            )
            user_msg = chat_repo.add_message(
                conversation_id=resolved_conversation_id,
                role="user",
                content=question,
            )
            user_message_id = user_msg["id"]

        yield {
            "event": "start",
            "data": {
                "conversation_id": resolved_conversation_id,
                "user_message_id": user_message_id,
                "model": settings.LLM_MODEL,
            },
        }

        retrieval_query = self._build_retrieval_query(question, history)
        retrieval_result = self.retrieval_service.retrieve_context(retrieval_query)

        if not retrieval_result.context.strip():
            yield {"event": "sources", "data": {"sources": []}}
            yield {"event": "delta", "data": {"text": NO_ANSWER_RESPONSE}}
            latency_ms = int((time.perf_counter() - started) * 1000)
            message_id = None
            if chat_repo is not None and resolved_conversation_id is not None:
                saved = chat_repo.add_message(
                    conversation_id=resolved_conversation_id,
                    role="assistant",
                    content=NO_ANSWER_RESPONSE,
                    sources=[],
                    model=settings.LLM_MODEL,
                    latency_ms=latency_ms,
                )
                message_id = saved["id"]
            yield {
                "event": "done",
                "data": {
                    "conversation_id": resolved_conversation_id,
                    "message_id": message_id,
                    "answer": NO_ANSWER_RESPONSE,
                    "sources": [],
                    "model": settings.LLM_MODEL,
                    "latency_ms": latency_ms,
                },
            }
            return

        yield {"event": "sources", "data": {"sources": retrieval_result.sources}}
        prompt = self._build_prompt_with_optional_history(
            question=question,
            context=retrieval_result.context,
            sources=retrieval_result.sources,
            history=history,
        )

        chunks: list[str] = []
        completed = False
        try:
            for token in self.llm_service.stream_response(prompt):
                chunks.append(token)
                yield {"event": "delta", "data": {"text": token}}
            completed = True
        finally:
            full_answer = "".join(chunks).strip()
            if full_answer and chat_repo is not None and resolved_conversation_id is not None:
                latency_ms = int((time.perf_counter() - started) * 1000)
                saved = chat_repo.add_message(
                    conversation_id=resolved_conversation_id,
                    role="assistant",
                    content=full_answer if completed else f"{full_answer}\n\n_(stopped)_",
                    sources=retrieval_result.sources,
                    model=settings.LLM_MODEL,
                    latency_ms=latency_ms,
                )
                if completed:
                    yield {
                        "event": "done",
                        "data": {
                            "conversation_id": resolved_conversation_id,
                            "message_id": saved["id"],
                            "answer": full_answer,
                            "sources": retrieval_result.sources,
                            "model": settings.LLM_MODEL,
                            "latency_ms": latency_ms,
                        },
                    }
            elif completed:
                latency_ms = int((time.perf_counter() - started) * 1000)
                yield {
                    "event": "done",
                    "data": {
                        "conversation_id": resolved_conversation_id,
                        "message_id": None,
                        "answer": full_answer,
                        "sources": retrieval_result.sources,
                        "model": settings.LLM_MODEL,
                        "latency_ms": latency_ms,
                    },
                }

    def _build_prompt_with_optional_history(
        self,
        question: str,
        context: str,
        sources: list[dict],
        history: list[dict],
    ) -> str:
        try:
            return self.prompt_service.build_prompt(
                question=question,
                context=context,
                sources=sources,
                history=history,
            )
        except TypeError:
            # Preserves compatibility with simplified PromptService test doubles
            return self.prompt_service.build_prompt(
                question=question,
                context=context,
                sources=sources,
            )
