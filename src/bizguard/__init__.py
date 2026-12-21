"""bizguard: business authorization for AI agent tool calls."""

from .canonical import CanonicalToolCall, args_digest, freeze_args
from .context import current_context, use_context
from .decisions import Action, Decision
from .errors import ConfirmationRequired, ToolCallDenied
from .guard import Guard
from .policy import Policy, ToolPolicy

__version__ = "0.1.0"

__all__ = [
    "Action",
    "CanonicalToolCall",
    "ConfirmationRequired",
    "Decision",
    "Guard",
    "Policy",
    "ToolCallDenied",
    "ToolPolicy",
    "args_digest",
    "current_context",
    "freeze_args",
    "use_context",
]