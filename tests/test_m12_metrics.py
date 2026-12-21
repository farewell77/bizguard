"""M12: lightweight metrics (callback + in-memory counter)."""

from bizguard import Guard, Metrics, Policy


def _deny_guard(metrics=None):
    policy = Policy.from_dict(
        {"tools": {"t": {"rules": [{"when": "args.x > 1", "action": "deny", "reason": "BIG"}]}}}
    )
    return Guard(policy, metrics=metrics)


def test_metrics_callback_receives_decisions():
    seen = []
    guard = Guard(Policy.empty(), metrics=lambda decision, latency_us: seen.append((decision.action.value, latency_us)))
    guard.check("t", {})
    assert seen
    assert seen[0][0] == "allow"
    assert seen[0][1] >= 0


def test_metrics_snapshot_counts_actions_and_reasons():
    metrics = Metrics()
    guard = _deny_guard(metrics)
    guard.check("t", {"x": 2})
    guard.check("t", {"x": 0})

    snapshot = metrics.snapshot()
    assert snapshot["checks"] == 2
    assert snapshot["by_action"]["deny"] == 1
    assert snapshot["by_action"]["allow"] == 1
    assert snapshot["by_reason"]["BIG"] == 1


def test_metrics_failure_does_not_change_the_decision():
    guard = Guard(Policy.empty(), metrics=lambda decision, latency_us: (_ for _ in ()).throw(RuntimeError("metrics down")))
    assert guard.check("t", {}).allowed


def test_metrics_counts_fail_closed():
    metrics = Metrics()
    policy = Policy.from_dict(
        {"tools": {"t": {"requires_context": True, "rules": [{"when": "context.x > 0", "action": "deny", "reason": "X"}]}}}
    )
    Guard(policy, metrics=metrics).check("t", {})
    assert metrics.snapshot()["by_reason"]["CONTEXT_REQUIRED"] == 1