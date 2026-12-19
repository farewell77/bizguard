"""An OpenAI tool-call round trip, blocked by a business rule.

    python examples/openai_function_calling/demo.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "library_agent"))

from bizguard import Guard, Policy
from bizguard.adapters.openai import handle_tool_calls
from library import Library
from policy import POLICY


def call(call_id: str, name: str, args: dict) -> dict:
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def main() -> None:
    library = Library()
    guard = Guard(Policy.from_dict(POLICY), context_provider=lambda c: {"user": library.user_view()})
    tools = {"borrow_book": library.borrow_book, "delete_book": library.delete_book}

    def execute(name: str, args: dict):
        return tools[name](**args)

    library.set_user("bob")
    print("== bob has 2/2 books, the model asks to borrow b2 ==")
    for message in handle_tool_calls(guard, [call("call_1", "borrow_book", {"book_id": "b2"})], execute=execute):
        print(f"{message['tool_call_id']} -> {message['content']}")

    library.set_user("alice")
    print("== alice has 0/2 books, the model asks to borrow b2 ==")
    for message in handle_tool_calls(guard, [call("call_2", "borrow_book", {"book_id": "b2"})], execute=execute):
        print(f"{message['tool_call_id']} -> {message['content']}")

    print("books left:", library.list_books())


if __name__ == "__main__":
    main()