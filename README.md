# bizguard

![CI](https://github.com/farewell77/bizguard/actions/workflows/ci.yml/badge.svg)

**Business authorization for AI agent tool calls.**

bizguard is a lightweight **Policy Enforcement Point (PEP)** for the agent tool-call layer. It sits between the agent and the tool and answers one question:

> Given trusted business context (role, quota, ownership), **is this tool call allowed right now?**
> If it cannot prove that it is, it denies.

It is not a command/path firewall, not a coding-agent diff gate, and it does not call models.

## Why

Most tool-call guards inspect the *arguments*: dangerous paths, shell commands, secrets, URLs. Those are useful, but they cannot answer "may this agent refund this customer", "may this user delete that book", or "has this account hit its daily limit". Those decisions need **trusted context** the application holds after authentication, never the model's own arguments. bizguard applies deterministic rules to that context and fails closed.

## Install and test

```bash
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\python.exe -m pytest -q      # 128 passed
```

Zero runtime dependencies.

```python
from bizguard import Guard, Policy

policy = Policy.from_dict({"tools": {"issue_refund": {"requires_context": True, "rules": [
    {"when": "args.amount > context.limits.max_refund", "action": "deny", "reason": "OVER_LIMIT"}
]}}})
guard = Guard(policy)
print(guard.check("issue_refund", {"amount": 800}, context={"limits": {"max_refund": 500}}).reason_code)
# OVER_LIMIT
```

## Two ways to integrate

- **In-process:** `@guard.tool("name")` wraps a tool function; a denied or confirm verdict raises and the body never runs.
- **Wire protocols:** `bizguard.adapters.openai` for Chat Completions `tool_calls`, `bizguard.adapters.anthropic` for Messages `tool_use` blocks, and `bizguard.adapters.mcp` for MCP `tools/call` (non-`tools/call` messages pass through untouched).

## Demo: business authorization for a book manager

```bash
.venv\Scripts\python.exe examples/library_agent/demo.py
```

```text
  audit: tool=borrow_book action=allow reason=OK
alice borrows b1: {'ok': True, 'book': 'b1', 'user': 'alice'}
  audit: tool=borrow_book action=deny reason=BORROW_LIMIT
bob borrows b1 (already 2/2): DENIED BORROW_LIMIT
  audit: tool=delete_book action=deny reason=NOT_OWNER
alice deletes b2 (bob's book): DENIED NOT_OWNER
  audit: tool=delete_book action=allow reason=OK
bob deletes b2 (owns it): {'ok': True, 'deleted': 'b2'}
books left: ['b1']
```

Same well-formed arguments; the difference is the trusted context.

## Demo: OpenAI function calling

```bash
.venv\Scripts\python.exe examples/openai_function_calling/demo.py
```

```text
== bob has 2/2 books, the model asks to borrow b2 ==
call_1 -> {"error": "bizguard_denied", "reason": "BORROW_LIMIT"}
== alice has 0/2 books, the model asks to borrow b2 ==
call_2 -> {"ok": true, "book": "b2", "user": "alice"}
```

## Demo: MCP tools/call

```bash
.venv\Scripts\python.exe examples/mcp_gate/demo.py
```

```text
bob  -> {"jsonrpc": "2.0", "id": 1, "error": {"code": -32001, "message": "blocked by bizguard: BORROW_LIMIT"}}
alice-> {"jsonrpc": "2.0", "id": 2, "result": {"content": [{"type": "text", "text": "{\"ok\": true, \"book\": \"b2\", \"user\": \"alice\"}"}], "isError": false}}
list -> None
```

## Usage

### Declarative policy (YAML)

```python
from bizguard import Guard, load_policy_file

guard = Guard(load_policy_file("policy.yaml"))
decision = guard.check("issue_refund", {"amount": 800}, context={"limits": {"max_refund": 500}})
print(decision.reason_code)   # OVER_LIMIT
```

```yaml
# policy.yaml
tools:
  issue_refund:
    requires_context: true
    rules:
      - when: args.amount > context.limits.max_refund
        action: deny
        reason: OVER_LIMIT
      - when: startswith(args.note, "fraud:")
        action: deny
        reason: FRAUD_NOTE
```

### Rule expressions

Rules are a small, dependency-free, `eval`-free language over `args` and `context`:

- comparisons `== != < <= > >=`, boolean `and` / `or` / `not`, `in`, `is null`
- arithmetic `+ - * / %`
- functions: `startswith(s, p)`, `endswith(s, p)`, `contains(haystack, needle)`,
  `matches(text, regex)` (full match), `exists(path)`, `length(x)`,
  `all([bool, ...])`, `any([bool, ...])`

Anything it cannot prove raises `RuleError`, which the guard turns into a deny.

### Audit log with a hash chain

```python
from bizguard import Guard, Policy, JsonlAuditSink, verify_chain

guard = Guard(Policy.empty(), audit_sink=JsonlAuditSink("audit.jsonl"))
...
assert verify_chain("audit.jsonl")   # detects an edited line
```

Each row carries the tool, action, reason code and argument digest — never argument or context values.

### Approval loop

```python
from bizguard import Guard

def approver(call, decision):
    return ask_a_human(call.name, decision.reason_code)   # -> bool

guard = Guard(policy_with_confirm_rules, approver=approver, approval_timeout=30)
```

A `confirm` rule asks the approver; a `false` return or a timeout denies. On approval the allow
carries a **single-use ticket** bound to the argument digest — the decorator and adapters consume
it once, so a replayed decision is denied (`APPROVAL_REPLAYED`) and never executes twice.

### Trusted context verification

```python
guard = Guard(policy, context_verifier=lambda ctx: verify_signature(ctx))
```

When set, the verifier runs before any rule; a false return or an exception fails closed
(`CONTEXT_UNVERIFIED`). Use it to reject context that did not come from your trusted layer.

### Metrics

```python
from bizguard import Guard, Metrics

metrics = Metrics()
guard = Guard(policy, metrics=metrics)
...
print(metrics.snapshot())   # {"checks": ..., "by_action": {...}, "by_reason": {...}, "avg_us": ...}
```

### Rate limiting

```yaml
tools:
  transfer:
    rate_limit:
      max_calls: 5
      window_seconds: 60
      key: user.id        # optional: per-identity budget from context
```

Over the budget, the guard denies with `RATE_LIMITED`. In-memory and single-process.
Hot-reload a policy at runtime with `guard.reload(new_policy)`; in-flight checks keep their snapshot.

### Signed audit (optional)

```python
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from bizguard import Guard, Policy
from bizguard.signed_audit import SignedJsonlAuditSink, verify_signed_log

key = Ed25519PrivateKey.generate()
guard = Guard(Policy.empty(), audit_sink=SignedJsonlAuditSink("audit.jsonl", key))
...
assert verify_signed_log("audit.jsonl", key.public_key())
```

Requires `pip install bizguard[signing]`. Each record keeps the hash chain and adds an
Ed25519 `sig`. `MultiSink(a, b)` fans a decision out to several sinks and never lets one
failure stop the others.

## Design

- [`docs/architecture.md`](docs/architecture.md) — the canonical call → rules → decision → adapter flow.
- [`docs/threat-model.md`](docs/threat-model.md) — what it protects, what it does not, and why it fails closed.
- [`docs/failure-modes.md`](docs/failure-modes.md) — what happens under each realistic failure.
- [`docs/compatibility.md`](docs/compatibility.md) — versioning, public API and stable reason codes.

Key properties: a dependency-free, `eval`-free rule evaluator; arguments frozen to a snapshot before evaluation; per-request context via `contextvars`; denial reasons and audit entries never carry argument or context values.

## Status

| Area | State |
|---|---|
| core engine (rules, context, fail-closed) | done |
| expression functions (`startswith`/`endswith`/`contains`/`matches`/`exists`/`length`/`all`/`any`) | done |
| approval loop (digest binding, timeout, fail-closed) | done |
| single-use approvals + optional context verification | done |
| YAML policy loader (optional `pyyaml`) | done |
| JSONL audit sink with tamper-evident hash chain | done |
| stable reason codes (`Reason`) | done |
| benchmark script (`benchmarks/`) | done |
| lightweight metrics (`Metrics` / callback) | done |
| OpenAI function-calling adapter | done |
| MCP `tools/call` adapter | done |
| Anthropic Messages `tool_use` adapter | done |
| per-tool rate limiting (`rate_limit`) | done |
| atomic policy hot-reload (`Guard.reload`) | done |
| Ed25519-signed audit (`signing` extra) + `MultiSink` | done |
| tests (128, incl. robustness, health, fuzz) | done |
| examples (book / OpenAI / MCP) | done |
| docs (architecture, threat model, failure modes) | done |
| GitHub Actions CI (lint + types + coverage) | done |
| pre-commit hooks + mypy | done |
| CONTRIBUTING / SECURITY / CHANGELOG | done |

## Versioning

Pre-1.0. bizguard follows [SemVer](https://semver.org/): the public API may change before 1.0, while rule semantics stay stable within a minor version.

## License

Apache-2.0. See [LICENSE](LICENSE).