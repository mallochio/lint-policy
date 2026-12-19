"""Reject explanatory comments.

Docstrings are not comments. Allowed Python hash comments are a shebang on
line 1, a PEP 263 encoding cookie, and tooling directives listed in the
configuration. A comment that carries prose followed by a directive is
reported so the prose can be deleted. Other enabled languages follow
``lintpolicy.polyglot.comments``. Findings are never baselined.
"""

from __future__ import annotations

import re
import tokenize
from collections.abc import Iterator, Sequence
from io import BytesIO
from itertools import chain
from pathlib import Path

from lintpolicy.baseline import Baseline
from lintpolicy.config import Config, load_config
from lintpolicy.directives import extract_directive, starts_with_directive
from lintpolicy.discovery import iter_python_files, relative_path
from lintpolicy.polyglot.comments import comment_findings
from lintpolicy.polyglot.sources import iter_sources
from lintpolicy.reporting import Finding, Scan, report, tally

_ENCODING_COOKIE = re.compile(r"^[ \t\f]*#.*?coding[:=][ \t]*[-_.a-zA-Z0-9]+")


def scan(config: Config) -> Scan:
    """Return comment findings and per-file counts."""
    sources = iter_sources(config, config.comment_roots, config.comment_exclude)
    others = ((source.relative, list(comment_findings(source, config))) for source in sources)
    return tally(chain(_python_results(config), others))


def _python_results(config: Config) -> Iterator[tuple[str, list[Finding]]]:
    """Yield comment findings for each Python file."""
    roots = config.python_roots(config.comment_roots)
    for path in iter_python_files(config.root, roots, config.comment_exclude):
        relative = relative_path(path, config.root)
        yield relative, check_file(relative, path, config.comment_allow)


def check_file(relative: str, path: Path, allow: Sequence[str]) -> list[Finding]:
    """Return disallowed comments in one file."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return [Finding(relative, 1, f"unable to read: {exc}")]
    return disallowed_comments_bytes(raw, relative, allow)


def disallowed_comments_bytes(raw: bytes, filename: str, allow: Sequence[str]) -> list[Finding]:
    """Return disallowed comments in one encoded Python source."""
    findings: list[Finding] = []
    cookie_lines = _cookie_line_numbers(raw)
    try:
        for token in tokenize.tokenize(BytesIO(raw).readline):
            if token.type != tokenize.COMMENT:
                continue
            kept = retained_comment(
                token.string,
                token.start[0],
                allow=allow,
                line=token.line,
                cookie_lines=cookie_lines,
            )
            if kept == token.string:
                continue
            message = f"disallowed comment: {token.string.strip()}; move the note into a docstring or delete it"
            findings.append(Finding(filename, token.start[0], message))
    except (SyntaxError, tokenize.TokenError, UnicodeError, ValueError) as exc:
        return [Finding(filename, 1, f"unable to tokenize: {exc}")]
    return findings


def retained_comment(
    comment: str,
    line_no: int,
    *,
    allow: Sequence[str],
    line: str = "",
    cookie_lines: frozenset[int] = frozenset({1, 2}),
) -> str | None:
    """Return the hash comment to keep, or None when it must be removed."""
    if line_no == 1 and comment.startswith("#!"):
        return comment
    if _is_encoding_cookie(line_no, line if line else comment, cookie_lines):
        return comment
    body = comment[1:].lstrip()
    if starts_with_directive(body, allow):
        return comment
    return extract_directive(comment, allow)


def _cookie_line_numbers(raw: bytes) -> frozenset[int]:
    """Return the line numbers where Python honors a PEP 263 cookie."""
    lines = raw.split(b"\n")[:2]
    numbers: set[int] = set()
    if not lines:
        return frozenset()
    if _matches_cookie(lines[0]):
        numbers.add(1)
    if len(lines) > 1 and (lines[0].strip() == b"" or lines[0].lstrip().startswith(b"#")):
        if _matches_cookie(lines[1]):
            numbers.add(2)
    return frozenset(numbers)


def _matches_cookie(line: bytes) -> bool:
    """Return whether one physical line is a PEP 263 cookie declaration."""
    return _ENCODING_COOKIE.match(line.decode("utf-8", "replace")) is not None


def _is_encoding_cookie(line_no: int, line: str, cookie_lines: frozenset[int]) -> bool:
    """Return whether this comment is a cookie Python would honor."""
    return line_no in cookie_lines and _ENCODING_COOKIE.match(line) is not None


def main() -> int:
    """Run the comment policy on the configured roots."""
    config = load_config()
    result = scan(config)
    errors = _baseline_comment_errors(config.baseline_path)
    return report("comments", result.findings, errors)


def _baseline_comment_errors(path: Path) -> list[str]:
    """Return an error when the baseline still stores comment counts."""
    comments = Baseline.load(path).data.get("comments")
    if not comments:
        return []
    message = f"comments: remove the comments section from {path.name}; explanatory comments are never baselined"
    return [message]
