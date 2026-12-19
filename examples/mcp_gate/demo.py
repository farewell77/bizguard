"""Gate an MCP tools/call message with bizguard.

    python examples/mcp_gate/demo.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "library_agent"))

from bizguard import Guard, Policy
from bizguard.adapters.mcp import handle_message
from library import Library
from policy import POLICY


def request(request_id: int, name: str, arguments: dict) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "method": "tools/call", "params": {"name": name, "arguments": arguments}}


def main() -> None:
    library = Library()
    guard = Guard(Policy.from_dict(POLICY), context_provider=lambda c: {"user": library.user_view()})
    tools = {"borrow_book": library.borrow_book, "delete_book": library.delete_book}

    def execute(name: str, args: dict):
        return tools[name](**args)

    library.set_user("bob")
    print("bob  ->", json.dumps(handle_message(guard, request(1, "borrow_book", {"book_id": "b2"}), execute=execute)))

    library.set_user("alice")
    print("alice->", json.dumps(handle_message(guard, request(2, "borrow_book", {"book_id": "b2"}), execute=execute)))

    print("list ->", handle_message(guard, {"jsonrpc": "2.0", "id": 3, "method": "tools/list"}))


if __name__ == "__main__":
    main()