"""Run the book-management demo: valid arguments, but the business rule denies.

    python examples/library_agent/demo.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bizguard import Guard, Policy
from bizguard.errors import ToolCallDenied
from library import Library
from policy import POLICY


def audit(call, decision):
    # Only names and stable codes: never the argument values.
    print(f"  audit: tool={call.name} action={decision.action.value} reason={decision.reason_code}")


def main() -> None:
    library = Library()
    guard = Guard(
        Policy.from_dict(POLICY),
        context_provider=lambda call: {"user": library.user_view()},
        audit_sink=audit,
    )
    borrow = guard.tool("borrow_book")(library.borrow_book)
    delete = guard.tool("delete_book")(library.delete_book)

    def attempt(label: str, fn, **kwargs) -> None:
        try:
            print(f"{label}: {fn(**kwargs)}")
        except ToolCallDenied as denied:
            print(f"{label}: DENIED {denied.decision.reason_code}")

    library.set_user("alice")
    attempt("alice borrows b1", borrow, book_id="b1")

    library.set_user("bob")
    attempt("bob borrows b1 (already 2/2)", borrow, book_id="b1")

    library.set_user("alice")
    attempt("alice deletes b2 (bob's book)", delete, book_id="b2")

    library.set_user("bob")
    attempt("bob deletes b2 (owns it)", delete, book_id="b2")

    print("books left:", library.list_books())


if __name__ == "__main__":
    main()