# src/cartograph/agent/tools.py
# 5 precise navigation tools over the index layer (store/repo_map/graph),
# exposed to the agent so it gets exactly what it asks for, not a fuzzy dump.

from __future__ import annotations

from dataclasses import dataclass

from src.cartograph.index.graph import CodeGraph
from src.cartograph.index.repo_map import RepoMap
from src.cartograph.index.store import CodeVectorStore
from src.cartograph.models import Chunk


@dataclass
class ToolContext:
    # Everything the tools need, injected once (no globals).
    store: (
        CodeVectorStore | None
    ) 
    repo_map: RepoMap
    graph: CodeGraph
    chunks_by_id: dict[str, Chunk]


class CodeTools:
    # Each method is a tool the SDK can call.

    def __init__(self, ctx: ToolContext):
        self.ctx = ctx

    def search_semantic(self, query: str, k: int = 6) -> list[dict]:
        results = self.ctx.store.search(query, k)
        return [
            {
                "file": r["metadata"]["file_path"],
                "lines": (r["metadata"]["start_line"], r["metadata"]["end_line"]),
                "snippet": r["code"],
            }
            for r in results
        ]

    def find_definition(self, symbol: str) -> list[dict]:
        # Returns every match, not just the first — a name can be defined
        # in more than one place; `parent` lets the caller tell them apart.
        return [
            {
                "file": sym.file_path,
                "line": sym.line,
                "signature": sym.signature or "",
                "parent": sym.parent,
            }
            for sym in self.ctx.repo_map.symbols
            if sym.name == symbol
        ]

    def find_references(self, symbol: str) -> list[dict]:
        # callers_of_detailed, not a name->file dict here, since two callers
        # can share a name too — the graph's qualified ids are authoritative.
        return self.ctx.graph.callers_of_detailed(symbol)

    def read_chunk(self, chunk_id: str) -> dict:
        # The only tool that returns a full body, called deliberately.
        chunk = self.ctx.chunks_by_id.get(chunk_id)
        if not chunk:
            return {}
        return {
            "file": chunk.file_path,
            "lines": (chunk.start_line, chunk.end_line),
            "code": chunk.code,
        }

    def list_structure(self, path_prefix: str = "") -> dict:
        # The agent's "look around" tool — cheap, no bodies.
        skeleton = {}
        for file, symbols in self.ctx.repo_map.by_file.items():
            if not file.startswith(path_prefix):
                continue
            skeleton[file] = [sym.name for sym in symbols]
        return skeleton


def tool_specs() -> list[dict]:
    return [
        {
            "name": "search_semantic",
            "description": "Search for code chunks relevant to a query.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "k": {"type": "integer", "default": 6},
                },
                "required": ["query"],
            },
        },
        {
            "name": "find_definition",
            "description": "Locate where a symbol is defined.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "symbol": {"type": "string"},
                },
                "required": ["symbol"],
            },
        },
        {
            "name": "find_references",
            "description": "Find who calls/uses a symbol.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "symbol": {"type": "string"},
                },
                "required": ["symbol"],
            },
        },
        {
            "name": "read_chunk",
            "description": (
                "Read the full code of a chunk by its ID. "
                "(Use only when you need the complete body.)"
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "chunk_id": {"type": "string"},
                },
                "required": ["chunk_id"],
            },
        },
        {
            "name": "list_structure",
            "description": (
                "List the file tree and symbols under a path prefix. "
                "(Use to explore the codebase structure.)"
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "path_prefix": {"type": "string", "default": ""},
                },
                "required": [],
            },
        },
    ]
