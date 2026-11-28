from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)
    conversation_id: str | None = None


class ChatResponse(BaseModel):
    answer: str
    sources: list[dict]
    conversation_id: str | None = None
    message_id: str | None = None
    model: str | None = None
    latency_ms: int | None = None


class ConversationCreateRequest(BaseModel):
    title: str = Field(default="New conversation", max_length=200)


class ConversationRenameRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)


class MessageFeedbackRequest(BaseModel):
    feedback: int = Field(..., ge=-1, le=1)
    comment: str | None = Field(default=None, max_length=1000)


class IngestionTriggerResponse(BaseModel):
    job_id: str
    status: str
    filename: str | None = None
