from dataclasses import dataclass


@dataclass
class ChatResult:
    """
    Represents the final result of a chat request.
    """

    answer: str

    sources: list[dict]