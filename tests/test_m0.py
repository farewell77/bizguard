"""M0 checks: the skeleton allows what it cannot judge, and freezes arguments."""

from bizguard import Decision, Guard, Policy, freeze_args


def test_empty_policy_allows():
    guard = Guard(Policy.empty())
    decision = guard.check("borrow_book", {"book_id": 1})
    assert decision.allowed
    assert decision.action.value == "allow"
    assert decision.reason_code == "OK"


def test_unknown_tool_allows():
    guard = Guard(Policy.from_dict({"tools": {}}))
    assert guard.check("delete_book", {"book_id": 2}).allowed


def test_freeze_args_is_a_snapshot():
    source = {"tags": ["vip"]}
    frozen = freeze_args(source)
    source["tags"].append("mutated")
    assert frozen == {"tags": ["vip"]}


def test_decision_deny_carries_a_stable_reason():
    decision = Decision.deny("BORROW_LIMIT", "over the limit")
    assert decision.denied
    assert decision.reason_code == "BORROW_LIMIT"
    assert decision.action.value == "deny"


def test_audit_sink_sees_the_decision():
    seen = []
    guard = Guard(Policy.empty(), audit_sink=lambda call, decision: seen.append((call.name, decision.action)))
    guard.check("list_books", {})
    assert seen == [("list_books", Decision.allow().action)]