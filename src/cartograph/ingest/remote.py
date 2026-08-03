from __future__ import annotations

import re
from pathlib import Path

import git

from src.cartograph.config import settings

_SHORTHAND = re.compile(r"^[\w.-]+/[\w.-]+$")
_SCP = re.compile(r"^(?:([\w.-]+)@)?([\w.-]+\.[\w.-]+):([\w./-]+?)(?:\.git)?/?$")
_HTTP = re.compile(r"^(?:https?|ssh|git)://(?:[^@/]+@)?([\w.-]+)/(.+?)(?:\.git)?/?$")


def is_git_url(spec: str) -> bool:
    s = spec.strip()
    if not s:
        return False
    if s.startswith(("http://", "https://", "ssh://", "git://")):
        return True
    if Path(s).expanduser().exists():
        return False
    return bool(_SCP.match(s) or _SHORTHAND.match(s))


def normalize_url(spec: str) -> str:
    s = spec.strip().rstrip("/")
    if _SHORTHAND.match(s):
        return f"https://github.com/{s}"
    return s


def split_url(url: str) -> tuple[str, str, str]:
    scp = _SCP.match(url)
    if scp:
        host, path = scp.group(2), scp.group(3)
    else:
        http = _HTTP.match(url)
        if not http:
            raise ValueError(f"Not a git URL: {url!r}")
        host, path = http.group(1), http.group(2)

    parts = [p for p in path.strip("/").split("/") if p]
    if len(parts) < 2:
        raise ValueError(f"Expected owner/repo in {url!r}")
    return host, "/".join(parts[:-1]), parts[-1].removesuffix(".git")


def web_url(remote: str | None) -> str | None:
    if not remote:
        return None
    try:
        host, owner, name = split_url(remote)
    except ValueError:
        return None
    return f"https://{host}/{owner}/{name}"


def clone_dir(spec: str) -> Path:
    host, owner, name = split_url(normalize_url(spec))
    return Path(settings.clone_path).expanduser() / host / owner / name


def clone_or_update(spec: str, depth: int = 1) -> str:
    url = normalize_url(spec)
    dest = clone_dir(url)

    try:
        if (dest / ".git").is_dir():
            repo = git.Repo(dest)
            origin = repo.remotes.origin
            origin.fetch(depth=depth, prune=True)
            branch = repo.active_branch.name if not repo.head.is_detached else None
            target = f"origin/{branch}" if branch else "FETCH_HEAD"
            repo.git.reset("--hard", target)
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            git.Repo.clone_from(url, dest, depth=depth)
    except git.GitCommandError as e:
        raise ValueError(f"Could not clone {url}: {e.stderr.strip() or e}") from e

    return str(dest)


def remote_of(repo_path: str) -> str | None:
    try:
        repo = git.Repo(repo_path)
        return next(iter(repo.remotes.origin.urls), None)
    except (git.InvalidGitRepositoryError, git.NoSuchPathError, AttributeError, ValueError):
        return None


def head_commit(repo_path: str) -> dict | None:
    try:
        repo = git.Repo(repo_path)
        commit = repo.head.commit
    except (git.InvalidGitRepositoryError, git.NoSuchPathError, ValueError):
        return None

    remote = remote_of(repo_path)
    site = web_url(remote)
    try:
        branch = None if repo.head.is_detached else repo.active_branch.name
    except (TypeError, ValueError):
        branch = None

    return {
        "sha": commit.hexsha,
        "short_sha": commit.hexsha[:7],
        "message": str(commit.summary),
        "author": commit.author.name,
        "committed_at": commit.committed_datetime.isoformat(),
        "branch": branch,
        "remote_url": remote,
        "web_url": site,
        "commit_url": f"{site}/commit/{commit.hexsha}" if site else None,
    }
