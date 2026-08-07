from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.models import Document, Chunk
from app.core.config import settings
from app.core.logger import logger


class ChunkManager:

    def __init__(self):

        self.splitter = RecursiveCharacterTextSplitter(

            chunk_size=settings.CHUNK_SIZE,

            chunk_overlap=settings.CHUNK_OVERLAP,

            separators=[
                "\n\n",
                "\n",
                " ",
                ""
            ]
        )

    def split(self, document: Document) -> list[Chunk]:

        texts = self.splitter.split_text(
            document.text
        )

        chunks = []

        for index, text in enumerate(texts):

            chunks.append(

                Chunk(

                    text=text,

                    source=document.source,

                    chunk_index=index

                )

            )

        logger.info(
            f"Total Chunks Created: {len(chunks)}"
        )

        return chunks