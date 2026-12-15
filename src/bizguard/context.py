"""Per-request trusted context, bound with a context variable.

A request binds its own context; concurrent requests never see each other's.
The guard falls back to this when no explicit ``context`` and no
``context_provider`` are supplied.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator, Mapping

_current: ContextVar[Mapping[str, Any] | None] = ContextVar("bizguard_context", default=None)


@contextmanager
def use_context(context: Mapping[str, Any] | None) -> Iterator[None]:
    """Bind *context* for the current request; restored on exit."""
    token = _current.set(context)
    try:
        yield
    finally:
        _current.reset(token)


def current_context() -> Mapping[str, Any] | None:
    """The context bound to the current request, if any."""
    return _current.get()