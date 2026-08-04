# src/cartograph/index/incremental.py
# Uses git to find which files changed since the last indexed commit and
# only re-chunk/re-embed those, instead of reprocessing the whole repo.

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import git

from src.cartograph.config import settings
from src.cartograph.index.incremental_helpers import parse_diff_status
from src.cartograph.index.store import CodeVectorStore
from src.cartograph.ingest.chunker import chunk_file, chunk_repo
from src.cartograph.ingest.loader import SourceFile, detect_language, load_repo


@dataclass
class IndexState:
    repo: str
    last_sha: str | None = None
    chunk_hashes: dict[str, str] = field(default_factory=dict)


@dataclass
class ChangeSet:
    changed_files: list[str] = field(default_factory=list)
    deleted_files: list[str] = field(default_factory=list)
    full_reindex: bool = False  # set when history rewritten / first run
    reason: str = ""


def load_state(path: str | None = None) -> IndexState | None:
    if path is None:
        path = settings.state_path
    try:
        with open(path, "r") as f:
            data = json.load(f)
        return IndexState(**data)
    except (FileNotFoundError, json.JSONDecodeError, TypeError):
        return None


def save_state(state: IndexState, path: str | None = None) -> None:
    if path is None:
        path = settings.state_path
    with open(path, "w") as f:
        json.dump(state.__dict__, f, indent=2)


def current_head_sha(repo_path: str) -> str | None:
    try:
        return git.Repo(repo_path).head.commit.hexsha
    except (git.InvalidGitRepositoryError, git.NoSuchPathError, ValueError):
        return None


def compute_changeset(repo_path: str, state: IndexState | None) -> ChangeSet:
    # Only committed changes count — this diffs HEAD, not the working tree.
    # Uncommitted/untracked files are picked up once they're committed.
    if state is None or state.last_sha is None:
        return ChangeSet(full_reindex=True, reason="no prior index state")

    try:
        repo = git.Repo(repo_path)
    except (git.InvalidGitRepositoryError, git.NoSuchPathError):
        return ChangeSet(full_reindex=True, reason=f"{repo_path!r} is not a git repo")

    try:
        committed_diff = repo.git.diff("--name-status", state.last_sha, "HEAD")
    except git.GitCommandError:
        return ChangeSet(
            full_reindex=True,
            reason=f"last indexed commit {state.last_sha!r} not found — history rewritten?",
        )

    changed, deleted = parse_diff_status(committed_diff)
    return ChangeSet(changed_files=sorted(changed), deleted_files=sorted(deleted))


def apply_changeset(
    changeset: ChangeSet, repo_path: str, store: CodeVectorStore, state: IndexState
) -> IndexState:
    # Returns the new state rather than persisting it — the orchestrator
    # saves IndexState in SQLite itself, so this stays reusable elsewhere.
    if changeset.full_reindex:
        if state.chunk_hashes:
            store.delete(list(state.chunk_hashes))
        files, _ = load_repo(repo_path)
        chunks = chunk_repo(files)
        if chunks:
            store.add(chunks)
        return IndexState(
            repo=state.repo,
            last_sha=current_head_sha(repo_path),
            chunk_hashes={c.id: c.content_hash for c in chunks},
        )

    chunk_hashes = dict(state.chunk_hashes)

    def _drop_file(file_path: str) -> None:
        stale_ids = [cid for cid in chunk_hashes if cid.split("::", 1)[0] == file_path]
        if stale_ids:
            store.delete(stale_ids)
            for cid in stale_ids:
                del chunk_hashes[cid]

    for file_path in changeset.deleted_files:
        _drop_file(file_path)

    for file_path in changeset.changed_files:
        old_ids = {cid for cid in chunk_hashes if cid.split("::", 1)[0] == file_path}
        abs_path = Path(repo_path) / file_path
        if not abs_path.exists():
            _drop_file(file_path)  # changed then deleted before we got to it
            continue
        try:
            text = abs_path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        source_file = SourceFile(
            path=file_path, abs_path=str(abs_path), language=detect_language(abs_path),
            size_bytes=abs_path.stat().st_size, text=text,
        )
        new_chunks = chunk_file(source_file)
        new_ids = {c.id for c in new_chunks}

        # Chunk.id bakes in (file_path, start_line, content_hash), so an id
        # already in old_ids is byte-identical text at the same position —
        # skip re-embedding it.
        to_add = [c for c in new_chunks if c.id not in old_ids]
        stale_ids = old_ids - new_ids
        if stale_ids:
            store.delete(list(stale_ids))
            for cid in stale_ids:
                del chunk_hashes[cid]
        if to_add:
            store.add(to_add)
            for c in to_add:
                chunk_hashes[c.id] = c.content_hash

    return IndexState(
        repo=state.repo, last_sha=current_head_sha(repo_path), chunk_hashes=chunk_hashes,
    )
