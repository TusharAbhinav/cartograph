# src/cartograph/models.py
# Shared typed models every module speaks in. Reference — read, don't reimplement.

from __future__ import annotations
from enum import Enum
from pydantic import BaseModel, Field


class SymbolKind(str, Enum):
    FUNCTION = "function"
    METHOD = "method"
    CLASS = "class"
    MODULE = "module"
    OTHER = "other"


class Chunk(BaseModel):
    """One structural unit of code (a function/class/method)."""
    id: str                       # stable id, e.g. "path::symbol::startline"
    file_path: str
    start_line: int
    end_line: int
    kind: SymbolKind = SymbolKind.OTHER
    symbol_name: str | None = None     # e.g. "load_middleware"
    parent: str | None = None          # enclosing class/module
    language: str | None = None
    code: str = ""                     # the actual source text
    content_hash: str = ""             # for incremental re-indexing


class Symbol(BaseModel):
    """A named definition, for the repo map + call graph."""
    name: str
    kind: SymbolKind
    file_path: str
    line: int
    signature: str | None = None       # e.g. "def load_middleware(self)"
    parent: str | None = None          # enclosing class name, for METHOD


class GraphEdge(BaseModel):
    """A relationship: caller -> callee, or importer -> imported."""
    src: str          # symbol or file
    dst: str
    kind: str         # "calls" | "imports" | "defines"


class Citation(BaseModel):
    file_path: str
    start_line: int
    end_line: int


class AgentStep(BaseModel):
    seq: int
    kind: str = "tool"
    tool: str = ""
    label: str
    detail: str = ""
    status: str = "running"
    summary: str = ""
    ms: int = 0


class Answer(BaseModel):
    text: str
    citations: list[Citation] = Field(default_factory=list)
    grounded: bool = True
    tokens_used: int = 0
    cost_usd: float = 0.0
    trace: list[str] = Field(default_factory=list)   # agent steps, for transparency
    steps: list[AgentStep] = Field(default_factory=list)
