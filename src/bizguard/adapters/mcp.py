"""MCP adapter: gate ``tools/call`` JSON-RPC messages.

Everything that is not a ``tools/call`` is passed through untouched (the caller
forwards it). A denied call becomes a JSON-RPC error and never executes.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, Callable

from ..canonical import CanonicalToolCall
from ..decisions import Action, Decision
from ..guard import Guard

Execute = Callable[[str, Mapping[str, Any]], Any]

BLOCKED_CODE = -32001
INVALID_PARAMS_CODE = -32602


def is_tools_call(message: Mapping[str, Any]) -> bool:
    return message.get("method") == "tools/call"


def from_tools_call(message: Mapping[str, Any]) -> CanonicalToolCall:
    """Map one MCP ``tools/call`` request to the canonical shape."""
    params = message.get("params")
    if params is None:
        params = {}
    if not isinstance(params, Mapping):
        raise ValueError("tools/call params must be an object")
    name = params.get("name")
    if not isinstance(name, str) or not name:
        raise ValueError("tools/call has no tool name")
    arguments = params.get("arguments") or {}
    if not isinstance(arguments, Mapping):
        raise ValueError("tools/call arguments must be an object")
    request_id = message.get("id")
    return CanonicalToolCall(
        name=name,
        args=dict(arguments),
        call_id=None if request_id is None else str(request_id),
    )


def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _result(request_id: Any, result: Any) -> dict[str, Any]:
    text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
    return {"jsonrpc": "2.0", "id": request_id, "result": {"content": [{"type": "text", "text": text}], "isError": False}}


def blocked_response(request_id: Any, decision: Decision) -> dict[str, Any]:
    """The JSON-RPC error a denied or confirm verdict maps to. Only the code leaves."""
    if decision.action is Action.DENY:
        return _error(request_id, BLOCKED_CODE, f"blocked by bizguard: {decision.reason_code}")
    return _error(request_id, BLOCKED_CODE, f"confirmation required by bizguard: {decision.reason_code}")


def handle_message(
    guard: Guard,
    message: Mapping[str, Any],
    *,
    context: Mapping[str, Any] | None = None,
    execute: Execute | None = None,
) -> dict[str, Any] | None:
    """Gate one MCP message.

    Returns ``None`` for anything that is not ``tools/call`` so the caller can
    forward it, otherwise the JSON-RPC response to send back to the agent.
    """
    if not is_tools_call(message):
        return None

    request_id = message.get("id")
    try:
        call = from_tools_call(message)
    except ValueError:
        return _error(request_id, INVALID_PARAMS_CODE, "invalid tools/call params")

    decision = guard.check(call.name, call.args, context=context, call_id=call.call_id)
    if decision.action is not Action.ALLOW:
        return blocked_response(request_id, decision)

    if decision.ticket is not None and not guard.consume(decision):
        return _error(request_id, BLOCKED_CODE, "bizguard: approval already used")

    if execute is None:
        return _result(request_id, {"ok": True})
    return _result(request_id, execute(call.name, dict(call.args)))