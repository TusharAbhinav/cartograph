# src/cartograph/db.py
# What survives a restart: the repo registry, index state, generated wiki,
# and resume checkpoints. Chroma already persists embeddings.

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from src.cartograph.config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS repos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    path        TEXT UNIQUE NOT NULL,
    head_sha    TEXT,
    indexed_at  TEXT,
    chunk_count INTEGER NOT NULL DEFAULT 0
);

-- One row per chunk: the content hash incremental re-indexing diffs against.
CREATE TABLE IF NOT EXISTS index_state (
    repo_id      INTEGER NOT NULL REFERENCES repos(id) ON DELETE CASCADE,
    chunk_id     TEXT    NOT NULL,
    content_hash TEXT    NOT NULL,
    PRIMARY KEY (repo_id, chunk_id)
);

CREATE TABLE IF NOT EXISTS wiki_pages (
    repo_id   INTEGER NOT NULL REFERENCES repos(id) ON DELETE CASCADE,
    position  INTEGER NOT NULL,          -- planned order, so reads are stable
    title     TEXT    NOT NULL,
    parent    TEXT,
    markdown  TEXT    NOT NULL,
    grounded  INTEGER NOT NULL,
    citations TEXT    NOT NULL,          -- JSON list[Citation]
    PRIMARY KEY (repo_id, title)
);

CREATE TABLE IF NOT EXISTS wiki_meta (
    repo_id       INTEGER PRIMARY KEY REFERENCES repos(id) ON DELETE CASCADE,
    diagram       TEXT,
    paused        INTEGER NOT NULL DEFAULT 0,
    resume_after  TEXT,
    failed_titles TEXT    NOT NULL DEFAULT '[]',   -- JSON list[str]
    planned_count INTEGER NOT NULL DEFAULT 0,
    built_at      TEXT
);

CREATE TABLE IF NOT EXISTS resume_state (
    repo_id   INTEGER NOT NULL REFERENCES repos(id) ON DELETE CASCADE,
    operation TEXT    NOT NULL,
    payload   TEXT    NOT NULL,          -- JSON of ResumeState
    PRIMARY KEY (repo_id, operation)
);

-- The wiki OUTLINE, separate from the generated pages. Without persisting
-- this, a cold process re-plans from scratch, and a renamed page becomes
-- unreachable to generate_all()'s title-keyed checkpoint.
CREATE TABLE IF NOT EXISTS wiki_plan (
    repo_id INTEGER PRIMARY KEY REFERENCES repos(id) ON DELETE CASCADE,
    payload TEXT    NOT NULL             -- JSON list[WikiPage]
);

