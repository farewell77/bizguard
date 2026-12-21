"""Stable, machine-readable reason codes.

These strings are part of bizguard's public contract. New codes may be added,
but the meaning of an existing one will not change within a minor version.
"""


class Reason:
    OK = "OK"
    DENY = "DENY"
    RULE_ERROR = "RULE_ERROR"
    CONTEXT_REQUIRED = "CONTEXT_REQUIRED"
    CONTEXT_UNVERIFIED = "CONTEXT_UNVERIFIED"
    RATE_LIMITED = "RATE_LIMITED"
    FREEZE_ERROR = "FREEZE_ERROR"
    PROVIDER_ERROR = "PROVIDER_ERROR"
    APPROVAL_REJECTED = "APPROVAL_REJECTED"
    APPROVER_ERROR = "APPROVER_ERROR"
    APPROVAL_TIMEOUT = "APPROVAL_TIMEOUT"
    APPROVAL_REPLAYED = "APPROVAL_REPLAYED"
    ARGS_MISMATCH = "ARGS_MISMATCH"