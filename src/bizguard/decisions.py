"""Decision types returned by the guard."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .reasons import Reason


class Action(str, Enum):
    """What the caller should do with the tool call."""

    ALLOW = "allow"
    DENY = "deny"
    CONFIRM = "confirm"


@dataclass(frozen=True)
class Decision:
    """The verdict for one tool call.

    ``reason_code`` is a stable token (see :class:`bizguard.reasons.Reason`).
    ``args_digest`` binds the verdict to the exact arguments. ``ticket`` is set on
    an approval-derived allow and is single-use: it must be consumed once, and a
    second consumption is treated as a replay. None of these carry business values.
    """

    action: Action
    reason_code: str = Reason.OK
    detail: str = ""
    rule: str | None = None
    args_digest: str | None = None
    ticket: str | None = None

    @property
    def allowed(self) -> bool:
        return self.action is Action.ALLOW

    @property
    def denied(self) -> bool:
        return self.action is Action.DENY

    @classmethod
    def allow(cls, args_digest: str | None = None, ticket: str | None = None) -> "Decision":
        return cls(Action.ALLOW, args_digest=args_digest, ticket=ticket)

    @classmethod
    def deny(
        cls,
        reason_code: str,
        detail: str = "",
        rule: str | None = None,
        args_digest: str | None = None,
    ) -> "Decision":
        return cls(Action.DENY, reason_code, detail, rule, args_digest)

    @classmethod
    def confirm(
        cls, reason_code: str, detail: str = "", rule: str | None = None, args_digest: str | None = None
    ) -> "Decision":
        return cls(Action.CONFIRM, reason_code, detail, rule, args_digest)