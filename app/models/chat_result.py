from dataclasses import dataclass, field


@dataclass
class ChatResult:
    """Represents the final result of a chat request."""

    answer: str
    sources: list[dict] = field(default_factory=list)
    conversation_id: str | None = None
    message_id: str | None = None
    model: str | None = None
    latency_ms: int | None = None
