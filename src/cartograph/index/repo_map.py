# src/cartograph/index/repo_map.py
# A compact structural skeleton of the repo: file tree + every symbol with
# its signature but no bodies, so the agent can reason cheaply.

from __future__ import annotations
from dataclasses import dataclass, field

from src.cartograph.index.repo_map_helpers import build_file_tree, symbols_for_file
from src.cartograph.ingest.loader import SourceFile
from src.cartograph.models import Symbol, SymbolKind

__all__ = ["RepoMap", "build_repo_map"]


@dataclass
class RepoMap:
    file_tree: dict
    symbols: list[Symbol]
    by_file: dict[str, list[Symbol]] = field(default_factory=dict)

    def render_skeleton(self, max_chars: int = 12_000) -> str:
        file_paths = sorted(self.by_file)
        blocks: list[str] = []
        total = 0
        for i, file_path in enumerate(file_paths):
            symbol_lines = [
                f"{'    ' if s.kind == SymbolKind.METHOD else '  '}{s.signature or s.name}"
                for s in self.by_file[file_path]
            ]
            block = "\n".join([file_path, *symbol_lines])
            if total + len(block) + 1 > max_chars:
                blocks.append(f"... ({len(file_paths) - i} more files omitted)")
                break
            blocks.append(block)
            total += len(block) + 1
        return "\n".join(blocks)


def build_repo_map(files: list[SourceFile]) -> RepoMap:
    # Parses whole files, independent of chunk boundaries, so a symbol is
    # found exactly once regardless of how the chunker later splits it.
    file_tree = build_file_tree(sorted(f.path for f in files))
    symbols: list[Symbol] = []
    by_file: dict[str, list[Symbol]] = {}

    for file in files:
        file_symbols = symbols_for_file(file)
        if file_symbols:
            by_file[file.path] = file_symbols
            symbols.extend(file_symbols)

    return RepoMap(file_tree=file_tree, symbols=symbols, by_file=by_file)
