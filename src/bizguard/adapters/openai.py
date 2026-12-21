"""OpenAI Chat Completions adapter: ``tool_calls`` in, tool messages out.

The adapter only translates shapes. The decision still comes from the guard, and
a denied or confirm verdict never calls ``execute``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any, Callable

from ..canonical import CanonicalToolCall
from ..decisions import Action, Decision
from ..guard import Guard

Execute = Callable[[str, Mapping[str, Any]], Any]


def _parse_arguments(raw: Any) -> dict[str, Any]:
    if raw is None or raw == "":
        return {}
    if isinstance(raw, Mapping):
        return dict(raw)
    if isinstance(raw, str):
        try:
            decoded = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError("tool call arguments are not valid JSON") from exc
        if not isinstance(decoded, dict):
            raise ValueError("tool call arguments must be a JSON object")
        return decoded
    raise ValueError("unsupported tool call arguments")


def from_tool_call(tool_call: Mapping[str, Any]) -> CanonicalToolCall:
    """Map one OpenAI ``tool_call`` entry to the canonical shape."""
    function = tool_call.get("function")
    if not isinstance(function, Mapping):
        raise ValueError("tool call has no function object")
    name = function.get("name")
    if not isinstance(name, str) or not name:
        raise ValueError("tool call has no function name")
    return CanonicalToolCall(
        name=name,
        args=_parse_arguments(function.get("arguments")),
        call_id=tool_call.get("id"),
    )


def _tool_message(call_id: str | None, payload: Mapping[str, Any]) -> dict[str, Any]:
    return {"role": "tool", "tool_call_id": call_id, "content": json.dumps(payload, ensure_ascii=False)}


def _content(result: Any) -> str:
    return result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)


def decision_to_tool_message(decision: Decision, call_id: str | None) -> dict[str, Any]:
    """A tool message for a verdict that did not run the tool."""
    if decision.action is Action.DENY:
        return _tool_message(call_id, {"error": "bizguard_denied", "reason": decision.reason_code})
    return _tool_message(call_id, {"error": "bizguard_confirmation_required", "reason": decision.reason_code})


def handle_tool_calls(
    guard: Guard,
    tool_calls: Sequence[Mapping[str, Any]],
    *,
    context: Mapping[str, Any] | None = None,
    execute: Execute | None = None,
) -> list[dict[str, Any]]:
    """Check every tool call and return the tool messages an OpenAI client expects.

    Allowed calls run through *execute* when provided; denied, unconfirmed and
    malformed calls produce an error message and never execute. Only stable codes
    leave this function, never argument values.
    """
    if tool_calls is None:
        return []
    if isinstance(tool_calls, (str, bytes)) or not isinstance(tool_calls, Sequence):
        raise ValueError("tool_calls must be a sequence of tool-call objects")

    messages: list[dict[str, Any]] = []
    for raw in tool_calls:
        if not isinstance(raw, Mapping):
            messages.append(_tool_message(None, {"error": "bizguard_invalid_arguments"}))
            continue
        try:
            call = from_tool_call(raw)
        except ValueError:
            messages.append(_tool_message(raw.get("id"), {"error": "bizguard_invalid_arguments"}))
            continue

        decision = guard.check(call.name, call.args, context=context, call_id=call.call_id)
        if decision.action is not Action.ALLOW:
            messages.append(decision_to_tool_message(decision, call.call_id))
            continue

        if decision.ticket is not None and not guard.consume(decision):
            messages.append(_tool_message(call.call_id, {"error": "bizguard_approval_replayed"}))
            continue

        if execute is None:
            messages.append(_tool_message(call.call_id, {"ok": True}))
        else:
            result = execute(call.name, dict(call.args))
            messages.append({"role": "tool", "tool_call_id": call.call_id, "content": _content(result)})
    return messages