# Threat model

bizguard answers one question: **given trusted business context, is this tool call allowed now?** This page states what it protects, what it does not, and why.

## Trust boundary

- The **arguments** come from the model and are untrusted.
- The **context** comes from the application after authentication and is trusted.
- bizguard never reads a role, quota or owner from the arguments. A model that writes `role: admin` changes nothing.

## What it protects

| Risk | Control |
|---|---|
| A valid-looking call that is not authorized (quota, ownership, role) | deterministic rules over trusted context |
| Missing context silently passing | `requires_context` → `CONTEXT_REQUIRED` deny |
| A rule that breaks passing the call | `RULE_ERROR` deny (fail closed) |
| Approve shape A, execute shape B | `freeze_args` snapshot used for inspection and execution |
| Business values leaking into reasons or logs | reasons carry stable codes; audit gets a call with `args={}` |

## Threats and mitigations

| Threat | Status |
|---|---|
| Model forges identity in arguments | not trusted; only `context` counts |
| Host forgets to pass context | denied when the tool requires it |
| Rule has a typo / type mismatch | denied, never allowed |
| Concurrent requests share context | `contextvars` per request; covered by a test |
| Denied call still executes | middleware and adapters never call the tool on deny/confirm |
| Sensitive values in logs | audit view drops argument values; reasons use codes |

## Non-goals

- Detecting or preventing prompt injection inside the model.
- Sandboxing a tool or the host process.
- Governing calls that bypass bizguard entirely.
- Proving an operator's policy is correct or strict enough.
- Replacing authentication, authorization services, or audit infrastructure.

## Assumptions

- The application authenticates the caller before building `context`.
- Policies are reviewed like code; a wrong rule is a policy bug, not a guard bug.
- The guard runs in-process, or as a proxy, on the path the tool call actually takes.