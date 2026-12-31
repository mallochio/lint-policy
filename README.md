# lint-policy

[![CI](https://github.com/mallochio/lint-policy/actions/workflows/ci.yml/badge.svg)](https://github.com/mallochio/lint-policy/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Deterministic pre-commit hooks for mistakes that coding agents repeat in code.
Python is the default; [other languages opt in](#enable-other-languages).
The rules reject explanatory comments, missing documentation, oversized
files and functions, bool-unsafe numeric guards, unregistered suppressions,
imports below the top of a file, and hand-rolled idioms. Checks parse source
locally, with no model or network calls. Each hook scans
the configured roots on every run, not only the staged files. The baseline
checks are global. A committed baseline records existing debt. New violations
fail, and stale entries force the baseline to shrink.

## Hooks

| Hook | Rejects |
|---|---|
| `no-comments` | Explanatory `#` comments. Docstrings only. Shebangs, encoding cookies, and tooling directives in `comments.allow` are allowed. |
| `require-docstrings` | Modules, classes, and functions in source roots without a docstring. Tests are exempt by default. |
| `line-limits` | Files at 300 lines or more, and functions at 30 lines or more excluding the docstring. |
| `numeric-guards` | A raising `isinstance(value, int)` or `isinstance(value, (int, float))` guard that accepts `bool`. |
| `suppression-ratchet` | A new `noqa`, `type: ignore`, `pyright: ignore`, `nosec`, or other configured directive without ` - reason: ...` or without a baseline entry. Baseline entries that no longer match also fail. |
| `top-level-order` | Imports outside the top import region, and imports inside a function or class. Module-level assignments after the first class or function; assignments inside a `__main__` guard are exempt. |
| `reinvention-guard` | Hand-rolled counter, `defaultdict`, dict-copy, `tempfile.mktemp`, mean, and retry shapes. The finding names the replacement. |
| `lint-policy` | Everything above, in one hook. It also installs the parser bundle that other languages need. |

## Enable other languages

Set `languages` in `.lintpolicy.toml` (or under `[tool.lintpolicy]` in
`pyproject.toml`). Keep `"python"` in the list if you want Python checked.
Omitting `languages` keeps existing Python-only behavior and baselines.

```toml
languages = ["python", "typescript", "javascript", "go", "swift", "shell"]
source-roots = ["src", "scripts"]
```

Use `languages = ["all"]` to enable every registered file type. The listed
order breaks ties for shared extensions such as `.m`; `"all"` treats `.m`
as MATLAB. The same roots and per-hook `exclude` settings apply. Exclude
generated sources or vendored files that live inside your source roots.

Then use the single `lint-policy` hook, which runs all seven checks and
installs the parser bundle itself:

```yaml
- repo: https://github.com/mallochio/lint-policy
  rev: v0.5.0
  hooks:
    - id: lint-policy
```

To run only some checks on other languages, list their hook ids instead and
add `additional_dependencies: [".[polyglot]"]` under each one.

Record existing debt from the target repository:

```bash
uvx --from 'lint-policy[polyglot] @ git+https://github.com/mallochio/lint-policy@v0.5.0' lintpolicy-baseline --write
```

Review the new entries. The hook IDs, baseline
version, section names, and Python keys do not change. Do not delete or
regenerate an existing baseline just to upgrade a Python-only installation.

See [language coverage](docs/languages.md) for rules, parser costs, and limits.

## Example: the suppression ratchet

A suppression is any directive in `comments.allow`: `noqa`, `type: ignore`,
`pyright: ignore`, `nosec`, and the rest of the default list. By default, a new
directive needs a reason and a baseline entry. With `suppression-ratchet`
installed and this file at `src/app.py`, the hook rejects it:

```python
"""Config loading."""

import json  # noqa: F401
```

```console
$ pre-commit run suppression-ratchet --all-files
lint policy | registered suppressions only...............................Failed
- hook id: suppression-ratchet
- exit code: 1

suppressions: 1 violation(s)
src/app.py:3: new suppression needs a reason: add ' - reason: <why>' and register it in the baseline
```

Add ` - reason: ...`, record the directive in the baseline, and commit the
entry. The hook passes. Delete the suppressed line later and the entry becomes
stale:

```console
$ pre-commit run suppression-ratchet --all-files
lint policy | registered suppressions only...............................Failed
- hook id: suppression-ratchet
- exit code: 1

error: suppressions: baseline entry is stale, remove it: src/app.py|noqa: f401 - reason: re-exported for callers
suppressions: 1 violation(s)
```

Regenerate the baseline and commit the smaller file. The baseline cannot keep
debt that the tree no longer has.

## Core or Omakase

Both presets point at the same hook repository and tag. The only difference is
the list of hook ids; there is no separate package or extra install step.
Both blocks and the failure output above were run at `v0.5.0` on Python 3.12.

### Core

Core runs two hooks: the suppression ratchet and the numeric guard.

```yaml
- repo: https://github.com/mallochio/lint-policy
  rev: v0.5.0
  hooks:
    - id: suppression-ratchet
    - id: numeric-guards
```

### Omakase

Omakase runs all seven checks. The `lint-policy` hook runs them in one
process with one line of output; the seven separate ids below do the same
with a line each.

```yaml
- repo: https://github.com/mallochio/lint-policy
  rev: v0.5.0
  hooks:
    - id: no-comments
    - id: require-docstrings
    - id: line-limits
    - id: numeric-guards
    - id: suppression-ratchet
    - id: top-level-order
    - id: reinvention-guard
```

## Install

Requires Python 3.12 or newer. `pre-commit` creates hook environments with the
default `python3`; if that interpreter is older, set
`default_language_version: {python: python3.12}` and put Python 3.12 on
`PATH`.

1. Add one preset to `.pre-commit-config.yaml`.

2. Install the commit hook:

   ```bash
   pre-commit install
   ```

   Add `pre-commit install --hook-type pre-push` to run the same hooks on
   push.

3. Set roots when they are not `src`, `scripts`, and `tests`. Put the table in
   `pyproject.toml`, or in a standalone `.lintpolicy.toml` with the same keys
   at top level:

   ```toml
   [tool.lintpolicy]
   source-roots = ["services/api/src"]
   test-roots = ["services/api/tests"]
   ```

4. Record the current tree:

   ```bash
   uvx --from git+https://github.com/mallochio/lint-policy@v0.5.0 lintpolicy-baseline --write
   ```

   The command writes every baselined tool section, including hooks a Core
   config does not run. The same baseline works if you move to Omakase. Commit
   the baseline with the hook block.

5. Run the hooks:

   ```bash
   pre-commit run --all-files
   ```

   A first Omakase run still fails on any explanatory comment; the baseline
   never covers them.

6. Add the policy block to `AGENTS.md` from
   [`docs/AGENTS-snippet.md`](docs/AGENTS-snippet.md).

For a repository with existing debt, see
[`docs/rollout.md`](docs/rollout.md).

## Baseline ratchet

The baseline records existing debt for every hook except `no-comments`, so a
repository can adopt those rules without a cleanup first. It is a JSON file at
`.lintpolicy-baseline.json` by default.

- A violation that is not in the baseline fails.
- A violation that grows past its baseline value fails.
- A baseline entry that no longer matches anything fails as stale. This is
  what forces the baseline to shrink after a cleanup.
- `lintpolicy-baseline --check` fails when the committed baseline differs from
  the tree. It compares the whole file, including sections for hooks a Core
  config does not run.
- Explanatory comments are never recorded. A non-empty `comments` section in
  the baseline fails until it is removed.
- `line-limits` baseline values are measurements, not counts: the file line
  count and the function line count.

The baseline key for a suppression includes the file, the normalized directive
text, and an occurrence suffix when the same directive appears more than once.
The reason is part of the key, so rewriting a reason creates a new entry and
leaves the old one stale.

## Configuration reference

| Key | Default | Effect |
|---|---|---|
| `languages` | `["python"]` | File types to include. Use `["all"]` for all supported types. |
| `source-roots` | `["src", "scripts"]` | Production roots. |
| `test-roots` | `["tests"]` | Test roots. |
| `baseline` | `.lintpolicy-baseline.json` | Baseline file name, relative to the repo root. |
| `comments.roots` | source + test | Roots scanned by `no-comments`. |
| `comments.allow` | `noqa`, `type: ignore`, `pyright: ignore`, `pragma: no cover`, `fmt:`, `ruff:`, `nosec` | Directive prefixes allowed as hash comments. The suppression hook also collects them. |
| `docstrings.roots` | source | Roots scanned by `require-docstrings`. |
| `<tool>.exclude` | `[]` | fnmatch patterns against repo-relative paths, for example `["**/tests/**", "**/test_*.py"]` to keep tests out of the docstring check. |
| `limits.roots` | source + test | Roots scanned by `line-limits`. |
| `limits.file-lines` | `300` | A file fails at this many lines or more. |
| `limits.function-lines` | `30` | A function fails at this many lines or more, excluding its docstring. |
| `suppressions.roots` | source + test | Roots scanned by `suppression-ratchet`. |
| `suppressions.require-reason` | `true` | A new directive without ` - reason: ...` fails. |
| `top-level.roots` | source + test | Roots scanned by `top-level-order`. |
| `reinvention.roots` | source + test | Roots scanned by `reinvention-guard`. |
| `numeric.roots` | source | Roots scanned by `numeric-guards`. |

Every section accepts a `roots` key that replaces the default. All sections
also accept `exclude`. Examples live in
[`templates/lintpolicy.toml`](templates/lintpolicy.toml).

## Rule details

### Counting

- A file fails at 300 lines or more. File length is the number of physical
  lines.
- A function fails at 30 lines or more, counted from the `def` line to the
  last line of the body, minus its docstring lines. Decorators are not
  counted.
- Only docstring lines are subtracted. Prose comments are rejected by
  `no-comments`; directive comments still count toward the length.

### Ordering

The import region of a file covers its docstring, imports, import fallback
blocks (`try`/`except` and conditional blocks whose bodies hold only imports),
`if TYPE_CHECKING:` blocks, and an `__all__` assignment. An import outside that
region, or any import inside a function or class, fails.

A module-level assignment after the first class or function definition fails.
Assignments inside a `__main__` guard are exempt, because that block is the
program entry point.

### Reinvention

`reinvention-guard` flags shapes that agents rewrite by hand and names the
library replacement:

- `d[k] = d.get(k, 0) + 1` -> `collections.Counter`
- `if k not in d: d[k] = []` -> `collections.defaultdict` or `dict.setdefault`
- `for k, v in src.items(): dst[k] = v` -> `dst.update(src)`
- `tempfile.mktemp` -> `NamedTemporaryFile`, `TemporaryDirectory`, or `mkstemp`
- `sum(values) / len(values)` -> `statistics.fmean`
- `time.sleep` inside an `except` in a loop -> `tenacity`, `backoff`, or the
  repo helper

Algorithm-level duplication of a library cannot be detected syntactically.
Cover that case with the `AGENTS.md` rule and review.

## Optional companions

The seven hooks do not run Ruff, complexity, or import-boundary checks. Those
are separate tools, configured in the target repository:

- Ruff: style, docstring style, and the `FURB`, `PTH`, `SIM`, `C4`, `PERF`,
  `DTZ`, and `PIE` idiom families. See
  [`templates/pyproject-fragment.toml`](templates/pyproject-fragment.toml).
- complexipy: cognitive complexity per function. See
  [`templates/design-gates-block.yaml`](templates/design-gates-block.yaml).
- import-linter: layer and independence contracts. See
  [`templates/importlinter-fragment.toml`](templates/importlinter-fragment.toml).
- docvet: docstring freshness. See
  [`templates/docvet-block.yaml`](templates/docvet-block.yaml).
- ondivi: changed-line Ruff gate. See
  [`templates/ruff_new_code.sh`](templates/ruff_new_code.sh).

[`templates/ci-parity.sh`](templates/ci-parity.sh) runs pre-commit scoped to a
branch or over all files for a pre-push stage. The comparison of these tools
against the hooks is in [`docs/tooling.md`](docs/tooling.md).

## Development

```bash
just install
just checks
just tests
just baseline-check
```

The repository runs all seven hooks on itself. `just checks` also runs Ruff,
complexipy, and import-linter.

## License

MIT. See [LICENSE](LICENSE).
