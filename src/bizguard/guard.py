"""The guard: the one entry point adapters call."""

from __future__ import annotations

import concurrent.futures
import functools
import inspect
import logging
import threading
import time
import uuid
from collections.abc import Mapping
from typing import Any, Callable

from .canonical import CanonicalToolCall, args_digest, freeze_args
from .context import current_context
from .decisions import Action, Decision
from .errors import ConfirmationRequired, ToolCallDenied
from .policy import Policy, ToolPolicy
from .ratelimit import RateLimiter
from .reasons import Reason
from .rules import RuleError, evaluate

log = logging.getLogger(__name__)

ContextProvider = Callable[[CanonicalToolCall], Mapping[str, Any]]
ContextVerifier = Callable[[Mapping[str, Any]], bool]
AuditSink = Callable[[CanonicalToolCall, Decision], None]
Approver = Callable[[CanonicalToolCall, Decision], bool]
MetricsSink = Callable[[Decision, float], None]

_PROVIDER_FAILED = object()
_MISSING = object()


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
        context_verifier: ContextVerifier | None = None,
        audit_sink: AuditSink | None = None,
        approver: Approver | None = None,
        approval_timeout: float | None = None,
        single_use_approvals: bool = True,
        rate_limiter: RateLimiter | None = None,
        metrics: MetricsSink | None = None,
    ) -> None:
        self._policy = policy if policy is not None else Policy.empty()
        self._policy_lock = threading.RLock()
        self._rate_limiter = rate_limiter if rate_limiter is not None else RateLimiter()
        self._context_provider = context_provider
        self._context_verifier = context_verifier
        self._audit_sink = audit_sink
        self._approver = approver
        self._approval_timeout = approval_timeout
        self._single_use = single_use_approvals
        self._metrics = metrics
        self._tickets: dict[str, str | None] = {}
        self._ticket_lock = threading.Lock()

    @property
    def policy(self) -> Policy:
        return self._policy

    def reload(self, policy: Policy) -> None:
        """Swap the active policy atomically; in-flight checks keep their snapshot."""
        with self._policy_lock:
            self._policy = policy

    def _check_rate(
        self,
        tool_name: str,
        tool_policy: ToolPolicy,
        context: Mapping[str, Any] | None,
        digest: str | None,
    ) -> Decision | None:
        limit = tool_policy.rate_limit
        if limit is None:
            return None
        bucket = self._rate_key(limit.key, context)
        if self._rate_limiter.allow((tool_name, bucket), limit.max_calls, limit.window_seconds):
            return None
        return Decision.deny(Reason.RATE_LIMITED, "rate limit exceeded", args_digest=digest)

    @staticmethod
    def _rate_key(key: str | None, context: Mapping[str, Any] | None) -> str:
        if not key or not isinstance(context, Mapping):
            return "global"
        value: Any = context
        for part in key.split("."):
            if isinstance(value, Mapping):
                value = value.get(part)
            else:
                return "global"
        return str(value) if value is not None else "global"

    def _resolve_context(self, call: CanonicalToolCall, context: Mapping[str, Any] | None) -> Any:
        """The trusted context for this call: explicit, else provider, else contextvar."""
        supplied: Any = context
        if supplied is None and self._context_provider is not None:
            try:
                supplied = self._context_provider(call)
            except Exception:
                return _PROVIDER_FAILED
        if supplied is None:
            supplied = current_context()
        return supplied

    def check(
        self,
        tool_name: str,
        args: Mapping[str, Any] | None = None,
        *,
        context: Mapping[str, Any] | None = None,
        call_id: str | None = None,
    ) -> Decision:
        start = time.perf_counter()
        decision = self._decide(tool_name, args, context, call_id)
        self._record_metrics(decision, (time.perf_counter() - start) * 1e6)
        return decision

    def consume(self, decision: Decision) -> bool:
        """Consume an approval ticket. True once, then False (a replay).

        A decision without a ticket (ordinary allow) needs no consumption and
        always returns True.
        """
        if decision.ticket is None:
            return True
        with self._ticket_lock:
            stored = self._tickets.pop(decision.ticket, _MISSING)
        return stored is not _MISSING and stored == decision.args_digest

    def _decide(
        self,
        tool_name: str,
        args: Mapping[str, Any] | None,
        context: Mapping[str, Any] | None,
        call_id: str | None,
    ) -> Decision:
        try:
            frozen = freeze_args(args)
        except Exception:
            decision = Decision.deny(Reason.FREEZE_ERROR, "arguments could not be frozen")
            self._audit(CanonicalToolCall(name=tool_name, args={}, call_id=call_id), decision)
            return decision

        digest = args_digest(frozen)
        call = CanonicalToolCall(name=tool_name, args=frozen, call_id=call_id)
        with self._policy_lock:
            policy = self._policy
        tool_policy = policy.for_tool(tool_name)

        if tool_policy is None:
            decision = Decision.allow(digest)
        else:
            needs_context = bool(tool_policy.rules) or (
                tool_policy.rate_limit is not None and tool_policy.rate_limit.key is not None
            )
            supplied: Any = self._resolve_context(call, context) if needs_context else context
            key_context = supplied if isinstance(supplied, Mapping) else None
            rate_denied = self._check_rate(tool_name, tool_policy, key_context, digest)
            if rate_denied is not None:
                decision = rate_denied
            elif not tool_policy.rules:
                decision = Decision.allow(digest)
            elif supplied is _PROVIDER_FAILED:
                decision = Decision.deny(Reason.PROVIDER_ERROR, "context provider failed", args_digest=digest)
            elif tool_policy.requires_context and supplied is None:
                decision = Decision.deny(
                    Reason.CONTEXT_REQUIRED, "tool needs trusted context but none was supplied", args_digest=digest
                )
            elif supplied is not None and not self._verify_context(supplied):
                decision = Decision.deny(
                    Reason.CONTEXT_UNVERIFIED, "context failed verification", args_digest=digest
                )
            else:
                decision = self._evaluate_rules(tool_policy, call, supplied, digest)

        if decision.action is Action.CONFIRM and self._approver is not None:
            decision = self._resolve_approval(call, decision)

        self._audit(call, decision)
        return decision

    def _verify_context(self, context: Mapping[str, Any]) -> bool:
        if self._context_verifier is None:
            return True
        try:
            return bool(self._context_verifier(context))
        except Exception:
            log.warning("bizguard: context verifier failed", exc_info=True)
            return False

    def _record_metrics(self, decision: Decision, latency_us: float) -> None:
        if self._metrics is None:
            return
        try:
            self._metrics(decision, latency_us)
        except Exception:
            log.warning("bizguard: metrics sink failed", exc_info=True)

    def _resolve_approval(self, call: CanonicalToolCall, decision: Decision) -> Decision:
        """Turn a confirm verdict into allow/deny using the configured approver."""
        if self._approver is None:
            return decision  # no approver: stay a confirm so the caller does not run it
        try:
            approved = self._call_approver(call, decision)
        except TimeoutError:
            return Decision.deny(Reason.APPROVAL_TIMEOUT, "approval timed out", args_digest=decision.args_digest)
        except Exception:
            log.warning("bizguard: approver failed", exc_info=True)
            return Decision.deny(Reason.APPROVER_ERROR, "approver failed", args_digest=decision.args_digest)
        if approved:
            ticket = None
            if self._single_use:
                ticket = uuid.uuid4().hex
                with self._ticket_lock:
                    self._tickets[ticket] = decision.args_digest
            return Decision.allow(args_digest=decision.args_digest, ticket=ticket)
        return Decision.deny(Reason.APPROVAL_REJECTED, "approval rejected", args_digest=decision.args_digest)

    def _call_approver(self, call: CanonicalToolCall, decision: Decision) -> bool:
        approver = self._approver
        if approver is None:
            raise RuntimeError("no approver configured")
        if self._approval_timeout is None:
            return bool(approver(call, decision))
        pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        future = None
        try:
            future = pool.submit(approver, call, decision)
            return bool(future.result(timeout=self._approval_timeout))
        except concurrent.futures.TimeoutError as exc:
            if future is not None:
                future.cancel()
            raise TimeoutError("approval timed out") from exc
        finally:
            # Do not block the caller waiting on a stuck approver thread.
            pool.shutdown(wait=False)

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
        :class:`ConfirmationRequired`. An approval-derived allow carries a
        single-use ticket that this wrapper consumes exactly once.
        """

        def decorator(func: Callable) -> Callable:
            tool_name = name or func.__name__
            signature = inspect.signature(func)

            @functools.wraps(func)
            def wrapper(*args: Any, **kwargs: Any) -> Any:
                bound = signature.bind(*args, **kwargs)
                bound.apply_defaults()
                call_args: dict[str, Any] = {}
                for key, value in bound.arguments.items():
                    if key in ("self", "cls"):
                        continue
                    if signature.parameters[key].kind is inspect.Parameter.VAR_KEYWORD:
                        call_args.update(value)
                    elif signature.parameters[key].kind is inspect.Parameter.VAR_POSITIONAL:
                        call_args[key] = list(value)
                    else:
                        call_args[key] = value

                decision = self.check(tool_name, call_args, context=context)
                if decision.action is Action.DENY:
                    raise ToolCallDenied(decision)
                if decision.action is Action.CONFIRM:
                    raise ConfirmationRequired(decision)
                if decision.ticket is not None and not self.consume(decision):
                    raise ToolCallDenied(Decision.deny(Reason.APPROVAL_REPLAYED, "approval already used"))
                if decision.args_digest is not None and args_digest(call_args) != decision.args_digest:
                    raise ToolCallDenied(Decision.deny(Reason.ARGS_MISMATCH, "arguments changed after the check"))
                return func(*args, **kwargs)

            return wrapper

        return decorator

    def _evaluate_rules(
        self,
        tool_policy: ToolPolicy,
        call: CanonicalToolCall,
        context: Mapping[str, Any] | None,
        digest: str | None,
    ) -> Decision:
        if context is not None and not isinstance(context, Mapping):
            return Decision.deny(Reason.RULE_ERROR, "policy_context must be a mapping", args_digest=digest)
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
                reason = str(rule.get("reason", Reason.DENY))
                if action == "deny":
                    return Decision.deny(reason, rule=when, args_digest=digest)
                if action == "confirm":
                    return Decision.confirm(reason, rule=when, args_digest=digest)
                raise RuleError(f"unsupported rule action {action!r}")
        except RuleError as exc:
            return Decision.deny(Reason.RULE_ERROR, str(exc), args_digest=digest)
        return Decision.allow(digest)