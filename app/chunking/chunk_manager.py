from app.core.config import settings
from app.core.logger import logger
from app.models import Chunk, Document


class RecursiveSplitter:
    """Lightweight recursive character splitter with overlap and separator hierarchy."""

    def __init__(
        self,
        chunk_size: int = 1000,
        chunk_overlap: int = 200,
        separators: list[str] | None = None,
    ):
        self.chunk_size = max(1, chunk_size)
        self.chunk_overlap = max(0, min(chunk_overlap, self.chunk_size - 1))
        self.separators = separators or ["\n\n", "\n", " ", ""]

    def split_text(self, text: str) -> list[str]:
        if not text:
            return []
        return self._split_recursive(text, self.separators)

    def _split_recursive(self, text: str, separators: list[str]) -> list[str]:
        if len(text) <= self.chunk_size:
            stripped = text.strip()
            return [stripped] if stripped else []

        separator = ""
        remaining_separators: list[str] = []
        for idx, candidate in enumerate(separators):
            if candidate == "" or candidate in text:
                separator = candidate
                remaining_separators = separators[idx + 1 :]
                break

        if separator == "":
            return self._hard_split(text)

        splits = text.split(separator)
        good_splits: list[str] = []
        final_chunks: list[str] = []

        for piece in splits:
            if len(piece) < self.chunk_size:
                good_splits.append(piece)
            else:
                if good_splits:
                    final_chunks.extend(self._merge_splits(good_splits, separator))
                    good_splits = []
                if remaining_separators:
                    final_chunks.extend(self._split_recursive(piece, remaining_separators))
                else:
                    final_chunks.extend(self._hard_split(piece))

        if good_splits:
            final_chunks.extend(self._merge_splits(good_splits, separator))

        return [chunk for chunk in final_chunks if chunk.strip()]

    def _merge_splits(self, splits: list[str], separator: str) -> list[str]:
        chunks: list[str] = []
        current: list[str] = []
        current_len = 0
        sep_len = len(separator)

        for piece in splits:
            piece_len = len(piece)
            added_len = piece_len + (sep_len if current else 0)

            if current and current_len + added_len > self.chunk_size:
                joined = separator.join(current).strip()
                if joined:
                    chunks.append(joined)

                while current and (
                    current_len > self.chunk_overlap
                    or current_len + piece_len + (sep_len if current else 0) > self.chunk_size
                ):
                    removed = current.pop(0)
                    current_len -= len(removed) + (sep_len if current else 0)

            current.append(piece)
            current_len += piece_len + (sep_len if len(current) > 1 else 0)

        if current:
            joined = separator.join(current).strip()
            if joined:
                chunks.append(joined)

        return chunks

    def _hard_split(self, text: str) -> list[str]:
        step = max(1, self.chunk_size - self.chunk_overlap)
        chunks = []
        for start in range(0, len(text), step):
            part = text[start : start + self.chunk_size].strip()
            if part:
                chunks.append(part)
            if start + self.chunk_size >= len(text):
                break
        return chunks


class ChunkManager:
    """Splits documents into overlapping chunks while preserving page metadata."""

    def __init__(
        self,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
    ):
        self.splitter = RecursiveSplitter(
            chunk_size=chunk_size if chunk_size is not None else settings.CHUNK_SIZE,
            chunk_overlap=chunk_overlap if chunk_overlap is not None else settings.CHUNK_OVERLAP,
            separators=["\n\n", "\n", " ", ""],
        )

    def split(self, document: Document) -> list[Chunk]:
        chunks: list[Chunk] = []
        chunk_index = 0
        file_type = getattr(document, "file_type", "pdf")

        if document.pages:
            for page_item in document.pages:
                for text in self.splitter.split_text(page_item.text):
                    chunks.append(
                        Chunk(
                            text=text,
                            source=document.source,
                            chunk_index=chunk_index,
                            page=page_item.page,
                            section=getattr(page_item, "section", None),
                            file_type=file_type,
                            page_start=page_item.page,
                            page_end=page_item.page,
                        )
                    )
                    chunk_index += 1
        else:
            for text in self.splitter.split_text(document.text):
                chunks.append(
                    Chunk(
                        text=text,
                        source=document.source,
                        chunk_index=chunk_index,
                        file_type=file_type,
                    )
                )
                chunk_index += 1

        logger.info(f"Total Chunks Created: {len(chunks)}")
        return chunks
