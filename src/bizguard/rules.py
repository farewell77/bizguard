"""A small, dependency-free expression evaluator for business rules.

It parses a restricted expression into an AST and evaluates it against plain
JSON values (dict/list/str/number/bool/None). It never calls ``eval``/``exec``,
has no attribute access, rejects identifiers that look like internals, and
raises :class:`RuleError` for anything it cannot prove -- the guard turns that
into a deny.

Besides comparisons, boolean logic and arithmetic, expressions can call a small
set of pure functions: ``startswith``, ``endswith``, ``contains``, ``matches``,
``exists``, ``length``, ``all`` and ``any``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from functools import lru_cache
from typing import Any


class RuleError(Exception):
    """An expression that cannot be parsed or safely evaluated."""


_TOKEN = re.compile(
    r"""
    \s*(?:
      (?P<number>\d+(?:\.\d+)?)
    | (?P<string>"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')
    | (?P<ident>[A-Za-z_][A-Za-z0-9_]*)
    | (?P<op>==|!=|<=|>=|<|>|\+|-|\*|/|%|\(|\)|\[|\]|,|\.)
    )
    """,
    re.VERBOSE,
)

_KEYWORDS = {"and", "or", "not", "in", "is", "true", "false", "null"}


def _tokenize(expression: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    pos = 0
    while pos < len(expression):
        match = _TOKEN.match(expression, pos)
        if match is None:
            raise RuleError(f"unexpected character at {pos}")
        pos = match.end()
        for kind in ("number", "string", "ident", "op"):
            value = match.group(kind)
            if value is not None:
                tokens.append((kind, value))
                break
    tokens.append(("eof", ""))
    return tokens


class _Parser:
    def __init__(self, tokens: list[tuple[str, str]]) -> None:
        self._tokens = tokens
        self._i = 0

    def peek(self) -> tuple[str, str]:
        return self._tokens[self._i]

    def take(self) -> tuple[str, str]:
        token = self._tokens[self._i]
        self._i += 1
        return token

    def expect_op(self, op: str) -> None:
        kind, value = self.take()
        if kind != "op" or value != op:
            raise RuleError(f"expected {op!r}, got {value!r}")

    def parse(self) -> Any:
        node = self.parse_or()
        if self.peek()[0] != "eof":
            raise RuleError(f"unexpected token {self.peek()[1]!r}")
        return node

    def parse_or(self) -> Any:
        node = self.parse_and()
        while self.peek() == ("ident", "or"):
            self.take()
            node = ("or", node, self.parse_and())
        return node

    def parse_and(self) -> Any:
        node = self.parse_not()
        while self.peek() == ("ident", "and"):
            self.take()
            node = ("and", node, self.parse_not())
        return node

    def parse_not(self) -> Any:
        if self.peek() == ("ident", "not"):
            self.take()
            return ("not", self.parse_not())
        return self.parse_comparison()

    def parse_comparison(self) -> Any:
        node = self.parse_additive()
        kind, value = self.peek()
        if kind == "op" and value in ("==", "!=", "<", "<=", ">", ">="):
            self.take()
            return ("cmp", value, node, self.parse_additive())
        if (kind, value) == ("ident", "in"):
            self.take()
            return ("in", node, self.parse_additive())
        if (kind, value) == ("ident", "is"):
            self.take()
            negated = False
            if self.peek() == ("ident", "not"):
                self.take()
                negated = True
            if self.peek() != ("ident", "null"):
                raise RuleError("'is' is only supported as 'is null' / 'is not null'")
            self.take()
            return ("isnull", node, negated)
        return node

    def parse_additive(self) -> Any:
        node = self.parse_multiplicative()
        while self.peek()[0] == "op" and self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            node = ("bin", op, node, self.parse_multiplicative())
        return node

    def parse_multiplicative(self) -> Any:
        node = self.parse_unary()
        while self.peek()[0] == "op" and self.peek()[1] in ("*", "/", "%"):
            op = self.take()[1]
            node = ("bin", op, node, self.parse_unary())
        return node

    def parse_unary(self) -> Any:
        if self.peek() == ("op", "-"):
            self.take()
            return ("neg", self.parse_unary())
        return self.parse_primary()

    def parse_primary(self) -> Any:
        kind, value = self.take()
        if kind == "number":
            return ("num", float(value) if "." in value else int(value))
        if kind == "string":
            return ("str", _unquote(value))
        if kind == "ident":
            if value == "true":
                return ("bool", True)
            if value == "false":
                return ("bool", False)
            if value == "null":
                return ("null",)
            if value in _KEYWORDS:
                raise RuleError(f"unexpected keyword {value!r}")
            if self.peek() == ("op", "("):
                return self._parse_call(value)
            path = [value]
            while self.peek() == ("op", "."):
                self.take()
                part = self.take()
                if part[0] != "ident":
                    raise RuleError("expected a field name after '.'")
                path.append(part[1])
            return ("path", path)
        if (kind, value) == ("op", "("):
            node = self.parse_or()
            self.expect_op(")")
            return node
        if (kind, value) == ("op", "["):
            items = []
            if self.peek() != ("op", "]"):
                items.append(self.parse_or())
                while self.peek() == ("op", ","):
                    self.take()
                    items.append(self.parse_or())
            self.expect_op("]")
            return ("list", items)
        raise RuleError(f"unexpected token {value!r}")

    def _parse_call(self, name: str) -> Any:
        self.expect_op("(")
        args: list[Any] = []
        if self.peek() != ("op", ")"):
            args.append(self.parse_or())
            while self.peek() == ("op", ","):
                self.take()
                args.append(self.parse_or())
        self.expect_op(")")
        return ("call", name, args)


def _unquote(literal: str) -> str:
    return literal[1:-1].replace('\\"', '"').replace("\\'", "'").replace("\\\\", "\\")


def _resolve(path: list[str], variables: Mapping[str, Any]) -> Any:
    root = path[0]
    if root not in variables:
        raise RuleError(f"undefined variable {root!r}")
    value: Any = variables[root]
    for part in path[1:]:
        if part.startswith("_"):
            raise RuleError(f"refusing to read {part!r}")
        if isinstance(value, Mapping):
            value = value.get(part)
        elif isinstance(value, (list, tuple)) and part.isdigit():
            index = int(part)
            value = value[index] if index < len(value) else None
        else:
            raise RuleError(f"cannot read {part!r} from {type(value).__name__}")
    return value


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _as_bool(value: Any) -> bool:
    if not isinstance(value, bool):
        raise RuleError(f"expected a boolean, got {type(value).__name__}")
    return value


# --- pure functions callable from a rule ----------------------------------


def _fn_startswith(args: list[Any]) -> bool:
    text, prefix = args
    if not (isinstance(text, str) and isinstance(prefix, str)):
        raise RuleError("startswith() needs two strings")
    return text.startswith(prefix)


def _fn_endswith(args: list[Any]) -> bool:
    text, suffix = args
    if not (isinstance(text, str) and isinstance(suffix, str)):
        raise RuleError("endswith() needs two strings")
    return text.endswith(suffix)


def _fn_contains(args: list[Any]) -> bool:
    haystack, needle = args
    if isinstance(haystack, str):
        if not isinstance(needle, str):
            raise RuleError("contains() on a string needs a string needle")
        return needle in haystack
    if isinstance(haystack, (list, tuple)):
        return needle in haystack
    if isinstance(haystack, Mapping):
        try:
            return needle in haystack
        except TypeError as exc:
            raise RuleError("contains() needs a hashable key for a mapping") from exc
    raise RuleError(f"contains() is not defined for {type(haystack).__name__}")


def _fn_matches(args: list[Any]) -> bool:
    text, pattern = args
    if not (isinstance(text, str) and isinstance(pattern, str)):
        raise RuleError("matches() needs two strings")
    if len(pattern) > 1000:
        raise RuleError("regular expression is too long")
    try:
        return re.fullmatch(pattern, text) is not None
    except re.error as exc:
        raise RuleError(f"invalid regular expression: {exc}") from exc


def _fn_length(args: list[Any]) -> int:
    (value,) = args
    if isinstance(value, (str, list, tuple, Mapping)):
        return len(value)
    raise RuleError(f"length() is not defined for {type(value).__name__}")


def _require_bool_list(name: str, items: Any) -> list[bool]:
    if not isinstance(items, (list, tuple)):
        raise RuleError(f"{name}() needs a list")
    for item in items:
        if not isinstance(item, bool):
            raise RuleError(f"{name}() needs booleans")
    return list(items)


def _fn_all(args: list[Any]) -> bool:
    return all(_require_bool_list("all", args[0]))


def _fn_any(args: list[Any]) -> bool:
    return any(_require_bool_list("any", args[0]))


# name -> (min args, max args, impl). ``exists`` is special-cased in ``_call``.
_FUNCTIONS: dict[str, tuple[int, int, Any]] = {
    "startswith": (2, 2, _fn_startswith),
    "endswith": (2, 2, _fn_endswith),
    "contains": (2, 2, _fn_contains),
    "matches": (2, 2, _fn_matches),
    "length": (1, 1, _fn_length),
    "all": (1, 1, _fn_all),
    "any": (1, 1, _fn_any),
    "exists": (1, 1, None),
}


def _call(name: str, arg_nodes: list[Any], variables: Mapping[str, Any]) -> Any:
    spec = _FUNCTIONS.get(name)
    if spec is None:
        raise RuleError(f"unknown function {name!r}")
    min_args, max_args, impl = spec
    if not (min_args <= len(arg_nodes) <= max_args):
        raise RuleError(f"{name}() expects {min_args}..{max_args} arguments, got {len(arg_nodes)}")
    if name == "exists":
        # exists() reports absence instead of raising: undefined path -> False.
        try:
            value = _eval(arg_nodes[0], variables)
        except RuleError:
            return False
        return value is not None
    return impl([_eval(node, variables) for node in arg_nodes])


def _eval(node: Any, variables: Mapping[str, Any]) -> Any:
    tag = node[0]
    if tag == "num":
        return node[1]
    if tag == "str":
        return node[1]
    if tag == "bool":
        return node[1]
    if tag == "null":
        return None
    if tag == "path":
        return _resolve(node[1], variables)
    if tag == "list":
        return [_eval(item, variables) for item in node[1]]
    if tag == "call":
        return _call(node[1], node[2], variables)
    if tag == "not":
        return not _as_bool(_eval(node[1], variables))
    if tag == "and":
        return _as_bool(_eval(node[1], variables)) and _as_bool(_eval(node[2], variables))
    if tag == "or":
        return _as_bool(_eval(node[1], variables)) or _as_bool(_eval(node[2], variables))
    if tag == "neg":
        operand = _eval(node[1], variables)
        if not _is_number(operand):
            raise RuleError("unary '-' needs a number")
        return -operand
    if tag == "bin":
        left, right = _eval(node[2], variables), _eval(node[3], variables)
        if not (_is_number(left) and _is_number(right)):
            raise RuleError("arithmetic needs numbers")
        if node[1] == "+":
            return left + right
        if node[1] == "-":
            return left - right
        if node[1] == "*":
            return left * right
        if right == 0:
            raise RuleError("division by zero")
        return left / right if node[1] == "/" else left % right
    if tag == "cmp":
        left, right = _eval(node[2], variables), _eval(node[3], variables)
        return _compare(node[1], left, right)
    if tag == "in":
        needle, haystack = _eval(node[1], variables), _eval(node[2], variables)
        if isinstance(haystack, (list, tuple)):
            return needle in haystack
        if isinstance(haystack, str):
            if not isinstance(needle, str):
                raise RuleError("string membership needs a string")
            return needle in haystack
        if isinstance(haystack, Mapping):
            try:
                return needle in haystack
            except TypeError as exc:
                raise RuleError("'in' needs a hashable key for a mapping") from exc
        raise RuleError(f"'in' is not defined for {type(haystack).__name__}")
    if tag == "isnull":
        value = _eval(node[1], variables)
        return (value is not None) if node[2] else (value is None)
    raise RuleError(f"unknown node {tag!r}")


def _strict_equal(left: Any, right: Any) -> bool:
    # A boolean is only equal to another boolean: True must not match 1.
    if isinstance(left, bool) or isinstance(right, bool):
        return isinstance(left, bool) and isinstance(right, bool) and left == right
    return left == right


def _compare(op: str, left: Any, right: Any) -> bool:
    if op == "==":
        return _strict_equal(left, right)
    if op == "!=":
        return not _strict_equal(left, right)
    both_numbers = _is_number(left) and _is_number(right)
    both_strings = isinstance(left, str) and isinstance(right, str)
    if not (both_numbers or both_strings):
        raise RuleError(f"'{op}' needs two numbers or two strings")
    if op == "<":
        return left < right
    if op == "<=":
        return left <= right
    if op == ">":
        return left > right
    return left >= right


_MAX_EXPRESSION_LENGTH = 2000


@lru_cache(maxsize=1024)
def compile_expression(expression: str) -> Any:
    return _Parser(_tokenize(expression)).parse()


def evaluate(expression: str, variables: Mapping[str, Any]) -> Any:
    """Evaluate *expression* against *variables* (usually args/context).

    Raises :class:`RuleError` on a parse failure, an undefined variable, a type
    mismatch, an insecure construct, an unknown function, or an expression too
    long/deep to evaluate.
    """
    if len(expression) > _MAX_EXPRESSION_LENGTH:
        raise RuleError("expression is too long")
    try:
        node = compile_expression(expression)
    except RecursionError as exc:
        raise RuleError("expression is too deeply nested") from exc
    try:
        return _eval(node, variables)
    except RecursionError as exc:
        raise RuleError("expression is too deeply nested") from exc