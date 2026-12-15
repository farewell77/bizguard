"""Exceptions raised by the middleware when a call is not allowed to run."""

from __future__ import annotations

from .decisions import Decision


class ToolCallDenied(Exception):
    """The guard denied the call; the tool function did not run."""

    def __init__(self, decision: Decision) -> None:
        self.decision = decision
        super().__init__(decision.reason_code)


class ConfirmationRequired(ToolCallDenied):
    """The guard wants a human decision before the tool may run."""