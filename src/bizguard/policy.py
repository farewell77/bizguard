"""Policy model: validated at load, then immutable for the life of the process."""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any


@dataclass(frozen=True)
class ToolPolicy:
    """Rules for one tool.

    ``requires_context`` marks a tool whose rules read the host-supplied
    ``context``; a check that supplies none must fail closed.
    """

    requires_context: bool = False
    rules: tuple[Mapping[str, Any], ...] = ()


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
            )
        return cls(tools=MappingProxyType(tools))

    def for_tool(self, name: str) -> ToolPolicy | None:
        return self.tools.get(name)