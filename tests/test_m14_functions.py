"""M14: expression functions (startswith/endswith/contains/matches/exists/length/all/any)."""

import pytest

from bizguard import Guard, Policy, Reason
from bizguard.rules import RuleError, evaluate


def test_startswith_and_endswith():
    assert evaluate("startswith(args.note, 'fraud:')", {"args": {"note": "fraud:x"}}) is True
    assert evaluate("startswith(args.note, 'fraud:')", {"args": {"note": "ok"}}) is False
    assert evaluate("endswith(args.path, '.exe')", {"args": {"path": "a.exe"}}) is True


def test_contains_over_string_list_and_mapping():
    assert evaluate("contains(args.tags, 'vip')", {"args": {"tags": ["vip", "x"]}}) is True
    assert evaluate("contains(args.name, 'bob')", {"args": {"name": "bobby"}}) is True
    assert evaluate("contains(context.roles, 'admin')", {"context": {"roles": {"admin": 1}}}) is True


def test_matches_is_full_match():
    assert evaluate("matches(args.email, '[a-z]+@[a-z]+\\\\.com')", {"args": {"email": "a@b.com"}}) is True
    assert evaluate("matches(args.email, '[a-z]+@[a-z]+\\\\.com')", {"args": {"email": "a@b.com.evil"}}) is False
    with pytest.raises(RuleError):
        evaluate("matches(args.x, '(')", {"args": {"x": "y"}})


def test_exists_reports_absence_without_raising():
    assert evaluate("exists(context.user.role)", {"context": {"user": {"role": "admin"}}}) is True
    assert evaluate("exists(context.user.role)", {"context": {"user": {}}}) is False
    assert evaluate("exists(context.user.role)", {"context": {}}) is False


def test_length_all_any():
    assert evaluate("length(args.items) > 2", {"args": {"items": [1, 2, 3]}}) is True
    assert evaluate("all([args.a > 0, args.b > 0])", {"args": {"a": 1, "b": 2}}) is True
    assert evaluate("all([args.a > 0, args.b > 0])", {"args": {"a": 1, "b": -1}}) is False
    assert evaluate("any([args.a > 0, args.b > 0])", {"args": {"a": -1, "b": 2}}) is True


def test_unknown_function_and_bad_arity_raise():
    with pytest.raises(RuleError):
        evaluate("do_evil(args.x)", {"args": {"x": 1}})
    with pytest.raises(RuleError):
        evaluate("startswith(args.x)", {"args": {"x": "a"}})
    with pytest.raises(RuleError):
        evaluate("all(args.x)", {"args": {"x": 1}})


def test_function_inside_a_guard_rule():
    policy = Policy.from_dict(
        {"tools": {"t": {"rules": [{"when": "startswith(args.note, 'fraud:')", "action": "deny", "reason": "FRAUD"}]}}}
    )
    guard = Guard(policy)
    assert guard.check("t", {"note": "fraud: chargeback"}).reason_code == "FRAUD"
    assert guard.check("t", {"note": "normal"}).allowed


def test_rule_error_becomes_deny():
    policy = Policy.from_dict(
        {"tools": {"t": {"rules": [{"when": "do_evil(args.x)", "action": "deny", "reason": "X"}]}}}
    )
    assert Guard(policy).check("t", {"x": 1}).reason_code == Reason.RULE_ERROR