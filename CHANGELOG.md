# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project adheres
to [Semantic Versioning](https://semver.org/). Pre-1.0, minor versions may change
the public API; rule semantics stay stable within a minor version.

## [Unreleased]

### Added

- Per-tool sliding-window rate limiting (`rate_limit`, optional per-identity key),
  denying with `RATE_LIMITED`.
- Atomic policy hot-reload (`Guard.reload`); in-flight checks keep their snapshot.
- Anthropic Messages `tool_use` adapter (`bizguard.adapters.anthropic`).
- Optional Ed25519-signed audit log (`bizguard.signed_audit`, extra `signing`) and a
  `MultiSink` that fans a decision out to several sinks.

### Fixed

- Approval timeout now returns promptly when an approver hangs (the worker thread no
  longer blocks the caller).
- Per-identity rate limiting now uses context from a `context_provider` or
  `use_context`, not only an explicitly passed `context`.
- The Anthropic adapter skips non-`tool_use` content blocks (e.g. text) instead of
  reporting them as invalid arguments.

## [0.1.0] - 2026-12-21

### Added

- Canonical tool call with frozen argument snapshot and a stable argument digest.
- Dependency-free, `eval`-free rule evaluator over `args` and `context`, with
  comparisons, boolean logic, arithmetic, membership and `is null`.
- Expression functions: `startswith`, `endswith`, `contains`, `matches`, `exists`,
  `length`, `all`, `any`.
- `Guard` with fail-closed decisions: `allow` / `deny` / `confirm`, stable reason
  codes and an `@guard.tool` decorator.
- Per-request trusted context via `contextvars`; decisions and logs never carry
  argument or context values.
- Approval loop with argument-digest binding, timeout and fail-closed handling, plus
  single-use approval tickets that reject replays (`APPROVAL_REPLAYED`).
- Optional trusted-context verification before any rule runs (`CONTEXT_UNVERIFIED`).
- OpenAI Chat Completions and MCP `tools/call` adapters.
- Optional YAML policy loader (PyYAML, `safe_load`).
- JSONL audit sink with a tamper-evident hash chain and `verify_chain`.
- Lightweight metrics (callback and in-memory counter) and a benchmark script.
- Documentation: architecture, threat model, failure modes and compatibility.
- Tooling: GitHub Actions CI (ruff, mypy, pytest with coverage) and pre-commit hooks.

[Unreleased]: https://github.com/farewell77/bizguard/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/farewell77/bizguard/releases/tag/v0.1.0
