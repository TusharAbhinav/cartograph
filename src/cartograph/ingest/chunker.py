# src/cartograph/ingest/chunker.py
# Splits each source file into structural chunks, not arbitrary character
# windows, using LangChain's language-aware splitter where supported.

from __future__ import annotations

from src.cartograph.ingest.chunker_helpers import LANGUAGE_MAP, chunk_fallback, chunk_structural
from src.cartograph.ingest.loader import SourceFile
from src.cartograph.models import Chunk

__all__ = ["chunk_file", "chunk_repo"]


def chunk_file(file: SourceFile) -> list[Chunk]:
    if file.language in LANGUAGE_MAP:
        return chunk_structural(file)
    else:
        return chunk_fallback(file)


def chunk_repo(files: list[SourceFile]) -> list[Chunk]:
    all_chunks = []
    for file in files:
        if not file.text.strip():
            continue
        try:
            chunks = chunk_file(file)
            all_chunks.extend(chunks)
        except Exception as e:
            print(f"Error chunking file {file.path}: {e}")
    return all_chunks
