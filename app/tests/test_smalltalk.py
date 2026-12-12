import asyncio

import pytest

from app.services.chat_service import ChatService, SMALLTALK_REPLIES


@pytest.mark.parametrize(
    ("phrase", "kind"),
    [
        ("hi", "greeting"),
        ("hii", "greeting"),
        ("hello", "greeting"),
        ("hey", "greeting"),
        ("namaste", "greeting"),
        ("namaskar", "greeting"),
        ("good morning", "greeting"),
        ("good afternoon", "greeting"),
        ("good evening", "greeting"),
        ("hello ji", "greeting"),
        ("thanks", "thanks"),
        ("thank you", "thanks"),
        ("dhanyavad", "thanks"),
        ("shukriya", "thanks"),
        ("bye", "goodbye"),
        ("goodbye", "goodbye"),
        ("see you", "goodbye"),
        ("help", "help"),
        ("what can you do", "help"),
        ("who are you", "help"),
        ("kya kar sakte ho", "help"),
        ("aap kya kar sakte hain", "help"),
    ],
)
def test_smalltalk_phrase_families_match(phrase, kind):
    assert ChatService._smalltalk_kind(f"  {phrase.upper()}!!! ") == kind


@pytest.mark.parametrize(
    "question",
    [
        "hi how do I add a programme",
        "hello, how do I add a programme?",
    ],
)
def test_smalltalk_mixed_manual_questions_do_not_match(question):
    assert ChatService._smalltalk_kind(question) is None


class _ForbiddenRetrieval:
    calls = 0

    def retrieve_context(self, _question):
        self.calls += 1
        raise AssertionError("small talk must not retrieve")

    async def aretrieve_context(self, _question):
        self.calls += 1
        raise AssertionError("small talk must not retrieve")


class _ForbiddenLLM:
    calls = 0

    def generate_response(self, _prompt):
        self.calls += 1
        raise AssertionError("small talk must not call the LLM")

    async def agenerate_response(self, _prompt):
        self.calls += 1
        raise AssertionError("small talk must not call the LLM")

    def stream_response(self, _prompt):
        self.calls += 1
        raise AssertionError("small talk must not call the LLM")

    async def astream_response(self, _prompt):
        self.calls += 1
        raise AssertionError("small talk must not call the LLM")


def _smalltalk_service():
    service = ChatService.__new__(ChatService)
    service.retrieval_service = _ForbiddenRetrieval()
    service.llm_service = _ForbiddenLLM()
    service.chat_repository = None
    service._prepare_sync_chat_state = lambda _question, conversation_id: (
        conversation_id or "conversation-1",
        [],
        "user-message-1",
    )
    saved = []
    service._save_assistant_message = lambda conversation_id, answer, sources, latency_ms: (
        saved.append((conversation_id, answer, sources, latency_ms)) or "assistant-message-1"
    )
    return service, saved


@pytest.mark.parametrize("method", ["ask", "aask", "stream_ask", "astream_ask"])
@pytest.mark.parametrize("phrase,kind", [("hello!", "greeting"), ("shukriya.", "thanks"), ("bye!", "goodbye"), ("help?", "help")])
def test_all_chat_paths_short_circuit_smalltalk_without_retrieval_or_llm(method, phrase, kind):
    service, saved = _smalltalk_service()

    if method == "ask":
        result = service.ask(phrase)
        assert result.answer == SMALLTALK_REPLIES[kind]
        assert result.sources == []
    elif method == "aask":
        result = asyncio.run(service.aask(phrase))
        assert result.answer == SMALLTALK_REPLIES[kind]
        assert result.sources == []
    elif method == "stream_ask":
        events = list(service.stream_ask(phrase))
        assert [event["event"] for event in events] == ["start", "delta", "sources", "done"]
        assert events[1]["data"]["text"] == SMALLTALK_REPLIES[kind]
        assert events[2]["data"]["sources"] == []
        assert events[3]["data"]["kind"] == "smalltalk"
    else:
        events = asyncio.run(_collect_events(service.astream_ask(phrase)))
        assert [event["event"] for event in events] == ["start", "delta", "sources", "done"]
        assert events[1]["data"]["text"] == SMALLTALK_REPLIES[kind]
        assert events[2]["data"]["sources"] == []
        assert events[3]["data"]["kind"] == "smalltalk"

    assert service.retrieval_service.calls == 0
    assert service.llm_service.calls == 0
    assert saved[0][1:3] == (SMALLTALK_REPLIES[kind], [])


async def _collect_events(events):
    return [event async for event in events]
