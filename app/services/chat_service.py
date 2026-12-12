import asyncio
from collections.abc import AsyncIterator, Iterator
import time
import unicodedata

from app.core.config import settings
from app.core.logger import logger
from app.models import ChatResult, RetrievalResult
from app.repositories.chat_repository import ChatRepository
from app.services.llm_service import LLMService
from app.services.prompt_service import PromptService
from app.services.retrieval_service import RetrievalService

NO_ANSWER_RESPONSE = "I couldn't find this information in the manual."

SMALLTALK_PHRASES = {
    "greeting": frozenset({
        "hi", "hii", "hello", "hey", "namaste", "namaskar", "good morning",
        "good afternoon", "good evening", "hello ji",
    }),
    "thanks": frozenset({"thanks", "thank you", "dhanyavad", "shukriya"}),
    "goodbye": frozenset({"bye", "goodbye", "see you"}),
    "help": frozenset({
        "help", "what can you do", "who are you", "kya kar sakte ho",
        "aap kya kar sakte hain",
    }),
}

SMALLTALK_REPLIES = {
    "greeting": (
        "Hello! I can answer questions about the Samarth eGov manuals, such as result processing, "
        "exam centers, grading setup, the student portal and importing students. What would you like to know?"
    ),
    "help": (
        "Hello! I can answer questions about the Samarth eGov manuals, such as result processing, "
        "exam centers, grading setup, the student portal and importing students. What would you like to know?"
    ),
    "thanks": "You're welcome! Ask me anything else about the manuals.",
    "goodbye": "Goodbye! Come back any time you have a question about the manuals.",
}


