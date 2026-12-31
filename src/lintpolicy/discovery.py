"""Discover the source files that policy checks apply to."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from fnmatch import fnmatchcase
from os import walk
from pathlib import Path

SKIP_DIR_NAMES: frozenset[str] = frozenset(
    {
        ".git",
        ".mypy_cache",
        ".nox",
        ".pytest_cache",
        ".ruff_cache",
        ".tox",
        ".venv",
        "__pycache__",
        "build",
        "dist",
        "node_modules",
        "notebooks",
        "venv",
    }
)
EXTRA_SKIP_DIR_NAMES: frozenset[str] = frozenset(
    {
        ".build",
        ".next",
        ".nuxt",
        ".output",
        ".svelte-kit",
        ".swiftpm",
        ".turbo",
        "Carthage",
        "DerivedData",
        "Pods",
        "coverage",
        "vendor",
    }
)


def iter_python_files(root: Path, roots: Sequence[str], exclude: Sequence[str] = ()) -> Iterator[Path]:
    """Yield Python files under each configured root, minus exclusions."""
    for relative in roots:
        base = root / relative
        if base.is_file() and base.suffix == ".py":
            if not _excluded(base, root, exclude):
                yield base
            continue
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.py")):
            if _is_skipped(base, path) or _excluded(path, root, exclude):
                continue
            yield path


def iter_source_files(
    root: Path,
    roots: Sequence[str],
    exclude: Sequence[str],
    file_types: frozenset[str],
) -> Iterator[Path]:
    """Yield non-Python source files with the given suffixes or names under each root.

    Dependency, build, and coverage directories of those ecosystems are
    skipped in addition to the Python ones, and so are ``.min.js`` bundles.
    """
    seen: set[Path] = set()
    for relative in roots:
        base = root / relative
        for path in _candidates(base):
            if path not in seen and _is_source(path, file_types) and not _excluded(path, root, exclude):
                seen.add(path)
                yield path


def _candidates(base: Path) -> Iterator[Path]:
    """Return a root file, or the files under a root outside skipped directories."""
    if base.is_file():
        yield base
        return
    for directory, dirs, files in walk(base):
        dirs[:] = sorted(set(dirs) - SKIP_DIR_NAMES - EXTRA_SKIP_DIR_NAMES)
        yield from (Path(directory) / name for name in sorted(files))


def _is_source(path: Path, file_types: frozenset[str]) -> bool:
    """Return whether a path is a source file with a wanted suffix, name, or ``#!`` interpreter."""
    matches = path.suffix.lower() in file_types or path.name in file_types
    if not matches and not path.suffix and path.is_file():
        matches = f"#!{shebang_interpreter(path)}" in file_types
    return matches and path.is_file() and not path.name.endswith(".min.js")


def shebang_interpreter(path: Path) -> str:
    """Return the interpreter a file's ``#!`` line names, such as ``bash`` for ``#!/usr/bin/env bash``."""
    try:
        with path.open("rb") as handle:
            first = handle.readline(256)
    except OSError:
        return ""
    words = first.removeprefix(b"#!").decode("utf-8", "replace").split() if first.startswith(b"#!") else []
    names = [word.rsplit("/", 1)[-1] for word in words if not word.startswith("-")]
    if names[:1] == ["env"]:
        names = names[1:]
    return names[0] if names else ""


def path_matches(relative: str, patterns: Sequence[str]) -> bool:
    """Return whether a repo-relative POSIX path matches an exclude pattern."""
    for pattern in patterns:
        if fnmatchcase(relative, pattern):
            return True
        if pattern.startswith("**/") and fnmatchcase(relative, pattern[3:]):
            return True
        if pattern.endswith("/**") and fnmatchcase(relative, pattern[:-3]):
            return True
    return False


def relative_path(path: Path, root: Path) -> str:
    """Return the repository-relative POSIX path, or the absolute path."""
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _is_skipped(base: Path, path: Path) -> bool:
    """Return whether a discovered file sits under a skipped directory."""
    parts = path.relative_to(base).parts[:-1]
    return any(part in SKIP_DIR_NAMES for part in parts)


def _excluded(path: Path, root: Path, patterns: Sequence[str]) -> bool:
    """Return whether a discovered file matches an exclusion pattern."""
    if not patterns:
        return False
    try:
        relative = path.relative_to(root).as_posix()
    except ValueError:
        return False
    return path_matches(relative, patterns)
