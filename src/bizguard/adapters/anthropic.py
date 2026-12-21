"""Anthropic Messages adapter: ``tool_use`` blocks in, ``tool_result`` blocks out.

The adapter only translates shapes. The decision still comes from the guard, and a
denied or confirm verdict never calls ``execute``. Pass it the ``tool_use`` content
blocks the model produced; it returns the ``tool_result`` blocks to send back.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any, Callable

from ..canonical import CanonicalToolCall
from ..decisions import Action, Decision
from ..guard import Guard

Execute = Callable[[str, Mapping[str, Any]], Any]


def from_tool_use(block: Mapping[str, Any]) -> CanonicalToolCall:
    """Map one Anthropic ``tool_use`` content block to the canonical shape."""
    if not isinstance(block, Mapping) or block.get("type") != "tool_use":
        raise ValueError("not a tool_use block")
    name = block.get("name")
    if not isinstance(name, str) or not name:
        raise ValueError("tool_use block has no name")
    tool_input = block.get("input")
    if tool_input is None:
        tool_input = {}
    if not isinstance(tool_input, Mapping):
        raise ValueError("tool_use input must be an object")
    return CanonicalToolCall(name=name, args=dict(tool_input), call_id=block.get("id"))


def _result(tool_use_id: str | None, content: str, *, is_error: bool) -> dict[str, Any]:
    return {"type": "tool_result", "tool_use_id": tool_use_id, "content": content, "is_error": is_error}


def decision_to_tool_result(decision: Decision, tool_use_id: str | None) -> dict[str, Any]:
    """A ``tool_result`` block for a verdict that did not run the tool."""
    code = "bizguard_denied" if decision.action is Action.DENY else "bizguard_confirmation_required"
    payload = {"error": code, "reason": decision.reason_code}
    return _result(tool_use_id, json.dumps(payload, ensure_ascii=False), is_error=True)


def _content(result: Any) -> str:
    return result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)


def handle_tool_uses(
    guard: Guard,
    tool_uses: Sequence[Mapping[str, Any]],
    *,
    context: Mapping[str, Any] | None = None,
    execute: Execute | None = None,
) -> list[dict[str, Any]]:
    """Check every ``tool_use`` block and return the ``tool_result`` blocks to send back."""
    if tool_uses is None:
        return []
    if isinstance(tool_uses, (str, bytes)) or not isinstance(tool_uses, Sequence):
        raise ValueError("tool_uses must be a sequence of content blocks")

    results: list[dict[str, Any]] = []
    for block in tool_uses:
        if not isinstance(block, Mapping):
            results.append(_result(None, json.dumps({"error": "bizguard_invalid_arguments"}), is_error=True))
            continue
        if block.get("type") != "tool_use":
            # e.g. a text block: not ours, leave it to the caller.
            continue
        try:
            call = from_tool_use(block)
        except ValueError:
            results.append(
                _result(block.get("id"), json.dumps({"error": "bizguard_invalid_arguments"}), is_error=True)
            )
            continue

        decision = guard.check(call.name, call.args, context=context, call_id=call.call_id)
        if decision.action is not Action.ALLOW:
            results.append(decision_to_tool_result(decision, call.call_id))
            continue

        if decision.ticket is not None and not guard.consume(decision):
            results.append(_result(call.call_id, json.dumps({"error": "bizguard_approval_replayed"}), is_error=True))
            continue

        if execute is None:
            results.append(_result(call.call_id, json.dumps({"ok": True}, ensure_ascii=False), is_error=False))
        else:
            results.append(_result(call.call_id, _content(execute(call.name, dict(call.args))), is_error=False))
    return results