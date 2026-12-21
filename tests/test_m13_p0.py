"""M13: P0 — single-use approvals and optional context verification."""

from bizguard import Guard, Policy, Reason


def _confirm_guard(**kwargs):
    policy = Policy.from_dict(
        {"tools": {"t": {"rules": [{"when": "args.amount > 100", "action": "confirm", "reason": "NEEDS_APPROVAL"}]}}}
    )
    return Guard(policy, **kwargs)


def _context_guard(verifier):
    policy = Policy.from_dict(
        {
            "tools": {
                "t": {
                    "requires_context": True,
                    "rules": [{"when": "context.user.role == 'admin'", "action": "deny", "reason": "ADMIN"}],
                }
            }
        }
    )
    return Guard(policy, context_verifier=verifier)


def test_approval_ticket_is_single_use():
    guard = _confirm_guard(approver=lambda call, decision: True)
    decision = guard.check("t", {"amount": 200})
    assert decision.allowed
    assert decision.ticket
    assert guard.consume(decision) is True
    assert guard.consume(decision) is False


def test_ordinary_allow_has_no_ticket():
    decision = Guard(Policy.empty()).check("t", {})
    assert decision.ticket is None


def test_tool_with_approval_executes():
    ran = []
    guard = _confirm_guard(approver=lambda call, decision: True)

    @guard.tool("t")
    def tool(amount):
        ran.append(amount)
        return amount

    assert tool(200) == 200
    assert ran == [200]


def test_context_verifier_rejects():
    guard = _context_guard(lambda ctx: ctx.get("signed") is True)
    decision = guard.check("t", {}, context={"user": {"role": "admin"}})
    assert decision.denied
    assert decision.reason_code == Reason.CONTEXT_UNVERIFIED


def test_context_verifier_raises_fails_closed():
    def broken(ctx):
        raise RuntimeError("verifier down")

    guard = _context_guard(broken)
    assert guard.check("t", {}, context={"user": {"role": "admin"}}).reason_code == Reason.CONTEXT_UNVERIFIED


def test_context_verifier_allows_then_rules_apply():
    guard = _context_guard(lambda ctx: True)
    assert guard.check("t", {}, context={"user": {"role": "admin"}}).reason_code == "ADMIN"