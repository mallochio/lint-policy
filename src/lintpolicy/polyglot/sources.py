"""Discover non-Python source files and parse them with bundled grammars."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from functools import cache, cached_property
from importlib import import_module
from typing import TYPE_CHECKING

from lintpolicy.config import Config
from lintpolicy.discovery import iter_source_files, relative_path, shebang_interpreter
from lintpolicy.languages import FILE_TYPES

if TYPE_CHECKING:
    from tree_sitter import Node, Parser


@dataclass(frozen=True)
class Source:
    """One UTF-8 source and the grammar used to interpret it, if any."""

    relative: str
    language: str
    grammar: str
    raw: bytes

    @cached_property
    def root(self) -> Node | None:
        """Parse on demand; file-length-only formats have no grammar."""
        return _parser(self.grammar).parse(self.raw).root_node if self.grammar else None


@cache
def _parser(grammar: str) -> Parser:
    """Load a bundled parser without importing native code for Python-only use."""
    try:
        pack = import_module("tree_sitter_language_pack")
    except ImportError as error:
        raise SystemExit("lintpolicy: install the [polyglot] extra to check non-Python syntax") from error
    return pack.get_parser(grammar)


def iter_sources(config: Config, roots: Sequence[str], exclude: Sequence[str]) -> Iterator[Source]:
    """Yield each enabled non-Python file; first configured language wins ambiguous suffixes.

    Extensionless files count by the interpreter on their ``#!`` line, such as Git hooks in Bash.
    """
    files: dict[str, tuple[str, str]] = {}
    for language in config.languages:
        for grammar, names in FILE_TYPES.get(language, {}).items():
            for name in names:
                files.setdefault(name, (language, grammar))
    if not files:
        return
    for path in iter_source_files(config.root, roots, exclude, frozenset(files)):
        language, grammar = (
            files.get(path.name) or files.get(path.suffix.lower()) or files[f"#!{shebang_interpreter(path)}"]
        )
        relative = relative_path(path, config.root)
        raw = path.read_bytes().removeprefix(b"\xef\xbb\xbf").replace(b"\r\n", b"\n")
        yield Source(relative, language, grammar, raw)


def walk_nodes(root: Node | None) -> Iterator[Node]:
    """Walk named nodes in source order, including nodes recovered from syntax errors."""
    stack = [root] if root is not None else []
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(node.named_children))


def node_text(node: Node) -> str:
    """Decode node text for diagnostics and directive matching."""
    return node.text.decode("utf-8", errors="replace")


def line(node: Node) -> int:
    """Return the one-based starting line for a node."""
    return node.start_point.row + 1
