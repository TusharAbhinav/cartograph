# src/cartograph/ingest/loader_helpers.py
# .cartographignore parsing and the skip-decision logic, used only by
# loader.py's load_repo().

from __future__ import annotations
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path

from src.cartograph.config import settings


@dataclass(frozen=True)
class IgnoreRules:
    paths: frozenset[Path] = frozenset()
    patterns: tuple[str, ...] = ()

    def __bool__(self) -> bool:
        return bool(self.paths or self.patterns)


GLOB_CHARS = set("*?[")


def load_ignore_extra(repo_root: str) -> IgnoreRules:
    # A line with *, ? or [ is a glob matched against the repo-relative
    # path and basename; any other line is an exact file/directory path
    # (a directory takes its whole subtree with it).
    ignore_file = Path(repo_root, ".cartographignore")
    if not ignore_file.exists():
        return IgnoreRules()

    paths: set[Path] = set()
    patterns: list[str] = []
    for line in ignore_file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if GLOB_CHARS & set(line):
            patterns.append(line.lstrip("/").rstrip("/"))
            continue
        candidate = Path(repo_root, line.lstrip("/"))
        if candidate.exists():
            paths.add(candidate.resolve())
        else:
            print(f"⚠️  .cartographignore: '{line}' does not match anything, skipping")
    return IgnoreRules(paths=frozenset(paths), patterns=tuple(patterns))


def matches_pattern(rel_path: str, name: str, patterns: tuple[str, ...]) -> bool:
    for pattern in patterns:
        if fnmatch(rel_path, pattern) or fnmatch(name, pattern):
            return True
        if fnmatch(rel_path, f"{pattern}/*"):
            return True
    return False


def should_skip(
    path: Path,
    size_bytes: int,
    extra_ignored: IgnoreRules | frozenset[Path] = IgnoreRules(),
    repo_root: str | Path | None = None,
) -> str | None:
    # Returns a skip-reason string ("ignored"/"binary"/"too_big") or None to keep.
    if set(path.parts) & set(settings.ignore_dirs):
        return "ignored"
    if path.name == ".cartographignore":
        return "ignored"

    rules = (
        extra_ignored if isinstance(extra_ignored, IgnoreRules)
        else IgnoreRules(paths=frozenset(extra_ignored))
    )
    resolved = path.resolve()
    if any(resolved == ignored or ignored in resolved.parents for ignored in rules.paths):
        return "ignored"
    if rules.patterns:
        try:
            rel = resolved.relative_to(Path(repo_root).resolve()).as_posix() if repo_root else path.as_posix()
        except ValueError:
            rel = path.as_posix()
        if matches_pattern(rel, path.name, rules.patterns):
            return "ignored"
    if path.suffix in settings.ignore_exts:
        return "binary"
    if size_bytes > settings.max_file_kb * 1024:
        return "too_big"
    try:
        with open(path, 'rb') as f:
            sample = f.read(1024)
    except OSError:
        return "binary"
    if b'\x00' in sample:
        return "binary"
    return None