class ChatService:
    """Orchestrates grounded retrieval, conversation memory, and LLM generation."""

    def __init__(
        self,
        chat_repository: ChatRepository | None = None,
        retrieval_service: RetrievalService | None = None,
    ):
        self.retrieval_service = retrieval_service or RetrievalService()
        self.prompt_service = PromptService()
        self.llm_service = LLMService()
        self.chat_repository = chat_repository or ChatRepository()

    @staticmethod
    def _smalltalk_kind(message: str) -> str | None:
        normalized = "".join(
            " " if unicodedata.category(char).startswith("P") else char
            for char in str(message or "").casefold().strip()
        )
        normalized = " ".join(normalized.split())
        if not normalized or len(normalized.split()) > 6:
            return None
        return next(
            (kind for kind, phrases in SMALLTALK_PHRASES.items() if normalized in phrases),
            None,
        )

    def _smalltalk_chat_result(
        self,
        conversation_id: str | None,
        kind: str,
        started: float,
    ) -> ChatResult:
        answer = SMALLTALK_REPLIES[kind]
        latency_ms = int((time.perf_counter() - started) * 1000)
        message_id = self._save_assistant_message(conversation_id, answer, [], latency_ms)
        return ChatResult(
            answer=answer,
            sources=[],
            conversation_id=conversation_id,
            message_id=message_id,
            model=settings.LLM_MODEL,
            latency_ms=latency_ms,
        )

    async def _smalltalk_chat_result_async(
        self,
        conversation_id: str | None,
        kind: str,
        started: float,
    ) -> ChatResult:
        answer = SMALLTALK_REPLIES[kind]
        latency_ms = int((time.perf_counter() - started) * 1000)
        message_id = await asyncio.to_thread(
            self._save_assistant_message, conversation_id, answer, [], latency_ms
        )
        return ChatResult(
            answer=answer,
            sources=[],
            conversation_id=conversation_id,
            message_id=message_id,
            model=settings.LLM_MODEL,
            latency_ms=latency_ms,
        )

    def _build_retrieval_query(self, question: str, history: list[dict]) -> str:
        if not history:
            return question
        recent_user = [
            item["content"] for item in history if item.get("role") == "user" and item.get("content")
        ]
        if not recent_user:
            return question
        return f"{recent_user[-1]}\n{question}"

    def _retrieve_with_history_fallback_sync(
        self,
        question: str,
        history: list[dict],
    ) -> RetrievalResult:
        result = self.retrieval_service.retrieve_context(question)
        if result.context.strip() or not history:
            return result

        combined_query = self._build_retrieval_query(question, history)
        if combined_query == question:
            return result
        return self.retrieval_service.retrieve_context(combined_query)

    async def _retrieve_with_history_fallback(
        self,
        question: str,
        history: list[dict],
    ) -> RetrievalResult:
        result = await self._retrieve_async(question)
        if result.context.strip() or not history:
            return result

        combined_query = self._build_retrieval_query(question, history)
        if combined_query == question:
            return result
        return await self._retrieve_async(combined_query)

    @staticmethod
    def _is_no_answer(answer: str) -> bool:
        normalized = " ".join((answer or "").casefold().split())
        refusal = " ".join(NO_ANSWER_RESPONSE.casefold().rstrip(".").split())
        trimmed = normalized.rstrip(" .!?")
        if trimmed == refusal:
            return True
        return len(normalized.split()) <= 25 and refusal in normalized

    @classmethod
    def _sources_for_answer(cls, answer: str, sources: list[dict]) -> list[dict]:
        return [] if cls._is_no_answer(answer) else sources

    async def _retrieve_async(self, query: str) -> RetrievalResult:
        if hasattr(self.retrieval_service, "aretrieve_context"):
            return await self.retrieval_service.aretrieve_context(query)
        return await asyncio.to_thread(self.retrieval_service.retrieve_context, query)

    async def _generate_async(self, prompt: str) -> str:
        if hasattr(self.llm_service, "agenerate_response"):
            return await self.llm_service.agenerate_response(prompt)
        return await asyncio.to_thread(self.llm_service.generate_response, prompt)

    async def _stream_async(self, prompt: str) -> AsyncIterator[str]:
        if hasattr(self.llm_service, "astream_response"):
            async for token in self.llm_service.astream_response(prompt):
                yield token
            return
        for token in self.llm_service.stream_response(prompt):
            yield token
            await asyncio.sleep(0)

    def _prepare_sync_chat_state(
        self,
        question: str,
        conversation_id: str | None,
    ) -> tuple[str | None, list[dict], str | None]:
        chat_repo = getattr(self, "chat_repository", None)
        if chat_repo is None:
            return conversation_id, [], None
        conversation = chat_repo.ensure_conversation(conversation_id, question)
        resolved_id = conversation["id"]
        history = chat_repo.get_recent_messages(
            resolved_id,
            limit_messages=settings.MEMORY_WINDOW_TURNS * 2,
        )
        user_msg = chat_repo.add_message(
            conversation_id=resolved_id,
            role="user",
            content=question,
        )
        return resolved_id, history, user_msg["id"]

    def _save_assistant_message(
        self,
        conversation_id: str | None,
        answer: str,
        sources: list[dict],
        latency_ms: int,
    ) -> str | None:
        chat_repo = getattr(self, "chat_repository", None)
        if chat_repo is None or conversation_id is None:
            return None
        saved = chat_repo.add_message(
            conversation_id=conversation_id,
            role="assistant",
            content=answer,
            sources=sources,
            model=settings.LLM_MODEL,
            latency_ms=latency_ms,
        )
        return saved["id"]

    async def aask(
        self,
        question: str,
        conversation_id: str | None = None,
    ) -> ChatResult:
        started = time.perf_counter()
        logger.info("Starting async chat pipeline...")

        resolved_conversation_id, history, _ = await asyncio.to_thread(
            self._prepare_sync_chat_state,
            question,
            conversation_id,
        )

        smalltalk_kind = self._smalltalk_kind(question)
        if smalltalk_kind:
            return await self._smalltalk_chat_result_async(
                resolved_conversation_id, smalltalk_kind, started
            )

        retrieval_result = await self._retrieve_with_history_fallback(question, history)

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
            answer = await self._generate_async(prompt)
            sources = retrieval_result.sources

        sources = self._sources_for_answer(answer, sources)

        latency_ms = int((time.perf_counter() - started) * 1000)
        message_id = await asyncio.to_thread(
            self._save_assistant_message,
            resolved_conversation_id,
            answer,
            sources,
            latency_ms,
        )

        logger.info("Async chat pipeline completed.")
        return ChatResult(
            answer=answer,
            sources=sources,
            conversation_id=resolved_conversation_id,
            message_id=message_id,
            model=settings.LLM_MODEL,
            latency_ms=latency_ms,
        )

    async def astream_ask(
        self,
        question: str,
        conversation_id: str | None = None,
    ) -> AsyncIterator[dict]:
        started = time.perf_counter()
        resolved_conversation_id, history, user_message_id = await asyncio.to_thread(
            self._prepare_sync_chat_state,
            question,
            conversation_id,
        )

        yield {
            "event": "start",
            "data": {
                "conversation_id": resolved_conversation_id,
                "user_message_id": user_message_id,
                "model": settings.LLM_MODEL,
            },
        }

        smalltalk_kind = self._smalltalk_kind(question)
        if smalltalk_kind:
            answer = SMALLTALK_REPLIES[smalltalk_kind]
            yield {"event": "delta", "data": {"text": answer}}
            yield {"event": "sources", "data": {"sources": []}}
            latency_ms = int((time.perf_counter() - started) * 1000)
            message_id = await asyncio.to_thread(
                self._save_assistant_message,
                resolved_conversation_id,
                answer,
                [],
                latency_ms,
            )
            yield {
                "event": "done",
                "data": {
                    "conversation_id": resolved_conversation_id,
                    "message_id": message_id,
                    "answer": answer,
                    "sources": [],
                    "model": settings.LLM_MODEL,
                    "latency_ms": latency_ms,
                    "kind": "smalltalk",
                },
            }
            return

        retrieval_result = await self._retrieve_with_history_fallback(question, history)

        if not retrieval_result.context.strip():
            yield {"event": "sources", "data": {"sources": []}}
            yield {"event": "delta", "data": {"text": NO_ANSWER_RESPONSE}}
            latency_ms = int((time.perf_counter() - started) * 1000)
            message_id = await asyncio.to_thread(
                self._save_assistant_message,
                resolved_conversation_id,
                NO_ANSWER_RESPONSE,
                [],
                latency_ms,
            )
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

        prompt = self._build_prompt_with_optional_history(
            question=question,
            context=retrieval_result.context,
            sources=retrieval_result.sources,
            history=history,
        )

        chunks: list[str] = []
        completed = False
        try:
            async for token in self._stream_async(prompt):
                chunks.append(token)
                yield {"event": "delta", "data": {"text": token}}
            completed = True
        finally:
            full_answer = "".join(chunks).strip()
            sources = self._sources_for_answer(full_answer, retrieval_result.sources)
            if full_answer and resolved_conversation_id is not None:
                latency_ms = int((time.perf_counter() - started) * 1000)
                message_id = await asyncio.to_thread(
                    self._save_assistant_message,
                    resolved_conversation_id,
                    full_answer if completed else f"{full_answer}\n\n_(stopped)_",
                    sources,
                    latency_ms,
                )
                if completed:
                    yield {"event": "sources", "data": {"sources": sources}}
                    yield {
                        "event": "done",
                        "data": {
                            "conversation_id": resolved_conversation_id,
                            "message_id": message_id,
                            "answer": full_answer,
                            "sources": sources,
                            "model": settings.LLM_MODEL,
                            "latency_ms": latency_ms,
                        },
                    }
            elif completed:
                latency_ms = int((time.perf_counter() - started) * 1000)
                yield {"event": "sources", "data": {"sources": sources}}
                yield {
                    "event": "done",
                    "data": {
                        "conversation_id": resolved_conversation_id,
                        "message_id": None,
                        "answer": full_answer,
                        "sources": sources,
                        "model": settings.LLM_MODEL,
                        "latency_ms": latency_ms,
                    },
                }

    def ask(
        self,
        question: str,
        conversation_id: str | None = None,
    ) -> ChatResult:
        started = time.perf_counter()
        logger.info("Starting chat pipeline...")

        resolved_conversation_id, history, _ = self._prepare_sync_chat_state(
            question,
            conversation_id,
        )

        smalltalk_kind = self._smalltalk_kind(question)
        if smalltalk_kind:
            return self._smalltalk_chat_result(resolved_conversation_id, smalltalk_kind, started)

        retrieval_result = self._retrieve_with_history_fallback_sync(question, history)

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

        sources = self._sources_for_answer(answer, sources)

        latency_ms = int((time.perf_counter() - started) * 1000)
        message_id = self._save_assistant_message(
            resolved_conversation_id,
            answer,
            sources,
            latency_ms,
        )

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
        resolved_conversation_id, history, user_message_id = self._prepare_sync_chat_state(
            question,
            conversation_id,
        )

        yield {
            "event": "start",
            "data": {
                "conversation_id": resolved_conversation_id,
                "user_message_id": user_message_id,
                "model": settings.LLM_MODEL,
            },
        }

        smalltalk_kind = self._smalltalk_kind(question)
        if smalltalk_kind:
            answer = SMALLTALK_REPLIES[smalltalk_kind]
            yield {"event": "delta", "data": {"text": answer}}
            yield {"event": "sources", "data": {"sources": []}}
            latency_ms = int((time.perf_counter() - started) * 1000)
            message_id = self._save_assistant_message(
                resolved_conversation_id,
                answer,
                [],
                latency_ms,
            )
            yield {
                "event": "done",
                "data": {
                    "conversation_id": resolved_conversation_id,
                    "message_id": message_id,
                    "answer": answer,
                    "sources": [],
                    "model": settings.LLM_MODEL,
                    "latency_ms": latency_ms,
                    "kind": "smalltalk",
                },
            }
            return

        retrieval_result = self._retrieve_with_history_fallback_sync(question, history)

        if not retrieval_result.context.strip():
            yield {"event": "sources", "data": {"sources": []}}
            yield {"event": "delta", "data": {"text": NO_ANSWER_RESPONSE}}
            latency_ms = int((time.perf_counter() - started) * 1000)
            message_id = self._save_assistant_message(
                resolved_conversation_id,
                NO_ANSWER_RESPONSE,
                [],
                latency_ms,
            )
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
            sources = self._sources_for_answer(full_answer, retrieval_result.sources)
            if full_answer and resolved_conversation_id is not None:
                latency_ms = int((time.perf_counter() - started) * 1000)
                message_id = self._save_assistant_message(
                    resolved_conversation_id,
                    full_answer if completed else f"{full_answer}\n\n_(stopped)_",
                    sources,
                    latency_ms,
                )
                if completed:
                    yield {"event": "sources", "data": {"sources": sources}}
                    yield {
                        "event": "done",
                        "data": {
                            "conversation_id": resolved_conversation_id,
                            "message_id": message_id,
                            "answer": full_answer,
                            "sources": sources,
                            "model": settings.LLM_MODEL,
                            "latency_ms": latency_ms,
                        },
                    }
            elif completed:
                latency_ms = int((time.perf_counter() - started) * 1000)
                yield {"event": "sources", "data": {"sources": sources}}
                yield {
                    "event": "done",
                    "data": {
                        "conversation_id": resolved_conversation_id,
                        "message_id": None,
                        "answer": full_answer,
                        "sources": sources,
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
            return self.prompt_service.build_prompt(
                question=question,
                context=context,
                sources=sources,
            )
