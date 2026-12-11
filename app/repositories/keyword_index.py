"""Persistent BM25 keyword index (SQLite FTS5) kept in sync with Chroma by chunk id."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

STOPWORDS = {
    # English
    "a", "an", "the", "is", "are", "was", "were", "do", "does", "did", "how", "what", "which",
    "who", "when", "where", "why", "can", "could", "i", "we", "you", "to", "of", "in", "on",
    "at", "for", "from", "and", "or", "my", "me", "it", "this", "that", "with", "by", "be",
    # Hinglish fillers
    "kya", "hai", "hain", "kaise", "kahan", "karein", "kare", "karna", "mein", "me", "ke",
    "ki", "ka", "ko", "se", "aur", "ye", "yeh", "wo", "woh", "dekhein", "kaun", "kab",
}

_TOKEN_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9_\-]*[A-Za-z0-9])?")

SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY,
    chunk_id TEXT UNIQUE NOT NULL,
    source TEXT NOT NULL,
    file_hash TEXT,
    section TEXT,
    text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chunks_source ON chunks(source);
CREATE INDEX IF NOT EXISTS idx_chunks_hash ON chunks(file_hash);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    section, text,
    content='chunks', content_rowid='id',
    tokenize='porter unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
    INSERT INTO chunks_fts(rowid, section, text) VALUES (new.id, new.section, new.text);
END;
CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, section, text)
    VALUES ('delete', old.id, old.section, old.text);
END;
CREATE TRIGGER IF NOT EXISTS chunks_au AFTER UPDATE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, section, text)
    VALUES ('delete', old.id, old.section, old.text);
    INSERT INTO chunks_fts(rowid, section, text) VALUES (new.id, new.section, new.text);
END;
"""


class _ClosingConnection(sqlite3.Connection):
    """Commit/rollback like sqlite3.Connection and close after each with block."""

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


def query_tokens(text: str) -> list[str]:
    seen, out = set(), []
    for raw in _TOKEN_RE.findall(text or ""):
        token = raw.lower()
        if token in STOPWORDS or token in seen:
            continue
        seen.add(token)
        out.append(token)
    return out


def identifier_tokens(text: str) -> list[str]:
    """Exact-looking terms: contain a digit, '-' or '_', or are ALL CAPS (4+ letters)."""
    out = []
    for raw in _TOKEN_RE.findall(text or ""):
        if raw.lower() in STOPWORDS:
            continue
        if any(c.isdigit() for c in raw) or "-" in raw or "_" in raw or (raw.isupper() and len(raw) >= 4):
            out.append(raw.lower())
    return list(dict.fromkeys(out))


def _match_expr(tokens: list[str]) -> str:
    return " OR ".join('"%s"' % t.replace('"', '""') for t in tokens)


class KeywordIndex:
    def __init__(self, path: str | Path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as con:
            con.execute("PRAGMA journal_mode=WAL")
            con.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path, timeout=5, factory=_ClosingConnection)
        con.execute("PRAGMA busy_timeout=5000")
        return con

    def upsert(self, rows: list[dict]) -> None:
        if not rows:
            return
        with self._connect() as con:
            con.executemany(
                """INSERT INTO chunks(chunk_id, source, file_hash, section, text)
                   VALUES (:chunk_id, :source, :file_hash, :section, :text)
                   ON CONFLICT(chunk_id) DO UPDATE SET
                     source=excluded.source, file_hash=excluded.file_hash,
                     section=excluded.section, text=excluded.text""",
                [{"file_hash": None, "section": None, **row} for row in rows],
            )

    def delete_source(self, source: str) -> None:
        with self._connect() as con:
            con.execute("DELETE FROM chunks WHERE source = ?", (source,))

    def delete_file_hash(self, file_hash: str) -> None:
        with self._connect() as con:
            con.execute("DELETE FROM chunks WHERE file_hash = ?", (file_hash,))

    def clear(self) -> None:
        with self._connect() as con:
            con.execute("DELETE FROM chunks")

    def count(self) -> int:
        with self._connect() as con:
            return con.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]

    def search(self, query: str, k: int = 30, tokens: list[str] | None = None) -> list[tuple[str, float]]:
        """Return [(chunk_id, bm25_score)], best first. Higher score = better."""
        tokens = tokens if tokens is not None else query_tokens(query)
        if not tokens or k < 1:
            return []
        with self._connect() as con:
            rows = con.execute(
                """SELECT c.chunk_id, bm25(chunks_fts, 2.0, 1.0) AS s
                   FROM chunks_fts JOIN chunks c ON c.id = chunks_fts.rowid
                   WHERE chunks_fts MATCH ? ORDER BY s LIMIT ?""",
                (_match_expr(tokens), k),
            ).fetchall()
        return [(chunk_id, -score) for chunk_id, score in rows]


def rrf_fuse(rank_lists: list[list[str]], weights: list[float] | None = None, k: int = 60) -> dict[str, float]:
    """Reciprocal Rank Fusion: score(d) = sum_i w_i / (k + rank_i(d)), rank starts at 1."""
    weights = weights or [1.0] * len(rank_lists)
    fused: dict[str, float] = {}
    for ids, weight in zip(rank_lists, weights):
        for rank, chunk_id in enumerate(ids, start=1):
            fused[chunk_id] = fused.get(chunk_id, 0.0) + weight / (k + rank)
    return fused
