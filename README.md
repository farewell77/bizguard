# bizguard

**Business authorization for AI agent tool calls.**

bizguard does not ask "is this command dangerous?" It asks one narrower question:

> Given trusted business context (role, quota, ownership), **is this tool call allowed right now?**
> If it cannot prove that it is, it denies.

It is not a command/path firewall, not a coding-agent diff gate, and it does not call models.

## Status

Core engine only. What works today:

- Protocol-neutral `CanonicalToolCall` / `Decision` (`allow` / `deny` / `confirm`)
- Argument freezing: the snapshot that is inspected is the one that executes
- A dependency-free, `eval`-free rule evaluator: field paths, comparison, boolean, `in`, `is null`, arithmetic
- Trusted `context` (explicit, via `context_provider`, or per-request with `use_context`)
- Fail closed: a missing required context, a broken rule, or an unfreezable argument denies
- `@guard.tool(...)`: a denied or confirm verdict raises and the tool body never runs

Adapters, tests, examples and docs land in the next commits.

## Quick start

```bash
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

```python
from bizguard import Guard, Policy

policy = Policy.from_dict({"tools": {"issue_refund": {"requires_context": True, "rules": [
    {"when": "args.amount > context.limits.max_refund", "action": "deny", "reason": "OVER_LIMIT"}
]}}})
guard = Guard(policy)
print(guard.check("issue_refund", {"amount": 800}, context={"limits": {"max_refund": 500}}).reason_code)
```

## Roadmap

| Phase | Scope | State |
|---|---|---|
| core | policy engine, rules, context, fail-closed | done |
| adapters | OpenAI function calling, MCP tools/call | next |
| tests | functional, robustness, health, fuzz | next |
| examples | book manager, OpenAI, MCP demos | next |
| docs | architecture, threat model, failure modes | next |
| ci | GitHub Actions | planned |

## License

Apache-2.0. See [LICENSE](LICENSE).