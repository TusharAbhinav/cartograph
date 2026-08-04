# src/cartograph/index/graph.py
# Who imports what, and who calls what — turns "find a function" into
# "trace how auth flows through the system"; needs reachability, not similarity.

from __future__ import annotations
from dataclasses import dataclass, field
from src.cartograph.index.graph_helpers import (
    enclosing_symbol,
    extract_imported_names,
    extract_imports,
    iter_calls,
    qualify,
    resolve_callee,
    symbols_by_file,
)
from src.cartograph.models import Chunk, Symbol, GraphEdge

__all__ = ["CodeGraph", "build_graph", "extract_imported_names"]


@dataclass
class CodeGraph:
    edges: list[GraphEdge] = field(default_factory=list)
    # Indexes are keyed by QUALIFIED symbol id ("file_path::[parent.]name"),
    # so two unrelated symbols sharing a bare name (two `greet`s) get
    # separate buckets instead of silently merging into one.
    _calls_out: dict[str, list[str]] = field(default_factory=dict)
    _calls_in: dict[str, list[str]] = field(default_factory=dict)
    _imports: dict[str, list[str]] = field(default_factory=dict)
    # bare name -> every qualified id sharing it (len > 1 = a real collision)
    _by_name: dict[str, list[str]] = field(default_factory=dict)
    _bare_name: dict[str, str] = field(default_factory=dict)
    _symbols: dict[str, Symbol] = field(default_factory=dict)

    def _resolve(self, symbol: str) -> list[str]:
        # A bare name may match several definitions; a qualified id matches itself.
        if symbol in self._bare_name:
            return [symbol]
        return self._by_name.get(symbol, [symbol])

    def callers_of(self, symbol: str) -> list[str]:
        # A bare name matching multiple definitions returns the union of
        # all their callers — an ambiguous name can't be split further
        # without a qualified id (see is_ambiguous()).
        result: set[str] = set()
        for key in self._resolve(symbol):
            result.update(self._bare_name.get(c, c) for c in self._calls_in.get(key, []))
        return sorted(result)

    def callees_of(self, symbol: str) -> list[str]:
        result: set[str] = set()
        for key in self._resolve(symbol):
            result.update(self._bare_name.get(c, c) for c in self._calls_out.get(key, []))
        return sorted(result)

    def imports_of(self, file_path: str) -> list[str]:
        return self._imports.get(file_path, [])

    def is_ambiguous(self, name: str) -> bool:
        # More than one distinct symbol shares this bare name; callers_of
        # returns a merged union in that case. Use definitions_of instead.
        return len(self._by_name.get(name, [])) > 1

    def definitions_of(self, name: str) -> list[str]:
        return self._by_name.get(name, [])

    def callers_of_detailed(self, symbol: str) -> list[dict]:
        # Like callers_of, but each caller's file comes straight off its own
        # qualified id instead of re-matching a bare name against repo_map,
        # which would hit the same collision problem this module fixes.
        result = []
        for key in self._resolve(symbol):
            for caller_key in self._calls_in.get(key, []):
                caller_symbol = self._symbols.get(caller_key)
                if caller_symbol is not None:
                    result.append({
                        "file": caller_symbol.file_path,
                        "parent": caller_symbol.parent,
                        "symbol": caller_symbol.name,
                    })
        return result


def build_graph(chunks: list[Chunk], symbols: list[Symbol]) -> CodeGraph:
    # "Which symbol is this chunk inside" is derived from `symbols` by line
    # position (enclosing_symbol), since chunker.py doesn't tag chunks with
    # a symbol name.
    known = {s.name for s in symbols}
    by_file = symbols_by_file(symbols)
    by_name: dict[str, list[Symbol]] = {}
    for s in symbols:
        by_name.setdefault(s.name, []).append(s)

    edges: list[GraphEdge] = []
    calls_out: dict[str, set[str]] = {}
    calls_in: dict[str, set[str]] = {}
    imports: dict[str, set[str]] = {}

    for chunk in chunks:
        for target in extract_imports(chunk):
            edges.append(GraphEdge(src=chunk.file_path, dst=target, kind="imports"))
            imports.setdefault(chunk.file_path, set()).add(target)

        for callee_name, line in iter_calls(chunk, known):
            caller_symbol = enclosing_symbol(by_file, chunk.file_path, line)
            if caller_symbol is None:
                continue  # no enclosing symbol (e.g. a top-level import line)
            caller_key = qualify(caller_symbol)

            for callee_symbol in resolve_callee(by_name, callee_name, chunk.file_path):
                if callee_symbol is caller_symbol:
                    continue  # recursion / a def-line false match
                callee_key = qualify(callee_symbol)
                edges.append(GraphEdge(src=caller_key, dst=callee_key, kind="calls"))
                calls_out.setdefault(caller_key, set()).add(callee_key)
                calls_in.setdefault(callee_key, set()).add(caller_key)

    by_name_keys = {name: [qualify(s) for s in syms] for name, syms in by_name.items()}
    bare_name = {qualify(s): s.name for s in symbols}
    qualified_symbols = {qualify(s): s for s in symbols}

    return CodeGraph(
        edges=edges,
        _calls_out={k: sorted(v) for k, v in calls_out.items()},
        _calls_in={k: sorted(v) for k, v in calls_in.items()},
        _imports={k: sorted(v) for k, v in imports.items()},
        _by_name=by_name_keys,
        _bare_name=bare_name,
        _symbols=qualified_symbols,
    )
