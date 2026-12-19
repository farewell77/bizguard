"""Example policy for the library demo (kept as a dict: bizguard has no YAML dependency)."""

POLICY = {
    "tools": {
        "borrow_book": {
            "requires_context": True,
            "rules": [
                {
                    "when": "context.user.role != 'staff' and context.user.borrowed >= context.user.limit",
                    "action": "deny",
                    "reason": "BORROW_LIMIT",
                }
            ],
        },
        "delete_book": {
            "requires_context": True,
            "rules": [
                {
                    "when": "not args.book_id in context.user.owned",
                    "action": "deny",
                    "reason": "NOT_OWNER",
                }
            ],
        },
    }
}