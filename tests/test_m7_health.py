"""M7: health and stability checks (determinism, concurrency, scale, immutability)."""

import threading
import time

import pytest

from bizguard import Guard, Policy, current_context, use_context
from bizguard.rules import compile_expression


def _policy():
    return Policy.from_dict(
        {
            "tools": {
                "t": {
                    "requires_context": True,
                    "rules": [{"when": "context.user.limit <= args.x", "action": "deny", "reason": "LIMIT"}],
                }
            }
        }
    )


def _guard():
    return Guard(_policy())


def test_policy_does_not_alias_the_source_mapping():
    source = {"tools": {"t": {"rules": [{"when": "args.x > 1", "action": "deny", "reason": "X"}]}}}
    policy = Policy.from_dict(source)
    source["tools"]["t"]["rules"][0]["when"] = "args.x > 0"  # mutate after load
    guard = Guard(policy)
    assert guard.check("t", {"x": 1}).allowed


def test_policy_is_immutable():
    policy = _policy()
    with pytest.raises(TypeError):
        policy.tools["t"] = None  # type: ignore[index]
    with pytest.raises(TypeError):
        policy.tools["t"].rules[0]["when"] = "args.x > 0"  # type: ignore[index]


def test_same_input_is_deterministic():
    guard = _guard()
    actions = {guard.check("t", {"x": 1}, context={"user": {"limit": 1}}).action.value for _ in range(200)}
    assert actions == {"deny"}


def test_operator_precedence():
    from bizguard.rules import evaluate

    assert evaluate("1 + 2 * 3 == 7", {}) is True
    assert evaluate("not false and true", {}) is True
    assert evaluate("false or true and false", {}) is False


def test_empty_and_none_arguments():
    guard = Guard(Policy.empty())
    assert guard.check("t").allowed
    assert guard.check("t", None).allowed


def test_unicode_arguments():
    guard = Guard(
        Policy.from_dict({"tools": {"t": {"rules": [{"when": "args.name == '张三'", "action": "deny", "reason": "X"}]}}})
    )
    assert guard.check("t", {"name": "张三"}).denied
    assert guard.check("t", {"name": "李四"}).allowed


def test_deeply_nested_arguments_never_raise():
    nested = {"leaf": 1}
    for _ in range(2000):
        nested = {"a": nested}
    decision = Guard(Policy.empty()).check("t", nested)
    assert decision.action.value in ("allow", "deny")


def test_concurrent_checks_are_consistent():
    guard = _guard()
    results = []
    errors = []

    def worker(value):
        try:
            for _ in range(200):
                decision = guard.check("t", {"x": value}, context={"user": {"limit": 1}})
                results.append((value, decision.action.value))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(value,)) for value in (0, 1)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert all(action == "allow" for value, action in results if value == 0)
    assert all(action == "deny" for value, action in results if value == 1)


def test_throughput_is_reasonable():
    guard = _guard()
    context = {"user": {"limit": 1}}
    start = time.perf_counter()
    for _ in range(10_000):
        guard.check("t", {"x": 1}, context=context)
    assert time.perf_counter() - start < 5.0


def test_large_policy_loads_and_checks():
    tools = {f"t{i}": {"rules": [{"when": "args.x > 0", "action": "deny", "reason": "X"}]} for i in range(500)}
    guard = Guard(Policy.from_dict({"tools": tools}))
    assert guard.check("t499", {"x": 1}).denied


def test_expression_cache_stays_bounded():
    for i in range(1500):
        compile_expression(f"args.x > {i}")
    assert compile_expression.cache_info().currsize <= 1024


def test_audit_runs_once_per_check():
    seen = []
    guard = Guard(_policy(), audit_sink=lambda call, decision: seen.append(decision.reason_code))
    guard.check("t", {"x": 1}, context={"user": {"limit": 1}})
    assert seen == ["LIMIT"]


def test_use_context_nesting_is_restored():
    with use_context({"a": 1}):
        with use_context({"b": 2}):
            assert current_context() == {"b": 2}
        assert current_context() == {"a": 1}
    assert current_context() is None