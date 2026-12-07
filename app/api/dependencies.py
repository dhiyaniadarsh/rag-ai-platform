from functools import lru_cache

from app.core.rate_limit import OllamaConcurrencyLimiter, SlidingWindowRateLimiter
from app.repositories.chat_repository import ChatRepository
from app.repositories.chroma_repository import ChromaRepository
from app.services.chat_service import ChatService
from app.services.ingestion_service import IngestionService
from app.services.retrieval_service import RetrievalService


class ServiceContainer:
    """Holds shared backend repositories, services, and limiters."""

    def __init__(self, database_url: str | None = None):
        self.chat_repository = ChatRepository(database_url=database_url)
        self.chroma_repository = ChromaRepository()
        self.retrieval_service = RetrievalService(repository=self.chroma_repository)
        self.chat_service = ChatService(
            chat_repository=self.chat_repository,
            retrieval_service=self.retrieval_service,
        )
        self.ingestion_service = IngestionService(
            chat_repository=self.chat_repository,
            repository=self.chroma_repository,
        )
        self.rate_limiter = SlidingWindowRateLimiter()
        self.ollama_limiter = OllamaConcurrencyLimiter()


@lru_cache(maxsize=1)
def get_container() -> ServiceContainer:
    return ServiceContainer()
