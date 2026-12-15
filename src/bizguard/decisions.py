"""Decision types returned by the guard."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Action(str, Enum):
    """What the caller should do with the tool call."""

    ALLOW = "allow"
    DENY = "deny"
    CONFIRM = "confirm"


@dataclass(frozen=True)
class Decision:
    """The verdict for one tool call.

    ``reason_code`` is a stable, machine-readable token. It never carries the
    business values the rule looked at, so a denied decision is safe to log.
    """

    action: Action
    reason_code: str = "OK"
    detail: str = ""
    rule: str | None = None

    @property
    def allowed(self) -> bool:
        return self.action is Action.ALLOW

    @property
    def denied(self) -> bool:
        return self.action is Action.DENY

    @classmethod
    def allow(cls) -> "Decision":
        return cls(Action.ALLOW)

    @classmethod
    def deny(cls, reason_code: str, detail: str = "", rule: str | None = None) -> "Decision":
        return cls(Action.DENY, reason_code, detail, rule)

    @classmethod
    def confirm(cls, reason_code: str, detail: str = "", rule: str | None = None) -> "Decision":
        return cls(Action.CONFIRM, reason_code, detail, rule)