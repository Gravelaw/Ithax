"""System dynamics expressions (spec 5 "System dynamics", Expressions).

A ``stock``'s ``initial``, a ``flow``'s ``rate`` and an ``auxiliary``'s ``equation`` are
strings that Ithax parses itself, never with ``eval``:

- operands: numbers in spec 1's JSON number grammar (without a sign, which is the unary
  minus), the ids of stocks, flows and auxiliaries, parameters written ``$id``, and
  ``time``;
- operators, loosest first: ``+`` and ``-``; ``*`` and ``/``; unary ``-``; ``^``, which
  binds to the right; parentheses group;
- functions ``min(a, b)``, ``max(a, b)``, ``exp(a)``, ``ln(a)``, ``abs(a)`` and
  ``if_then_else(c, a, b)``, whose condition ``c`` is one comparison (``<``, ``<=``,
  ``>``, ``>=``, ``==``, ``!=``) between two expressions; comparisons appear nowhere else.

``parse`` returns the tree or a ``SyntaxProblem`` (E404, with the position); it never
raises, whatever the text. Nesting deeper than ``MAX_DEPTH`` is a syntax problem, so the
recursive descent is bounded. ``names`` and ``parameters`` list what a tree refers to, for
E403 and E150. ``find_loop`` finds a loop in a dependency graph, for E405. ``render`` writes
a tree as an XMILE 1.0 equation.

The interface ports ``renamed`` and the grammar it parses (``ui/src/canvas/sdExpression.ts``,
#642); ``tests/fixtures/sd_rename_cases.json`` holds the cases both must agree on. It is
written by ``scripts/sd_rename_cases.py``, so a change to the grammar here needs its case
added there and the file written again.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field

__all__ = [
    "COMPARISONS",
    "FUNCTIONS",
    "HELP",
    "MAX_DEPTH",
    "RESERVED",
    "Binary",
    "Call",
    "Comparison",
    "Expr",
    "Name",
    "Negate",
    "Number",
    "Param",
    "SyntaxProblem",
    "Time",
    "find_loop",
    "names",
    "parameters",
    "parse",
    "renamed",
    "render",
]

#: Each function and its number of arguments; ``if_then_else`` takes a comparison first.
FUNCTIONS: Mapping[str, int] = {
    "min": 2,
    "max": 2,
    "exp": 1,
    "ln": 1,
    "abs": 1,
    "if_then_else": 3,
}
#: Words that may not be a component id in this domain (E112): ``time`` and the functions.
RESERVED: tuple[str, ...] = ("time", *FUNCTIONS)
COMPARISONS: tuple[str, ...] = ("<=", ">=", "==", "!=", "<", ">")
#: How to write an expression, for a client that has not seen one (#807): what
#: ``GET /v1/schema`` gives with each type that has an expression setting.
HELP: Mapping[str, object] = {
    "grammar": (
        "Text. Numbers; the ids of stocks, flows and auxiliaries; parameters written $id; and "
        "time, in the model's time_unit from 0. Operators + - * / ^ (^ binds to the right) and "
        "parentheses. A comparison stands only as the first argument of if_then_else."
    ),
    "functions": (
        "min(a, b)",
        "max(a, b)",
        "exp(a)",
        "ln(a)",
        "abs(a)",
        "if_then_else(a < b, c, d)",
    ),
    "comparisons": COMPARISONS,
    "example": "if_then_else(time < 10, $birth_rate * people, 0)",
}
#: The deepest nesting of parentheses, calls, unary minus and powers a text may have: PySD
#: parses each at this depth with room to spare when nested bare (fourth review of PR #486;
#: measured again with PySD 3.15.0, #706: it takes 36 nested calls, 37 powers and 42 unary
#: minuses); operators at each level can reach E411 from about 20 levels (spec 5, E411).
MAX_DEPTH = 32


@dataclass(frozen=True)
class Number:
    value: float


@dataclass(frozen=True)
class Name:
    """The id of a stock, flow or auxiliary; ``position`` is where it starts in the text
    (not part of equality), for a rewrite that keeps the rest of the text as written."""

    id: str
    position: int = field(default=-1, compare=False)


@dataclass(frozen=True)
class Param:
    """A parameter, written ``$id``; ``position`` is where its ``$`` is in the text."""

    id: str
    position: int = field(default=-1, compare=False)


@dataclass(frozen=True)
class Time:
    """The model's time, in ``time_unit`` from 0."""


