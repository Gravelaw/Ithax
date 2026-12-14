"""Every value of a PySD model checked where it is computed (spec 5 "Values that are not
finite"; third review of PR #486).

PySD writes each model as a Python module and casts each function's result with
``float()``, so most of the arithmetic is Python's: ``1e308 * 10`` is an infinity, and a
negative number to a power that is not whole is a complex number, with no error. Such a
value could then hide inside ``abs``, ``min``, ``max``, a comparison or a division, and the
run would end with wrong numbers. So ``checked_source`` rewrites the module PySD wrote, and
three things go through ``value``, which raises ``NotFinite`` on anything but a finite real
number:

- each ``+``, ``-``, ``*``, ``/`` and ``^`` (through ``operation``);
- each call of the numpy functions the expressions use (``exp``, ``ln``, ``min``, ``max``,
  ``abs``);
- each component's value, so a stock that PySD's own Euler update carried beyond the floats
  fails when it is next computed, at its own step (every component is computed at every
  step: ``c__seen`` in ``xmile``).

Python's own float errors (``ZeroDivisionError``, ``OverflowError``) and ``NotFinite`` are
E409 in the adapter's one handler.
"""

from __future__ import annotations

import ast
import math
import operator
from collections.abc import Callable

__all__ = ["NUMPY_FUNCTIONS", "NotFinite", "checked_source", "operation", "value"]

_OPERATIONS: dict[str, Callable[[float, float], float | complex]] = {
    "Add": operator.add,
    "Sub": operator.sub,
    "Mult": operator.mul,
    "Div": operator.truediv,
    "Pow": operator.pow,
}
#: The numpy functions PySD writes for the expressions' functions.
NUMPY_FUNCTIONS = ("exp", "log", "minimum", "maximum", "abs")
_PRELUDE = (
    "from ithax.engines.system_dynamics.checked import operation as _ithax_operation\n"
    "from ithax.engines.system_dynamics.checked import value as _ithax_value\n"
)


class NotFinite(ArithmeticError):
    """A value of the run is not a finite real number."""


def value(result: float | complex) -> float:
    """``result`` when it is a finite real number; ``NotFinite`` otherwise."""
    if isinstance(result, complex) or not math.isfinite(result):
        raise NotFinite(f"{result!r} is not a finite real number")
    return result


def operation(name: str, left: float, right: float) -> float:
    """One arithmetic operation, its result checked by ``value``."""
    return value(_OPERATIONS[name](left, right))


def _call(function: str, *arguments: ast.expr) -> ast.Call:
    return ast.Call(func=ast.Name(function, ast.Load()), args=list(arguments), keywords=[])


class _Checked(ast.NodeTransformer):
    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:  # ast's visitor names
        self.generic_visit(node)
        name = type(node.op).__name__
        if name not in _OPERATIONS:
            return node
        call = _call("_ithax_operation", ast.Constant(name), node.left, node.right)
        return ast.copy_location(call, node)

    def visit_Call(self, node: ast.Call) -> ast.AST:
        self.generic_visit(node)
        function = node.func
        if (
            isinstance(function, ast.Attribute)
            and isinstance(function.value, ast.Name)
            and function.value.id == "np"
            and function.attr in NUMPY_FUNCTIONS
        ):
            return ast.copy_location(_call("_ithax_value", node), node)
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        self.generic_visit(node)
        if any(_is_component(decorator) for decorator in node.decorator_list):
            for statement in ast.walk(node):
                if isinstance(statement, ast.Return) and statement.value is not None:
                    statement.value = _call("_ithax_value", statement.value)
        return node


def _is_component(decorator: ast.expr) -> bool:
    """``@component.add(...)``, which PySD puts on each variable's function."""
    return (
        isinstance(decorator, ast.Call)
        and isinstance(decorator.func, ast.Attribute)
        and decorator.func.attr == "add"
        and isinstance(decorator.func.value, ast.Name)
        and decorator.func.value.id == "component"
    )


def checked_source(source: str) -> str:
    """The module PySD wrote, with every operation, numpy call and component value checked."""
    tree = ast.fix_missing_locations(_Checked().visit(ast.parse(source)))
    return _PRELUDE + ast.unparse(tree) + "\n"
