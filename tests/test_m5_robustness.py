"""M5: failure modes that must never crash or fall open."""

import json
import threading

import pytest

from bizguard import Guard, Policy
from bizguard.adapters import mcp, openai


def _policy(rules, requires=False):
    return Policy.from_dict({"tools": {"t": {"requires_context": requires, "rules": rules}}})


def test_provider_failure_fails_closed():
    guard = Guard(
        _policy([{"when": "args.x > 0", "action": "deny", "reason": "X"}]),
        context_provider=lambda call: (_ for _ in ()).throw(RuntimeError("db down")),
    )
    decision = guard.check("t", {"x": 1})
    assert decision.denied
    assert decision.reason_code == "PROVIDER_ERROR"


def test_audit_failure_does_not_break_the_decision():
    guard = Guard(Policy.empty(), audit_sink=lambda call, d: (_ for _ in ()).throw(RuntimeError("log down")))
    assert guard.check("t", {}).allowed


def test_unfreezable_arguments_fail_closed():
    guard = Guard(Policy.empty())
    decision = guard.check("t", {"lock": threading.Lock()})
    assert decision.denied
    assert decision.reason_code == "FREEZE_ERROR"


def test_deep_expression_fails_closed():
    expression = "(" * 600 + "args.x > 0" + ")" * 600
    guard = Guard(_policy([{"when": expression, "action": "deny", "reason": "X"}]))
    decision = guard.check("t", {"x": 1})
    assert decision.denied
    assert decision.reason_code == "RULE_ERROR"


def test_long_expression_fails_closed():
    expression = "args.x > 0 or " * 300 + "args.x > 0"
    guard = Guard(_policy([{"when": expression, "action": "deny", "reason": "X"}]))
    assert guard.check("t", {"x": 1}).reason_code == "RULE_ERROR"


def test_mcp_params_not_a_mapping():
    response = mcp.handle_message(
        Guard(Policy.empty()),
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": [1]},
    )
    assert response["error"]["code"] == -32602


def test_openai_none_is_empty():
    assert openai.handle_tool_calls(Guard(Policy.empty()), None) == []


def test_openai_wrong_container_raises():
    with pytest.raises(ValueError):
        openai.handle_tool_calls(Guard(Policy.empty()), {"id": "1"})


def test_openai_bad_element_fails_closed():
    messages = openai.handle_tool_calls(Guard(Policy.empty()), ["not-a-mapping"])
    assert json.loads(messages[0]["content"]) == {"error": "bizguard_invalid_arguments"}