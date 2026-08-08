# src/cartograph/api/server_helpers.py
# Ignore-file resolution/writing used only by the /ignore and /index endpoints.

from __future__ import annotations
from pathlib import Path

from fastapi import HTTPException


def known_repo_path(orch, repo: str) -> Path:
    # The ignore endpoints write to disk, so `repo` must be one this server
    # already indexed, never an arbitrary caller-supplied location.
    known = {r.path for r in orch.db.list_repos()}
    if repo not in known:
        raise HTTPException(
            status_code=400,
            detail="Unknown repository — index it before editing its ignore file.",
        )
    path = Path(repo)
    if not path.is_dir():
        raise HTTPException(status_code=400, detail=f"No such directory: {repo}")
    return path


def write_ignore(repo_path: Path, content: str) -> str:
    ignore_file = repo_path / ".cartographignore"
    cleaned = content.strip()
    try:
        if cleaned:
            ignore_file.write_text(cleaned + "\n")
        elif ignore_file.is_file():
            ignore_file.unlink()
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"Could not write ignore file: {e}") from e
    return cleaned
