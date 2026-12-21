"""bizguard: business authorization for AI agent tool calls."""

from .audit import JsonlAuditSink, MultiSink, verify_chain
from .canonical import CanonicalToolCall, args_digest, freeze_args
from .context import current_context, use_context
from .decisions import Action, Decision
from .errors import ConfirmationRequired, ToolCallDenied
from .guard import Guard
from .metrics import Metrics
from .policy import Policy, RateLimit, ToolPolicy
from .ratelimit import RateLimiter
from .reasons import Reason
from .yaml_loader import load_policy_file, load_policy_text

__version__ = "0.1.0"

__all__ = [
    "Action",
    "CanonicalToolCall",
    "ConfirmationRequired",
    "Decision",
    "Guard",
    "JsonlAuditSink",
    "Metrics",
    "MultiSink",
    "Policy",
    "RateLimit",
    "RateLimiter",
    "Reason",
    "ToolCallDenied",
    "ToolPolicy",
    "args_digest",
    "current_context",
    "freeze_args",
    "load_policy_file",
    "load_policy_text",
    "use_context",
    "verify_chain",
]