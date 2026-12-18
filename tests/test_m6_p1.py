"""M6: P1 hardening (config validation, bool semantics, bounded cache)."""

import pytest

from bizguard import Guard, Policy
from bizguard.rules import compile_expression


def _policy(rule):
    return Policy.from_dict({"tools": {"t": {"rules": [rule]}}})


def test_rules_must_be_a_list():
    with pytest.raises(ValueError):
        Policy.from_dict({"tools": {"t": {"rules": 5}}})


def test_rule_must_be_an_object():
    with pytest.raises(ValueError):
        Policy.from_dict({"tools": {"t": {"rules": ["not-a-rule"]}}})


def test_rule_needs_a_when_string():
    with pytest.raises(ValueError):
        Policy.from_dict({"tools": {"t": {"rules": [{"action": "deny"}]}}})


def test_tool_policy_must_be_an_object():
    with pytest.raises(ValueError):
        Policy.from_dict({"tools": {"t": 5}})


def test_tools_must_be_a_mapping():
    with pytest.raises(ValueError):
        Policy.from_dict({"tools": [1, 2]})


def test_bool_is_not_equal_to_a_number():
    guard = Guard(_policy({"when": "args.flag == 1", "action": "deny", "reason": "X"}))
    assert guard.check("t", {"flag": True}).allowed
    assert guard.check("t", {"flag": 1}).denied


def test_bool_equality_still_works():
    guard = Guard(_policy({"when": "args.flag == true", "action": "deny", "reason": "X"}))
    assert guard.check("t", {"flag": True}).denied
    assert guard.check("t", {"flag": 1}).allowed


def test_expression_cache_is_bounded():
    assert compile_expression.cache_info().maxsize == 1024
    first = compile_expression("args.x > 0")
    assert compile_expression("args.x > 0") is first