# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 0.1.x | yes |

Pre-1.0, the latest minor release receives fixes.

## Reporting a vulnerability

Please report security issues **privately**. Do not open a public issue.

- Email: **taozhao662@gmail.com**
- Include: affected version, a description, and a minimal reproduction if you can.
- You can expect an initial acknowledgement within a few days. We will keep you
  informed of the fix and coordinate disclosure.

## What is in scope

Because bizguard makes authorization decisions, the interesting bugs are the ones
that turn a deny into an allow, or that leak data:

- Bypassing fail-closed behaviour (an error, timeout or missing context becoming an allow).
- Escaping the rule evaluator (achieving code execution, reading internals, or
  reaching attributes/underscore names).
- Forging or replaying an approval, or changing arguments between approval and execution.
- Spoofing trusted context that is accepted without the configured verifier.
- Tampering with the audit log without `verify_chain` detecting it.
- Leaking argument or context values through decisions, reason codes or audit rows.

## Out of scope

- The host application trusting model-authored context on purpose (the context must
  come from a trusted layer; bizguard cannot know your authentication).
- Denial-of-service from pathological regular expressions beyond the built-in length
  limit, or from very large inputs.
- Multi-process consistency: the audit hash chain and approval tickets are in-process.
- Issues that require an already-compromised host process.

## Disclosure

We follow coordinated disclosure: a fix is prepared and released, then the issue is
described publicly. Credit is given unless you prefer to stay anonymous.
