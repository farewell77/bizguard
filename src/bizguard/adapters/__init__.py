"""Protocol adapters. The core never imports a protocol; each adapter maps one in."""

from . import anthropic, mcp, openai

__all__ = ["anthropic", "mcp", "openai"]