@dataclass(frozen=True)
class Negate:
    operand: Expr


@dataclass(frozen=True)
class Binary:
    op: str  # one of + - * / ^
    left: Expr
    right: Expr


@dataclass(frozen=True)
class Comparison:
    op: str  # one of COMPARISONS
    left: Expr
    right: Expr


@dataclass(frozen=True)
class Call:
    """A function call; for ``if_then_else`` the first argument is a ``Comparison``."""

    function: str
    arguments: tuple[Expr | Comparison, ...]


Expr = Number | Name | Param | Time | Negate | Binary | Call


@dataclass(frozen=True)
class SyntaxProblem:
    """Why a text is not an expression (E404): ``message`` names what was found at
    ``position``, a 0-based index into the text."""

    message: str
    position: int


# A token: a number, an identifier, a parameter, or an operator or punctuation mark.
_TOKEN = re.compile(
    r"\s*(?:"
    r"(?P<number>(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)"
    r"|(?P<param>\$[a-z][a-z0-9_]*)"
    r"|(?P<name>[a-z][a-z0-9_]*)"
    r"|(?P<op><=|>=|==|!=|[-+*/^(),<>])"
    r")"
)


class _Fail(Exception):
    """Raised inside the parser only; ``parse`` turns it into a ``SyntaxProblem``."""

    def __init__(self, message: str, position: int) -> None:
        super().__init__(message)
        self.problem = SyntaxProblem(message, position)


@dataclass(frozen=True)
class _Token:
    kind: str  # number, param, name, op, end
    text: str
    position: int


def _tokens(text: str) -> list[_Token]:
    found: list[_Token] = []
    position = 0
    while True:  # bound: each pass consumes at least one character, or stops
        while position < len(text) and text[position].isspace():
            position += 1
        if position == len(text):
            found.append(_Token("end", "", position))
            return found
        match = _TOKEN.match(text, position)
        if match is None or match.lastgroup is None:
            raise _Fail(f"{_show(text[position])} cannot start a term here", position)
        kind = match.lastgroup
        found.append(_Token(kind, match.group(kind), match.start(kind)))
        position = match.end()


def _show(text: str) -> str:
    return "the end of the text" if not text else f"'{text}'"


