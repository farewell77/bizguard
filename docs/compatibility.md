# Compatibility

## Versioning

bizguard follows [SemVer](https://semver.org/). It is pre-1.0: the public API may change in a minor release while the project stabilizes. Rule *semantics* (how an expression is evaluated) are stable within a minor version.

## Public API

The names exported from the `bizguard` package (see `bizguard.__all__`) are public:

- `Guard`, `Policy`, `CanonicalToolCall`, `Decision`, `Action`, `ToolCallDenied`, `ConfirmationRequired`
- `args_digest`, `freeze_args`, `use_context`, `current_context`
- `JsonlAuditSink`, `verify_chain`
- `load_policy_file`, `load_policy_text`
- `Reason`

Anything not exported there is internal and may change without notice.

## Reason codes

`Decision.reason_code` is a stable string. The constants live in `bizguard.Reason`:

| Constant | Meaning |
|---|---|
| `OK` | allowed |
| `DENY` | denied by a rule that declared no reason |
| `RULE_ERROR` | a rule or context could not be evaluated |
| `CONTEXT_REQUIRED` | a required trusted context was missing |
| `CONTEXT_UNVERIFIED` | the context verifier rejected the context |
| `RATE_LIMITED` | the per-tool rate limit was exceeded |
| `PROVIDER_ERROR` | the context provider raised |
| `FREEZE_ERROR` | arguments could not be snapshotted |
| `APPROVAL_REJECTED` | an approver rejected the call |
| `APPROVER_ERROR` | the approver raised |
| `APPROVAL_TIMEOUT` | approval did not arrive in time |
| `APPROVAL_REPLAYED` | an approval ticket was already consumed |
| `ARGS_MISMATCH` | arguments changed between approval and execution |

New codes may be added in a minor release. The meaning of an existing code will not change within a minor version.

## Adapters

`bizguard.adapters.openai` and `bizguard.adapters.mcp` are public. Their mapping rules (a deny becomes a tool error / JSON-RPC `-32001`) are stable within a minor version.
