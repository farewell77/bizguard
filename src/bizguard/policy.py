"""Policy model: validated at load, then immutable for the life of the process."""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any


@dataclass(frozen=True)
class RateLimit:
    """A per-tool sliding-window limit.

    ``key`` optionally names a context path (e.g. ``"user.id"``) so the budget is
    per-identity; without it the budget is global per tool. Single-process only.
    """

    max_calls: int
    window_seconds: float
    key: str | None = None


@dataclass(frozen=True)
class ToolPolicy:
    """Rules for one tool.

    ``requires_context`` marks a tool whose rules read the host-supplied
    ``context``; a check that supplies none must fail closed.
    """

    requires_context: bool = False
    rules: tuple[Mapping[str, Any], ...] = ()
    rate_limit: RateLimit | None = None


def _validated_rules(tool_name: str, raw: Any) -> tuple[Mapping[str, Any], ...]:
    if raw is None:
        return ()
    if isinstance(raw, (str, bytes)) or not isinstance(raw, Sequence):
        raise ValueError(f"rules for tool {tool_name!r} must be a list of rule objects")
    rules: list[Mapping[str, Any]] = []
    for rule in raw:
        if not isinstance(rule, Mapping):
            raise ValueError(f"each rule for tool {tool_name!r} must be an object")
        when = rule.get("when")
        if not isinstance(when, str) or not when:
            raise ValueError(f"each rule for tool {tool_name!r} needs a non-empty 'when' string")
        # Copy and freeze: a later mutation of the caller's mapping must not change policy.
        rules.append(MappingProxyType(copy.deepcopy(dict(rule))))
    return tuple(rules)


def _validated_rate_limit(tool_name: str, raw: Any) -> RateLimit | None:
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        raise ValueError(f"rate_limit for tool {tool_name!r} must be an object")
    max_calls = raw.get("max_calls")
    window = raw.get("window_seconds")
    if not isinstance(max_calls, int) or isinstance(max_calls, bool) or max_calls <= 0:
        raise ValueError(f"rate_limit.max_calls for tool {tool_name!r} must be a positive integer")
    if not isinstance(window, (int, float)) or isinstance(window, bool) or window <= 0:
        raise ValueError(f"rate_limit.window_seconds for tool {tool_name!r} must be a positive number")
    key = raw.get("key")
    if key is not None and not isinstance(key, str):
        raise ValueError(f"rate_limit.key for tool {tool_name!r} must be a string")
    return RateLimit(max_calls=int(max_calls), window_seconds=float(window), key=key)


@dataclass(frozen=True)
class Policy:
    """A set of per-tool policies, immutable once loaded."""

    tools: Mapping[str, ToolPolicy] = field(default_factory=lambda: MappingProxyType({}))

    @classmethod
    def empty(cls) -> "Policy":
        return cls()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Policy":
        """Load the minimal policy shape from a decoded YAML/JSON mapping."""
        if not isinstance(data, Mapping):
            raise ValueError("policy must be a mapping")
        raw_tools = data.get("tools", {})
        if raw_tools is None:
            raw_tools = {}
        if not isinstance(raw_tools, Mapping):
            raise ValueError("policy 'tools' must be a mapping")

        tools: dict[str, ToolPolicy] = {}
        for name, spec in raw_tools.items():
            if not isinstance(spec, Mapping):
                raise ValueError(f"policy for tool {name!r} must be an object")
            tools[name] = ToolPolicy(
                requires_context=bool(spec.get("requires_context", False)),
                rules=_validated_rules(name, spec.get("rules")),
                rate_limit=_validated_rate_limit(name, spec.get("rate_limit")),
            )
        return cls(tools=MappingProxyType(tools))

    def for_tool(self, name: str) -> ToolPolicy | None:
        return self.tools.get(name)