# src/cartograph/index/repo_map_helpers.py
# Per-file symbol extraction and file-tree building, used only by
# repo_map.py's build_repo_map().

from __future__ import annotations
from pathlib import Path

from src.cartograph.ingest.loader import SourceFile
from src.cartograph.ingest.parsing import is_supported, parse_definitions
from src.cartograph.models import Symbol


def symbols_for_file(file: SourceFile) -> list[Symbol]:
    # Real tree-sitter parse; [] for languages without a grammar. In file
    # order, so a class appears just before its methods for render_skeleton.
    suffix = Path(file.path).suffix
    if not is_supported(suffix):
        return []
    source = file.text.encode("utf-8")
    symbols: list[Symbol] = []
    for defn in parse_definitions(file.text, suffix):
        line = source[:defn.start_byte].count(b"\n") + 1
        snippet = source[defn.start_byte:defn.end_byte].decode("utf-8", errors="replace")
        first_line = next((s.strip() for s in snippet.splitlines() if s.strip()), defn.name)
        signature = first_line.rstrip("{:").rstrip() or defn.name
        symbols.append(
            Symbol(name=defn.name, kind=defn.kind, file_path=file.path, line=line,
                   signature=signature, parent=defn.parent)
        )
    return symbols


def build_file_tree(file_paths: list[str]) -> dict:
    tree: dict = {}
    for path in file_paths:
        node = tree
        parts = path.split("/")
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = None
    return tree
