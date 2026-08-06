# src/cartograph/agent/budget.py
# Detects a subscription usage-limit lockout distinctly from a generic
# error, and lets a long operation pause and resume.

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta

from src.cartograph.config import settings


class UsageLimitReached(Exception):
    # An account-level lockout (5-hour window or weekly cap), not a
    # per-query failure — the caller should stop the whole operation.
    def __init__(self, message: str, reset_at: datetime | None = None):
        super().__init__(message)
        self.reset_at = reset_at


# ── Usage-limit detection ─────────────────────────────────────
# The SDK surfaces this as a message, not a distinct exception type or HTTP
# status, so every call site matches on text via is_usage_limit_error.

USAGE_LIMIT_PATTERNS = (
    r"usage limit reached",
    r"5-hour limit reached",
    r"weekly limit reached",
)


def is_usage_limit_error(exc: Exception) -> bool:
    message = str(exc).lower()
    return any(re.search(pattern, message) for pattern in USAGE_LIMIT_PATTERNS)


def parse_reset_time(message: str) -> datetime | None:
    # Best-effort only — the SDK's message format isn't a stable contract,
    # so treat this as a UI hint, never something to schedule against.
    match = re.search(r"(?:resets|after)\s+(\d{1,2})\s*(am|pm)", message, re.IGNORECASE)
    if not match:
        return None

    hour = int(match.group(1)) % 12
    if match.group(2).lower() == "pm":
        hour += 12

    now = datetime.now()
    reset_at = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if reset_at <= now:
        reset_at += timedelta(days=1)
    return reset_at


# ── Resumable progress (for long, multi-step operations) ──────

@dataclass
class ResumeState:
    operation: str
    completed_steps: list[str] = field(default_factory=list)
    total_steps: int = 0
    paused_reason: str | None = None
    resume_after: str | None = None
    # Keyed the same as completed_steps — without this a resumed run knows
    # which steps to skip but has lost what they actually produced.
    step_outputs: dict[str, dict] = field(default_factory=dict)


def resume_state_path(operation: str) -> str:
    directory = os.path.dirname(settings.state_path) or "."
    return os.path.join(directory, f"{operation}.resume.json")


def load_resume_state(operation: str) -> ResumeState | None:
    try:
        with open(resume_state_path(operation)) as f:
            return ResumeState(**json.load(f))
    except (FileNotFoundError, json.JSONDecodeError, TypeError):
        return None


def save_resume_state(state: ResumeState) -> None:
    path = resume_state_path(state.operation)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        json.dump(asdict(state), f, indent=2)


def clear_resume_state(operation: str) -> None:
    try:
        os.remove(resume_state_path(operation))
    except FileNotFoundError:
        pass


# ── Where a checkpoint lives ──────────────────────────────────
# resume_state_path() alone is keyed only by operation name, so every repo
# (and every test run) would share one file. These stores scope it properly.

class JsonResumeStore:
    # Single-file checkpoint keyed by operation only — fine for a one-repo
    # script, not safe once more than one repo is in play.

    def __init__(self, operation: str):
        self.operation = operation

    def load(self) -> ResumeState | None:
        return load_resume_state(self.operation)

    def save(self, state: ResumeState) -> None:
        save_resume_state(state)

    def clear(self) -> None:
        clear_resume_state(self.operation)


class DbResumeStore:
    # Per-repo checkpoint in SQLite, so two repos indexing concurrently
    # can't overwrite each other's progress.

    def __init__(self, db, repo_id: int, operation: str):
        self.db = db
        self.repo_id = repo_id
        self.operation = operation

    def load(self) -> ResumeState | None:
        payload = self.db.load_resume(self.repo_id, self.operation)
        if payload is None:
            return None
        try:
            return ResumeState(**payload)
        except TypeError:
            return None  # schema drifted; treat as no checkpoint

    def save(self, state: ResumeState) -> None:
        self.db.save_resume(self.repo_id, self.operation, asdict(state))

    def clear(self) -> None:
        self.db.clear_resume(self.repo_id, self.operation)
