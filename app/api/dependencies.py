from functools import lru_cache

from app.repositories.chat_repository import ChatRepository
from app.repositories.chroma_repository import ChromaRepository
from app.services.chat_service import ChatService
from app.services.ingestion_service import IngestionService


class ServiceContainer:
    """Holds shared backend repositories and services."""

    def __init__(self, database_url: str | None = None):
        self.chat_repository = ChatRepository(database_url=database_url)
        self.chroma_repository = ChromaRepository()
        self.chat_service = ChatService(chat_repository=self.chat_repository)
        self.ingestion_service = IngestionService(chat_repository=self.chat_repository)


@lru_cache(maxsize=1)
def get_container() -> ServiceContainer:
    return ServiceContainer()
