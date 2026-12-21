# Contributing to bizguard

Thanks for your interest. bizguard is a small, dependency-free Policy Enforcement
Point for agent tool calls; the bar for a change is that it keeps the surface
small and the guarantees intact.

## Development setup

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\python.exe -m pre_commit install   # optional, runs checks on commit
```

## Checks we run

Run all of these before opening a pull request; CI runs the same on Python 3.11, 3.12 and 3.13.

```powershell
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m mypy src/bizguard
.venv\Scripts\python.exe -m pytest -q --cov=bizguard --cov-report=term-missing
.venv\Scripts\python.exe -m build
```

Coverage must stay at or above the configured threshold (see `[tool.coverage.report]`).

## Project layout

```
src/bizguard/
  canonical.py     canonical tool call, argument freezing and digest
  rules.py         dependency-free expression evaluator (no eval/exec)
  policy.py        validated policy model
  guard.py         the decision pipeline and @guard.tool
  decisions.py     Decision / Action
  reasons.py       stable reason codes
  context.py       per-request trusted context via contextvars
  audit.py         JSONL audit sink with a hash chain
  metrics.py       optional metrics callback and counter
  yaml_loader.py   optional PyYAML loader
  adapters/        openai.py, mcp.py
tests/             one module per milestone
docs/              architecture, threat model, failure modes, compatibility
```

## Design rules

A change is much easier to accept if it respects these:

- **Fail closed.** When unsure, deny. A missing rule, a broken provider or an
  unparseable expression must never turn into an allow.
- **No `eval`/`exec`, no dynamic attribute access** in the evaluator. Expressions
  are parsed to an AST and evaluated against plain JSON values only.
- **No argument or context values in decisions, reasons or audit rows.** Only the
  tool name, action, reason code and argument digest are recorded.
- **Zero runtime dependencies.** New optional features go behind an extra.
- **Stable contracts.** Reason codes and the public API are versioned; see
  `docs/compatibility.md`.

## Adding a rule function or an adapter

- Rule functions live in `src/bizguard/rules.py`: add a handler, register it in
  `_FUNCTIONS`, and add tests in `tests/`. Keep them pure and total (raise
  `RuleError`, never `Exception`).
- Adapters translate a host format to a `CanonicalToolCall`, call `guard.check`,
  and translate the `Decision` back. A denied call must not execute the tool.

## Commit and pull request conventions

- Keep commits focused; use a short imperative subject.
- Describe the behaviour change and the failure mode it addresses.
- Add or update tests for any behaviour change.
- Link the related issue when there is one.

## Reporting security issues

Please do not open a public issue for security problems; follow
[SECURITY.md](SECURITY.md).
