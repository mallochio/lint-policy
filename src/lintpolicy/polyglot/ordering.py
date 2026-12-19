"""Put static imports in the import region of script, Swift, and Dart files."""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

from lintpolicy.polyglot.comments import COMMENT_NODES
from lintpolicy.polyglot.sources import Source, line
from lintpolicy.reporting import Finding

if TYPE_CHECKING:
    from tree_sitter import Node

IMPORTS = {
    "typescript": "import_statement",
    "javascript": "import_statement",
    "swift": "import_declaration",
    "dart": "import_or_export",
}
PREAMBLE = COMMENT_NODES | {"hash_bang_line", "directive", "library_name", "part_directive"}


def ordering_findings(source: Source) -> Iterator[Finding]:
    """Yield static imports after other top-level declarations or statements."""
    import_kind = IMPORTS.get(source.language)
    if import_kind is None or source.root is None:
        return
    region = True
    for node in source.root.named_children:
        if node.type == import_kind and not node.has_error:
            if not region:
                yield Finding(
                    source.relative, line(node), "import is not at the top of the file; move it into the import region"
                )
        elif not _allows_preamble(node):
            region = False


def _allows_preamble(node: Node) -> bool:
    """Allow comments, shebangs, conditional Swift directives, and script prologues/re-exports."""
    if node.type in PREAMBLE:
        return True
    if node.type == "export_statement" and node.child_by_field_name("source") is not None:
        return True
    return node.type == "expression_statement" and bool(node.named_children) and node.named_children[0].type == "string"
