# Failure modes

bizguard is built so that when something goes wrong the call is **denied**, not allowed. This page lists what happens under each realistic failure.

## Guarantee

- **Fail closed.** Any condition the guard cannot evaluate becomes a `deny`.
- **Audit is a side channel.** A broken audit sink never changes the verdict.

## Behaviour

| Situation | Result |
|---|---|
| `context_provider` raises (e.g. database down) | `deny` `PROVIDER_ERROR` — the decision is never handed back to a caller that might continue |
| a required context is missing | `deny` `CONTEXT_REQUIRED` |
| a rule raises (type mismatch, missing field, bad syntax) | `deny` `RULE_ERROR` |
| expression too long (> 2000 chars) or too deeply nested | `deny` `RULE_ERROR` |
| arguments cannot be snapshotted (`deepcopy` fails) | `deny` `FREEZE_ERROR` |
| `context` is not a mapping | `deny` `RULE_ERROR` |
| `audit_sink` raises | verdict unchanged; a warning is logged |
| approval approver rejects | `deny` `APPROVAL_REJECTED` (the tool does not run) |
| approval approver raises | `deny` `APPROVER_ERROR` |
| approval times out | `deny` `APPROVAL_TIMEOUT` |
| approval ticket reused | `deny` `APPROVAL_REPLAYED` |
| context verifier rejects or raises | `deny` `CONTEXT_UNVERIFIED` |
| a tool is over its rate limit | `deny` `RATE_LIMITED` |
| arguments change between approval and execution | `deny` `ARGS_MISMATCH` |
| OpenAI arguments are not valid JSON / not an object | `bizguard_invalid_arguments` tool message |
| OpenAI `tool_calls` is not a sequence | `ValueError` (a programming error at the call site) |
| MCP `params` is not an object | JSON-RPC `-32602` |
| the tool body raises during `execute` | propagates to the caller — an execution error, not a policy decision |
| multi-threaded code without a bound context | `CONTEXT_REQUIRED` (`contextvars` are not inherited across threads; pass `context=` explicitly) |

## Tested

71 tests, including a robustness suite, a health/scale suite and randomized fuzzing (3,800+ random inputs). The invariant: a check returns `allow` / `deny` / `confirm`, or raises only `RuleError` / `ValueError` — never an unexpected exception.

## Non-goals

- Detecting or preventing prompt injection inside the model.
- Sandboxing a tool or the host process.
- Governing calls that bypass bizguard.
- Proving that an operator's policy is correct or strict enough.
- Replacing authentication, authorization services, or audit infrastructure.
