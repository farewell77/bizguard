"""M16: hot policy reload."""

from bizguard import Guard, Policy, Reason


def test_reload_swaps_policy():
    deny = Policy.from_dict({"tools": {"t": {"rules": [{"when": "args.x > 0", "action": "deny", "reason": "BLOCK"}]}}})
    guard = Guard(Policy.empty())
    assert guard.check("t", {"x": 1}).allowed
    guard.reload(deny)
    assert guard.check("t", {"x": 1}).reason_code == "BLOCK"
    guard.reload(Policy.empty())
    assert guard.check("t", {"x": 1}).allowed


def test_reload_keeps_rate_limiter_state():
    limited = Policy.from_dict({"tools": {"t": {"rate_limit": {"max_calls": 1, "window_seconds": 60}}}})
    guard = Guard(limited)
    assert guard.check("t", {}).allowed
    guard.reload(limited)
    assert guard.check("t", {}).reason_code == Reason.RATE_LIMITED


def test_policy_property_reflects_reload():
    guard = Guard(Policy.empty())
    new = Policy.from_dict({"tools": {"t": {}}})
    guard.reload(new)
    assert guard.policy.for_tool("t") is not None