class _Parser:
    def __init__(self, tokens: list[_Token]) -> None:
        self.tokens = tokens
        self.index = 0
        self.depth = 0

    @property
    def token(self) -> _Token:
        return self.tokens[self.index]

    def take(self, text: str) -> bool:
        if self.token.kind == "op" and self.token.text == text:
            self.index += 1
            return True
        return False

    def expect(self, text: str) -> None:
        if not self.take(text):
            raise _Fail(
                f"expected '{text}' but found {_show(self.token.text)}", self.token.position
            )

    def deeper(self) -> None:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise _Fail(f"the expression nests deeper than {MAX_DEPTH} levels", self.token.position)

    def whole(self) -> Expr:
        expression = self.sum()
        if self.token.kind != "end":
            raise _Fail(
                f"{_show(self.token.text)} does not continue the expression", self.token.position
            )
        return expression

    def sum(self) -> Expr:
        left = self.product()
        while self.token.kind == "op" and self.token.text in ("+", "-"):  # bound: tokens
            op = self.token.text
            self.index += 1
            left = Binary(op, left, self.product())
        return left

    def product(self) -> Expr:
        left = self.unary()
        while self.token.kind == "op" and self.token.text in ("*", "/"):  # bound: tokens
            op = self.token.text
            self.index += 1
            left = Binary(op, left, self.unary())
        return left

    def unary(self) -> Expr:
        if self.take("-"):
            self.deeper()
            operand = self.unary()
            self.depth -= 1
            return Negate(operand)
        return self.power()

    def power(self) -> Expr:
        base = self.atom()
        if self.take("^"):
            self.deeper()
            exponent = self.unary()  # right-binding, and a^-b is allowed
            self.depth -= 1
            return Binary("^", base, exponent)
        return base

    def atom(self) -> Expr:
        token = self.token
        if token.kind == "number":
            self.index += 1
            value = float(token.text)
            if not math.isfinite(value):
                raise _Fail(f"the number {token.text} is too large", token.position)
            return Number(value)
        if token.kind == "param":
            self.index += 1
            return Param(token.text[1:], token.position)
        if token.kind == "name":
            self.index += 1
            if self.token.kind == "op" and self.token.text == "(":
                return self.call(token)
            return Time() if token.text == "time" else Name(token.text, token.position)
        if self.take("("):
            self.deeper()
            inner = self.sum()
            self.expect(")")
            self.depth -= 1
            return inner
        raise _Fail(
            f"expected a number, a name or '(' but found {_show(token.text)}", token.position
        )

    def call(self, name: _Token) -> Call:
        if name.text not in FUNCTIONS:
            raise _Fail(
                f"'{name.text}' is not a function; the functions are " + ", ".join(FUNCTIONS),
                name.position,
            )
        self.expect("(")
        self.deeper()
        arguments: list[Expr | Comparison] = []
        if name.text == "if_then_else":
            arguments.append(self.comparison())
            self.expect(",")
        arguments.append(self.sum())
        while self.take(","):  # bound: tokens
            arguments.append(self.sum())
        self.expect(")")
        self.depth -= 1
        if len(arguments) != FUNCTIONS[name.text]:
            raise _Fail(
                f"'{name.text}' takes {FUNCTIONS[name.text]} arguments, not {len(arguments)}",
                name.position,
            )
        return Call(name.text, tuple(arguments))

    def comparison(self) -> Comparison:
        left = self.sum()
        token = self.token
        if token.kind != "op" or token.text not in COMPARISONS:
            raise _Fail(
                f"expected a comparison (<, <=, >, >=, ==, !=) but found {_show(token.text)}",
                token.position,
            )
        self.index += 1
        return Comparison(token.text, left, self.sum())


def parse(text: str) -> Expr | SyntaxProblem:
    """The expression ``text`` holds, or why it holds none (E404). Never raises."""
    try:
        return _Parser(_tokens(text)).whole()
    except _Fail as failure:
        return failure.problem


def _walk(expression: Expr | Comparison) -> Iterator[Expr | Comparison]:
    stack: list[Expr | Comparison] = [expression]
    while stack:  # bound: the nodes of a finite tree
        node = stack.pop()
        yield node
        if isinstance(node, Negate):
            stack.append(node.operand)
        elif isinstance(node, Binary | Comparison):
            stack += [node.right, node.left]
        elif isinstance(node, Call):
            stack += reversed(node.arguments)


def names(expression: Expr) -> tuple[str, ...]:
    """The ids of stocks, flows and auxiliaries ``expression`` names, first use first."""
    return tuple(dict.fromkeys(node.id for node in _walk(expression) if isinstance(node, Name)))


def parameters(expression: Expr) -> tuple[str, ...]:
    """The parameter ids ``expression`` names (``$id``), first use first."""
    return tuple(dict.fromkeys(node.id for node in _walk(expression) if isinstance(node, Param)))


def renamed(text: str, old: str, new: str, *, parameter: bool = False) -> str:
    """``text`` with each use of the component ``old`` (or, with ``parameter``, of
    ``$old``) renamed ``new``, found by parsing and spliced in at its position, so the
    rest of the text stays as written. Text that does not parse is returned unchanged:
    it names nothing (it is E404)."""
    tree = parse(text)
    if isinstance(tree, SyntaxProblem):
        return text
    kind = Param if parameter else Name
    skip = 1 if parameter else 0  # a parameter's position is its '$'
    starts = sorted(
        node.position + skip
        for node in _walk(tree)
        if isinstance(node, kind) and node.id == old and node.position >= 0
    )
    pieces: list[str] = []
    done = 0
    for start in starts:
        pieces += [text[done:start], new]
        done = start + len(old)
    pieces.append(text[done:])
    return "".join(pieces)


