"""A small, dependency-free benchmark for bizguard.

    python benchmarks/benchmark.py
"""

from __future__ import annotations

import statistics
import time

from bizguard import Guard, Policy


def make_policy(n_rules: int) -> Policy:
    rules = [{"when": f"args.x > {i}", "action": "deny", "reason": f"R{i}"} for i in range(n_rules)]
    return Policy.from_dict({"tools": {"t": {"rules": rules}}})


def _time_checks(guard: Guard, iterations: int) -> tuple[float, float]:
    args = {"x": -1}  # never matches, so every rule is evaluated each call
    samples = []
    for _ in range(iterations):
        start = time.perf_counter()
        guard.check("t", args)
        samples.append((time.perf_counter() - start) * 1e6)
    samples.sort()
    p95 = samples[min(len(samples) - 1, int(len(samples) * 0.95))]
    return statistics.mean(samples), p95


def run_suite() -> list[tuple[int, float, float]]:
    rows = []
    for n_rules in (1, 10, 100, 1000):
        guard = Guard(make_policy(n_rules))
        iterations = 2000 if n_rules <= 10 else (500 if n_rules <= 100 else 100)
        mean, p95 = _time_checks(guard, iterations)
        rows.append((n_rules, mean, p95))
    return rows


def main() -> None:
    print(f"{'rules':>6} {'mean_us':>10} {'p95_us':>10}")
    for n_rules, mean, p95 in run_suite():
        print(f"{n_rules:>6} {mean:>10.2f} {p95:>10.2f}")


if __name__ == "__main__":
    main()