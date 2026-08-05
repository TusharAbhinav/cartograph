# src/cartograph/agent/groundedness.py
# Verifies every citation resolves to real file:line, and flags symbols the
# model claims exist but don't — over structured fields, not scraped prose.

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.cartograph.models import Citation


@dataclass
class GroundednessResult:
    grounded: bool
    citations: list[Citation] = field(default_factory=list)
    invented_symbols: list[str] = field(default_factory=list)
    bad_citations: list[Citation] = field(default_factory=list)


def verify_citations(citations: list[Citation], valid_files: set[str],
                     file_line_counts: dict[str, int]) -> tuple[list[Citation], list[Citation]]:
    # Valid means the file exists AND the line is within its length.
    valid_citations = []
    bad_citations = []

    for citation in citations:
        if citation.file_path in valid_files:
            if 1 <= citation.start_line <= file_line_counts[citation.file_path]:
                valid_citations.append(citation)
            else:
                bad_citations.append(citation)
        else:
            bad_citations.append(citation)

    return valid_citations, bad_citations


def find_invented_symbols(referenced_symbols: list[str], known_symbols: set[str],
                          cited_text: str = "") -> list[str]:
    # A qualified name like "Worker.drain" is accepted when both halves are
    # real. cited_text is a fallback: if the symbol table's tree-sitter
    # queries missed a construct, the source itself is the better authority.
    invented = []
    for symbol in referenced_symbols:
        if symbol in known_symbols:
            continue
        owner, _, member = symbol.rpartition(".")
        if owner and member and owner in known_symbols and member in known_symbols:
            continue
        if cited_text and _appears_verbatim(symbol, cited_text):
            continue
        invented.append(symbol)
    return invented


def _appears_verbatim(symbol: str, text: str) -> bool:
    # Anchored on non-identifier chars rather than \b, since \b doesn't
    # treat a leading `$` (as in `$fetch`) as a word boundary.
    name = symbol.rpartition(".")[2] or symbol
    if not name:
        return False
    return re.search(rf"(?<![\w$]){re.escape(name)}(?![\w$])", text) is not None


def check_groundedness(citations: list[Citation], referenced_symbols: list[str],
                       valid_files: set[str], file_line_counts: dict[str, int],
                       known_symbols: set[str], needs_citations: bool = True,
                       cited_text: str = "") -> GroundednessResult:
    # needs_citations is the model's own declaration — a greeting has
    # nothing to cite, so it's exempt from "must have >=1 valid citation"
    # but still fails on any bad citation or invented symbol.
    valid_citations, bad_citations = verify_citations(citations, valid_files, file_line_counts)
    invented_symbols = find_invented_symbols(referenced_symbols, known_symbols, cited_text)

    grounded = (
        (not bad_citations)
        and (not invented_symbols)
        and (not needs_citations or len(valid_citations) > 0)
    )

    return GroundednessResult(
        grounded=grounded,
        citations=valid_citations,
        bad_citations=bad_citations,
        invented_symbols=invented_symbols,
    )
