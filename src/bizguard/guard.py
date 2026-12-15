"""The guard: the one entry point adapters call."""

from __future__ import annotations

import functools
import inspect
import logging
from collections.abc import Mapping
from typing import Any, Callable

from .canonical import CanonicalToolCall, freeze_args
from .context import current_context
from .decisions import Action, Decision
from .errors import ConfirmationRequired, ToolCallDenied
from .policy import Policy, ToolPolicy
from .rules import RuleError, evaluate

log = logging.getLogger(__name__)

ContextProvider = Callable[[CanonicalToolCall], Mapping[str, Any]]
AuditSink = Callable[[CanonicalToolCall, Decision], None]

_PROVIDER_FAILED = object()


def _audit_view(call: CanonicalToolCall) -> CanonicalToolCall:
    """A copy with the argument values dropped, so an audit sink cannot log them."""
    return CanonicalToolCall(name=call.name, args={}, call_id=call.call_id)


class Guard:
    """Decide whether one tool call may run.

    Only a protocol-neutral call goes in and a ``Decision`` comes out; adapters
    translate to and from each host's format. A tool with no policy, or a policy
    with no rules, is allowed -- there is nothing to enforce. A rule that needs
    trusted context and gets none fails closed.
    """

    def __init__(
        self,
        policy: Policy | None = None,
        *,
        context_provider: ContextProvider | None = None,
        audit_sink: AuditSink | None = None,
    ) -> None:
        self._policy = policy if policy is not None else Policy.empty()
        self._context_provider = context_provider
        self._audit_sink = audit_sink

    @property
    def policy(self) -> Policy:
        return self._policy

    def check(
        self,
        tool_name: str,
        args: Mapping[str, Any] | None = None,
        *,
        context: Mapping[str, Any] | None = None,
        call_id: str | None = None,
    ) -> Decision:
        try:
            frozen = freeze_args(args)
        except Exception:
            # An argument we cannot snapshot cannot be inspected safely.
            decision = Decision.deny("FREEZE_ERROR", "arguments could not be frozen")
            self._audit(CanonicalToolCall(name=tool_name, args={}, call_id=call_id), decision)
            return decision

        call = CanonicalToolCall(name=tool_name, args=frozen, call_id=call_id)
        tool_policy = self._policy.for_tool(tool_name)

        if tool_policy is None or not tool_policy.rules:
            decision = Decision.allow()
        else:
            supplied = context
            if supplied is None and self._context_provider is not None:
                try:
                    supplied = self._context_provider(call)
                except Exception:
                    # Never hand the decision back to a caller that might continue.
                    supplied = _PROVIDER_FAILED
            if supplied is None:
                supplied = current_context()

            if supplied is _PROVIDER_FAILED:
                decision = Decision.deny("PROVIDER_ERROR", "context provider failed")
            elif tool_policy.requires_context and supplied is None:
                decision = Decision.deny("CONTEXT_REQUIRED", "tool needs trusted context but none was supplied")
            else:
                decision = self._evaluate_rules(tool_policy, call, supplied)

        self._audit(call, decision)
        return decision

    def _audit(self, call: CanonicalToolCall, decision: Decision) -> None:
        """Audit is a side channel: a broken sink must not change the verdict."""
        if self._audit_sink is None:
            return
        try:
            self._audit_sink(_audit_view(call), decision)
        except Exception:
            log.warning("bizguard: audit sink failed", exc_info=True)

    def tool(self, name: str | None = None, *, context: Mapping[str, Any] | None = None) -> Callable:
        """Wrap a tool function so it is checked before it runs.

        A denied call raises :class:`ToolCallDenied`; a ``confirm`` verdict raises
        :class:`ConfirmationRequired`. Neither reaches the function body.
        """

        def decorator(func: Callable) -> Callable:
            tool_name = name or func.__name__

            @functools.wraps(func)
            def wrapper(*args: Any, **kwargs: Any) -> Any:
                bound = inspect.signature(func).bind(*args, **kwargs)
                bound.apply_defaults()
                call_args = {key: value for key, value in bound.arguments.items() if key not in ("self", "cls")}
                decision = self.check(tool_name, call_args, context=context)
                if decision.action is Action.DENY:
                    raise ToolCallDenied(decision)
                if decision.action is Action.CONFIRM:
                    raise ConfirmationRequired(decision)
                return func(*args, **kwargs)

            return wrapper

        return decorator

    def _evaluate_rules(
        self, tool_policy: ToolPolicy, call: CanonicalToolCall, context: Mapping[str, Any] | None
    ) -> Decision:
        if context is not None and not isinstance(context, Mapping):
            return Decision.deny("RULE_ERROR", "policy_context must be a mapping")
        variables: dict[str, Any] = {"args": dict(call.args), "context": dict(context or {})}
        try:
            for rule in tool_policy.rules:
                when = rule.get("when") if isinstance(rule, Mapping) else None
                if not isinstance(when, str):
                    raise RuleError("rule has no 'when' expression")
                matched = evaluate(when, variables)
                if not isinstance(matched, bool):
                    raise RuleError("rule did not return a boolean")
                if not matched:
                    continue
                action = rule.get("action", "deny")
                reason = str(rule.get("reason", "DENY"))
                if action == "deny":
                    return Decision.deny(reason, rule=when)
                if action == "confirm":
                    return Decision.confirm(reason, rule=when)
                raise RuleError(f"unsupported rule action {action!r}")
        except RuleError as exc:
            # A rule that cannot be evaluated must not fall through to allow.
            return Decision.deny("RULE_ERROR", str(exc))
        return Decision.allow()