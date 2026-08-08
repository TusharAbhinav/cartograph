# src/cartograph/wiki/patterns.py
# Design-pattern/decision detection: cheap structural signals from the graph
# as evidence, combined with an LLM naming pass. Not wired into the wiki yet.

from __future__ import annotations
from dataclasses import dataclass, field
from src.cartograph.index.graph import CodeGraph
from src.cartograph.index.repo_map import RepoMap


@dataclass
class PatternFinding:
    name: str
    confidence: str
    evidence: list[str] = field(default_factory=list)
    explanation: str = ""


def structural_signals(repo_map: RepoMap, graph: CodeGraph) -> list[PatternFinding]:
    # TODO
    raise NotImplementedError


def build_pattern_prompt(signals: list[PatternFinding], skeleton: str) -> str:
    # TODO
    raise NotImplementedError


def detect_patterns(repo_map: RepoMap, graph: CodeGraph, llm_invoke) -> list[PatternFinding]:
    # TODO
    raise NotImplementedError
