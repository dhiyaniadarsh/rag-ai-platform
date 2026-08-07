import ollama

from app.core.logger import logger


class EmbeddingService:

    def __init__(self, model="nomic-embed-text"):

        self.model = model

    def generate_embedding(self, text: str):

        logger.info("Generating embedding...")

        response = ollama.embed(
            model=self.model,
            input=text
        )

        logger.info("Embedding generated successfully")

        return response["embeddings"][0]

    def generate_embeddings(self, texts: list[str]):

        embeddings = []

        total = len(texts)

        logger.info(f"Generating embeddings for {total} chunks...")

        for index, text in enumerate(texts):

            embedding = self.generate_embedding(text)

            embeddings.append(embedding)

            logger.info(f"Chunk {index + 1}/{total} completed")

        logger.info("All embeddings generated successfully")

        return embeddings