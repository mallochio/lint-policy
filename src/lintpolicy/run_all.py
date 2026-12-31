"""Run every policy check in one process, for the single ``lint-policy`` hook.

Each check reports on its own and all of them run, so one failure does not hide another. Python-only
checks find nothing to do when Python is not among the configured languages.
"""

from __future__ import annotations

import sys

from lintpolicy import (
    check_comments,
    check_docstrings,
    check_limits,
    check_reinvention,
    check_suppressions,
    check_toplevel,
)
from lintpolicy.numeric import entry as numeric

CHECKS = (
    check_comments.main,
    check_docstrings.main,
    check_limits.main,
    numeric.main,
    check_suppressions.main,
    check_toplevel.main,
    check_reinvention.main,
)


def main() -> int:
    """Run all seven checks and fail when any of them fails."""
    results = []
    for check in CHECKS:
        results.append(check())
        sys.stdout.flush()
    return int(any(results))
