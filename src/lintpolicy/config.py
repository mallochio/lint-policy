"""Load lintpolicy configuration for a target repository.

Configuration lives in ``pyproject.toml`` under ``[tool.lintpolicy]`` or in a
standalone ``.lintpolicy.toml`` with the same keys at top level. Every key is
optional; defaults target a standard ``src``/``scripts``/``tests`` layout.
``languages`` defaults to Python only, so other languages are opt-in.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lintpolicy.languages import KNOWN_LANGUAGES

DEFAULT_ALLOWED_DIRECTIVES: tuple[str, ...] = (
    "noqa",
    "type: ignore",
    "pyright: ignore",
    "pragma: no cover",
    "fmt:",
    "ruff:",
    "nosec",
)
DEFAULT_SOURCE_ROOTS: tuple[str, ...] = ("src", "scripts")
DEFAULT_TEST_ROOTS: tuple[str, ...] = ("tests",)
DEFAULT_BASELINE_NAME = ".lintpolicy-baseline.json"
DEFAULT_FILE_LINES = 300
DEFAULT_FUNCTION_LINES = 30
DEFAULT_LANGUAGES: tuple[str, ...] = ("python",)


@dataclass(frozen=True)
class Config:
    """Resolved lintpolicy configuration for one repository."""

    root: Path
    source_roots: tuple[str, ...]
    test_roots: tuple[str, ...]
    baseline_path: Path
    comment_roots: tuple[str, ...]
    comment_allow: tuple[str, ...]
    comment_exclude: tuple[str, ...]
    docstring_roots: tuple[str, ...]
    docstring_exclude: tuple[str, ...]
    limit_roots: tuple[str, ...]
    limit_exclude: tuple[str, ...]
    file_line_limit: int
    function_line_limit: int
    suppression_roots: tuple[str, ...]
    suppression_require_reason: bool
    suppression_exclude: tuple[str, ...]
    toplevel_roots: tuple[str, ...]
    toplevel_exclude: tuple[str, ...]
    reinvention_roots: tuple[str, ...]
    reinvention_exclude: tuple[str, ...]
    numeric_roots: tuple[str, ...]
    numeric_exclude: tuple[str, ...]
    languages: tuple[str, ...] = DEFAULT_LANGUAGES
    comment_directives: dict[str, tuple[str, ...]] = field(default_factory=dict)
    suppression_directives: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def python_roots(self, roots: tuple[str, ...]) -> tuple[str, ...]:
        """Return the roots to scan for Python files, or none when Python is off."""
        return roots if "python" in self.languages else ()


def load_config(start: Path | None = None) -> Config:
    """Load configuration using the repository root as the base."""
    root = (start or Path.cwd()).resolve()
    return _assemble(root, _load_table(root))


def _assemble(root: Path, table: dict[str, Any]) -> Config:
    """Assemble the resolved configuration from the section tables."""
    source = _string_tuple(table, "source-roots", DEFAULT_SOURCE_ROOTS)
    tests = _string_tuple(table, "test-roots", DEFAULT_TEST_ROOTS)
    comments, docstrings, limits, suppressions, top_level, reinvention, numeric = _seven_sections(table)
    return Config(
        root=root,
        source_roots=source,
        test_roots=tests,
        baseline_path=root / _string(table, "baseline", DEFAULT_BASELINE_NAME),
        comment_roots=tuple(_roots(comments, source + tests)),
        comment_allow=_string_tuple(comments, "allow", DEFAULT_ALLOWED_DIRECTIVES),
        comment_exclude=_string_tuple(comments, "exclude", ()),
        docstring_roots=tuple(_roots(docstrings, source)),
        docstring_exclude=_string_tuple(docstrings, "exclude", ()),
        limit_roots=tuple(_roots(limits, source + tests)),
        limit_exclude=_string_tuple(limits, "exclude", ()),
        file_line_limit=_int(limits, "file-lines", DEFAULT_FILE_LINES),
        function_line_limit=_int(limits, "function-lines", DEFAULT_FUNCTION_LINES),
        suppression_roots=tuple(_roots(suppressions, source + tests)),
        suppression_require_reason=_bool(suppressions, "require-reason", True),
        suppression_exclude=_string_tuple(suppressions, "exclude", ()),
        toplevel_roots=tuple(_roots(top_level, source + tests)),
        toplevel_exclude=_string_tuple(top_level, "exclude", ()),
        reinvention_roots=tuple(_roots(reinvention, source + tests)),
        reinvention_exclude=_string_tuple(reinvention, "exclude", ()),
        numeric_roots=tuple(_roots(numeric, source)),
        numeric_exclude=_string_tuple(numeric, "exclude", ()),
        **_language_settings(table, comments, suppressions),
    )


def _language_settings(table: dict[str, Any], comments: dict[str, Any], suppressions: dict[str, Any]) -> dict:
    """Return the enabled languages and the per-language directive overrides."""
    raw = table.get("languages", list(DEFAULT_LANGUAGES))
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise ValueError('lintpolicy: languages must be an array of names, for example ["python", "go"]')
    languages = KNOWN_LANGUAGES if raw == ["all"] else tuple(raw)
    unknown = sorted(set(languages) - set(KNOWN_LANGUAGES))
    if unknown:
        known = ", ".join(KNOWN_LANGUAGES)
        raise ValueError(f"lintpolicy: unknown language {', '.join(unknown)}; choose from {known}")
    return {
        "languages": languages,
        "comment_directives": _directive_table(comments),
        "suppression_directives": _directive_table(suppressions),
    }


def _directive_table(section: dict[str, Any]) -> dict[str, tuple[str, ...]]:
    """Return the ``directives`` sub-table as language name to directive prefixes."""
    table = _section(section, "directives")
    return {str(name): tuple(str(item) for item in value) for name, value in table.items()}


def _seven_sections(table: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    """Return the nested section tables in constructor order."""
    names = ("comments", "docstrings", "limits", "suppressions", "top-level", "reinvention", "numeric")
    return tuple(_section(table, name) for name in names)


def _load_table(root: Path) -> dict[str, Any]:
    """Return the lintpolicy table from pyproject or the standalone file."""
    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        table = data.get("tool", {}).get("lintpolicy")
        if isinstance(table, dict):
            return table
    standalone = root / ".lintpolicy.toml"
    if standalone.is_file():
        return tomllib.loads(standalone.read_text(encoding="utf-8"))
    return {}


def _section(table: dict[str, Any], key: str) -> dict[str, Any]:
    """Return a nested configuration section, or an empty mapping."""
    value = table.get(key)
    return value if isinstance(value, dict) else {}


def _roots(section: dict[str, Any], fallback: tuple[str, ...]) -> list[str]:
    """Return the section roots, or the fallback roots."""
    value = section.get("roots")
    if value is None:
        return list(fallback)
    return [str(item) for item in value]


def _string(table: dict[str, Any], key: str, fallback: str) -> str:
    """Return a string configuration value, or the fallback."""
    value = table.get(key)
    return value if isinstance(value, str) else fallback


def _string_tuple(table: dict[str, Any], key: str, fallback: tuple[str, ...]) -> tuple[str, ...]:
    """Return a string-list configuration value, or the fallback."""
    value = table.get(key)
    if value is None:
        return fallback
    return tuple(str(item) for item in value)


def _int(section: dict[str, Any], key: str, fallback: int) -> int:
    """Return an integer configuration value, or the fallback."""
    value = section.get(key)
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return fallback


def _bool(section: dict[str, Any], key: str, fallback: bool) -> bool:
    """Return a boolean configuration value, or the fallback."""
    value = section.get(key)
    return value if isinstance(value, bool) else fallback
