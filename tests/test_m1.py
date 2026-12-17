"""M1: rule evaluation, trusted context, fail-closed."""

import pytest

from bizguard import Decision, Guard, Policy
from bizguard.rules import RuleError, evaluate


def _policy(rules, *, requires=True):
    return Policy.from_dict({"tools": {"borrow_book": {"requires_context": requires, "rules": rules}}})


def test_rule_blocks_over_limit():
    guard = Guard(
        _policy([{"when": "context.user.borrowed >= context.user.limit", "action": "deny", "reason": "BORROW_LIMIT"}])
    )
    decision = guard.check("borrow_book", {"book_id": 1}, context={"user": {"borrowed": 3, "limit": 3}})
    assert decision.denied
    assert decision.reason_code == "BORROW_LIMIT"


def test_rule_allows_within_limit():
    guard = Guard(
        _policy([{"when": "context.user.borrowed >= context.user.limit", "action": "deny", "reason": "BORROW_LIMIT"}])
    )
    assert guard.check("borrow_book", {"book_id": 1}, context={"user": {"borrowed": 1, "limit": 3}}).allowed


def test_missing_context_fails_closed():
    guard = Guard(_policy([{"when": "context.user.borrowed >= 3", "action": "deny", "reason": "X"}]))
    decision = guard.check("borrow_book", {"book_id": 1})
    assert decision.denied
    assert decision.reason_code == "CONTEXT_REQUIRED"


def test_rule_error_fails_closed():
    guard = Guard(_policy([{"when": "context.user.borrowed > 3", "action": "deny", "reason": "X"}], requires=False))
    decision = guard.check("borrow_book", {"book_id": 1})
    assert decision.denied
    assert decision.reason_code == "RULE_ERROR"


def test_confirm_action_is_reported():
    guard = Guard(_policy([{"when": "args.amount > 100", "action": "confirm", "reason": "NEEDS_APPROVAL"}]))
    decision = guard.check("borrow_book", {"amount": 200}, context={})
    assert decision.action.value == "confirm"
    assert decision.reason_code == "NEEDS_APPROVAL"


def test_context_provider_is_used():
    guard = Guard(
        _policy([{"when": "context.user.role != 'staff'", "action": "deny", "reason": "NOT_STAFF"}]),
        context_provider=lambda call: {"user": {"role": "staff"}},
    )
    assert guard.check("borrow_book", {"book_id": 1}).allowed


def test_evaluator_arithmetic_and_boolean():
    variables = {"args": {"x": 2}, "context": {}}
    assert evaluate("args.x * 2 == 4 and not false", variables) is True


def test_evaluator_membership_and_null():
    variables = {"args": {"tags": ["vip"]}, "context": {}}
    assert evaluate("'vip' in args.tags", variables) is True
    assert evaluate("args.missing is null", variables) is True
    assert evaluate("args.tags is not null", variables) is True


def test_evaluator_rejects_unsafe_syntax():
    with pytest.raises(RuleError):
        evaluate("__import__('os')", {"args": {}, "context": {}})
    with pytest.raises(RuleError):
        evaluate("args.__class__", {"args": {}, "context": {}})


def test_evaluator_rejects_type_mismatch():
    with pytest.raises(RuleError):
        evaluate("args.x > 3", {"args": {"x": "many"}, "context": {}})


def test_audit_sink_receives_denial():
    seen = []
    guard = Guard(
        _policy([{"when": "args.book_id < 0", "action": "deny", "reason": "BAD_ID"}]),
        audit_sink=lambda call, decision: seen.append((call.name, decision.reason_code)),
    )
    guard.check("borrow_book", {"book_id": -1}, context={})
    assert seen == [("borrow_book", "BAD_ID")]