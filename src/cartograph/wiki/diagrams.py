# src/cartograph/wiki/diagrams.py
# Mermaid diagrams built from the real call/import graph, never hallucinated
# by the LLM, so the boxes and arrows reflect actual code relationships.

from __future__ import annotations

from src.cartograph.index.graph import CodeGraph
from src.cartograph.index.repo_map import RepoMap
from src.cartograph.wiki.diagrams_helpers import (
    internal_module_map,
    resolve_relative_import,
    sanitize_mermaid_id,
)

__all__ = ["call_flow_diagram", "module_dependency_diagram", "sanitize_mermaid_id"]


def module_dependency_diagram(repo_map: RepoMap, graph: CodeGraph,
                              max_nodes: int = 20) -> str:
    internal = internal_module_map(repo_map)
    known_files = set(repo_map.by_file)
    edges: set[tuple[str, str]] = set()
    for e in graph.edges:
        if e.kind != "imports":
            continue
        # Two resolution models, tried in order: Python's absolute dotted
        # style (via the precomputed spelling table), then JS/TS/Go's
        # path-relative style (resolved against the importing file).
        target_file = internal.get(e.dst) or resolve_relative_import(e.src, e.dst, known_files)
        if target_file is None or target_file == e.src:
            continue  # external/stdlib dependency, or a (rare) self-import
        edges.add((e.src, target_file))

    if not edges:
        return "graph LR\n"

    # Cap to the most-connected nodes (by total in+out degree) so large
    # repos stay readable — a diagram's job is insight, not completeness.
    degree: dict[str, int] = {}
    for src, dst in edges:
        degree[src] = degree.get(src, 0) + 1
        degree[dst] = degree.get(dst, 0) + 1
    kept = {node for node, _ in sorted(degree.items(), key=lambda kv: -kv[1])[:max_nodes]}

    lines = ["graph LR"]
    for src, dst in sorted(edges):
        if src not in kept or dst not in kept:
            continue
        lines.append(f"  {sanitize_mermaid_id(src)}[{src}] --> {sanitize_mermaid_id(dst)}[{dst}]")
    return "\n".join(lines)


def call_flow_diagram(graph: CodeGraph, root_symbol: str, depth: int = 3,
                      max_nodes: int = 40) -> str:
    lines = ["graph TD"]
    visited = {root_symbol}
    seen_edges: set[tuple[str, str]] = set()
    frontier = [root_symbol]

    for _ in range(depth):
        if not frontier or len(visited) >= max_nodes:
            break
        next_frontier = []
        for node in frontier:
            for callee in graph.callees_of(node):
                if (node, callee) not in seen_edges:
                    seen_edges.add((node, callee))
                    lines.append(f"  {sanitize_mermaid_id(node)}[{node}] --> {sanitize_mermaid_id(callee)}[{callee}]")
                if callee not in visited and len(visited) < max_nodes:
                    visited.add(callee)
                    next_frontier.append(callee)
        frontier = next_frontier

    if len(lines) == 1:
        # root has no callees (a leaf) — still emit a valid single-node diagram
        lines.append(f"  {sanitize_mermaid_id(root_symbol)}[{root_symbol}]")
    return "\n".join(lines)
