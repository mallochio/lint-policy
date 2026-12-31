"""Classify actual comment nodes and recognized tooling directives."""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

from lintpolicy.config import Config
from lintpolicy.directives import starts_with_directive
from lintpolicy.polyglot.sources import Source, line, node_text, walk_nodes
from lintpolicy.reporting import Finding

if TYPE_CHECKING:
    from tree_sitter import Node

COMMENT_NODES = frozenset(
    {
        "comment",
        "line_comment",
        "block_comment",
        "multiline_comment",
        "documentation_comment",
        "js_comment",
        "marginalia",
    }
)
SCRIPT_SUPPRESSIONS = (
    "eslint-disable",
    "eslint-disable-line",
    "eslint-disable-next-line",
    "eslint",
    "@ts-ignore",
    "@ts-expect-error",
    "@ts-nocheck",
    "prettier-ignore",
    "biome-ignore",
    "biome-ignore-all",
    "oxlint-disable",
    "oxlint-disable-line",
    "oxlint-disable-next-line",
    "deno-lint-ignore",
    "deno-lint-ignore-file",
    "istanbul ignore",
    "c8 ignore",
    "v8 ignore",
)
SCRIPT_ALLOWED = (
    "eslint-enable",
    "eslint-env",
    "global",
    "globals",
    "@ts-check",
    "<reference",
    "<amd-module",
    "@jsx",
    "@jsxImportSource",
    "@jsxRuntime",
    "@jsxFrag",
    "@type",
    "@satisfies",
    "#__PURE__",
    "@__PURE__",
    "#__NO_SIDE_EFFECTS__",
    "webpackChunkName",
    "webpackIgnore",
    "@vite-ignore",
)
SUPPRESSIONS = {
    "typescript": SCRIPT_SUPPRESSIONS,
    "javascript": SCRIPT_SUPPRESSIONS,
    "go": ("nolint", "lint:ignore", "lint:file-ignore", "#nosec", "nosec"),
    "swift": ("swiftlint:disable", "swiftformat:disable", "swift-format-ignore", "periphery:ignore"),
    "dart": ("ignore:", "ignore_for_file:"),
    "shell": ("shellcheck disable=",),
    "ruby": ("rubocop:disable", "rubocop:todo", "standard:disable"),
    "matlab": ("#ok",),
    "c": ("nolint", "nolintnextline", "nolintbegin"),
    "cpp": ("nolint", "nolintnextline", "nolintbegin"),
    "cuda": ("nolint", "nolintnextline", "nolintbegin"),
    "css": ("stylelint-disable", "stylelint-disable-line", "stylelint-disable-next-line"),
    "php": ("@phpstan-ignore", "@phpstan-ignore-next-line", "@phpstan-ignore-line", "@psalm-suppress"),
}
ALLOWED = {
    "typescript": SCRIPT_ALLOWED,
    "javascript": SCRIPT_ALLOWED,
    "go": ("go:", "+build", "line "),
    "swift": ("swiftlint:enable", "swiftformat:enable", "MARK:", "sourcery:", "swift-tools-version:"),
    "latex": ("!TEX", "!BIB"),
    "shell": ("shellcheck shell=", "shellcheck source=", "shellcheck source-path="),
    "ruby": ("rubocop:enable", "frozen_string_literal:", "encoding:", "coding:"),
    "css": ("stylelint-enable",),
    "dockerfile": ("syntax=", "escape="),
}
SHELL_DOC_FOLLOWERS = frozenset({"function_definition"})
REASONS = {"typescript": (" -- ", " - "), "javascript": (" -- ", " - "), "go": (" // ", " - "), "shell": (" # ", " - ")}
GO_DOC_FOLLOWERS = frozenset(
    {
        "package_clause",
        "type_declaration",
        "type_spec",
        "type_alias",
        "function_declaration",
        "method_declaration",
        "const_declaration",
        "const_spec",
        "var_declaration",
        "var_spec",
        "field_declaration",
    }
)
DOC_PREFIXES = {
    "typescript": ("/**",),
    "javascript": ("/**",),
    "swift": ("///", "/**"),
    "rust": ("///", "//!", "/**", "/*!"),
    "c": ("///", "//!", "/**", "/*!"),
    "cpp": ("///", "//!", "/**", "/*!"),
    "cuda": ("///", "//!", "/**", "/*!"),
    "objc": ("///", "//!", "/**", "/*!"),
    "csharp": ("///", "/**"),
    "dart": ("///", "/**"),
    "kotlin": ("/**",),
    "php": ("/**",),
}
DELIMITERS = (
    ("<!--", "-->"),
    ("/*", "*/"),
    ("%{", "%}"),
    ("<#", "#>"),
    ("//", ""),
    ("#", ""),
    ("%", ""),
    ("!", ""),
    ("--", ""),
)


def comment_body(text: str) -> str:
    """Strip the comment delimiters from a parser-confirmed comment."""
    for start, end in DELIMITERS:
        if text.startswith(start):
            return text.removeprefix(start).removesuffix(end).lstrip("*/").strip()
    return text.strip()


