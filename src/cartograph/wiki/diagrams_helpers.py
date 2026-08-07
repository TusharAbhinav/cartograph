# src/cartograph/wiki/diagrams_helpers.py
# Import-target resolution and id sanitizing used only by diagrams.py.

from __future__ import annotations

import posixpath
import re

from src.cartograph.index.repo_map import RepoMap

SOURCE_SUFFIXES = (".py", ".ts", ".tsx", ".js", ".jsx", ".go")


def internal_module_map(repo_map: RepoMap) -> dict[str, str]:
    # Maps every plausible import spelling to its real file path, so
    # module_dependency_diagram can filter out external/stdlib deps.
    mapping: dict[str, str] = {}
    for file_path in repo_map.by_file:
        stem = file_path.removesuffix(".py")
        dotted = stem.replace("/", ".")
        for spelling in (dotted, f"src.{dotted}", stem, stem.split("/")[-1]):
            mapping[spelling] = file_path
    return mapping


def resolve_relative_import(src_file: str, target: str, known_files: set[str]) -> str | None:
    # JS/TS/Go resolve imports relative to the importing file, unlike
    # Python's absolute dotted imports; TS also often imports a .ts file
    # by its compiled .js name, so every real source suffix is tried.
    if not target.startswith(("./", "../")):
        return None  # bare specifier: an external package, not this repo's own file

    joined = posixpath.normpath(posixpath.join(posixpath.dirname(src_file), target))
    stem = joined
    for suf in SOURCE_SUFFIXES:
        if stem.endswith(suf):
            stem = stem[: -len(suf)]
            break
    for suf in SOURCE_SUFFIXES:
        if stem + suf in known_files:
            return stem + suf
        indexed = posixpath.join(stem, "index" + suf)
        if indexed in known_files:
            return indexed
    return None


def sanitize_mermaid_id(name: str) -> str:
    # Mermaid node ids can't contain /, ., -, spaces; the label stays readable.
    safe = re.sub(r"[^0-9a-zA-Z_]", "_", name)
    if not safe or safe[0].isdigit():
        safe = f"n_{safe}"
    return safe
