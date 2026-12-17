"""M3: MCP adapter."""

from bizguard import Guard, Policy
from bizguard.adapters.mcp import from_tools_call, handle_message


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


def _request(request_id=1, name="borrow_book", arguments=None):
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments or {"book_id": "b2"}},
    }


def test_from_tools_call_parses():
    call = from_tools_call(_request())
    assert call.name == "borrow_book"
    assert call.args == {"book_id": "b2"}
    assert call.call_id == "1"


def test_non_tools_call_is_transparent():
    assert handle_message(_guard(), {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) is None


def test_allowed_call_executes():
    executed = []
    response = handle_message(
        _guard(),
        _request(),
        context={"user": {"borrowed": 1, "limit": 2}},
        execute=lambda name, args: executed.append((name, args)) or {"ok": True},
    )
    assert executed == [("borrow_book", {"book_id": "b2"})]
    assert response["id"] == 1
    assert response["result"]["isError"] is False


def test_denied_call_is_error_and_never_executes():
    executed = []
    response = handle_message(
        _guard(),
        _request(),
        context={"user": {"borrowed": 2, "limit": 2}},
        execute=lambda name, args: executed.append(1),
    )
    assert executed == []
    assert response["error"]["code"] == -32001
    assert "BORROW_LIMIT" in response["error"]["message"]


def test_malformed_params_fail_closed():
    bad = {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "", "arguments": {}}}
    response = handle_message(_guard(), bad)
    assert response["error"]["code"] == -32602