"""Select named function and type declarations from each grammar's syntax tree."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

from lintpolicy.polyglot.sources import Source, line, node_text, walk_nodes

if TYPE_CHECKING:
    from tree_sitter import Node

SCRIPT_FUNCTIONS = frozenset({"function_declaration", "generator_function_declaration", "method_definition"})
C_FUNCTIONS = frozenset({"function_definition"})
FUNCTIONS = {
    "javascript": SCRIPT_FUNCTIONS,
    "typescript": SCRIPT_FUNCTIONS,
    "go": frozenset({"function_declaration", "method_declaration"}),
    "swift": frozenset({"function_declaration", "init_declaration", "deinit_declaration", "subscript_declaration"}),
    "shell": C_FUNCTIONS,
    "c": C_FUNCTIONS,
    "cpp": C_FUNCTIONS,
    "cuda": C_FUNCTIONS,
    "glsl": C_FUNCTIONS,
    "rust": frozenset({"function_item"}),
    "csharp": frozenset({"method_declaration", "constructor_declaration", "local_function_statement"}),
    "dart": frozenset({"function_signature"}),
    "matlab": C_FUNCTIONS,
    "objc": C_FUNCTIONS | {"method_definition"},
    "kotlin": frozenset({"function_declaration"}),
    "ruby": frozenset({"method", "singleton_method"}),
    "perl": frozenset({"subroutine_declaration_statement"}),
    "php": C_FUNCTIONS | {"method_declaration"},
    "fortran": frozenset({"function", "subroutine"}),
    "powershell": frozenset({"function_statement"}),
}
SCRIPT_TYPES = frozenset(
    {"class_declaration", "abstract_class_declaration", "interface_declaration", "enum_declaration"}
)
TYPES = {
    "javascript": SCRIPT_TYPES,
    "typescript": SCRIPT_TYPES,
    "go": frozenset({"type_spec", "type_alias"}),
    "swift": frozenset({"class_declaration", "protocol_declaration"}),
    "rust": frozenset({"struct_item", "enum_item", "trait_item", "union_item"}),
    "csharp": frozenset({"class_declaration", "struct_declaration", "interface_declaration", "record_declaration"}),
    "dart": frozenset({"class_definition", "enum_declaration", "mixin_declaration"}),
    "kotlin": frozenset({"class_declaration", "object_declaration"}),
}
SCRIPT_BINDINGS = frozenset({"variable_declarator", "public_field_definition", "field_definition"})
SCRIPT_VALUES = frozenset({"arrow_function", "function_expression", "generator_function", "class"})
NAME_NODES = frozenset({"simple_identifier", "identifier", "operator", "function_name", "type_identifier"})
SWIFT_SPECIAL = {"init_declaration": "init", "deinit_declaration": "deinit", "subscript_declaration": "subscript"}


@dataclass(frozen=True)
class Definition:
    """One named declaration and the node where leading docs attach."""

    kind: str
    name: str
    node: Node
    head: Node
    end: Node

    @property
    def length(self) -> int:
        """Count inclusive physical lines, excluding decorators before the declaration."""
        start = self.node
        while start.children and start.children[0].type in {"decorator", "attribute_list", "modifiers"}:
            start = start.children[0].next_sibling
        end = self.end.end_point
        return end.row - start.start_point.row + bool(end.column)


def definitions(source: Source) -> Iterator[Definition]:
    """Yield recognized definitions in source order, skipping damaged nodes."""
    functions = FUNCTIONS.get(source.language, ())
    types = TYPES.get(source.language, ())
    if not functions and not types:
        return
    for node in walk_nodes(source.root):
        kind = _kind(node, functions, types)
        if kind and not node.has_error:
            end = _end(node)
            if end is not None:
                yield Definition(kind, _qualified_name(node), node, _doc_head(node), end)


def _kind(node: Node, functions: frozenset[str], types: frozenset[str]) -> str:
    """Recognize a function, a named type, or a named script initializer."""
    if node.type in functions:
        return "function"
    if node.type in types:
        if any(child.type == "extension" for child in node.children):
            return ""
        return "type"
    value = node.child_by_field_name("value") if node.type in SCRIPT_BINDINGS else None
    if value is not None and value.type in SCRIPT_VALUES:
        return "type" if value.type == "class" else "function"
    return ""


def _end(node: Node) -> Node | None:
    """Find the body sibling for Dart and skip bodyless Go declarations."""
    if node.type == "function_signature":
        carrier = node.parent if node.parent.type == "method_signature" else node
        body = carrier.next_named_sibling
        return body if body is not None and body.type == "function_body" and not body.has_error else None
    if node.type in {"function_declaration", "method_declaration"} and node.child_by_field_name("body") is None:
        if not any(child.type in {"function_body", "arrow_expression_clause"} for child in node.named_children):
            return None
    return node


def _doc_head(node: Node) -> Node:
    """Walk through wrappers such as exports, bindings, templates, and single Go type specs."""
    parent = node.parent
    if parent is None:
        return node
    if parent.type in {
        "export_statement",
        "lexical_declaration",
        "variable_declaration",
        "template_declaration",
        "method_signature",
    }:
        return _doc_head(parent)
    if parent.type == "type_declaration" and not any(child.type == "(" for child in parent.children):
        return parent
    return node


def _name(node: Node) -> str:
    """Read the declaration name through its grammar's name or declarator fields."""
    if node.type in SWIFT_SPECIAL:
        return SWIFT_SPECIAL[node.type]
    for field in ("name", "property", "declarator"):
        child = node.child_by_field_name(field)
        if child is not None:
            return _name(child) if field == "declarator" else node_text(child)
    for child in node.named_children:
        if child.type in NAME_NODES:
            return node_text(child)
        if child.type in {"function_statement", "subroutine_statement"}:
            return _name(child)
    return node_text(node) if not node.child_count else node.type


def _qualified_name(node: Node) -> str:
    """Qualify functions by their enclosing declared type and Go receiver type."""
    name = _name(node)
    receiver = node.child_by_field_name("receiver")
    if receiver is not None:
        types = (child for child in walk_nodes(receiver) if child.type == "type_identifier")
        first = next(types, None)
        if first is not None:
            return f"{node_text(first)}.{name}"
    parent = node.parent
    while parent is not None:
        if parent.type in SCRIPT_TYPES | {
            "class_definition",
            "class_specifier",
            "impl_item",
            "struct_declaration",
            "class",
        }:
            qualifier = parent.child_by_field_name("type") or parent
            return f"{_name(qualifier)}.{name}"
        parent = parent.parent
    return name


def function_spans(source: Source) -> Iterator[tuple[str, int, int]]:
    """Yield stable measurement names, starting lines, and inclusive lengths."""
    for item in definitions(source):
        if item.kind == "function":
            yield item.name, line(item.node), item.length
