"""Require leading documentation in ecosystems with a clear declaration convention."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import PurePosixPath

from lintpolicy.polyglot.comments import COMMENT_NODES, is_doc
from lintpolicy.polyglot.outline import Definition, definitions
from lintpolicy.polyglot.sources import Source, line, node_text
from lintpolicy.reporting import Finding

DOC_LANGUAGES = frozenset({"javascript", "typescript", "go", "swift", "rust", "dart", "csharp", "kotlin"})
TEST_NAMES = ("*.test.*", "*.spec.*", "*_test.go", "*_test.dart", "*Tests.swift")


def doc_findings(source: Source) -> Iterator[Finding]:
    """Yield missing type and function documentation in source files."""
    if source.language not in DOC_LANGUAGES or any(PurePosixPath(source.relative).match(name) for name in TEST_NAMES):
        return
    for item in definitions(source):
        if not _has_doc(source, item):
            yield Finding(source.relative, line(item.head), f"missing {item.kind} doc comment: {item.name}")


def _has_doc(source: Source, item: Definition) -> bool:
    """Look past attributes and decorators for the declaration's own docs."""
    head = item.head
    previous = head.prev_named_sibling
    while previous is not None and previous.type in {"attribute_item", "decorator", "annotation"}:
        head, previous = previous, previous.prev_named_sibling
    while (
        previous is not None and previous.type in COMMENT_NODES and previous.end_point.row >= head.start_point.row - 1
    ):
        if is_doc(source, previous):
            return source.language != "rust" or not node_text(previous).startswith(("//!", "/*!"))
        if source.language != "go":
            break
        head, previous = previous, previous.prev_named_sibling
    return False
