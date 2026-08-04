# src/cartograph/index/graph_helpers.py
# Regex-based import/call extraction and symbol resolution used only by
# graph.py's build_graph(). Kept separate so graph.py reads as the public API.

from __future__ import annotations
import bisect
import re
from src.cartograph.models import Chunk, Symbol

_IMPORT_PATTERNS: dict[str, list[re.Pattern]] = {
    "python": [
        re.compile(r"^\s*import\s+([\w.]+)", re.MULTILINE),
        re.compile(r"^\s*from\s+([\w.]+)\s+import", re.MULTILINE),
    ],
    "javascript": [
        re.compile(r"""import\s+(?:[\w*\s{},]+\s+from\s+)?['"]([^'"]+)['"]"""),
        re.compile(r"""require\(\s*['"]([^'"]+)['"]\s*\)"""),
    ],
}
_IMPORT_PATTERNS["typescript"] = _IMPORT_PATTERNS["javascript"]

_GO_IMPORT_BLOCK = re.compile(r"import\s*\((.*?)\)", re.DOTALL)
_GO_IMPORT_SINGLE = re.compile(r'import\s+"([^"]+)"')
_GO_QUOTED = re.compile(r'"([^"]+)"')


def extract_imports(chunk: Chunk) -> list[str]:
    if chunk.language == "go":
        targets = list(_GO_IMPORT_SINGLE.findall(chunk.code))
        for block in _GO_IMPORT_BLOCK.finditer(chunk.code):
            targets.extend(_GO_QUOTED.findall(block.group(1)))
        return targets

    patterns = _IMPORT_PATTERNS.get(chunk.language, [])
    return [target for pattern in patterns for target in pattern.findall(chunk.code)]


# extract_imports returns the imported MODULE; these return the NAMES bound
# into scope by it, which groundedness needs to accept a real import as a
# legitimate reference even though it isn't defined in this repo.
_JS_NAMED_IMPORT = re.compile(r"import\s+([^;'\"]+?)\s+from\s+['\"]", re.DOTALL)
_JS_BRACE_GROUP = re.compile(r"\{([^}]*)\}")
_PY_FROM_IMPORT = re.compile(r"^\s*from\s+[\w.]+\s+import\s+([^\n#]+)", re.MULTILINE)
_PY_PLAIN_IMPORT = re.compile(r"^\s*import\s+([^\n#]+)", re.MULTILINE)
_IDENT = re.compile(r"^[A-Za-z_]\w*$")


def _clean_alias(fragment: str) -> str | None:
    # "Foo as Bar" -> "Bar"; "Foo" -> "Foo"; non-identifier -> None.
    part = fragment.strip()
    if not part or part == "*":
        return None
    # "X as Y" binds Y; the trailing name is what's actually in scope.
    name = part.split(" as ")[-1].strip() if " as " in part else part
    # A dotted python import ("os.path") binds only its first segment.
    name = name.split(".")[0].strip()
    return name if _IDENT.match(name) else None


def extract_imported_names(chunk: Chunk) -> list[str]:
    # Deliberately permissive: under-collecting flags real library symbols
    # as invented, which is the failure that actually erodes trust.
    names: list[str] = []
    code = chunk.code

    if chunk.language in ("javascript", "typescript"):
        for clause in _JS_NAMED_IMPORT.findall(code):
            # `import Default, { A, B as C } from "mod"` -> Default, A, C
            for group in _JS_BRACE_GROUP.findall(clause):
                names.extend(filter(None, (_clean_alias(p) for p in group.split(","))))
            outside = _JS_BRACE_GROUP.sub("", clause)
            for part in outside.split(","):
                part = part.replace("* as", "").strip()
                cleaned = _clean_alias(part)
                if cleaned:
                    names.append(cleaned)

    elif chunk.language == "python":
        for clause in _PY_FROM_IMPORT.findall(code):
            names.extend(filter(None, (_clean_alias(p) for p in clause.split(","))))
        for clause in _PY_PLAIN_IMPORT.findall(code):
            names.extend(filter(None, (_clean_alias(p) for p in clause.split(","))))

    elif chunk.language == "go":
        # A Go import binds the package's final path segment ("net/http" ->
        # "http"), unless it's explicitly aliased.
        for target in extract_imports(chunk):
            segment = target.rstrip("/").split("/")[-1]
            if _IDENT.match(segment):
                names.append(segment)

    return names


_CALL_RE = re.compile(r"\b([A-Za-z_]\w*)\s*\(")
_DEF_KEYWORDS = {"def", "class", "function", "func", "fn"}


def extract_calls(chunk: Chunk, known_symbols: set[str]) -> list[str]:
    # Restricted to known_symbols so this stays about THIS codebase, not
    # every built-in/stdlib call. Heuristic — no full type resolution.
    return sorted({name for name, _ in iter_calls(chunk, known_symbols)})


def iter_calls(chunk: Chunk, known_symbols: set[str]):
    # Line is computed per-call, not the chunk's start_line, since a chunk
    # can span more than one function.
    for match in _CALL_RE.finditer(chunk.code):
        name = match.group(1)
        if name not in known_symbols:
            continue
        # skip "def foo(" / "function foo(" — a definition, not a call
        preceding = chunk.code[:match.start()].rstrip()
        prev_word = preceding.rsplit(maxsplit=1)[-1] if preceding else ""
        if prev_word in _DEF_KEYWORDS:
            continue
        line = chunk.start_line + chunk.code.count("\n", 0, match.start())
        yield name, line


def qualify(symbol: Symbol) -> str:
    # A unique id per real definition, so two symbols sharing a bare name
    # (two files each defining `greet`) live in separate graph buckets.
    label = f"{symbol.parent}.{symbol.name}" if symbol.parent else symbol.name
    return f"{symbol.file_path}::{label}"


def symbols_by_file(symbols: list[Symbol]) -> dict[str, list[Symbol]]:
    by_file: dict[str, list[Symbol]] = {}
    for symbol in symbols:
        by_file.setdefault(symbol.file_path, []).append(symbol)
    for group in by_file.values():
        group.sort(key=lambda s: s.line)
    return by_file


def enclosing_symbol(by_file: dict[str, list[Symbol]], file_path: str, line: int) -> Symbol | None:
    # The symbol whose body this line falls inside: the closest definition
    # line at-or-before `line`. None if line precedes any symbol (imports).
    group = by_file.get(file_path)
    if not group:
        return None
    lines = [s.line for s in group]
    pos = bisect.bisect_right(lines, line)
    return group[pos - 1] if pos > 0 else None


def resolve_callee(by_name: dict[str, list[Symbol]], name: str, calling_file: str) -> list[Symbol]:
    # A bare call-site name is ambiguous with no import context: prefer a
    # same-file candidate (the common case), else fall back to every match.
    candidates = by_name.get(name, [])
    if len(candidates) <= 1:
        return candidates
    same_file = [c for c in candidates if c.file_path == calling_file]
    return same_file or candidates
