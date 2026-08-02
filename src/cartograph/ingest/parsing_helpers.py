# src/cartograph/ingest/parsing_helpers.py
# Per-language tree-sitter queries and grammar/parser caching, used only by
# parsing.py's parse_definitions().

from __future__ import annotations
from dataclasses import dataclass
from functools import lru_cache

from tree_sitter import Language, Node, Parser, Query, QueryCursor
from tree_sitter_language_pack import get_language

from src.cartograph.models import SymbolKind

# file suffix -> tree-sitter grammar name. .ts/.tsx need distinct grammars
# (tsx adds JSX on top of TS syntax); .js/.jsx share the "javascript" grammar,
# which parses JSX natively.
GRAMMAR_BY_SUFFIX = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".go": "go",
}

_FUNCTION_LIKE = {"function_definition", "function_declaration", "method_definition",
                  "function_expression", "arrow_function"}
_CLASS_LIKE = {"class_definition", "class_declaration"}


@dataclass
class Definition:
    name: str
    kind: SymbolKind          # FUNCTION, METHOD, or CLASS
    parent: str | None        # enclosing class name, for METHOD
    start_byte: int
    end_byte: int


@lru_cache(maxsize=None)
def get_language_cached(grammar: str) -> Language:
    return get_language(grammar)


@lru_cache(maxsize=None)
def get_parser(grammar: str) -> Parser:
    parser = Parser()
    parser.language = get_language_cached(grammar)
    return parser


@lru_cache(maxsize=None)
def _get_query(grammar: str, pattern: str) -> Query:
    return Query(get_language_cached(grammar), pattern)


def _nearest_container(node: Node, types: set[str]) -> Node | None:
    # Walk up from node's parent; the first ancestor whose type is in
    # `types`, or None if the definition is at the top level.
    parent = node.parent
    while parent is not None:
        if parent.type in types:
            return parent
        parent = parent.parent
    return None


def _text(source: bytes, node: Node) -> str:
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def definitions_python(tree, source: bytes) -> list[Definition]:
    query = _get_query("python", """
        (function_definition name: (identifier) @name) @def
        (class_definition name: (identifier) @name) @def
    """)
    defs: list[Definition] = []
    for _, captures in QueryCursor(query).matches(tree.root_node):
        node = captures["def"][0]
        name = _text(source, captures["name"][0])
        container = _nearest_container(node, _FUNCTION_LIKE | _CLASS_LIKE)

        if node.type == "class_definition":
            if container is not None:
                continue  # nested class — out of scope, kept pragmatic
            defs.append(Definition(name, SymbolKind.CLASS, None, node.start_byte, node.end_byte))
        else:
            if container is None:
                defs.append(Definition(name, SymbolKind.FUNCTION, None, node.start_byte, node.end_byte))
            elif container.type == "class_definition":
                parent_name = _text(source, container.child_by_field_name("name"))
                defs.append(Definition(name, SymbolKind.METHOD, parent_name, node.start_byte, node.end_byte))
            # else: nested inside a function — a closure, skip
    return defs


