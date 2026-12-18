"""M8: randomized fuzz. Only allow/deny/confirm, or a clean RuleError/ValueError."""

import random

import pytest

from bizguard import Guard, Policy
from bizguard.adapters import mcp, openai
from bizguard.rules import RuleError, evaluate

SEED = 20261215

ATOMS = [
    "args.x",
    "args.name",
    "args.items",
    "context.user.limit",
    "context.user.role",
    "0",
    "1",
    "-1",
    "2.5",
    "'a'",
    "true",
    "false",
    "null",
]
OPERATORS = ["+", "-", "*", "/", "%", "==", "!=", "<", "<=", ">", ">=", "and", "or", "in", "is"]
NOISE = ["(", ")", "[", "]", ","]


def rand_expr(rng):
    parts = []
    for _ in range(rng.randint(1, 8)):
        parts.append(rng.choice(ATOMS))
        if rng.random() < 0.7:
            parts.append(rng.choice(OPERATORS))
    if rng.random() < 0.3:
        parts.append(rng.choice(NOISE))
    return " ".join(parts)


def rand_value(rng, depth=0):
    if depth > 3 or rng.random() < 0.5:
        return rng.choice([None, True, False, 0, 1, -1, 2.5, "a", "", 10**9, []])
    if rng.random() < 0.5:
        return [rand_value(rng, depth + 1) for _ in range(rng.randint(0, 3))]
    return {
        rng.choice(["x", "name", "user", "limit", "role", "items", "a"]): rand_value(rng, depth + 1)
        for _ in range(rng.randint(0, 3))
    }


def rand_args(rng):
    roll = rng.random()
    if roll < 0.15:
        return None
    if roll < 0.25:
        return rng.choice([[], "str", 5, [1, 2]])
    return {key: rand_value(rng) for key in rng.sample(["x", "name", "items", "a", "amount"], rng.randint(0, 3))}


def test_guard_fuzz_only_produces_verdicts():
    rng = random.Random(SEED)
    for _ in range(1500):
        expression = rand_expr(rng)
        policy = Policy.from_dict(
            {
                "tools": {
                    "t": {
                        "requires_context": rng.random() < 0.5,
                        "rules": [{"when": expression, "action": rng.choice(["deny", "confirm"]), "reason": "R"}],
                    }
                }
            }
        )
        guard = Guard(policy)
        args = rand_args(rng)
        context = rng.choice([None, {"user": {"limit": 1, "role": "staff"}}, {"user": {}}, [1, 2], {}])
        try:
            decision = guard.check("t", args, context=context)
        except Exception as exc:  # noqa: BLE001
            pytest.fail(f"unexpected {type(exc).__name__}: {exc} | expr={expression!r} args={args!r} ctx={context!r}")
        assert decision.action.value in {"allow", "deny", "confirm"}


def test_evaluate_fuzz_never_escapes_as_a_random_error():
    rng = random.Random(SEED + 1)
    for _ in range(1500):
        expression = rand_expr(rng)
        variables = {
            "args": {key: rand_value(rng) for key in rng.sample(["x", "name", "items", "a"], rng.randint(0, 3))},
            "context": {"user": {"limit": rand_value(rng), "role": rand_value(rng)}},
        }
        try:
            evaluate(expression, variables)
        except RuleError:
            continue
        except Exception as exc:  # noqa: BLE001
            pytest.fail(f"unexpected {type(exc).__name__}: {exc} | expr={expression!r}")


def _rand_tool_call(rng):
    if rng.random() < 0.3:
        return rng.choice([None, 5, "x", [1]])
    return {
        "id": rng.choice(["1", None, 5]),
        "type": "function",
        "function": {
            "name": rng.choice(["t", "", "borrow_book"]),
            "arguments": rng.choice(["{}", "not json", {"x": 1}, None, "[]"]),
        },
    }


def test_openai_adapter_fuzz_never_raises_unexpectedly():
    rng = random.Random(SEED + 2)
    guard = Guard(Policy.empty())
    for _ in range(400):
        container = rng.choice(
            [
                [_rand_tool_call(rng) for _ in range(rng.randint(0, 3))],
                None,
                {"id": "1"},
            ]
        )
        try:
            messages = openai.handle_tool_calls(guard, container)
        except ValueError:
            continue
        assert isinstance(messages, list)


def test_mcp_adapter_fuzz_never_raises_unexpectedly():
    rng = random.Random(SEED + 3)
    guard = Guard(Policy.empty())
    for _ in range(400):
        message = {
            "jsonrpc": "2.0",
            "id": rng.choice([1, None, "x"]),
            "method": rng.choice(["tools/call", "tools/list"]),
            "params": rng.choice(
                [None, {"name": "t", "arguments": {"x": 1}}, {"name": "", "arguments": {}}, {"name": "t", "arguments": []}, [1]]
            ),
        }
        response = mcp.handle_message(guard, message)
        assert response is None or isinstance(response, dict)