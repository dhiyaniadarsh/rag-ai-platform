import ollama

from app.models import Chunk
from app.models import EmbeddedChunk
from app.core.logger import logger
from app.core.config import settings


class EmbeddingService:

    def __init__(self):

        self.model = settings.EMBEDDING_MODEL

    def generate_embedding(
        self,
        text: str
    ):

        logger.info("Generating embedding...")

        response = ollama.embed(
            model=self.model,
            input=text
        )

        logger.info("Embedding generated successfully")

        return response["embeddings"][0]

    def generate_embeddings(
        self,
        chunks: list[Chunk]
    ) -> list[EmbeddedChunk]:

        embedded_chunks = []

        total = len(chunks)

        logger.info(
            f"Generating embeddings for {total} chunks..."
        )

        for index, chunk in enumerate(chunks):

            embedding = self.generate_embedding(
                chunk.text
            )

            embedded_chunk = EmbeddedChunk(
                text=chunk.text,
                embedding=embedding,
                source=chunk.source,
                chunk_index=chunk.chunk_index,
                page=chunk.page
            )

            embedded_chunks.append(
                embedded_chunk
            )

            logger.info(
                f"Chunk {index + 1}/{total} completed"
            )

        logger.info(
            "All embeddings generated successfully"
        )

        return embedded_chunks
