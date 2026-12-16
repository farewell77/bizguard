"""Protocol adapters. The core never imports a protocol; each adapter maps one in."""

from . import mcp, openai

__all__ = ["mcp", "openai"]