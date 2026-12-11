"""Rebuild the SQLite keyword index from the existing Chroma collection."""

from __future__ import annotations

import argparse

from app.repositories.chroma_repository import ChromaRepository


def reindex_keywords(page_size: int = 500) -> tuple[int, int]:
    if page_size < 1:
        raise ValueError("page_size must be at least 1")

    repository = ChromaRepository()
    keyword_index = repository.keyword_index
    keyword_index.clear()

    offset = 0
    while True:
        batch = repository.collection.get(
            limit=page_size,
            offset=offset,
            include=["documents", "metadatas"],
        )
        ids = batch.get("ids") or []
        if not ids:
            break

        documents = batch.get("documents") or []
        metadatas = batch.get("metadatas") or []
        rows = []
        for index, chunk_id in enumerate(ids):
            metadata = metadatas[index] if index < len(metadatas) else None
            text = documents[index] if index < len(documents) else None
            if not metadata or not metadata.get("source") or text is None:
                continue
            rows.append(
                {
                    "chunk_id": chunk_id,
                    "source": metadata["source"],
                    "file_hash": metadata.get("file_hash"),
                    "section": metadata.get("section"),
                    "text": text,
                }
            )
        keyword_index.upsert(rows)
        offset += len(ids)
        if len(ids) < page_size:
            break

    chroma_count = repository.collection.count()
    keyword_count = keyword_index.count()
    print(f"Chroma chunks: {chroma_count}")
    print(f"Keyword index chunks: {keyword_count}")
    return chroma_count, keyword_count


def main() -> None:
    parser = argparse.ArgumentParser(description="Rebuild the local keyword index from Chroma.")
    parser.add_argument("--page-size", type=int, default=500)
    args = parser.parse_args()
    reindex_keywords(page_size=args.page_size)


if __name__ == "__main__":
    main()
