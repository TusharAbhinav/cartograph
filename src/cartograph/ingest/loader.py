# src/cartograph/ingest/loader.py
# Turns a repo (local path or git URL) into source files worth indexing,
# skipping vendored, binary, generated, and huge files.

from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from langchain_community.document_loaders import GitLoader

from src.cartograph.ingest.loader_helpers import load_ignore_extra, should_skip

__all__ = ["SourceFile", "LoadReport", "detect_language", "load_repo"]


@dataclass
class SourceFile:
    path: str            # repo-relative path
    abs_path: str
    language: str | None
    size_bytes: int
    text: str


@dataclass
class LoadReport:
    repo: str
    included: int
    skipped_binary: int = 0
    skipped_ignored: int = 0
    skipped_too_big: int = 0
    languages: dict[str, int] = field(default_factory=dict)

    def pretty(self) -> str:
        lines = [
            f"Repo: {self.repo}",
            f"Included: {self.included}",
            f"Skipped (ignored): {self.skipped_ignored}",
            f"Skipped (binary): {self.skipped_binary}",
            f"Skipped (too big): {self.skipped_too_big}",
        ]
        if self.languages:
            lines.append("Languages:")
            for language, count in sorted(self.languages.items(), key=lambda kv: -kv[1]):
                lines.append(f"  {language}: {count}")
        return "\n".join(lines)


def detect_language(path: Path) -> str | None:
    suffix_to_language = {
        '.py': 'python',
        '.js': 'javascript',
        '.ts': 'typescript',
        '.go': 'go',
        '.java': 'java',
        '.cpp': 'cpp',
        '.c': 'c',
        '.rb': 'ruby',
        '.php': 'php',
        '.rs': 'rust',
        '.swift': 'swift',
        '.kt': 'kotlin',
        '.tsx': 'typescript',
        '.jsx': 'javascript',
    }
    return suffix_to_language.get(path.suffix, None)


def load_repo(repo: str) -> tuple[list[SourceFile], LoadReport]:
    # repo may be a local path or a git URL (cloned to a temp dir first).
    if repo.startswith(("http://", "https://", "git@")):
        clone_dir = Path(tempfile.mkdtemp(prefix="cartograph-"))
        GitLoader(repo_path=str(clone_dir), clone_url=repo, branch="master").load()
        repo_path = clone_dir
    else:
        repo_path = Path(repo)

    extra_ignored = load_ignore_extra(str(repo_path))

    files: list[SourceFile] = []
    report = LoadReport(repo=repo, included=0)

    for path in repo_path.rglob("*"):
        if not path.is_file():
            continue

        rel_path = path.relative_to(repo_path)
        try:
            size_bytes = path.stat().st_size
        except OSError:
            report.skipped_ignored += 1
            continue

        reason = should_skip(path, size_bytes, extra_ignored, repo_path)
        if reason == "ignored":
            report.skipped_ignored += 1
            continue
        if reason == "binary":
            report.skipped_binary += 1
            continue
        if reason == "too_big":
            report.skipped_too_big += 1
            continue

        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            report.skipped_binary += 1
            continue

        language = detect_language(rel_path)
        files.append(
            SourceFile(
                path=rel_path.as_posix(),
                abs_path=str(path),
                language=language,
                size_bytes=size_bytes,
                text=text,
            )
        )
        report.included += 1
        if language:
            report.languages[language] = report.languages.get(language, 0) + 1

    return files, report
