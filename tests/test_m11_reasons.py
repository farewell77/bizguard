"""M11: stable reason codes."""

from bizguard import Guard, Policy, Reason
from bizguard.decisions import Decision

CONSTANTS = [
    "OK",
    "DENY",
    "RULE_ERROR",
    "CONTEXT_REQUIRED",
    "FREEZE_ERROR",
    "PROVIDER_ERROR",
    "APPROVAL_REJECTED",
    "APPROVER_ERROR",
    "APPROVAL_TIMEOUT",
    "ARGS_MISMATCH",
]


def test_reason_constants_are_strings():
    for name in CONSTANTS:
        assert isinstance(getattr(Reason, name), str)


def test_guard_uses_reason_constants():
    guard = Guard(
        Policy.from_dict(
            {"tools": {"t": {"requires_context": True, "rules": [{"when": "context.x > 0", "action": "deny", "reason": "X"}]}}}
        )
    )
    assert guard.check("t", {}).reason_code == Reason.CONTEXT_REQUIRED


def test_rule_error_uses_reason_constant():
    guard = Guard(
        Policy.from_dict({"tools": {"t": {"rules": [{"when": "args.x > 0", "action": "deny", "reason": "X"}]}}})
    )
    assert guard.check("t", {"x": "many"}).reason_code == Reason.RULE_ERROR


def test_allow_default_reason_is_ok():
    assert Decision.allow().reason_code == Reason.OK