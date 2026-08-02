# src/cartograph/ingest/parsing.py
# One tree-sitter parse per file gives the exact byte range of every
# definition, so chunker.py can chunk along real syntax boundaries.

from __future__ import annotations

from src.cartograph.ingest.parsing_helpers import (
    HANDLERS,
    GRAMMAR_BY_SUFFIX,
    Definition,
    get_parser,
)

__all__ = ["Definition", "is_supported", "parse_definitions"]


def is_supported(suffix: str) -> bool:
    return suffix in GRAMMAR_BY_SUFFIX


def parse_definitions(text: str, suffix: str) -> list[Definition]:
    # `suffix` must satisfy is_supported() first. Can legitimately return
    # [] for a supported suffix (e.g. a file with only imports/constants).
    grammar = GRAMMAR_BY_SUFFIX[suffix]
    handler = HANDLERS[grammar]
    source = text.encode("utf-8")
    tree = get_parser(grammar).parse(source)
    defs = handler(tree, source)
    return sorted(defs, key=lambda d: d.start_byte)
