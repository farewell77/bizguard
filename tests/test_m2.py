"""M2: middleware decorator, demo-shaped checks, audit."""

import pytest

from bizguard import Action, Guard, Policy
from bizguard.errors import ConfirmationRequired, ToolCallDenied


def _guard(rules, *, requires=False):
    return Guard(Policy.from_dict({"tools": {"t": {"requires_context": requires, "rules": rules}}}))


BAD_ID = [{"when": "args.book_id < 0", "action": "deny", "reason": "BAD_ID"}]


def test_decorator_runs_when_allowed():
    ran = []
    guard = _guard(BAD_ID)

    @guard.tool("t")
    def tool(book_id):
        ran.append(book_id)
        return book_id

    assert tool(book_id=1) == 1
    assert ran == [1]


def test_decorator_blocks_and_skips_the_body():
    ran = []
    guard = _guard(BAD_ID)

    @guard.tool("t")
    def tool(book_id):
        ran.append(book_id)
        return book_id

    with pytest.raises(ToolCallDenied) as info:
        tool(book_id=-1)
    assert info.value.decision.reason_code == "BAD_ID"
    assert ran == []


def test_positional_arguments_are_visible_to_rules():
    guard = _guard(BAD_ID)

    @guard.tool("t")
    def tool(book_id):
        return book_id

    with pytest.raises(ToolCallDenied):
        tool(-1)


def test_confirm_raises_confirmation_required():
    guard = _guard([{"when": "args.amount > 100", "action": "confirm", "reason": "NEEDS_APPROVAL"}])

    @guard.tool("t")
    def tool(amount):
        return amount

    with pytest.raises(ConfirmationRequired):
        tool(200)


def test_missing_context_blocks_through_the_decorator():
    guard = _guard([{"when": "context.user.limit > 0", "action": "deny", "reason": "X"}], requires=True)

    @guard.tool("t")
    def tool(book_id):
        return book_id

    with pytest.raises(ToolCallDenied) as info:
        tool(book_id=1)
    assert info.value.decision.reason_code == "CONTEXT_REQUIRED"


def test_audit_sink_sees_the_decision():
    seen = []
    guard = Guard(Policy.empty(), audit_sink=lambda call, decision: seen.append((call.name, decision.action)))

    @guard.tool("t")
    def tool():
        return "ok"

    tool()
    assert seen == [("t", Action.ALLOW)]