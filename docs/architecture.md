# Architecture

bizguard has one job: decide, **before** a tool runs, whether the call is allowed given trusted business context.

## Flow

```mermaid
flowchart LR
    A[agent / app] --> B[adapter]
    B --> C[CanonicalToolCall]
    C --> D[Guard]
    D --> E[rules + trusted context]
    E --> F{Decision}
    F -->|allow| G[execute tool]
    F -->|deny / confirm| H[stop + structured error]
```

The core never imports a protocol. Adapters translate a host's message into `CanonicalToolCall`, and translate the `Decision` back into the host's shape.

## Modules

| Module | Role |
|---|---|
| `canonical.py` | `CanonicalToolCall` and `freeze_args` (a deep-copied snapshot) |
| `decisions.py` | `Decision` / `Action` (`allow`, `deny`, `confirm`) |
| `rules.py` | dependency-free, `eval`-free expression evaluator |
| `policy.py` | `Policy` / `ToolPolicy`, loaded from a mapping |
| `context.py` | per-request trusted context via `contextvars` |
| `guard.py` | the entry point: `check()` and the `@guard.tool` middleware |
| `errors.py` | `ToolCallDenied` / `ConfirmationRequired` |
| `adapters/openai.py` | Chat Completions `tool_calls` in, tool messages out |
| `adapters/mcp.py` | MCP `tools/call` in, JSON-RPC result/error out |

## Decision semantics

- A rule that evaluates to `true` produces its configured `action` (`deny`, or `confirm`).
- A tool that declares `requires_context` and is checked without context is `deny` with `CONTEXT_REQUIRED`.
- A rule that cannot be evaluated is `deny` with `RULE_ERROR`; it never falls through to allow.
- A tool with no policy, or a policy with no rules, is `allow`.

## Extension points

| Point | Signature |
|---|---|
| Policy source | pass a `Policy` built from your own loader |
| Context provider | `context_provider(call) -> Mapping` |
| Audit sink | `audit_sink(call, decision) -> None`, where `call.args` is emptied first |

## Why freeze arguments

`freeze_args` snapshots the arguments before evaluation. The same snapshot is what the adapter reports and what the caller executes, so a later mutation cannot turn an approved shape into a different executed one.