from __future__ import annotations

import json
import time
from typing import Callable

from src.cartograph.models import AgentStep

MCP_PREFIX = "mcp__cartograph__"

EventCallback = Callable[[AgentStep], None]


def short_tool_name(name: str) -> str:
    return name[len(MCP_PREFIX):] if name.startswith(MCP_PREFIX) else name


def _quote(value, limit: int = 60) -> str:
    text = str(value or "").replace("\n", " ").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _chunk_location(chunk_id: str) -> str:
    parts = str(chunk_id or "").split("::")
    if len(parts) >= 2:
        return f"{parts[0]}:{parts[1]}"
    return _quote(chunk_id)


def _relative(path, repo_root: str = "") -> str:
    text = str(path or "")
    if repo_root and text.startswith(repo_root):
        text = text[len(repo_root):].lstrip("/")
    return _quote(text)


def describe(tool: str, args: dict, repo_root: str = "") -> tuple[str, str]:
    args = args or {}
    if tool == "search_semantic":
        return f'Searched for "{_quote(args.get("query"))}"', ""
    if tool == "find_definition":
        return f'Looked up {_quote(args.get("symbol"), 40)}', "definition"
    if tool == "find_references":
        return f'Found callers of {_quote(args.get("symbol"), 40)}', "references"
    if tool == "read_chunk":
        return f'Read {_chunk_location(args.get("chunk_id"))}', ""
    if tool == "list_structure":
        prefix = args.get("path_prefix") or ""
        return f'Listed {_quote(prefix) or "the repo"}', "structure"
    if tool == "submit_answer":
        citations = args.get("citations") or []
        return "Composed the answer", f"{len(citations)} citation(s)"
    if tool == "Read":
        return f'Read {_relative(args.get("file_path"), repo_root)}', ""
    if tool == "Grep":
        return (
            f'Grepped "{_quote(args.get("pattern"))}"',
            _relative(args.get("path") or "", repo_root),
        )
    if tool == "Glob":
        return f'Globbed {_quote(args.get("pattern"))}', ""
    if tool == "WebFetch":
        return f'Fetched {_quote(args.get("url"))}', ""
    if tool == "WebSearch":
        return f'Searched the web for "{_quote(args.get("query"))}"', ""
    return tool, _quote(json.dumps(args), 60) if args else ""


def summarise(tool: str, content) -> str:
    if tool == "submit_answer":
        return ""
    if isinstance(content, list):
        texts = [b.get("text", "") for b in content if isinstance(b, dict)]
        content = "\n".join(t for t in texts if t)
    if not isinstance(content, str) or not content.strip():
        return ""

    if tool in ("Read", "Grep", "Glob", "WebFetch", "WebSearch"):
        lines = [ln for ln in content.splitlines() if ln.strip()]
        if tool == "Read":
            return f"{len(lines)} line(s)"
        if tool == "Grep":
            return f"{len(lines)} match(es)" if lines else "no matches"
        if tool == "Glob":
            return f"{len(lines)} file(s)" if lines else "no files"
        return f"{len(content)} chars"

    try:
        data = json.loads(content)
    except (ValueError, TypeError):
        return _quote(content.splitlines()[0] if content.splitlines() else content)

    if isinstance(data, list):
        if tool == "search_semantic":
            files = {r.get("file") for r in data if isinstance(r, dict)}
            return f"{len(data)} chunk(s) across {len(files)} file(s)"
        return f"{len(data)} result(s)" if data else "nothing found"
    if isinstance(data, dict):
        if "file" in data and "lines" in data:
            lines = data.get("lines") or []
            span = f":{lines[0]}-{lines[1]}" if len(lines) == 2 else ""
            return f"{data['file']}{span}"
        if not data:
            return "nothing found"
        return f"{len(data)} file(s)"
    return _quote(str(data))


class StepTracker:
    def __init__(self, on_event: EventCallback | None = None, repo_root: str = ""):
        self.steps: list[AgentStep] = []
        self._on_event = on_event
        self._repo_root = repo_root.rstrip("/")
        self._pending: dict[str, tuple[AgentStep, float]] = {}

    def _emit(self, step: AgentStep) -> None:
        if self._on_event:
            try:
                self._on_event(step)
            except Exception:
                pass

    def _add(self, step: AgentStep) -> AgentStep:
        self.steps.append(step)
        self._emit(step)
        return step

    def tool_start(self, tool_use_id: str, name: str, args: dict) -> AgentStep:
        tool = short_tool_name(name)
        label, detail = describe(tool, args, self._repo_root)
        step = self._add(AgentStep(
            seq=len(self.steps),
            kind="answer" if tool == "submit_answer" else "tool",
            tool=tool,
            label=label,
            detail=detail,
        ))
        self._pending[tool_use_id] = (step, time.monotonic())
        return step

    def tool_end(self, tool_use_id: str, content=None, is_error: bool = False) -> None:
        entry = self._pending.pop(tool_use_id, None)
        if entry is None:
            return
        step, started = entry
        step.status = "error" if is_error else "ok"
        step.ms = int((time.monotonic() - started) * 1000)
        step.summary = summarise(step.tool, content)
        self._emit(step)

    def thinking(self, text: str) -> None:
        cleaned = " ".join(str(text or "").split())
        if not cleaned:
            return
        self._add(AgentStep(
            seq=len(self.steps),
            kind="thinking",
            label=_quote(cleaned, 90),
            detail=cleaned,
            status="ok",
        ))

    def close(self) -> None:
        for tool_use_id in list(self._pending):
            self.tool_end(tool_use_id)

    def trace(self) -> list[str]:
        return [
            f"{s.tool}: {s.label}" if s.kind != "thinking" else f"thinking: {s.label}"
            for s in self.steps
        ]
