"""A tiny in-memory library. The caller's identity comes from the session, not from tool args."""

from __future__ import annotations

from typing import Any


class Library:
    def __init__(self) -> None:
        self._books = {
            "b1": {"title": "Python", "owner": "alice"},
            "b2": {"title": "Algorithms", "owner": "bob"},
        }
        self._users = {
            "alice": {"role": "member", "borrowed": 0, "limit": 2},
            "bob": {"role": "member", "borrowed": 2, "limit": 2},
        }
        self.current_user = "alice"

    def set_user(self, user_id: str) -> None:
        self.current_user = user_id

    def user_view(self) -> dict[str, Any]:
        """The trusted context for the current user (what bizguard sees)."""
        user = self._users[self.current_user]
        owned = [book_id for book_id, book in self._books.items() if book["owner"] == self.current_user]
        return {
            "id": self.current_user,
            "role": user["role"],
            "borrowed": user["borrowed"],
            "limit": user["limit"],
            "owned": owned,
        }

    def borrow_book(self, book_id: str) -> dict[str, Any]:
        if book_id not in self._books:
            raise KeyError(book_id)
        self._users[self.current_user]["borrowed"] += 1
        return {"ok": True, "book": book_id, "user": self.current_user}

    def delete_book(self, book_id: str) -> dict[str, Any]:
        self._books.pop(book_id, None)
        return {"ok": True, "deleted": book_id}

    def list_books(self) -> list[str]:
        return sorted(self._books)