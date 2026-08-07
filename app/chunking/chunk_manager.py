from langchain_text_splitters import RecursiveCharacterTextSplitter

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

    def split(self, text: str) -> list[str]:

        chunks = self.splitter.split_text(text)

        logger.info(f"Total Chunks Created: {len(chunks)}")

        return chunks