"""


@dataclass
class RepoRecord:
    id: int
    path: str
    head_sha: str | None
    indexed_at: str | None
    chunk_count: int

    @property
    def collection(self) -> str:
        # A single shared collection was the bug: indexing a second repo
        # left the first one's chunks in place, polluting search results.
        return f"{settings.collection}_{self.id}"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, path: str | None = None):
        self.path = path or settings.db_path
        parent = Path(self.path).parent
        if str(parent):
            parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _conn(self):
        # check_same_thread=False: FastAPI runs sync endpoints in a thread
        # pool, so the connection is reached from more than one thread. Each
        # call opens and closes its own connection, so they never overlap.
        conn = sqlite3.connect(self.path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._conn() as conn:
            conn.executescript(SCHEMA)

    # ---- repos ----------------------------------------------------

    def upsert_repo(self, path: str, head_sha: str | None = None,
                    chunk_count: int = 0) -> RepoRecord:
        # Resolved path is the identity.
        resolved = str(Path(path).resolve())
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO repos (path, head_sha, indexed_at, chunk_count)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET
                    head_sha = excluded.head_sha,
                    indexed_at = excluded.indexed_at,
                    chunk_count = excluded.chunk_count
                """,
                (resolved, head_sha, _now(), chunk_count),
            )
        record = self.get_repo(resolved)
        assert record is not None  # just inserted
        return record

    def get_repo(self, path: str) -> RepoRecord | None:
        resolved = str(Path(path).resolve())
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM repos WHERE path = ?", (resolved,)).fetchone()
        return RepoRecord(**dict(row)) if row else None

    def list_repos(self) -> list[RepoRecord]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM repos ORDER BY indexed_at DESC").fetchall()
        return [RepoRecord(**dict(r)) for r in rows]

    # ---- index state ----------------------------------------------

    def save_index_state(self, repo_id: int, head_sha: str | None,
                         chunk_hashes: dict[str, str]) -> None:
        # Replaces wholesale — a partial merge would leave hashes for
        # chunks that no longer exist.
        with self._conn() as conn:
            conn.execute("UPDATE repos SET head_sha = ?, indexed_at = ?, chunk_count = ? WHERE id = ?",
                         (head_sha, _now(), len(chunk_hashes), repo_id))
            conn.execute("DELETE FROM index_state WHERE repo_id = ?", (repo_id,))
            conn.executemany(
                "INSERT INTO index_state (repo_id, chunk_id, content_hash) VALUES (?, ?, ?)",
                [(repo_id, cid, h) for cid, h in chunk_hashes.items()],
            )

    def load_index_state(self, repo_id: int) -> tuple[str | None, dict[str, str]]:
        with self._conn() as conn:
            row = conn.execute("SELECT head_sha FROM repos WHERE id = ?", (repo_id,)).fetchone()
            rows = conn.execute(
                "SELECT chunk_id, content_hash FROM index_state WHERE repo_id = ?", (repo_id,)
            ).fetchall()
        return (row["head_sha"] if row else None), {r["chunk_id"]: r["content_hash"] for r in rows}

    # ---- wiki -----------------------------------------------------

    def save_wiki(self, repo_id: int, wiki: dict) -> None:
        # Merges rather than replaces: a build that regenerates fewer pages
        # than are already stored must not destroy the difference. A
        # single-page regeneration once replaced nine stored pages with one.
        incoming = {p["title"]: p for p in wiki.get("pages", [])}
        existing = self.load_wiki(repo_id, wiki.get("repo", "")) or {}
        kept = [p for p in existing.get("pages", []) if p["title"] not in incoming]
        if kept:
            print(
                f"ℹ️  carrying {len(kept)} stored wiki page(s) through a build that "
                f"regenerated {len(incoming)} for repo_id={repo_id}"
            )
        merged = list(wiki.get("pages", [])) + kept

        with self._conn() as conn:
            conn.execute("DELETE FROM wiki_pages WHERE repo_id = ?", (repo_id,))
            conn.executemany(
                """INSERT INTO wiki_pages
                   (repo_id, position, title, parent, markdown, grounded, citations)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [
                    (repo_id, i, p["title"], p.get("parent"), p.get("markdown", ""),
                     1 if p.get("grounded") else 0, json.dumps(p.get("citations", [])))
                    for i, p in enumerate(merged)
                ],
            )
            conn.execute(
                """INSERT INTO wiki_meta
                   (repo_id, diagram, paused, resume_after, failed_titles, planned_count, built_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(repo_id) DO UPDATE SET
                     diagram = excluded.diagram,
                     paused = excluded.paused,
                     resume_after = excluded.resume_after,
                     failed_titles = excluded.failed_titles,
                     planned_count = excluded.planned_count,
                     built_at = excluded.built_at""",
                (repo_id, wiki.get("diagram", ""), 1 if wiki.get("paused") else 0,
                 wiki.get("resume_after"), json.dumps(wiki.get("failed_titles", [])),
                 wiki.get("planned_count", 0), _now()),
            )

    def load_wiki(self, repo_id: int, repo_path: str) -> dict | None:
        with self._conn() as conn:
            meta = conn.execute("SELECT * FROM wiki_meta WHERE repo_id = ?", (repo_id,)).fetchone()
            if meta is None:
                return None
            rows = conn.execute(
                "SELECT * FROM wiki_pages WHERE repo_id = ? ORDER BY position", (repo_id,)
            ).fetchall()

        return {
            "repo": repo_path,
            "pages": [
                {
                    "title": r["title"],
                    "parent": r["parent"],
                    "markdown": r["markdown"],
                    "grounded": bool(r["grounded"]),
                    "citations": json.loads(r["citations"]),
                }
                for r in rows
            ],
            "diagram": meta["diagram"] or "",
            "paused": bool(meta["paused"]),
            "resume_after": meta["resume_after"],
            "failed_titles": json.loads(meta["failed_titles"]),
            "planned_count": meta["planned_count"],
        }

    def clear_wiki(self, repo_id: int, keep_plan: bool = False) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM wiki_pages WHERE repo_id = ?", (repo_id,))
            conn.execute("DELETE FROM wiki_meta WHERE repo_id = ?", (repo_id,))
            if not keep_plan:
                conn.execute("DELETE FROM wiki_plan WHERE repo_id = ?", (repo_id,))

    # ---- wiki outline (survives a process restart; see wiki_plan above) --

    def save_plan(self, repo_id: int, pages: list[dict]) -> None:
        with self._conn() as conn:
            conn.execute(
                """INSERT INTO wiki_plan (repo_id, payload) VALUES (?, ?)
                   ON CONFLICT(repo_id) DO UPDATE SET payload = excluded.payload""",
                (repo_id, json.dumps(pages)),
            )

    def load_plan(self, repo_id: int) -> list[dict] | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT payload FROM wiki_plan WHERE repo_id = ?", (repo_id,)
            ).fetchone()
        return json.loads(row["payload"]) if row else None

    # ---- resume checkpoints ---------------------------------------

    def save_resume(self, repo_id: int, operation: str, payload: dict) -> None:
        with self._conn() as conn:
            conn.execute(
                """INSERT INTO resume_state (repo_id, operation, payload) VALUES (?, ?, ?)
                   ON CONFLICT(repo_id, operation) DO UPDATE SET payload = excluded.payload""",
                (repo_id, operation, json.dumps(payload)),
            )

    def load_resume(self, repo_id: int, operation: str) -> dict | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT payload FROM resume_state WHERE repo_id = ? AND operation = ?",
                (repo_id, operation),
            ).fetchone()
        return json.loads(row["payload"]) if row else None

    def clear_resume(self, repo_id: int, operation: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "DELETE FROM resume_state WHERE repo_id = ? AND operation = ?",
                (repo_id, operation),
            )
