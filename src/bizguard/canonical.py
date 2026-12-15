"""Protocol-neutral input: one tool call, with a frozen snapshot of its arguments."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Mapping


def freeze_args(args: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return a deep-copied snapshot of *args*.

    Freezing before the check means a later mutation by the caller or by another
    hook cannot change what was inspected. The engine executes with the same
    snapshot, which closes the approve-A-execute-B gap.
    """
    if not args:
        return {}
    return copy.deepcopy(dict(args))


@dataclass(frozen=True)
class CanonicalToolCall:
    """One tool call in the shape every adapter maps into."""

    name: str
    args: Mapping[str, Any] = field(default_factory=dict)
    call_id: str | None = None
    meta: Mapping[str, Any] = field(default_factory=dict)