# src/cartograph/eval/harness.py
# A golden set of questions on a known repo, measuring retrieval recall,
# groundedness rate, and cost per query. Not yet implemented.

from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class GoldenCase:
    question: str
    expected_files: list[str] = field(default_factory=list)
    must_mention: list[str] = field(default_factory=list)
    notes: str = ""


@dataclass
class EvalResult:
    total: int
    retrieval_recall: float
    groundedness_rate: float
    avg_tokens: float
    avg_cost_usd: float
    failures: list[dict] = field(default_factory=list)

    def pretty(self) -> str:
        # TODO
        raise NotImplementedError


def file_recall(cited_files: list[str], expected_files: list[str]) -> float:
    # TODO
    raise NotImplementedError


def default_golden_set() -> list[GoldenCase]:
    # TODO
    raise NotImplementedError


class EvalHarness:
    def __init__(self, ask_fn):
        self.ask_fn = ask_fn

    def run(self, golden: list[GoldenCase]) -> EvalResult:
        # TODO
        raise NotImplementedError
