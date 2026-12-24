"""Finds code that takes the items of a set in the set's own order (#726).

The order of a set of texts changes from one process to the next, so a message, a file or a list
made from one in its own order differs between two runs on the same input. ``uses`` reads one
module's code. A value is a set when it is written as one, when the function or the package says
so by an annotation (``Collection`` and ``Container`` too, which a set may stand for), or when it
is worked out from one by ``|``, ``-``, ``&`` or ``^``.
"""

import ast
from collections.abc import Iterable, Iterator, Set
from dataclasses import dataclass

_TYPES = {"set", "frozenset", "Set", "Collection", "Container"}
#: Calls whose answer does not depend on the order of what they are given.
_FREE = {"sorted", "set", "frozenset", "any", "all", "sum", "len", "min", "max"}
_FREE |= {"update", "union", "difference", "intersection", "difference_update"}
_OPERATORS = (ast.BitOr, ast.Sub, ast.BitAnd, ast.BitXor)
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def _says_set(annotation: ast.expr | None) -> bool:
    if isinstance(annotation, ast.Subscript):
        return _says_set(annotation.value)
    if isinstance(annotation, ast.BinOp):
        return _says_set(annotation.left) or _says_set(annotation.right)
    return isinstance(annotation, ast.Name) and annotation.id in _TYPES


def set_attributes(trees: Iterable[ast.AST]) -> set[str]:
    """The names of the attributes and methods that ``trees`` say hold or give a set."""
    found: set[str] = set()
    for tree in trees:
        for owner in (node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)):
            for node in ast.walk(owner):
                if isinstance(node, _FUNCTIONS) and _says_set(node.returns):
                    found.add(node.name)
                if isinstance(node, ast.AnnAssign) and _says_set(node.annotation):
                    target = node.target
                    found.add(target.attr if isinstance(target, ast.Attribute) else "")
                    found.add(target.id if isinstance(target, ast.Name) else "")
    return found - {""}


@dataclass(frozen=True)
class _Scope:
    names: Set[str]
    attributes: Set[str]

    def is_set(self, node: ast.expr) -> bool:
        if isinstance(node, ast.Call):
            called = node.func
            if isinstance(called, ast.Name):
                return called.id in {"set", "frozenset"} or f"{called.id}()" in self.names
            return isinstance(called, ast.Attribute) and called.attr in self.attributes
        if isinstance(node, ast.BinOp) and isinstance(node.op, _OPERATORS):
            return any(self.is_set(side) or _is_keys(side) for side in (node.left, node.right))
        if isinstance(node, ast.IfExp):
            return self.is_set(node.body) or self.is_set(node.orelse)
        if isinstance(node, ast.Name):
            return node.id in self.names
        if isinstance(node, ast.Attribute):
            return node.attr in self.attributes
        return isinstance(node, ast.Set | ast.SetComp)

    def within(self, body: ast.AST, shadowed: Set[str] = frozenset()) -> "_Scope":
        """The scope of ``body``, with the names it gives a set."""
        names = set(self.names - shadowed)
        for _ in range(2):  # a name may be given one before the code that shows it is a set
            for node in ast.walk(body):
                inner = _Scope(names, self.attributes)
                if isinstance(node, _FUNCTIONS) and _says_set(node.returns):
                    names.add(f"{node.name}()")
                elif isinstance(node, ast.Assign) and inner.is_set(node.value):
                    names |= {item.id for item in node.targets if isinstance(item, ast.Name)}
                elif isinstance(node, ast.AnnAssign) and _says_set(node.annotation):
                    names |= {node.target.id} if isinstance(node.target, ast.Name) else set()
        return _Scope(names, self.attributes)

    def function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> "_Scope":
        given = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
        scope = self.within(node, {item.arg for item in given})
        sets = {item.arg for item in given if _says_set(item.annotation)}
        return _Scope(scope.names | sets, self.attributes)


def _is_keys(node: ast.expr) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "keys"
    )


def _called(node: ast.AST) -> str:
    called = node.func if isinstance(node, ast.Call) else None
    if isinstance(called, ast.Attribute):
        return called.attr
    return called.id if isinstance(called, ast.Name) else ""


def _taken(node: ast.AST) -> list[ast.expr]:
    """What ``node`` takes the items of, one after the other."""
    if isinstance(node, ast.For | ast.AsyncFor):
        return [node.iter]
    if isinstance(node, ast.ListComp | ast.GeneratorExp | ast.DictComp):
        return [part.iter for part in node.generators]
    if isinstance(node, ast.Starred | ast.FormattedValue):
        return [node.value]
    takes = {"join", "list", "tuple", "enumerate", "iter", "next", "fromkeys", "zip", "map"}
    takes |= {"extend", "_words", "_listed", "dumps", "encode_json"}
    return node.args if isinstance(node, ast.Call) and _called(node) in takes else []


def uses(tree: ast.Module, attributes: Set[str]) -> Iterator[tuple[str, int]]:
    """Where ``tree`` takes a set in its own order: the function's name, and the line."""
    top = ast.Module([node for node in tree.body if not isinstance(node, ast.ClassDef)], [])
    flat = [node for node in top.body if not isinstance(node, _FUNCTIONS)]
    names = _Scope(set(), attributes).within(ast.Module(flat, [])).names
    names |= {f"{n.name}()" for n in top.body if isinstance(n, _FUNCTIONS) and _says_set(n.returns)}

    def visit(node: ast.AST, scope: _Scope, function: str, free: bool) -> Iterator[tuple[str, int]]:
        for child in ast.iter_child_nodes(node):
            inner, name = scope, function
            if isinstance(child, _FUNCTIONS):
                inner, name = scope.function(child), child.name
            if not free and any(map(inner.is_set, _taken(child))):
                yield name, getattr(child, "lineno", 0)
            orderless = isinstance(child, ast.Set | ast.SetComp) or _called(child) in _FREE
            yield from visit(child, inner, name, orderless)

    yield from visit(tree, _Scope(names, attributes), "", False)
