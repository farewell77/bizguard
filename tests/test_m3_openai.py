"""M3: OpenAI function-calling adapter."""

import json

from bizguard import Guard, Policy
from bizguard.adapters.openai import from_tool_call, handle_tool_calls


def _guard(requires=True):
    return Guard(
        Policy.from_dict(
            {
                "tools": {
                    "borrow_book": {
                        "requires_context": requires,
                        "rules": [
                            {
                                "when": "context.user.borrowed >= context.user.limit",
                                "action": "deny",
                                "reason": "BORROW_LIMIT",
                            }
                        ],
                    }
                }
            }
        )
    )


def _call(call_id, name, args):
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def test_from_tool_call_parses_arguments():
    call = from_tool_call(_call("c1", "borrow_book", {"book_id": "b1"}))
    assert call.name == "borrow_book"
    assert call.args == {"book_id": "b1"}
    assert call.call_id == "c1"


def test_allowed_call_executes():
    executed = []
    messages = handle_tool_calls(
        _guard(),
        [_call("c1", "borrow_book", {"book_id": "b1"})],
        context={"user": {"borrowed": 1, "limit": 2}},
        execute=lambda name, args: executed.append((name, args)) or {"ok": True},
    )
    assert executed == [("borrow_book", {"book_id": "b1"})]
    assert messages[0]["tool_call_id"] == "c1"


def test_denied_call_never_executes():
    executed = []
    messages = handle_tool_calls(
        _guard(),
        [_call("c1", "borrow_book", {"book_id": "b1"})],
        context={"user": {"borrowed": 2, "limit": 2}},
        execute=lambda name, args: executed.append((name, args)),
    )
    assert executed == []
    payload = json.loads(messages[0]["content"])
    assert payload == {"error": "bizguard_denied", "reason": "BORROW_LIMIT"}


def test_malformed_arguments_fail_closed():
    executed = []
    raw = {"id": "c1", "type": "function", "function": {"name": "borrow_book", "arguments": "not json"}}
    messages = handle_tool_calls(_guard(), [raw], context={}, execute=lambda name, args: executed.append(1))
    assert executed == []
    assert json.loads(messages[0]["content"]) == {"error": "bizguard_invalid_arguments"}


def test_confirm_maps_to_confirmation_required():
    guard = Guard(
        Policy.from_dict(
            {
                "tools": {
                    "borrow_book": {
                        "rules": [{"when": "args.book_id == 'x'", "action": "confirm", "reason": "NEEDS_APPROVAL"}]
                    }
                }
            }
        )
    )
    messages = handle_tool_calls(guard, [_call("c1", "borrow_book", {"book_id": "x"})])
    assert json.loads(messages[0]["content"]) == {
        "error": "bizguard_confirmation_required",
        "reason": "NEEDS_APPROVAL",
    }