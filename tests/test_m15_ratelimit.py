"""M15: per-tool rate limiting."""

import pytest

from bizguard import Guard, Policy, Reason


def test_global_rate_limit():
    policy = Policy.from_dict({"tools": {"t": {"rate_limit": {"max_calls": 2, "window_seconds": 60}}}})
    guard = Guard(policy)
    assert guard.check("t", {}).allowed
    assert guard.check("t", {}).allowed
    decision = guard.check("t", {})
    assert decision.denied
    assert decision.reason_code == Reason.RATE_LIMITED


def test_rate_limit_per_identity():
    policy = Policy.from_dict(
        {"tools": {"t": {"rate_limit": {"max_calls": 1, "window_seconds": 60, "key": "user.id"}}}}
    )
    guard = Guard(policy)
    assert guard.check("t", {}, context={"user": {"id": "a"}}).allowed
    assert guard.check("t", {}, context={"user": {"id": "a"}}).reason_code == Reason.RATE_LIMITED
    assert guard.check("t", {}, context={"user": {"id": "b"}}).allowed


def test_rate_limit_without_rules_still_applies():
    policy = Policy.from_dict({"tools": {"t": {"rate_limit": {"max_calls": 1, "window_seconds": 60}}}})
    guard = Guard(policy)
    assert guard.check("t", {}).allowed
    assert guard.check("t", {}).denied


def test_invalid_rate_limit_rejected():
    with pytest.raises(ValueError):
        Policy.from_dict({"tools": {"t": {"rate_limit": {"max_calls": 0, "window_seconds": 60}}}})
    with pytest.raises(ValueError):
        Policy.from_dict({"tools": {"t": {"rate_limit": {"max_calls": 1}}}})


def test_rate_limit_per_identity_via_provider():
    policy = Policy.from_dict(
        {"tools": {"t": {"rate_limit": {"max_calls": 1, "window_seconds": 60, "key": "user.id"}}}}
    )
    current = {"id": "a"}
    guard = Guard(policy, context_provider=lambda call: {"user": current})
    assert guard.check("t", {}).allowed
    current["id"] = "b"
    assert guard.check("t", {}).allowed  # a different identity is a different bucket


def test_limiter_window_expires():
    from bizguard import RateLimiter

    limiter = RateLimiter()
    assert limiter.allow(("t", "g"), 1, 10, now=0.0) is True
    assert limiter.allow(("t", "g"), 1, 10, now=5.0) is False
    assert limiter.allow(("t", "g"), 1, 10, now=11.0) is True