def find_loop(graph: Mapping[str, Sequence[str]]) -> tuple[str, ...] | None:
    """A loop in ``graph`` (each node to the nodes it needs), as the nodes along it with
    the first repeated at the end, or ``None``. Nodes are visited in the mapping's order
    and each node's needs in their order, so the loop found is the same for the same
    graph. A need that is not a node of ``graph`` is ignored."""
    state: dict[str, int] = {}  # 1 on the current path, 2 finished
    for start in graph:
        if state.get(start):
            continue
        path: list[str] = [start]
        pending: list[Iterator[str]] = [iter(graph[start])]
        state[start] = 1
        while pending:  # bound: each node enters the path once
            need = next(pending[-1], None)
            if need is None:
                state[path.pop()] = 2
                pending.pop()
            elif need in graph and state.get(need) == 1:
                return (*path[path.index(need) :], need)
            elif need in graph and not state.get(need):
                state[need] = 1
                path.append(need)
                pending.append(iter(graph[need]))
    return None


_XMILE_COMPARISONS = {"<": "<", "<=": "<=", ">": ">", ">=": ">=", "==": "=", "!=": "<>"}


def render(
    expression: Expr,
    name: Callable[[str], str],
    parameter: Callable[[str], float],
    time: str = "TIME",
) -> str:
    """``expression`` as an XMILE 1.0 equation: each id through ``name`` (the adapter's
    ``c_<id>``), each parameter as the number ``parameter`` gives, ``time`` as ``time``
    (``TIME``, or the adapter's ``(TIME * step)`` when it runs in steps).

    Every operand that is an operation is parenthesised, so XMILE's own precedence never
    decides, except the left operand of a chain of ``+`` and ``-`` or of ``*`` and ``/``,
    which reads the same either way: ``a + b - c`` stays flat, so a long sum is not
    nested once per term. The tree is walked with a stack, not by recursion, since a flat
    sum of many terms is a deep tree, and its text is written into one buffer, so memory
    grows with the text, not with each subtree's (reviews of PR #458)."""
    out: list[str] = []
    stack: list[str | Expr | Comparison] = [expression]
    while stack:  # bound: each node is expanded once, and each piece written once
        item = stack.pop()
        if isinstance(item, str):
            out.append(item)
        else:
            stack += reversed(_pieces(item, name, parameter, time))
    return "".join(out)


_GROUPS = {"+": "add", "-": "add", "*": "mul", "/": "mul"}


def _operand(node: Expr | Comparison) -> list[str | Expr | Comparison]:
    """An operand, in parentheses when it is an operation."""
    return ["(", node, ")"] if isinstance(node, Binary | Comparison) else [node]


def _pieces(
    node: Expr | Comparison,
    name: Callable[[str], str],
    parameter: Callable[[str], float],
    time: str = "TIME",
) -> list[str | Expr | Comparison]:
    """One node as text and the children still to write, in order."""
    if isinstance(node, Number):
        return [repr(node.value)]
    if isinstance(node, Name):
        return [name(node.id)]
    if isinstance(node, Param):
        return [f"({parameter(node.id)!r})"]
    if isinstance(node, Time):
        return [time]
    if isinstance(node, Negate):
        return ["(-", *_operand(node.operand), ")"]
    if isinstance(node, Binary):
        left = node.left
        chained = (
            isinstance(left, Binary)
            and left.op in _GROUPS
            and _GROUPS[left.op] == _GROUPS.get(node.op)
        )
        return [*([left] if chained else _operand(left)), f" {node.op} ", *_operand(node.right)]
    if isinstance(node, Comparison):
        op = _XMILE_COMPARISONS[node.op]
        return [*_operand(node.left), f" {op} ", *_operand(node.right)]
    if node.function == "if_then_else":
        condition, then, otherwise = node.arguments
        return [
            "(IF ",
            *_operand(condition),
            " THEN ",
            *_operand(then),
            " ELSE ",
            *_operand(otherwise),
            ")",
        ]
    pieces: list[str | Expr | Comparison] = [f"{node.function.upper()}("]
    for index, argument in enumerate(node.arguments):
        pieces += [", "] if index else []
        pieces.append(argument)
    return [*pieces, ")"]
