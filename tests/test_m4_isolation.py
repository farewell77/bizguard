"""M4a: per-request isolation and privacy."""

import asyncio

from bizguard import Guard, Policy, current_context, use_context


def _limit_guard():
    return Guard(
        Policy.from_dict(
            {
                "tools": {
                    "t": {
                        "requires_context": True,
                        "rules": [
                            {
                                "when": "context.user.borrowed >= context.user.limit",
                                "action": "deny",
                                "reason": "BORROW_LIMIT",
                            }
                        ],
                    }
                }
            }
        )
    )


def test_context_is_empty_by_default():
    assert current_context() is None


def test_concurrent_requests_are_isolated():
    guard = _limit_guard()

    async def worker(borrowed, limit):
        with use_context({"user": {"borrowed": borrowed, "limit": limit}}):
            await asyncio.sleep(0)  # let the other worker interleave
            return guard.check("t", {}).action.value

    async def main():
        return await asyncio.gather(worker(5, 5), worker(1, 5))

    blocked, allowed = asyncio.run(main())
    assert blocked == "deny"
    assert allowed == "allow"


def test_bound_context_is_restored_after_the_request():
    with use_context({"user": {"borrowed": 0, "limit": 1}}):
        assert current_context() == {"user": {"borrowed": 0, "limit": 1}}
    assert current_context() is None


def test_denial_does_not_echo_context_or_argument_values():
    secret = "s3cr3t-token-value"
    guard = Guard(
        Policy.from_dict(
            {
                "tools": {
                    "t": {
                        "requires_context": True,
                        "rules": [{"when": "context.user.token != 'expected'", "action": "deny", "reason": "TOKEN_MISMATCH"}],
                    }
                }
            }
        )
    )
    decision = guard.check("t", {"amount": 42}, context={"user": {"token": secret}})
    assert decision.denied
    exposed = " ".join([decision.reason_code, decision.detail, decision.rule or "", str(decision)])
    assert secret not in exposed
    assert "42" not in exposed


def test_audit_sink_never_receives_argument_values():
    seen = []
    guard = Guard(
        Policy.from_dict(
            {"tools": {"t": {"rules": [{"when": "args.amount > 100", "action": "deny", "reason": "TOO_LARGE"}]}}}
        ),
        audit_sink=lambda call, decision: seen.append((call.name, dict(call.args), decision.reason_code)),
    )
    guard.check("t", {"amount": 999})
    assert seen == [("t", {}, "TOO_LARGE")]