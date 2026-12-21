"""M17: Anthropic Messages tool_use adapter."""

from bizguard import Guard, Policy
from bizguard.adapters import anthropic


def _guard():
    policy = Policy.from_dict(
        {
            "tools": {
                "delete": {
                    "requires_context": True,
                    "rules": [{"when": "context.user.role != 'admin'", "action": "deny", "reason": "NOT_ADMIN"}],
                }
            }
        }
    )
    return Guard(policy)


def test_from_tool_use_maps_fields():
    call = anthropic.from_tool_use({"type": "tool_use", "id": "toolu_1", "name": "delete", "input": {"id": 1}})
    assert call.name == "delete"
    assert call.args == {"id": 1}
    assert call.call_id == "toolu_1"


def test_handle_allows_and_executes():
    results = anthropic.handle_tool_uses(
        _guard(),
        [{"type": "tool_use", "id": "t1", "name": "delete", "input": {"id": 1}}],
        context={"user": {"role": "admin"}},
        execute=lambda name, args: {"deleted": args["id"]},
    )
    assert results[0]["type"] == "tool_result"
    assert results[0]["is_error"] is False
    assert '"deleted": 1' in results[0]["content"]


def test_handle_denies_without_executing():
    ran = []
    results = anthropic.handle_tool_uses(
        _guard(),
        [{"type": "tool_use", "id": "t1", "name": "delete", "input": {}}],
        context={"user": {"role": "user"}},
        execute=lambda name, args: ran.append(name),
    )
    assert results[0]["is_error"] is True
    assert "NOT_ADMIN" in results[0]["content"]
    assert ran == []


def test_non_tool_use_blocks_are_skipped():
    results = anthropic.handle_tool_uses(_guard(), [{"type": "text", "text": "hi"}])
    assert results == []


def test_malformed_tool_use_reports_error():
    results = anthropic.handle_tool_uses(_guard(), [{"type": "tool_use", "id": "u1", "input": {}}])
    assert results[0]["is_error"] is True
    assert "bizguard_invalid_arguments" in results[0]["content"]