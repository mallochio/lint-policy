# Changelog

## 0.5.0

Other languages are ready to use, with one hook. Python-only projects and
version 1 baselines behave exactly as in 0.4.4.

- Added opt-in policies for TypeScript, JavaScript, Go, Swift, Shell, LaTeX,
  and other source and build formats. The optional parser bundle runs offline.
- Added the `lint-policy` hook, which runs all seven checks in one process and
  installs the `polyglot` extra itself. The seven separate hook ids are
  unchanged.
- Shell files without a suffix, such as Git hooks, are found by the
  interpreter on their `#!` line.
- The comment block that opens a shell script, and a comment group directly
  above a shell function, count as documentation instead of prose.
- Swift's `// swift-tools-version:` line and LaTeX `% !TEX` and `% !BIB`
  magic comments are allowed directives.
- `biome-ignore` suppressions take their reason in Biome's own syntax, after
  the colon.
- Relicensed under MIT.
- Rewrote the README with Core and Omakase presets and a verified
  suppression-ratchet example.

## 0.4.4

Explanatory `#` comments are never baselined.

- Every prose `#` comment in the configured roots fails. Shebangs, PEP 263
  encoding cookies, and the directive allow-list (`noqa`, `type: ignore`,
  `pyright: ignore`, `pragma: no cover`, `fmt:`, `ruff:`, `nosec`) are unchanged.
- A non-empty `comments` section in the baseline fails with a message to remove it.
- `lintpolicy-baseline` no longer writes comment counts.
