# Changelog

## Unreleased

- Added opt-in policies for TypeScript, JavaScript, Go, Swift, Shell, and other
  source and build formats. The optional parser bundle runs offline; Python
  defaults and version 1 baselines stay unchanged.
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
