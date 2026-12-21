"""Protocol-neutral input: one tool call, with a frozen snapshot of its arguments."""

from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


def freeze_args(args: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return a deep-copied snapshot of *args*.

    Freezing before the check means a later mutation by the caller or by another
    hook cannot change what was inspected or executed.
    """
    if args is None:
        return {}
    if not isinstance(args, Mapping):
        raise TypeError("tool arguments must be a mapping")
    return copy.deepcopy(dict(args))


def _plain(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def args_digest(args: Mapping[str, Any] | None) -> str | None:
    """A stable hash of the arguments, or None when they are not JSON-serializable.

    Order-independent (keys sorted), so the same call inspected twice yields the
    same digest. Used to bind an approval to the exact arguments it approved.
    """
    try:
        canonical = json.dumps(_plain(dict(args or {})), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    except (TypeError, ValueError):
        return None
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class CanonicalToolCall:
    """One tool call in the shape every adapter maps into."""

    name: str
    args: Mapping[str, Any] = field(default_factory=dict)
    call_id: str | None = None
    meta: Mapping[str, Any] = field(default_factory=dict)