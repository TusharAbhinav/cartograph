# src/cartograph/ingest/chunker_helpers.py
# The two splitting strategies (structural / fallback) and the shared
# assembly logic, used only by chunker.py's chunk_file().

from __future__ import annotations
import hashlib

from langchain_text_splitters import Language, RecursiveCharacterTextSplitter
from src.cartograph.ingest.loader import SourceFile
from src.cartograph.models import Chunk

# Languages LangChain's splitter supports well (extend as needed). Maps our
# language names (from loader.detect_language) to LangChain's Language enum,
# whose values don't always match ours (e.g. "js"/"ts").
LANGUAGE_MAP = {
    "python": Language.PYTHON,
    "javascript": Language.JS,
    "typescript": Language.TS,
    "java": Language.JAVA,
    "go": Language.GO,
    "rust": Language.RUST,
    "cpp": Language.CPP,
    "c": Language.C,
    "ruby": Language.RUBY,
    "php": Language.PHP,
    "csharp": Language.CSHARP,
    "kotlin": Language.KOTLIN,
    "swift": Language.SWIFT,
    "scala": Language.SCALA,
}


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def build_chunks(file: SourceFile, splitter: RecursiveCharacterTextSplitter) -> list[Chunk]:
    # Start/end lines come from each split's actual offset in the original
    # text (LangChain's start-index tracking), not summed lengths — overlap
    # means splits aren't contiguous.
    chunks: list[Chunk] = []
    for doc in splitter.create_documents([file.text]):
        code = doc.page_content
        start_offset = doc.metadata["start_index"]
        end_offset = start_offset + len(code)
        start_line = file.text.count("\n", 0, start_offset) + 1
        end_line = file.text.count("\n", 0, end_offset) + 1
        chash = content_hash(code)
        chunks.append(
            Chunk(
                id=f"{file.path}::{start_line}::{chash}",
                file_path=file.path,
                start_line=start_line,
                end_line=end_line,
                content_hash=chash,
                language=file.language,
                code=code,
            )
        )
    return chunks


def chunk_structural(file: SourceFile) -> list[Chunk]:
    # from_language splits on language-aware separators (def/class/etc.), so
    # chunks tend to align to functions/classes. Approximate, not exact —
    # exact symbol boundaries are repo_map.py's job via tree-sitter.
    file_language = file.language
    if file_language not in LANGUAGE_MAP:
        raise ValueError(f"Language {file_language} not supported for structural chunking.")
    splitter = RecursiveCharacterTextSplitter.from_language(
        language=LANGUAGE_MAP[file_language],
        chunk_size=1000,
        chunk_overlap=200,
        add_start_index=True,
    )
    return build_chunks(file, splitter)


def chunk_fallback(file: SourceFile) -> list[Chunk]:
    # For languages LangChain doesn't support: a plain recursive char
    # splitter with overlap.
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        add_start_index=True,
    )
    return build_chunks(file, splitter)
