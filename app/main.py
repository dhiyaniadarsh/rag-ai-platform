from fastapi import FastAPI
from pydantic import BaseModel

from app.services.chat_service import ChatService


app = FastAPI(
    title="Samarth eGov AI",
    version="2.0.0"
)


chat_service = ChatService()


class ChatRequest(BaseModel):
    question: str


class ChatResponse(BaseModel):
    answer: str
    sources: list[dict]


@app.get("/")
def home():

    return {
        "message": "Samarth eGov AI is running."
    }


@app.post(
    "/chat",
    response_model=ChatResponse
)
def chat(request: ChatRequest):

    result = chat_service.ask(
        request.question
    )

    return ChatResponse(
        answer=result.answer,
        sources=result.sources
    )