def definitions_js_like(tree, source: bytes, grammar: str) -> list[Definition]:
    # interface/type/enum are captured because in TypeScript they ARE the
    # architecture; the javascript grammar has no such nodes, so those
    # patterns are TS/TSX-only.
    patterns = """
        (function_declaration name: (_) @name) @def
        (class_declaration name: (_) @name) @def
        (method_definition name: (_) @name) @def
        (variable_declarator name: (_) @name value: [(arrow_function) (function_expression)]) @def
        (variable_declarator name: (_) @name value: [(object) (array) (call_expression)]) @def
        (variable_declarator name: (_) @name value: [(identifier) (member_expression) (await_expression)]) @def
    """
    if grammar in ("typescript", "tsx"):
        patterns += """
        (interface_declaration name: (_) @name) @def
        (type_alias_declaration name: (_) @name) @def
        (enum_declaration name: (_) @name) @def
        """
    query = _get_query(grammar, patterns)
    defs: list[Definition] = []
    for _, captures in QueryCursor(query).matches(tree.root_node):
        node = captures["def"][0]
        name = _text(source, captures["name"][0])
        container = _nearest_container(node, _FUNCTION_LIKE | _CLASS_LIKE)

        # A type definition, not a callable. CLASS is the closest existing
        # SymbolKind, and it makes render_skeleton indent members under it.
        if node.type in ("interface_declaration", "type_alias_declaration", "enum_declaration"):
            if container is not None:
                continue
            defs.append(Definition(name, SymbolKind.CLASS, None, node.start_byte, node.end_byte))
        elif node.type == "class_declaration":
            if container is not None:
                continue
            defs.append(Definition(name, SymbolKind.CLASS, None, node.start_byte, node.end_byte))
        elif node.type == "method_definition":
            # method_definition's immediate defining scope is always a class_body;
            # walk up one more level to the class_declaration for its name.
            class_node = _nearest_container(node, _CLASS_LIKE)
            parent_name = _text(source, class_node.child_by_field_name("name")) if class_node else None
            defs.append(Definition(name, SymbolKind.METHOD, parent_name, node.start_byte, node.end_byte))
        elif node.type == "function_declaration":
            if container is None:
                defs.append(Definition(name, SymbolKind.FUNCTION, None, node.start_byte, node.end_byte))
            # else: nested inside a function/method — a closure, skip
        else:
            # a const/let/var — widen the span to the full statement
            # (declaration keyword + "export", if any) so the signature reads
            # "export const Foo = (...) =>" not just "Foo:".
            if container is not None:
                continue  # nested inside a function/method — a closure, skip
            value = node.child_by_field_name("value")
            # `const TEMPLATES = {...}` is a data table, not a callable, so it
            # isn't a FUNCTION, but it's still worth indexing under OTHER.
            kind = (
                SymbolKind.FUNCTION
                if value is not None and value.type in ("arrow_function", "function_expression")
                else SymbolKind.OTHER
            )
            stmt = node.parent  # lexical_declaration / variable_declaration
            if stmt.parent is not None and stmt.parent.type == "export_statement":
                stmt = stmt.parent
            defs.append(Definition(name, kind, None, stmt.start_byte, stmt.end_byte))
    return defs


def definitions_go(tree, source: bytes) -> list[Definition]:
    # type_spec covers struct/interface/alias declarations — in Go these are
    # the architecture, and skipping them broke the "Owner.member" qualified
    # name check since a method's receiver type was never a known symbol.
    query = _get_query("go", """
        (function_declaration name: (_) @name) @def
        (method_declaration name: (_) @name) @def
        (type_spec name: (_) @name) @def
    """)
    defs: list[Definition] = []
    for _, captures in QueryCursor(query).matches(tree.root_node):
        node = captures["def"][0]
        name = _text(source, captures["name"][0])
        if node.type == "type_spec":
            defs.append(Definition(name, SymbolKind.CLASS, None, node.start_byte, node.end_byte))
        elif node.type == "function_declaration":
            defs.append(Definition(name, SymbolKind.FUNCTION, None, node.start_byte, node.end_byte))
        else:
            receiver = node.child_by_field_name("receiver")
            recv_type = receiver.named_children[0].child_by_field_name("type") if receiver else None
            parent_name = _text(source, recv_type).lstrip("*") if recv_type else None
            defs.append(Definition(name, SymbolKind.METHOD, parent_name, node.start_byte, node.end_byte))
    return defs


HANDLERS = {
    "python": definitions_python,
    "javascript": lambda tree, source: definitions_js_like(tree, source, "javascript"),
    "typescript": lambda tree, source: definitions_js_like(tree, source, "typescript"),
    "tsx": lambda tree, source: definitions_js_like(tree, source, "tsx"),
    "go": definitions_go,
}