def is_doc(source: Source, node: Node) -> bool:
    """Recognize documentation syntax or Go's leading declaration comment group."""
    text = node_text(node)
    if source.language == "go":
        return not _matches(comment_body(text), ALLOWED["go"] + SUPPRESSIONS["go"]) and _go_doc(source, node)
    if source.language == "shell":
        return _shell_header(source, node) or _leading_group(source, node, SHELL_DOC_FOLLOWERS)
    return text != "/**/" and any(
        text.startswith(prefix) and not text.startswith(prefix + prefix[-1])
        for prefix in DOC_PREFIXES.get(source.language, ())
    )


def _go_doc(source: Source, node: Node) -> bool:
    """Recognize a standalone comment group directly above a Go declaration."""
    return _leading_group(source, node, GO_DOC_FOLLOWERS)


def _shell_header(source: Source, node: Node) -> bool:
    """Recognize the comment block that opens a shell script, after any ``#!`` line, as its documentation."""
    lines = source.raw.split(b"\n")[: node.start_point.row + 1]
    return all(text.startswith(b"#") for text in lines)


def _leading_group(source: Source, node: Node, followers: frozenset[str]) -> bool:
    """Recognize a standalone comment group directly above a declaration of one of the given types."""
    start = source.raw.rfind(b"\n", 0, node.start_byte) + 1
    if source.raw[start : node.start_byte].strip():
        return False
    following = node.next_named_sibling
    while following is not None and following.start_point.row == node.end_point.row + 1:
        if following.type not in COMMENT_NODES:
            return following.type in followers
        node, following = following, following.next_named_sibling
    return False


def _matches(body: str, prefixes: tuple[str, ...]) -> bool:
    """Match a directive, including tool syntax such as `disable=` or `NOLINT(rule)`."""
    for prefix in prefixes:
        if prefix.endswith(("=", ":")) and body.lower().startswith(prefix.lower()):
            return True
        if starts_with_directive(body, (prefix,)) or body.lower().startswith(
            (prefix.lower() + "(", prefix.lower() + "<")
        ):
            return True
    return False


def _suppression_prefixes(source: Source, config: Config) -> tuple[str, ...]:
    """Return the suppression directives enabled for this language."""
    return config.suppression_directives.get(source.language, SUPPRESSIONS.get(source.language, ()))


def _is_comment(node: Node) -> bool:
    """Ignore HTML grammar extras inside quoted attribute values."""
    return node.type in COMMENT_NODES and (node.parent is None or node.parent.type != "quoted_attribute_value")


def suppressions(source: Source, config: Config) -> Iterator[tuple[str, int, str | None, str]]:
    """Yield each directive, line, optional reason, and reason syntax hint."""
    prefixes = _suppression_prefixes(source, config)
    separators = REASONS.get(source.language, (" - ",))
    for node in walk_nodes(source.root):
        body = comment_body(node_text(node)) if _is_comment(node) else ""
        if body and _matches(body, prefixes):
            yield body, line(node), *_reason_and_hint(body, separators)
        if source.language == "rust" and _rust_lint_attribute(node):
            yield node_text(node), line(node), _rust_reason(node), '`reason = "<why>"`'


def _comment_reason(body: str, separators: tuple[str, ...]) -> str | None:
    """Extract any text after the preferred reason separator."""
    for separator in separators:
        if separator in body:
            return body.split(separator, 1)[1].strip() or None
    return None


def _reason_and_hint(body: str, separators: tuple[str, ...]) -> tuple[str | None, str]:
    """Return a directive's reason and the syntax to suggest when it has none.

    Biome's own syntax carries the reason after the colon, as in ``biome-ignore lint/rule: <why>``.
    """
    if body.startswith("biome-ignore"):
        return body.partition(":")[2].strip() or None, "': <why>'"
    return _comment_reason(body, separators), f"'{separators[0]}<why>'"


def _rust_lint_attribute(node: Node) -> bool:
    """Recognize a direct `allow` or `expect` lint attribute."""
    if node.type not in {"attribute_item", "inner_attribute_item"} or not node.named_children:
        return False
    name = next(iter(node.named_children[0].named_children), None)
    return name is not None and node_text(name) in {"allow", "expect"}


def _rust_reason(node: Node) -> str | None:
    """Read the reason string from the attribute's argument tokens."""
    args = next((child for child in node.named_children[0].named_children if child.type == "token_tree"), None)
    tokens = args.children if args is not None else []
    for name, equals, value in zip(tokens, tokens[1:], tokens[2:]):
        if node_text(name) == "reason" and equals.type == "=" and value.type == "string_literal":
            return node_text(value).strip('" ').strip() or None
    return None


def comment_findings(source: Source, config: Config) -> Iterator[Finding]:
    """Yield prose comment findings, which are never counted in a baseline."""
    allowed = config.comment_directives.get(source.language, ALLOWED.get(source.language, ()))
    prefixes = allowed + _suppression_prefixes(source, config)
    for node in walk_nodes(source.root):
        if not _is_comment(node):
            continue
        text = node_text(node)
        if (
            (node.start_byte == 0 and text.startswith("#!"))
            or _matches(comment_body(text), prefixes)
            or is_doc(source, node)
        ):
            continue
        first = text.splitlines()[0].strip()
        yield Finding(
            source.relative, line(node), f"disallowed comment: {first}; move it into documentation or delete it"
        )
