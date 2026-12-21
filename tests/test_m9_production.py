"""M9: production additions (approval loop) and audit fixes."""

import json
import time

import pytest

from bizguard import Guard, Policy, args_digest
from bizguard import __version__ as package_version
from bizguard.adapters import openai
from bizguard.errors import ConfirmationRequired, ToolCallDenied


def _confirm_policy():
    return Policy.from_dict(
        {"tools": {"t": {"rules": [{"when": "args.amount > 100", "action": "confirm", "reason": "NEEDS_APPROVAL"}]}}}
    )


def test_confirm_without_approver_is_returned():
    decision = Guard(_confirm_policy()).check("t", {"amount": 200})
    assert decision.action.value == "confirm"


def test_approver_rejects():
    calls = []
    guard = Guard(_confirm_policy(), approver=lambda call, decision: (calls.append(1) or False))
    decision = guard.check("t", {"amount": 200})
    assert decision.denied
    assert decision.reason_code == "APPROVAL_REJECTED"
    assert calls == [1]


def test_approver_approves():
    guard = Guard(_confirm_policy(), approver=lambda call, decision: True)
    assert guard.check("t", {"amount": 200}).allowed


def test_approver_error_fails_closed():
    guard = Guard(_confirm_policy(), approver=lambda call, decision: (_ for _ in ()).throw(RuntimeError("approver down")))
    decision = guard.check("t", {"amount": 200})
    assert decision.denied
    assert decision.reason_code == "APPROVER_ERROR"


def test_approval_timeout_does_not_block_the_caller():
    def slow(call, decision):
        time.sleep(0.3)
        return True

    guard = Guard(_confirm_policy(), approver=slow, approval_timeout=0.05)
    start = time.perf_counter()
    decision = guard.check("t", {"amount": 200})
    elapsed = time.perf_counter() - start
    assert decision.denied
    assert decision.reason_code == "APPROVAL_TIMEOUT"
    assert elapsed < 0.2  # the caller must not wait for the stuck approver


def test_tool_confirm_raises_without_approver():
    guard = Guard(_confirm_policy())

    @guard.tool("t")
    def tool(amount):
        return amount

    with pytest.raises(ConfirmationRequired):
        tool(200)


def test_tool_with_approver_runs():
    ran = []
    guard = Guard(_confirm_policy(), approver=lambda call, decision: True)

    @guard.tool("t")
    def tool(amount):
        ran.append(amount)
        return amount

    assert tool(200) == 200
    assert ran == [200]


def test_args_digest_is_order_independent():
    assert args_digest({"a": 1, "b": 2}) == args_digest({"b": 2, "a": 1})
    assert args_digest({"a": 1}) != args_digest({"a": 2})


def test_version_matches_package():
    assert package_version == "0.1.0"


def test_freeze_rejects_non_mapping():
    decision = Guard(Policy.empty()).check("t", [["x", 1]])  # type: ignore[arg-type]
    assert decision.denied
    assert decision.reason_code == "FREEZE_ERROR"


def test_openai_function_not_a_mapping_fails_closed():
    messages = openai.handle_tool_calls(Guard(Policy.empty()), [{"id": "1", "function": [1, 2]}])
    assert json.loads(messages[0]["content"])["error"] == "bizguard_invalid_arguments"


def test_tool_kwargs_are_expanded_for_rules():
    guard = Guard(Policy.from_dict({"tools": {"t": {"rules": [{"when": "args.x > 0", "action": "deny", "reason": "POS"}]}}}))

    @guard.tool("t")
    def tool(**kwargs):
        return kwargs

    with pytest.raises(ToolCallDenied):
        tool(x=1)