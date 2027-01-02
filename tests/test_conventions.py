"""House rules that ruff cannot express (docs/retrospective/proposed-agent-setup.md, P5; #99).

"A JSON number, not a bool" is written once, in ``ithax.strict_json`` (``is_whole``,
``is_number``, ``is_finite_real``, ``whole_in``, ``real_in``). This test finds the two
hand-written shapes of it elsewhere in ``src``:

- ``isinstance(x, int) and not isinstance(x, bool)`` (or ``int | float``, ``(int, float)``);
- ``isinstance(x, bool) or not isinstance(x, int)`` (the same, negated).

Only the numeric type sets are matched, so a check of a real boolean, or of "an int or a
string" (``ithax.model.migration``), is not flagged. Other shapes, such as an early
``if isinstance(value, bool): return``, are left to review: the test is a backstop.

A file is replaced in one way, ``ithax.files.atomic_write`` (or ``atomic_write_with``).
Ruff bans ``os.replace`` and ``os.rename``; this test finds the method form ruff cannot
see, ``path.replace(target)`` or ``path.rename(target)``: a call of an attribute named
``replace`` or ``rename`` with one argument and no keywords (``str.replace`` takes two,
``dataclasses.replace`` keywords). A line marked ``# noqa: TID251`` carries its reason
beside it and is allowed. A file is removed in one way too, ``ithax.files.remove``, which waits
for a program that has it open on Windows (#833; review of PR #900): the test finds
``path.unlink()`` and ``os.unlink`` or ``os.remove`` anywhere else.

A quantity is converted to or from a unit in one place, ``ithax.model.units`` (``UNIT_SIZES``,
``in_unit``; review of PR #165): a hand-written ``value * 3600`` overflows near 1e308, an
exact conversion does not. This test finds a product, quotient or remainder with 60, 3600 or
86400, and a unit symbol paired with such a size, anywhere else in ``src``. A line marked
``# unit factor:`` with its reason (a whole number of minutes from a setting, a constant) is
allowed.

A project folder's model, ``project.json`` and column index are read only inside one
``ModelStore.settled(pid)`` hold, which finishes a recorded save under the project's lock
before the read (fifth review of PR #182: a read in a second hold of the lock found an import
left half done). This test finds a call of a reader in ``ithax.service`` outside a
``with ....settled(...)`` block or a step given to ``RunService._settled``, which runs it in
one, other than in a helper that is itself only called inside one
(``SETTLED_HELPERS``, checked the same way). ``projects_store`` is the settling itself.
"""

import ast
import re
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

import ithax

# The package as imported, so a moved or renamed package cannot leave the scans empty (#70).
SRC = Path(ithax.__file__).resolve().parent
HELPERS = {SRC / "strict_json.py"}
FILE_HELPERS = {SRC / "files.py"}
UNIT_HELPERS = {SRC / "model" / "units.py"}
UNIT_FACTORS = frozenset({60, 3600, 86400})
UNIT_SYMBOLS = frozenset({"s", "min", "h", "d", "1/s", "1/min", "1/h", "1/d"})
NUMERIC = frozenset({"int", "float"})


def _type_names(node: ast.expr) -> set[str] | None:
    """The names in an ``isinstance`` type argument: ``int``, ``(int, float)`` or
    ``int | float``; ``None`` for anything else."""
    if isinstance(node, ast.Name):
        return {node.id}
    if isinstance(node, ast.Tuple):
        names: set[str] = set()
        for element in node.elts:
            found = _type_names(element)
            if found is None:
                return None
            names |= found
        return names
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        left, right = _type_names(node.left), _type_names(node.right)
        return None if left is None or right is None else left | right
    return None


def _isinstance_types(node: ast.expr) -> set[str] | None:
    """The type names of ``isinstance(x, <types>)``; ``None`` when ``node`` is not one."""
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "isinstance"
        and len(node.args) == 2
    ):
        return _type_names(node.args[1])
    return None


def _negated(node: ast.expr) -> ast.expr | None:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return node.operand
    return None


def _is_numeric(types: set[str] | None) -> bool:
    return types is not None and "int" in types and types <= NUMERIC


def number_checks(tree: ast.AST) -> list[int]:
    """Lines of a hand-written "JSON number, not a bool" check."""
    lines = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.BoolOp):
            continue
        values = node.values
        if isinstance(node.op, ast.And):
            numeric = any(_is_numeric(_isinstance_types(value)) for value in values)
            not_bool = any(
                (inner := _negated(value)) is not None and _isinstance_types(inner) == {"bool"}
                for value in values
            )
        else:
            numeric = any(
                (inner := _negated(value)) is not None and _is_numeric(_isinstance_types(inner))
                for value in values
            )
            not_bool = any(_isinstance_types(value) == {"bool"} for value in values)
        if numeric and not_bool:
            lines.append(node.lineno)
    return lines


def test_number_checks_go_through_strict_json() -> None:
    offenders = [
        f"{path.relative_to(SRC)}:{line}"
        for path in sorted(SRC.rglob("*.py"))
        if path not in HELPERS
        for line in number_checks(ast.parse(path.read_text(encoding="utf-8")))
    ]
    assert not offenders, (
        "Use ithax.strict_json.is_whole, is_number or is_finite_real instead of a "
        "hand-written int-but-not-bool check: " + ", ".join(offenders)
    )


def test_the_check_finds_each_shape_and_only_numeric_ones() -> None:
    source = "\n".join(
        [
            "a = isinstance(x, int) and not isinstance(x, bool)",  # 1
            "b = isinstance(x, int | float) and not isinstance(x, bool)",  # 2
            "c = isinstance(x, (int, float)) and not isinstance(x, bool)",  # 3
            "d = isinstance(x, bool) or not isinstance(x, int)",  # 4
            "e = isinstance(x, bool) or not isinstance(x, int | float)",  # 5
            "f = isinstance(x, bool) or not isinstance(x, int | str)",  # 6: int or text
            "g = isinstance(x, bool)",  # 7: a real boolean
            "h = isinstance(x, str) and not isinstance(x, bool)",  # 8: not numeric
            "i = isinstance(x, float) and not isinstance(x, bool)",  # 9: no int
        ]
    )
    assert number_checks(ast.parse(source)) == [1, 2, 3, 4, 5]


def unlinks(source: str) -> list[int]:
    """Lines that name an attribute ``unlink``, or ``os.remove``."""
    return [
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Attribute)
        and (node.attr == "unlink" or ast.unparse(node) == "os.remove")
    ]


def test_files_are_removed_only_through_the_files_helper() -> None:
    assert unlinks("path.unlink()\nos.unlink(p)\nos.remove(p)\nitems.remove(p)\n") == [1, 2, 3]
    found = {
        str(path.relative_to(SRC)): lines
        for path in sorted(SRC.rglob("*.py"))
        if path not in FILE_HELPERS and (lines := unlinks(path.read_text(encoding="utf-8")))
    }
    assert found == {}, "use ithax.files.remove"


def renames(source: str) -> list[int]:
    """Lines of a ``path.replace(target)`` or ``path.rename(target)`` call not marked
    ``# noqa: TID251``."""
    lines = source.splitlines()
    found = []
    for node in ast.walk(ast.parse(source)):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in {"replace", "rename"}
            and len(node.args) == 1
            and not node.keywords
            and "# noqa: TID251" not in lines[node.lineno - 1]
        ):
            found.append(node.lineno)
    return sorted(found)


def test_files_are_replaced_through_ithax_files() -> None:
    offenders = [
        f"{path.relative_to(SRC)}:{line}"
        for path in sorted(SRC.rglob("*.py"))
        if path not in FILE_HELPERS
        for line in renames(path.read_text(encoding="utf-8"))
    ]
    assert not offenders, (
        "Replace a file with ithax.files.atomic_write or atomic_write_with, not a "
        "hand-written rename: " + ", ".join(offenders)
    )


def test_the_rename_check_finds_the_method_forms_only() -> None:
    source = "\n".join(
        [
            "partial.replace(path)",  # 1
            "temporary.rename(path)",  # 2
            "text.replace('a', 'b')",  # 3: str.replace
            "dataclasses.replace(value, values=values)",  # 4: keywords
            "os.replace(a, b)  # noqa: TID251",  # 5: two arguments, and marked
            "aside.replace(path)  # noqa: TID251",  # 6: marked
            "value.replace(tzinfo=None)",  # 7: a keyword only
        ]
    )
    assert renames(source) == [1, 2]


def _is_factor(node: ast.expr) -> bool:
    return (
        isinstance(node, ast.Constant)
        and type(node.value) in (int, float)
        and node.value in UNIT_FACTORS
    )


def unit_factors(source: str) -> list[int]:
    """Lines that scale by a unit's size by hand: ``x * 3600``, ``x / 60``, ``x % 60``, or
    a pair such as ``("h", 3600)``; a line marked ``# unit factor:`` is allowed."""
    lines = source.splitlines()
    found: set[int] = set()
    for node in ast.walk(ast.parse(source)):
        hit = (
            isinstance(node, ast.BinOp)
            and isinstance(node.op, (ast.Mult, ast.Div, ast.FloorDiv, ast.Mod))
            and (_is_factor(node.left) or _is_factor(node.right))
        ) or (
            isinstance(node, ast.Tuple)
            and len(node.elts) == 2
            and isinstance(node.elts[0], ast.Constant)
            and node.elts[0].value in UNIT_SYMBOLS
            and _is_factor(node.elts[1])
        )
        if hit and "# unit factor:" not in lines[node.lineno - 1]:  # type: ignore[attr-defined]
            found.add(node.lineno)  # type: ignore[attr-defined]
    return sorted(found)


def test_quantities_are_converted_through_ithax_model_units() -> None:
    offenders = [
        f"{path.relative_to(SRC)}:{line}"
        for path in sorted(SRC.rglob("*.py"))
        if path not in UNIT_HELPERS
        for line in unit_factors(path.read_text(encoding="utf-8"))
    ]
    assert not offenders, (
        "Convert a quantity with ithax.model.units.in_unit and UNIT_SIZES, not by hand: "
        + ", ".join(offenders)
    )


def test_the_unit_factor_check_finds_hand_scaling_only() -> None:
    source = "\n".join(
        [
            "per_hour = rate * 3600",  # 1
            "minutes = seconds / 60",  # 2
            'units = (("d", 86_400.0), ("h", 3_600.0))',  # 3: two pairs, one line
            "left = seconds % 60",  # 4
            "limit = 7 * 24 * 3600.0  # unit factor: a constant",  # 5: marked
            "count = items * 61",  # 6: not a unit's size
            'shown = in_unit(rate, "1/h")',  # 7: the helper
            "flag = 60 == value",  # 8: a comparison
        ]
    )
    assert unit_factors(source) == [1, 2, 3, 4]


# --- reads of a project folder inside a settled hold (fifth review of PR #182) --------------

SERVICE = SRC / "service"
SETTLER = SERVICE / "projects_store.py"
#: The readers of the files a commit writes.
SETTLED_READERS = frozenset({"read_data_index", "data_index", "read_project"})
#: Helpers given a folder from a settled hold; each is called only inside one, or from another.
SETTLED_HELPERS = frozenset(
    {
        *("_record", "_raw", "_stored", "_check_revision", "_entry", "_submit", "_local_target"),
        *(
            "_taken_in",
            "_usable",
            "_commit",
            "_overtaken",
            "_writable",
        ),  # an outside change taken in (#811)
    }
)


def _called(node: ast.Call) -> str | None:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return None


def _settles(node: ast.With) -> bool:
    return any(
        isinstance(item.context_expr, ast.Call) and _called(item.context_expr) == "settled"
        for item in node.items
    )


def unsettled_reads(source: str) -> list[int]:
    """Lines of reader or helper calls outside a ``settled`` hold and outside a helper."""
    found: list[int] = []

    def visit(node: ast.AST, allowed: bool) -> None:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            allowed = node.name in SETTLED_HELPERS or node.name == "settled"
        elif isinstance(node, ast.With) and _settles(node):
            allowed = True
        elif isinstance(node, ast.Call) and _called(node) == "_settled":
            allowed = True  # its step runs in the hold
        elif isinstance(node, ast.Call) and not allowed:
            name = _called(node)
            # The helpers are methods (``self._stored``): a module's own ``_stored`` is not one.
            method = isinstance(node.func, ast.Attribute)
            if name in SETTLED_READERS or (method and name in SETTLED_HELPERS):
                found.append(node.lineno)
        for child in ast.iter_child_nodes(node):
            visit(child, allowed)

    visit(ast.parse(source), False)
    return found


def test_project_folders_are_read_inside_a_settled_hold() -> None:
    sources = [path for path in sorted(SERVICE.rglob("*.py")) if path != SETTLER]
    assert sources
    found = {
        str(path.relative_to(SRC)): lines
        for path in sources
        if (lines := unsettled_reads(path.read_text(encoding="utf-8")))
    }
    assert found == {}


def test_the_settled_read_check_finds_a_read_outside_the_hold_only() -> None:
    source = """
def validate(self, pid):
    with self.locked(pid):
        data = self.data_index(folder)
    with self.settled(pid) as (folder, record):
        raw = self._raw(folder)
    record = read_project(folder)

def _stored(cls, folder):
    return cls._raw(folder)

def read_settings(path):
    self._stored(path)
    return _stored(path)
"""
    assert unsettled_reads(source) == [4, 7, 13]


# No test synchronises by sleeping (P22; JPL D-60411 rule 7; #247). A sleep in a test is a
# polling interval inside a loop with a deadline, or it says on its line why it is not
# synchronisation: `# sleep: <a window in which nothing may happen, simulated work, a delay
# injected into the step under test, or a period being measured>`. Waiting for something
# to happen is a deadline loop, an Event or `tests/overlap.py`, never a fixed sleep.
TESTS = Path(__file__).resolve().parent
SLEEP_REASON = "# sleep: "


def bare_sleeps(source: str) -> list[int]:
    """The lines of ``source`` with a ``time.sleep`` or ``asyncio.sleep`` call outside every
    loop and without a ``# sleep:`` reason."""
    lines = source.splitlines()
    found: list[int] = []

    def visit(node: ast.AST, in_loop: bool) -> None:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
            in_loop = False
        loop = in_loop or isinstance(node, ast.While | ast.For | ast.AsyncFor)
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "sleep"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id in ("time", "asyncio")
            and not in_loop
            and SLEEP_REASON not in lines[node.lineno - 1]
        ):
            found.append(node.lineno)
        for child in ast.iter_child_nodes(node):
            visit(child, loop)

    visit(ast.parse(source), False)
    return found


def test_no_test_synchronises_by_sleeping() -> None:
    bare = [
        f"{path.relative_to(TESTS.parent)}:{line}"
        for path in sorted(TESTS.rglob("*.py"))
        for line in bare_sleeps(path.read_text(encoding="utf-8"))
    ]
    assert bare == []


def test_bare_sleeps_finds_a_fixed_sleep_and_allows_polling_and_reasons() -> None:
    assert bare_sleeps("import time\ntime.sleep(0.5)\n") == [2]
    assert bare_sleeps("import asyncio\nasync def f():\n    await asyncio.sleep(1)\n") == [3]
    assert bare_sleeps("import time\nwhile x:\n    time.sleep(0.05)\n") == []
    assert bare_sleeps("import time\ntime.sleep(1)  # sleep: a window\n") == []
    # A function defined inside a loop is not polling in that loop.
    looped = "import time\nfor i in x:\n    def f():\n        time.sleep(1)\n"
    assert bare_sleeps(looped) == [4]


# Every loop names its bound (P22; Power of Ten rule 2, JPL D-60411 rule 3; #247): a
# `while True` (or `while 1`) carries `# bound: <what ends it>` on its own line, a deadline,
# a count, a cancel check or "none" with what stops it, so review checks the stated bound.
BOUND = "# bound: "


def unbounded_loops(source: str) -> list[int]:
    """The lines of ``source`` holding a ``while`` on a constant true test with no
    ``# bound:`` comment."""
    lines = source.splitlines()
    return [
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.While)
        and isinstance(node.test, ast.Constant)
        and bool(node.test.value)
        and BOUND not in lines[node.lineno - 1]
    ]


def test_every_while_true_names_its_bound() -> None:
    missing = [
        f"{path.relative_to(SRC.parent)}:{line}"
        for path in sorted(SRC.rglob("*.py"))
        for line in unbounded_loops(path.read_text(encoding="utf-8"))
    ]
    assert missing == []


def test_unbounded_loops_finds_each_form() -> None:
    assert unbounded_loops("while True:\n    pass\n") == [1]
    assert unbounded_loops("while 1:\n    pass\n") == [1]
    assert unbounded_loops("while True:  # bound: deadline\n    pass\n") == []
    assert unbounded_loops("while x:\n    pass\nwhile False:\n    pass\n") == []


# Nothing a run starts leaves the run worker's process group (#316): the group is how a stop
# reaches every process an engine starts (ithax.runs.groups). A new session or process group
# anywhere else in src fails here, so an adapter cannot escape the group silently; an
# engine that needs one must stop it itself, and is added below with the reason.
GROUP_ESCAPES = frozenset(
    {
        "start_new_session",
        "process_group",
        "preexec_fn",
        "creationflags",
        "setsid",
        "setpgid",
        "setpgrp",
        "CREATE_NEW_PROCESS_GROUP",
        "DETACHED_PROCESS",
    }
)
#: (file under src/ithax, function): why it may.
GROUP_ESCAPE_ALLOWED = {
    # The run worker's own group: the worker leads it and the service adopts it.
    ("runs/groups.py", "lead_group"): "the worker becomes its group's leader",
    ("runs/groups.py", "adopt_group"): "the service makes the worker a group leader",
    # The remote host's worker leads its own group too, which run_worker ends (M22, #433).
    ("runs/remote_host.py", "_start_worker"): "the remote worker becomes its group's leader",
    # Each ssh child leads its own group, so a stop ends its proxy too (review of #481).
    ("runs/remote.py", "_start"): "an ssh child and what it starts",
    # A decoding child leads its own group, which run_child ends with killpg on every path;
    # it also dies with the service (PR_SET_PDEATHSIG). It is the service's child, not a run's.
    ("model/bounded_child.py", "run_child"): "a decoding child, ended by run_child",
    # These detach the service itself from the launcher or the MCP server, so that it
    # outlives them; the service is not a run's child.
    ("launcher/launch.py", "detach_options"): "starts the service, not a run",
    ("mcp/client.py", "detached_options"): "starts the service, not a run",
    # The Windows flags those two functions use, defined at module level beside them.
    ("launcher/launch.py", ""): "the Windows flags of detach_options",
    ("mcp/client.py", ""): "the Windows flags of detached_options",
}


def group_escapes(source: str) -> list[tuple[str, int, str]]:
    """Each (enclosing function, line, name) where ``source`` uses a name in
    ``GROUP_ESCAPES``: a keyword argument, an attribute, or a name."""
    found: list[tuple[str, int, str]] = []

    def visit(node: ast.AST, function: str) -> None:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            function = node.name
        name = None
        if isinstance(node, ast.keyword):
            name = node.arg
        elif isinstance(node, ast.Attribute):
            name = node.attr
        elif isinstance(node, ast.Name | ast.Constant) and isinstance(
            getattr(node, "id", getattr(node, "value", None)), str
        ):
            name = getattr(node, "id", None) or str(getattr(node, "value", ""))
        for escape in GROUP_ESCAPES:
            if name is not None and (name == escape or name.lstrip("_") == escape):
                found.append((function, getattr(node, "lineno", 0), escape))
        for child in ast.iter_child_nodes(node):
            visit(child, function)

    visit(ast.parse(source), "")
    return found


def test_no_process_leaves_the_run_workers_group_outside_the_allowed_places() -> None:
    escapes = [
        f"{path.relative_to(SRC)}:{line} {name} in {function or 'the module'}"
        for path in sorted(SRC.rglob("*.py"))
        for function, line, name in group_escapes(path.read_text(encoding="utf-8"))
        if (str(path.relative_to(SRC)), function) not in GROUP_ESCAPE_ALLOWED
    ]
    assert escapes == []


#: What starts a child process, by the last name of the call.
STARTS_A_CHILD = {"Popen", "ProcessPoolExecutor", "Pool", "Process", "run", "check_output"}
#: Every function of ``src`` that starts one, and what ends the child when whatever comes next
#: fails: a log line, or a thread that cannot start (#698, #725). Each reason was checked by a
#: test that makes that step fail.
CHILD_OWNERS = {
    ("engines/nonlinear/adapter.py", "_solved"): "_stop, on any exception of the wait",
    ("engines/pool.py", "__init__"): "close, on any exception of a run and at the end of a with",
    ("launcher/launch.py", "start_service"): "nothing: the service is meant to outlive it",
    ("mcp/client.py", "_start"): "nothing: the service is meant to outlive it",
    ("model/bounded_child.py", "run_child"): "_let_go, in the finally of the read",
    ("runs/remote.py", "_start"): "_supervise, when the setup fails",
    ("runs/remote_host.py", "_start_worker"): "end_group, in the finally of run_worker",
    ("runs/targets.py", "_in_worker_with"): "_stop in _watched, then end_group",
}


def child_starts(source: str) -> set[str]:
    """The functions of ``source`` that start a child process: a call of a name of
    ``STARTS_A_CHILD``, where ``run`` and ``check_output`` count only as ``subprocess``'s."""
    found: set[str] = set()

    def visit(node: ast.AST, function: str) -> None:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            function = node.name
        if isinstance(node, ast.Call):
            owner, _, name = ast.unparse(node.func).rpartition(".")
            of_subprocess = name not in {"run", "check_output"} or owner == "subprocess"
            named = name != "Process" or owner  # a bare one is ``ithax.runs.proc.Process``
            if name in STARTS_A_CHILD and of_subprocess and named:
                found.add(function)
        for child in ast.iter_child_nodes(node):
            visit(child, function)

    visit(ast.parse(source), "")
    return found


def test_every_child_process_has_an_owner_from_its_start() -> None:
    found = {
        (str(path.relative_to(SRC)), function)
        for path in sorted(SRC.rglob("*.py"))
        for function in child_starts(path.read_text(encoding="utf-8"))
    }
    assert found == set(CHILD_OWNERS), "say what ends the child when the next step fails"


def test_a_child_s_start_is_found() -> None:
    assert child_starts("def f():\n    subprocess.Popen(c)\n") == {"f"}
    assert child_starts("async def g():\n    ProcessPoolExecutor(2)\n") == {"g"}
    assert child_starts("def h():\n    context.Process(target=t).start()\n") == {"h"}
    assert child_starts("subprocess.run(c)\n") == {""}
    assert child_starts("def k(p: Popen):\n    adapter.run(p)\n    Process(1)\n") == set()


def test_group_escapes_finds_each_way_out() -> None:
    assert group_escapes("subprocess.Popen(c, start_new_session=True)\n") == [
        ("", 1, "start_new_session")
    ]
    assert group_escapes("def f():\n    os.setsid()\n") == [("f", 2, "setsid")]
    assert group_escapes("Popen(c, process_group=0)\n")[0][2] == "process_group"
    assert group_escapes("Popen(c, preexec_fn=os.setpgrp)\n") != []
    assert group_escapes("x = {'start_new_session': True}\n") == [("", 1, "start_new_session")]
    assert group_escapes("Popen(c)\n") == []


PROPERTIES = TESTS / "properties"
PROFILES = PROPERTIES / "profiles.py"


def fixed_example_counts(source: str) -> list[int]:
    """Lines that set ``max_examples=`` to anything but a call of ``examples(...)``: such a
    count overrides the long Hypothesis profiles too (review of PR #331)."""
    lines: list[int] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.keyword) or node.arg != "max_examples":
            continue
        value = node.value
        helper = (
            isinstance(value, ast.Call)
            and isinstance(value.func, ast.Name)
            and value.func.id == "examples"
        )
        if not helper:
            lines.append(node.lineno)
    return lines


def test_property_tests_set_their_example_count_through_the_helper() -> None:
    found = {
        f"{path.relative_to(TESTS)}:{line}"
        for path in sorted(PROPERTIES.rglob("*.py"))
        if path != PROFILES
        for line in fixed_example_counts(path.read_text(encoding="utf-8"))
    }
    assert not found, f"max_examples set without properties.profiles.examples: {sorted(found)}"


def test_fixed_example_counts_finds_a_literal_and_allows_the_helper() -> None:
    assert fixed_example_counts("@settings(max_examples=60)\ndef f(): pass\n") == [1]
    assert fixed_example_counts("s = settings(deadline=None,\n    max_examples=N)\n") == [2]
    assert fixed_example_counts("@settings(max_examples=examples(60))\ndef f(): pass\n") == []
    assert fixed_example_counts("settings(deadline=None)\n") == []


# An exact number an engine reports goes through one helper (review of PR #375: a
# ``float()`` of an exact gap of about 1e310 raised OverflowError and lost a feasible plan):
# ``ithax.model.exact.reported`` gives ``None`` beyond the largest float. This
# check finds, in each function under ``src/ithax/engines``, a ``float()`` of an expression
# built from ``Fraction(...)``, ``exact_gap(...)`` or a name assigned from one.
EXACT_SOURCES = frozenset({"Fraction", "exact_gap"})
EXACT_HELPER = "reported"


def _is_exact(node: ast.AST, exact: set[str]) -> bool:
    """Whether ``node`` is an exact number: a source's call, an exact name, or arithmetic on
    one, or a call on one (``abs(e)``); ``reported(e)`` and ``float(e)`` are floats."""
    if isinstance(node, ast.Call):
        name = _called(node)
        if name in EXACT_SOURCES:
            return True
        if name in (EXACT_HELPER, "float"):
            return False
    if isinstance(node, ast.Name):
        return node.id in exact
    return any(_is_exact(child, exact) for child in ast.iter_child_nodes(node))


def exact_floats(source: str) -> list[int]:
    """The lines of ``source`` where ``float()`` converts an exact number outside
    ``EXACT_HELPER``."""
    found: list[int] = []
    for function in ast.walk(ast.parse(source)):
        if not isinstance(function, ast.FunctionDef) or function.name == EXACT_HELPER:
            continue
        exact: set[str] = set()
        for node in ast.walk(function):
            if isinstance(node, ast.Assign) and _is_exact(node.value, exact):
                exact |= {t.id for t in node.targets if isinstance(t, ast.Name)}
        for node in ast.walk(function):
            if isinstance(node, ast.Call) and _called(node) == "float" and node.args:
                if _is_exact(node.args[0], exact):
                    found.append(node.lineno)
    return found


def test_exact_numbers_are_reported_through_one_helper() -> None:
    unguarded = [
        f"{path.relative_to(SRC.parent)}:{line}"
        for path in sorted((SRC / "engines").rglob("*.py"))
        for line in exact_floats(path.read_text(encoding="utf-8"))
    ]
    assert unguarded == []


def test_exact_floats_finds_a_conversion_outside_the_helper_only() -> None:
    source = (
        "def gap(r):\n    e = exact_gap(r, False)\n    return float(e)\n"
        "def ratio(a):\n    return float(Fraction(a) / 3)\n"
        "def reported(e):\n    return float(e)\n"
        "def plain(x):\n    return float(x)\n"
        "def guarded(r):\n    e = exact_gap(r, False)\n    g = reported(e)\n    return float(g)\n"
        "def summed(r):\n    e = exact_gap(r, False)\n    return float(abs(e) + 1)\n"
    )
    assert exact_floats(source) == [3, 5, 16]


# A number the findings show as a percentage is scaled exactly (review of PR #375: a gap of
# 1e307 times 100 left the range of a float and read "beyond any number%"). This check finds
# a product or quotient by 100 in ``ithax.findings`` outside ``display.scaled`` and
# ``display.percent``, which take the product as a fraction.
SCALERS = frozenset({"scaled", "percent"})


def float_percentages(source: str) -> list[int]:
    """The lines of ``source`` that multiply or divide by 100 outside ``SCALERS``."""
    found: list[int] = []
    for function in ast.walk(ast.parse(source)):
        if not isinstance(function, ast.FunctionDef) or function.name in SCALERS:
            continue
        for node in ast.walk(function):
            if not isinstance(node, ast.BinOp) or not isinstance(node.op, ast.Mult | ast.Div):
                continue
            sides = (node.left, node.right)
            if any(isinstance(side, ast.Constant) and side.value == 100 for side in sides):
                found.append(node.lineno)
    return sorted(set(found))


def test_findings_scale_percentages_through_one_helper() -> None:
    unguarded = [
        f"{path.relative_to(SRC.parent)}:{line}"
        for path in sorted((SRC / "findings").rglob("*.py"))
        for line in float_percentages(path.read_text(encoding="utf-8"))
    ]
    assert unguarded == []


def test_float_percentages_finds_scaling_by_100_outside_the_helpers_only() -> None:
    source = (
        "def text(gap):\n    return f'{gap * 100}%'\n"
        "def share(x):\n    return 100 * x / 100\n"
        "def scaled(v, f):\n    return v * 100\n"
        "def other(x):\n    return x * 10\n"
    )
    assert float_percentages(source) == [2, 4]


# A check in model validation of whether derived arithmetic fits a float computes it exactly
# through ``ithax.model.exact`` (review of PR #373: ``rate * (end - start)`` overflowed in
# floats where the exact product fits, so validation rejected a table the source runs).
# This finds, under ``src/ithax/model/validation``, ``math.fsum`` and a ``math.isfinite`` of
# arithmetic.
FLOAT_RANGE_TESTS = frozenset({"isfinite", "fsum"})


def float_range_arithmetic(source: str) -> list[int]:
    """The lines of ``source`` with ``fsum(...)``, or ``isfinite(...)`` of arithmetic."""
    found: list[int] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or _called(node) not in FLOAT_RANGE_TESTS:
            continue
        arithmetic = any(
            isinstance(inner, ast.BinOp) for arg in node.args for inner in ast.walk(arg)
        )
        if _called(node) == "fsum" or arithmetic:
            found.append(node.lineno)
    return found


def test_validation_checks_derived_arithmetic_exactly() -> None:
    unguarded = [
        f"{path.relative_to(SRC.parent)}:{line}"
        for path in sorted((SRC / "model" / "validation").rglob("*.py"))
        for line in float_range_arithmetic(path.read_text(encoding="utf-8"))
    ]
    assert unguarded == []


def test_the_float_range_check_finds_what_it_should() -> None:
    source = (
        "def a(x, y):\n    return math.isfinite(x * y)\n"
        "def b(xs):\n    return math.fsum(xs)\n"
        "def c(x):\n    return math.isfinite(x)\n"
    )
    assert float_range_arithmetic(source) == [2, 4]


# Whether a test's process has ended is read from /proc in one place, tests/processes.py
# (#389: a copy without #185's ProcessLookupError handling failed CI three times). This
# finds another read of /proc/<pid>/stat in tests, and an os.kill in a ``finally`` that is
# not inside ``contextlib.suppress`` (a clean-up whose process may already have gone).
PROCESSES_HELPER = TESTS / "processes.py"
PROC_STAT = re.compile(r'f"/proc/\{\w+\}/stat"')


def _suppressed(node: ast.With) -> bool:
    return any(
        isinstance(item.context_expr, ast.Call) and _called(item.context_expr) == "suppress"
        for item in node.items
    )


def _is_os_kill(node: ast.AST) -> bool:
    """``os.kill`` or ``os.killpg``: ``Popen.kill`` does nothing for a process already
    reaped."""
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in ("kill", "killpg")
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "os"
    )


def unguarded_cleanup_kills(source: str) -> list[int]:
    """The lines of an ``os.kill`` in a ``finally`` outside ``contextlib.suppress``."""
    found: list[int] = []

    def walk(node: ast.AST, in_finally: bool) -> None:
        if isinstance(node, ast.With) and _suppressed(node):
            return
        if in_finally and isinstance(node, ast.Call) and _is_os_kill(node):
            found.append(node.lineno)
        if isinstance(node, ast.Try):
            for child in [*node.body, *node.handlers, *node.orelse]:
                walk(child, in_finally)
            for child in node.finalbody:
                walk(child, True)
            return
        for child in ast.iter_child_nodes(node):
            walk(child, in_finally)

    walk(ast.parse(source), False)
    return found


def test_processes_are_read_and_cleaned_up_through_one_helper() -> None:
    reads = [
        str(path.relative_to(TESTS))
        for path in sorted(TESTS.rglob("*.py"))
        if path != PROCESSES_HELPER and PROC_STAT.search(path.read_text(encoding="utf-8"))
    ]
    assert reads == []
    kills = [
        f"{path.relative_to(TESTS)}:{line}"
        for path in sorted(TESTS.rglob("*.py"))
        for line in unguarded_cleanup_kills(path.read_text(encoding="utf-8"))
    ]
    assert kills == []


def test_unguarded_cleanup_kills_finds_a_bare_kill_in_finally_only() -> None:
    source = (
        "try:\n    run()\nfinally:\n    os.kill(pid, 9)\n"
        "try:\n    run()\nfinally:\n    with contextlib.suppress(ProcessLookupError):\n"
        "        os.kill(pid, 9)\n"
        "os.kill(pid, 15)\n"
        "try:\n    run()\nfinally:\n    child.kill()\n"
        "try:\n    run()\nfinally:\n    os.killpg(group, 9)\n"
    )
    assert unguarded_cleanup_kills(source) == [4, 18]


# A SimPy timeout fires at ``now + delay``, so a delay of ``end - now`` can land one float
# after ``end`` (review of PR #390, the fourth finding of the class "a hold's time and work
# lose range or precision"). Every timeout to an absolute time takes its delay from
# ``ithax.engines.process.clock.delay_until``; this check finds a subtraction of ``now``
# (``now``, ``env.now``, ``self.now``) anywhere else in the process engine, a delay kept in a
# variable included.
CLOCK = "clock.py"


def _is_now(node: ast.expr) -> bool:
    return (isinstance(node, ast.Name) and node.id == "now") or (
        isinstance(node, ast.Attribute) and node.attr == "now"
    )


def delays_from_now(source: str) -> list[int]:
    """The lines of ``source`` that subtract ``now`` from a time."""
    return sorted(
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Sub) and _is_now(node.right)
    )


def test_timeouts_to_a_time_go_through_delay_until() -> None:
    engine = SRC / "engines" / "process"
    unguarded = [
        f"{path.relative_to(SRC.parent)}:{line}"
        for path in sorted(engine.rglob("*.py"))
        if path.name != CLOCK
        for line in delays_from_now(path.read_text(encoding="utf-8"))
    ]
    assert unguarded == []


def test_delays_from_now_finds_each_subtraction_of_now() -> None:
    source = (
        "def a(env, due):\n    yield env.timeout(due - env.now)\n"
        "def b(self, hold):\n    d = hold.ends - self.now\n    return d\n"
        "def c(now, end):\n    return end - now\n"
        "def d(now, item):\n    return now - item.arrived\n"
        "def e(env, due):\n    yield env.timeout(delay_until(env.now, due))\n"
    )
    assert delays_from_now(source) == [2, 4, 7]


# A number enters exact arithmetic in the process engine only through
# ``ithax.engines.process.clock.exact``, which keeps infinity out (review of PR #390, the
# fifth finding of the class "a hold's time and work lose range or precision": a service
# drew infinity, and ``Fraction(inf)`` raised). This check finds a ``Fraction(...)`` of
# anything but an integer literal elsewhere in the process engine.
EXACT_ENTRY = ("clock.py", "exact")


def fractions_of_numbers(source: str, allowed: str | None = None) -> list[int]:
    """The lines of ``source`` that make a ``Fraction`` of a value, outside the function
    ``allowed``; ``Fraction(0)`` and other integer literals are constants."""
    tree = ast.parse(source)
    skipped = {
        id(node)
        for function in ast.walk(tree)
        if isinstance(function, ast.FunctionDef) and function.name == allowed
        for node in ast.walk(function)
    }
    return sorted(
        {
            node.lineno
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "Fraction"
            and id(node) not in skipped
            and not all(
                isinstance(arg, ast.Constant) and type(arg.value) is int for arg in node.args
            )
        }
    )


def test_numbers_enter_exact_arithmetic_through_one_helper() -> None:
    engine = SRC / "engines" / "process"
    file, function = EXACT_ENTRY
    unguarded = [
        f"{path.relative_to(SRC.parent)}:{line}"
        for path in sorted(engine.rglob("*.py"))
        for line in fractions_of_numbers(
            path.read_text(encoding="utf-8"), function if path.name == file else None
        )
    ]
    assert unguarded == []


def test_fractions_of_numbers_finds_each_conversion_outside_the_helper() -> None:
    source = (
        "def exact(value):\n    return Fraction(value)\n"
        "def end(now, work):\n    return Fraction(now) + Fraction(work)\n"
        "def zero():\n    return Fraction(0) + Fraction(1, 2)\n"
        "def half(x):\n    return Fraction(x / 2)\n"
    )
    assert fractions_of_numbers(source, "exact") == [4, 8]
    assert fractions_of_numbers(source) == [2, 4, 8]


# A model number becomes a float only through ``ithax.model.exact.to_float``, which gives
# ``None`` beyond the floats (E123; reviews of PR #402, the class "a model whole number
# reaches a float conversion": a match, an attribute's field, a normal's mean in the
# clipping warning). This check finds a bare ``float(...)`` in validation and the engine's
# translate layer outside the functions below, each converting a number that is not a
# model's own or is bounded already.
#: A codec function's reason: it converts only a real; integers go through _exact_float.
REAL_FLOAT = (
    "a real (number or quantity) bound or value, a float already; an integer takes its own "
    "branch, and a wide one goes through _exact_float (review of PR #405)"
)
FLOAT_ALLOWED = {
    ("_common.py", "_figures"): "an exact number shown in a message; OverflowError is caught",
    ("_common.py", "_duration"): "a mean of finite floats, as its docstring says",
    ("warnings.py", "_failed_before"): "a ratio of at most 700, by the branch it is in",
    # The search's variables pass to and from its samplers through _Codec, whose integers go
    # through _exact_float (``to_float``); a real is a float already (review of PR #405).
    (
        "search.py",
        "upper",
    ): REAL_FLOAT,
    (
        "search.py",
        "lower",
    ): REAL_FLOAT,
    (
        "search.py",
        "encode",
    ): REAL_FLOAT,
    (
        "search.py",
        "decode",
    ): REAL_FLOAT,
    (
        "search.py",
        "to_unit",
    ): REAL_FLOAT,
    (
        "search.py",
        "from_unit",
    ): REAL_FLOAT,
    (
        "search.py",
        "_value",
    ): REAL_FLOAT,
    (
        "search.py",
        "_suggest",
    ): REAL_FLOAT,
    ("search.py", "__init__"): "the planned replication count, a sum of small counts",
    ("search.py", "_run_range"): "a replication count",
    ("search.py", "_indifference_zone"): "an indifference zone, a real quantity",
    ("pareto.py", "tell"): "a violation rank, at most the population's size",
    ("pareto.py", "_key"): "a numpy float pymoo holds",
    ("pareto.py", "ask"): "a numpy float pymoo holds",
    ("pareto.py", "front"): "a numpy float pymoo holds",
}
FLOAT_SCOPE = (
    *sorted((SRC / "model" / "validation").glob("*.py")),
    SRC / "engines" / "process" / "translate.py",
    SRC / "runs" / "search.py",
    SRC / "runs" / "pareto.py",
)


def bare_floats(source: str) -> list[tuple[str, int]]:
    """The enclosing function and line of each ``float(...)`` call in ``source``."""
    found: list[tuple[str, int]] = []

    def visit(node: ast.AST, function: str) -> None:
        for child in ast.iter_child_nodes(node):
            name = (
                child.name
                if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef)
                else function
            )
            if (
                isinstance(child, ast.Call)
                and isinstance(child.func, ast.Name)
                and child.func.id == "float"
            ):
                found.append((function, child.lineno))
            visit(child, name)

    visit(ast.parse(source), "")
    return found


def test_model_numbers_become_floats_through_one_helper() -> None:
    unguarded = [
        f"{path.relative_to(SRC.parent)}:{line} ({function})"
        for path in FLOAT_SCOPE
        for function, line in bare_floats(path.read_text(encoding="utf-8"))
        if (path.name, function) not in FLOAT_ALLOWED
    ]
    assert unguarded == []


def test_bare_floats_finds_each_call_with_its_function() -> None:
    source = "def a(x):\n    return float(x)\ndef b(x):\n    return to_float(x)\nfloat(1)\n"
    assert bare_floats(source) == [("a", 2), ("", 5)]


# Whether a search's constraint holds is decided once, by ``pareto.satisfied`` (review of PR
# #405: the NSGA-II adapter re-derived it from a float margin and told a satisfied -inf as a
# violation). This check finds a comparison of a margin with 0 in ``ithax.runs`` outside it.
def _names_margin(node: ast.expr) -> bool:
    name = (
        node.id
        if isinstance(node, ast.Name)
        else node.attr
        if isinstance(node, ast.Attribute)
        else ""
    )
    return "margin" in name.lower()


def margin_decisions(source: str) -> list[int]:
    """The lines of ``source`` that compare a margin with 0 outside ``satisfied``."""
    found: list[int] = []
    for function in ast.walk(ast.parse(source)):
        if not isinstance(function, ast.FunctionDef) or function.name == "satisfied":
            continue
        for node in ast.walk(function):
            if not isinstance(node, ast.Compare):
                continue
            sides = [node.left, *node.comparators]
            zero = any(isinstance(side, ast.Constant) and side.value == 0 for side in sides)
            if zero and any(_names_margin(side) for side in sides):
                found.append(node.lineno)
    return sorted(set(found))


def test_a_constraint_is_decided_through_one_helper() -> None:
    unguarded = [
        f"{path.relative_to(SRC.parent)}:{line}"
        for path in sorted((SRC / "runs").rglob("*.py"))
        for line in margin_decisions(path.read_text(encoding="utf-8"))
    ]
    assert unguarded == []


def test_margin_decisions_finds_a_comparison_outside_the_helper_only() -> None:
    source = (
        "def feasible(margins):\n    return all(margin <= 0 for margin in margins)\n"
        "def told(self):\n    return 0 < self.margin\n"
        "def satisfied(margin):\n    return margin <= 0\n"
        "def other(margin, x):\n    return margin < LARGE or x <= 0\n"
    )
    assert margin_decisions(source) == [2, 4]


# --- no virtual environment is tracked (review of PR #449; M22's #451) ---------------------

REPOSITORY = Path(__file__).resolve().parent.parent


def tracked_venvs(paths: list[str]) -> list[str]:
    """The tracked paths named ``.venv`` or under one, at any depth."""
    return [path for path in paths if ".venv" in path.split("/")]


def test_no_virtual_environment_is_tracked() -> None:
    """A ``.venv`` symlink was committed twice: ``.gitignore``'s ``.venv/`` matches only a
    directory. ``.gitignore`` now says ``.venv``; this catches the next one in CI."""
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPOSITORY, capture_output=True, check=True, timeout=60
    ).stdout.decode("utf-8")
    assert tracked_venvs([path for path in listed.split("\0") if path]) == []
    assert ".venv" in (REPOSITORY / ".gitignore").read_text("utf-8").splitlines()


def test_tracked_venvs_finds_a_link_or_a_folder_at_any_depth() -> None:
    assert tracked_venvs([".venv", "ui/.venv/bin/python", "src/a.py", "docs/venv.md"]) == [
        ".venv",
        "ui/.venv/bin/python",
    ]


#: What git writes at the start of a line where a merge left a conflict. Built from parts, so
#: that this file does not hold one.
_CONFLICT_STARTS = (b"<" * 7 + b" ", b">" * 7 + b" ")


def conflict_markers(content: bytes) -> list[int]:
    """The numbers of the lines that start with a merge conflict marker and a space."""
    lines = content.split(b"\n")
    return [n for n, line in enumerate(lines, 1) if line.startswith(_CONFLICT_STARTS)]


def test_no_tracked_file_holds_a_merge_conflict_marker() -> None:
    """A merge of #621 committed ``docs/research/phase-2-milestones.md`` with its conflict
    markers (review of pull request 621, third round): a document is no program, so no check
    saw it. Every tracked file is read as bytes; a binary file has no such line."""
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPOSITORY, capture_output=True, check=True, timeout=60
    ).stdout.decode("utf-8")
    found = {}
    for name in listed.split("\0"):
        path = REPOSITORY / name
        if name and path.is_file() and not path.is_symlink():
            lines = conflict_markers(path.read_bytes())
            if lines:
                found[name] = lines
    assert not found, f"resolve the merge conflicts left in: {found}"


def test_conflict_markers_finds_both_ends_and_no_other_line() -> None:
    ours, theirs = _CONFLICT_STARTS
    merged = b"a\n" + ours + b"HEAD\nb\n=======\nc\n" + theirs + b"branch\nd\n"
    assert conflict_markers(merged) == [2, 6]
    assert conflict_markers(b"=======\n<<<<<<<<\n >>>>>>> quoted\n<<<<<<<no space\n") == []


# --- a data file is opened at its stored name (review of PR #480) --------------------------

DATA_FILE_MODULES = ("model/data.py", "service/data_store.py", "runs/snapshots.py")
# A join onto a data folder in code: ``folder / x`` or ``....folder / x`` (spaced, as ruff
# formats it; a docstring's ``folder/data/...`` is a description, not a join).
DATA_JOIN = re.compile(r"\bfolder / ([A-Za-z_][\w.]*)")
# What such a join may name: the stored name from the index, or the index file.
DATA_JOIN_ALLOWED = {"stored", "INDEX_FILE", "DATA_FOLDER"}


def unresolved_data_joins(text: str) -> list[str]:
    """The operands joined onto a ``folder`` that are not a resolved, stored name."""
    return [name for name in DATA_JOIN.findall(text) if name not in DATA_JOIN_ALLOWED]


def test_data_files_are_opened_at_their_stored_names() -> None:
    """A model's ``data.file`` may be spelled decomposed or in another case; a path joined
    from it as written misses the stored file on Linux. Every data path is joined from the
    stored name that ``DataIndex.file``/``path`` or the import resolve."""
    found = {
        module: unresolved_data_joins((SRC / module).read_text("utf-8"))
        for module in DATA_FILE_MODULES
    }
    assert {module: names for module, names in found.items() if names} == {}


def test_unresolved_data_joins_finds_a_name_as_written() -> None:
    assert unresolved_data_joins("raw = (folder / name).read_bytes()\n") == ["name"]
    assert unresolved_data_joins("p = data.folder / reference.file\n") == ["reference.file"]
    assert unresolved_data_joins("return self.folder / stored\n") == []
    assert unresolved_data_joins("index = folder / INDEX_FILE\n") == []


#: The one module that may catch ``UnicodeEncodeError``: ``strict_json.is_unicode`` (#480).
UNICODE_CHECK = SRC / "strict_json.py"
HAND_ROLLED_UNICODE = re.compile(r"\bexcept\b[^:\n]*\bUnicode(Encode)?Error\b")


def hand_rolled_unicode_checks(text: str) -> int:
    """The ``except UnicodeEncodeError`` clauses of ``text``: each is a Unicode check
    written by hand, where ``ithax.strict_json.is_unicode`` belongs."""
    return len(HAND_ROLLED_UNICODE.findall(text))


def test_text_is_checked_for_unicode_only_through_is_unicode() -> None:
    """Codex on PR 480: a name from a multipart form was encoded before any Unicode check.
    One helper checks text (``is_unicode``; ``ithax.service.form_text`` for a form's
    parts), so a new check is not written by hand somewhere it can be missed."""
    found = {
        str(path.relative_to(SRC)): count
        for path in sorted(SRC.rglob("*.py"))
        if path != UNICODE_CHECK and (count := hand_rolled_unicode_checks(path.read_text("utf-8")))
    }
    assert found == {}


def test_hand_rolled_unicode_checks_finds_a_catch() -> None:
    assert hand_rolled_unicode_checks("    except UnicodeEncodeError:\n") == 1
    assert hand_rolled_unicode_checks("    except (ValueError, UnicodeError):\n") == 1
    assert hand_rolled_unicode_checks("    if not is_unicode(name):\n") == 0


#: The limits of a data file's name, which only ``file_name_problem`` applies (#480).
NAME_LIMITS = frozenset({"MAX_NAME_LENGTH", "MAX_NAME_BYTES"})
NAME_RULE = ("model/data_files.py", "file_name_problem")


def name_limit_uses(tree: ast.Module) -> list[str]:
    """Where ``tree`` reads a name limit, as ``<function>`` (``<module>`` outside one),
    and where it calls ``form_text`` for the part ``file`` with a cap other than the
    form's own (``MAX_FORM_BYTES``): a second copy of the name rule."""
    found: list[str] = []

    def visit(node: ast.AST, function: str) -> None:
        for child in ast.iter_child_nodes(node):
            inner = child.name if isinstance(child, ast.FunctionDef) else function
            if isinstance(child, ast.Name) and child.id in NAME_LIMITS:
                found.append(function)
            if (
                isinstance(child, ast.Call)
                and isinstance(child.func, ast.Name)
                and child.func.id == "form_text"
                and child.args
                and isinstance(child.args[0], ast.Constant)
                and child.args[0].value == "file"
            ):
                cap = next((k.value for k in child.keywords if k.arg == "max_length"), None)
                if not (isinstance(cap, ast.Name) and cap.id == "MAX_FORM_BYTES"):
                    found.append(f"{function}: form_text('file') with its own cap")
            visit(child, inner)

    visit(tree, "<module>")
    return found


def test_a_data_file_name_s_limits_live_only_in_file_name_problem() -> None:
    """Review of PR 480: the route capped the name at 200 characters as sent, before NFC,
    and refused a decomposed name that the rule accepts. The limits are applied in one
    place, after NFC; the definitions themselves are module-level assignments."""
    found = {
        str(path.relative_to(SRC)): uses
        for path in sorted(SRC.rglob("*.py"))
        if (
            uses := [
                use
                for use in name_limit_uses(ast.parse(path.read_text("utf-8")))
                if (str(path.relative_to(SRC)), use) != NAME_RULE
                and not (path.relative_to(SRC).as_posix() == NAME_RULE[0] and use == "<module>")
            ]
        )
    }
    assert found == {}


def test_name_limit_uses_finds_a_second_copy() -> None:
    copy = "def route():\n    if len(name) > MAX_NAME_LENGTH:\n        pass\n"
    assert name_limit_uses(ast.parse(copy)) == ["route"]
    capped = "def route():\n    form_text('file', name, max_length=200)\n"
    assert name_limit_uses(ast.parse(capped)) == ["route: form_text('file') with its own cap"]
    fine = "def route():\n    form_text('file', name, max_length=MAX_FORM_BYTES)\n"
    assert name_limit_uses(ast.parse(fine)) == []


#: The one module that names temporary files: ``temporary_path`` and ``is_temporary``.
TEMPORARY_NAMES = SRC / "files.py"


def test_temporary_names_are_made_and_recognised_only_in_files() -> None:
    """Review of PR 480: the temporary names changed and the export kept matching the old
    ones. A reader asks ``ithax.files.is_temporary`` rather than spell the pattern."""
    found = [
        str(path.relative_to(SRC))
        for path in sorted(SRC.rglob("*.py"))
        if path != TEMPORARY_NAMES and re.search(r"[\"'][^\"'\n]*\.tmp\b", path.read_text("utf-8"))
    ]
    assert found == []


#: The methods that make a class in tests an engine adapter stub.
ADAPTER_METHODS = {"translate", "run", "collect"}
#: Writes that a reader polling for the file can catch half done (#464).
PARTIAL_WRITES = {"write_text", "write_bytes"}


def partial_writes_in_adapter_stubs(source: str) -> list[tuple[str, int]]:
    """Each (class, line) where an adapter stub in ``source`` (a class with ``translate``,
    ``run`` and ``collect``) writes a file with ``write_text`` or ``write_bytes``."""
    found: list[tuple[str, int]] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.ClassDef):
            continue
        methods = {item.name for item in node.body if isinstance(item, ast.FunctionDef)}
        bases = {base.id for base in node.bases if isinstance(base, ast.Name)}
        if not (ADAPTER_METHODS <= methods or bases & ADAPTER_STUB_NAMES or methods & {"work"}):
            continue
        for inner in ast.walk(node):
            if isinstance(inner, ast.Attribute) and inner.attr in PARTIAL_WRITES:
                found.append((node.name, inner.lineno))
    return found


#: Base classes of the stubs whose own classes override only some of the methods.
ADAPTER_STUB_NAMES = {
    "DummyAdapter",
    "SearchAdapter",
    "GatedAdapter",
    "HighsAdapter",
    "ProcessAdapter",
    "GroupLeavingAdapter",
}


def test_adapter_stubs_write_their_records_atomically() -> None:
    """#464: a test polls for a stub's record and then reads it, so a stub writes every
    record through ``ithax.files.atomic_write``; a ``write_text`` could be read half done."""
    found = [
        f"{path.relative_to(TESTS)}:{line} in {name}"
        for path in sorted(TESTS.rglob("*.py"))
        for name, line in partial_writes_in_adapter_stubs(path.read_text(encoding="utf-8"))
    ]
    assert found == []


def test_the_stub_check_finds_a_partial_write() -> None:
    stub = (
        "class Stub:\n"
        "    def translate(self): pass\n"
        "    def run(self, workdir):\n"
        "        (workdir / 'x').write_text('1')\n"
        "    def collect(self): pass\n"
        "class Child(DummyAdapter):\n"
        "    def work(self, workdir):\n"
        "        (workdir / 'y').write_bytes(b'')\n"
        "class NotAStub:\n"
        "    def save(self, path):\n"
        "        path.write_text('fine')\n"
    )
    assert partial_writes_in_adapter_stubs(stub) == [("Stub", 4), ("Child", 8)]


#: Where a data file's bytes may be read into a table (#484): the one reader of an
#: imported file (``table_of``, which reads it as its entry records; #888), and the import
#: (``_read_upload``), which reads a new file with the request's options. Everything else asks
#: ``ithax.model.data`` for ``read_column``, ``columns_of`` or ``table_of``.
TABLE_READERS = {
    ("model/data.py", "table_of"),
    ("service/data_store.py", "_read_upload"),
}


def _calls_data_reader(call: ast.Call) -> bool:
    """Whether ``call`` is the data reader: ``read_table(...)``, or ``<module>.read_table``
    on any receiver but ``pq`` (Parquet's reader)."""
    target = call.func
    if isinstance(target, ast.Name):
        return target.id == "read_table"
    return (
        isinstance(target, ast.Attribute)
        and target.attr == "read_table"
        and not (isinstance(target.value, ast.Name) and target.value.id == "pq")
    )


def table_reads(tree: ast.Module) -> list[str]:
    """The functions of ``tree``, ``async`` ones included, that call the data reader
    (``_calls_data_reader``), by name; ``<module>`` outside one."""
    found: list[str] = []

    def visit(node: ast.AST, function: str) -> None:
        for child in ast.iter_child_nodes(node):
            inner = (
                child.name
                if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef)
                else function
            )
            if isinstance(child, ast.Call) and _calls_data_reader(child):
                found.append(function)
            visit(child, inner)

    visit(tree, "<module>")
    return found


def test_an_imported_file_is_read_only_through_read_column() -> None:
    """Review of PR 484: the fit indexed into a table it read itself and raised when an
    edited index named a delimiter that split the file differently; the run's reader
    checked. One reader finds the column and checks it; no caller reads a table."""
    found = {
        (str(path.relative_to(SRC)), function)
        for path in sorted(SRC.rglob("*.py"))
        if path.relative_to(SRC).as_posix() != "model/data_files.py"
        for function in table_reads(ast.parse(path.read_text("utf-8")))
    }
    assert found - TABLE_READERS == set()


def test_table_reads_finds_a_call_but_not_parquet() -> None:
    tree = ast.parse("def fit():\n    table = read_table(raw, 'csv')\n    pq.read_table(p)\n")
    assert table_reads(tree) == ["fit"]
    attribute = ast.parse("def fit():\n    data_files.read_table(raw, 'csv')\n")
    assert table_reads(attribute) == ["fit"]
    awaited = ast.parse("async def route():\n    return read_table(raw, 'csv')\n")
    assert table_reads(awaited) == ["route"]
    nested = ast.parse("async def route():\n    ithax.model.data_files.read_table(raw)\n")
    assert table_reads(nested) == ["route"]


# The edits find references to components and parameters only through
# ``ithax.model.references`` (review of PR #483: a rename and a removal missed the names
# written inside expressions). A reference walker of their own would miss the next form.
REFERENCE_FORMS = {
    '"$param"': re.compile(r'"\$param"'),
    "refers_to": re.compile(r"\brefers_to\b"),
    "parse(": re.compile(r"(?<![\w.])parse\("),
    "names(": re.compile(r"(?<![\w.])names\("),
    "parameters(": re.compile(r"(?<![\w.])parameters\("),
}


def own_reference_walks(source: str) -> list[str]:
    """The reference forms ``source`` handles itself."""
    return [form for form, pattern in REFERENCE_FORMS.items() if pattern.search(source)]


def test_the_edits_walk_references_only_through_the_walker() -> None:
    for name in ("edits.py", "edit_index.py", "edit_parts.py"):
        found = own_reference_walks((SRC / "model" / name).read_text(encoding="utf-8"))
        assert not found, f"{name} walks references itself: {found}"


def test_the_reference_walk_check_finds_each_form() -> None:
    assert own_reference_walks('if list(value) == ["$param"]:') == ['"$param"']
    assert own_reference_walks("if spec.refers_to:") == ["refers_to"]
    assert own_reference_walks("for name in names(tree):") == ["names("]
    assert own_reference_walks("uses = references(model, types)") == []
    assert own_reference_walks("parameters = _parameters(model)") == []


def ownership_escapes(source: str) -> list[int]:
    """Lines in ``source`` where a remote run's connection is created outside its owner
    (the reviews of #481): ``_HostRun(...)`` anywhere but as the context expression of a
    ``with``, or ``_Connection(...)`` anywhere but in ``_HostRun.__init__``."""
    tree = ast.parse(source)
    owned = {
        id(item.context_expr)
        for node in ast.walk(tree)
        if isinstance(node, ast.With | ast.AsyncWith)
        for item in node.items
    }
    allowed: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "_HostRun":
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == "__init__":
                    allowed |= {id(inner) for inner in ast.walk(item)}
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "_HostRun" and id(node) not in owned:
                found.append(node.lineno)
            if node.func.id == "_Connection" and id(node) not in allowed:
                found.append(node.lineno)
    return found


def test_a_remote_runs_connection_is_owned_from_its_start() -> None:
    """The reviews of #481: whatever runs between starting ssh and the start of its owner
    can leave ssh, its writer and the host's folder behind, so the owner is created in the
    ``with`` statement itself."""
    found = [
        f"{path.relative_to(SRC)}:{line}"
        for path in sorted(SRC.rglob("*.py"))
        for line in ownership_escapes(path.read_text(encoding="utf-8"))
    ]
    assert found == []


def test_the_ownership_check_finds_a_connection_outside_its_owner() -> None:
    source = (
        "class _HostRun:\n"
        "    def __init__(self):\n"
        "        self.connection = _Connection()\n"
        "def good():\n"
        "    with _HostRun() as host:\n"
        "        pass\n"
        "def bad():\n"
        "    host = _HostRun()\n"
        "    connection = _Connection()\n"
    )
    assert ownership_escapes(source) == [8, 9]


#: Where ``ithax.runs.remote`` may start, wait for and kill an ssh child (reviews of #481).
CHILD_STARTS = {"_start"}
CHILD_WAITS = {"_supervise"}
CHILD_KILLS = {"_kill"}
#: The ``threading.Event`` receivers whose ``wait`` is not a wait on a child.
EVENT_RECEIVERS = {"self._stopped"}
#: What signals a process, outside ``CHILD_KILLS``.
SIGNALS = {"kill", "killpg", "terminate", "send_signal"}
#: A child's pipes: touched only in ``_start`` and the setups it runs, which hand the output
#: pipes to their owning readers (``_own``); anywhere else a read or write of one is a wait
#: that no cancel or limit reaches (the fourth review of #481).
PIPES = {"stdin", "stdout", "stderr"}


def child_setups(tree: ast.AST) -> set[str]:
    """The functions ``_start`` runs as a child's ``setup``: its second argument, a name or
    an attribute, or what a lambda there calls."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and ast.unparse(node.func) == "_start"):
            continue
        for argument in node.args[1:2]:
            called = (
                [inner.func for inner in ast.walk(argument) if isinstance(inner, ast.Call)]
                if isinstance(argument, ast.Lambda)
                else [argument]
            )
            for function in called:
                if isinstance(function, ast.Name):
                    names.add(function.id)
                elif isinstance(function, ast.Attribute):
                    names.add(function.attr)
    return names


def identity_setups(tree: ast.AST) -> list[int]:
    """The lines of each ``_start`` whose setup is a lambda that calls nothing, which leaves
    the child's pipes without an owner."""
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and ast.unparse(node.func) == "_start"
        for argument in node.args[1:2]
        if isinstance(argument, ast.Lambda)
        and not any(isinstance(inner, ast.Call) for inner in ast.walk(argument.body))
    ]


def _child_call(called: str, within: set[str]) -> str | None:
    """What a call spelled ``called`` does to a child outside its one place, if any."""
    name = called.rsplit(".", 1)[-1]
    receiver = called.rsplit(".", 1)[0] if "." in called else ""
    if name == "Popen" and not CHILD_STARTS & within:
        return "Popen"
    if name in {"run", "call", "check_output", "check_call"} and receiver == "subprocess":
        return f"subprocess.{name}"
    if name == "communicate":
        return "communicate"
    waits = name in {"wait", "poll"} and receiver not in EVENT_RECEIVERS
    if waits and not CHILD_WAITS & within:
        return called
    if (name in SIGNALS or called == "os.kill") and not CHILD_KILLS & within:
        return called
    return None


def _unsupervised_call(node: ast.Call, within: list[str], setups: set[str]) -> str | None:
    """What ``node`` does to a child or its watchers outside the one place for it, if any."""
    called = ast.unparse(node.func)
    found = _child_call(called, set(within))
    if found is not None:
        return found
    if called in {"threading.Thread", "Thread"} and "_thread" not in within:
        return "threading.Thread"
    if called == "_thread" and not (setups | {"_own"}) & set(within):
        return "_thread"
    if called == "_own" and not setups & set(within):
        return "_own"
    return None


def unsupervised_children(source: str) -> list[tuple[str, int, str]]:
    """Each (function, line, what) in ``source`` that starts, waits for or signals a child
    process outside ``_start``, ``_supervise`` and ``_kill`` (``Popen``, ``subprocess.run``,
    ``communicate``, ``check_output``, ``call``; any ``wait`` or ``poll`` but an Event's in
    ``EVENT_RECEIVERS``; any ``kill``, ``killpg``, ``terminate``, ``send_signal`` or
    ``os.kill``), that calls a child's ``setup`` anywhere but as ``_start``'s argument, or
    that starts a thread outside a ``setup`` that ``_start`` runs under the child's
    ownership: ``_own`` or ``_thread`` elsewhere, or a ``threading.Thread`` outside
    ``_thread``, where a failed start would not end the child (reviews of #481)."""
    tree = ast.parse(source)
    setups = child_setups(tree)
    given = {  # the nodes inside a ``setup`` argument of ``_start``
        id(inner)
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and ast.unparse(node.func) == "_start"
        for argument in node.args[1:2]
        for inner in ast.walk(argument)
    }
    found = [("", line, "a setup that owns nothing") for line in identity_setups(tree)]

    def visit(node: ast.AST, within: list[str]) -> None:
        if isinstance(node, ast.FunctionDef):
            within = [*within, node.name]
        if isinstance(node, ast.Attribute) and node.attr in PIPES:
            owned = ast.unparse(node.value) == "self" or (CHILD_STARTS | setups) & set(within)
            if not owned:
                found.append((within[-1] if within else "", node.lineno, ast.unparse(node)))
        if isinstance(node, ast.Call):
            called = ast.unparse(node.func).rsplit(".", 1)[-1]
            what = _unsupervised_call(node, within, setups)
            if what is None and called in setups and id(node) not in given:
                what = f"setup {called} outside _start"
            if what is not None:
                found.append((within[-1] if within else "", node.lineno, what))
        for child in ast.iter_child_nodes(node):
            visit(child, within)

    visit(tree, [])
    return found


def test_every_ssh_child_of_a_remote_run_is_supervised() -> None:
    """The review of #481: a wait on an ssh child that no cancel or limit reaches held a
    cancelled run for 600 s. Every child starts in ``_start`` and is waited for only in
    ``_supervise``, which a cancel, the time limit and its own limit end."""
    source = (SRC / "runs" / "remote.py").read_text(encoding="utf-8")
    assert unsupervised_children(source) == []


def test_the_supervision_check_finds_each_way_around_it() -> None:
    source = (
        "def _start():\n"
        "    return subprocess.Popen(c)\n"
        "def _supervise(process):\n"
        "    process.wait(1)\n"
        "def elsewhere(self, event):\n"
        "    subprocess.run(c)\n"
        "    p = subprocess.Popen(c)\n"
        "    p.communicate()\n"
        "    self.process.wait()\n"
        "    self._stopped.wait(1)\n"
        "    _thread(read)\n"
        "    self.process.kill()\n"
        "def _own():\n"
        "    _thread(read)\n"
        "def _kill(process):\n"
        "    process.kill()\n"
        "def _collect(process):\n"
        "    _own(process.stdout)\n"
        "def _setup(process):\n"
        "    _own(process.stdout)\n"
        "def _download(command):\n"
        "    _start(command, _collect)\n"
        "    process = _start(command, lambda p: p)\n"
        "    _own(process.stdout)\n"
        "    threading.Thread(target=read).start()\n"
        "    os.kill(connection.process.pid, SIGKILL)\n"
        "    connection.process.terminate()\n"
        "    ssh.wait()\n"
        "    _collect(process)\n"
        "    output = process.stdout.read()\n"
        "    for line in process.stdout:\n"
        "        pass\n"
    )
    assert [what for _, _, what in unsupervised_children(source)] == [
        "a setup that owns nothing",
        "subprocess.run",
        "Popen",
        "communicate",
        "self.process.wait",
        "_thread",
        "self.process.kill",
        "_own",
        "process.stdout",
        "_own",
        "process.stdout",
        "threading.Thread",
        "os.kill",
        "connection.process.terminate",
        "ssh.wait",
        "setup _collect outside _start",
        "process.stdout",
        "process.stdout",
    ]


# The service process decodes no outside file with a third-party decoder (#561; spec 3 "Service
# rules"). It must not even load one: each import of a decoder is inside a function listed here
# with the process that calls it, or in a module that only a child process imports.
# ``tests/service/test_no_decoder_in_the_service.py`` checks the same on a service that runs.
#: The third-party packages that read a file format. ``pyarrow`` itself is not one: its tables
#: are what an adapter returns, and each of its formats is a module of its own.
DECODERS = (
    *("openpyxl", "xlrd", "lxml", "defusedxml", "pandas", "pysd"),
    *(f"pyarrow.{name}" for name in ("parquet", "dataset", "csv", "json", "feather", "orc")),
    "pyarrow.ipc",
)
#: The modules that only a decode worker runs (``bounded_child.run_child``).
CHILD_MODULES = {
    "model/data_child.py",
    "service/run_table_child.py",
    "service/run_table_convergence.py",
    "service/run_table_part.py",
}
_RUN = "a run's worker or driver"
#: (file, function) -> the process that calls it.
DECODER_USERS = {
    ("model/data_files.py", "read_parquet_here"): "the data child",
    ("model/data_files.py", "_open_workbook"): "the data child",
    ("engines/process/writer.py", "<module>"): _RUN,
    ("engines/run_tables.py", "read_run_table"): _RUN,
    ("engines/run_tables.py", "parts"): _RUN,
    ("engines/stepped_adapter.py", "_write_parquet"): _RUN,
    ("engines/system_dynamics/adapter.py", "_load"): _RUN,
    ("runs/tables.py", "write_tables"): _RUN,
    ("runs/snapshots.py", "write_snapshots"): "the service, which only writes",
}


def _imported(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom) and node.module and not node.level:
        return [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
    return []


def decoder_imports(source: str) -> list[tuple[str, str]]:
    """Each (function, decoder) that ``source`` imports, ``<module>`` outside a function; an
    import for the type checker alone does not count."""
    found: set[tuple[str, str]] = set()

    def visit(node: ast.AST, function: str) -> None:
        if isinstance(node, ast.If) and ast.unparse(node.test) == "TYPE_CHECKING":
            for other in node.orelse:
                visit(other, function)
            return
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            function = node.name
        for name in _imported(node):
            for decoder in DECODERS:
                if name == decoder or name.startswith(f"{decoder}."):
                    found.add((function, decoder))
        for child in ast.iter_child_nodes(node):
            visit(child, function)

    visit(ast.parse(source), "<module>")
    return sorted(found)


def test_a_decoder_is_imported_only_where_a_child_process_uses_it() -> None:
    found = {
        (path.relative_to(SRC).as_posix(), function)
        for path in sorted(SRC.rglob("*.py"))
        if path.relative_to(SRC).as_posix() not in CHILD_MODULES
        for function, _ in decoder_imports(path.read_text("utf-8"))
    }
    assert found == set(DECODER_USERS)


def test_the_service_only_writes_with_the_decoder_it_imports() -> None:
    tree = ast.parse((SRC / "runs" / "snapshots.py").read_text("utf-8"))
    used = {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and ast.unparse(node.value) == "pq"
    }
    assert used == {"write_table"}


def test_only_the_child_helper_names_a_child_module() -> None:
    """A module that only a decode worker runs is imported by no module of another process."""
    names = {f"ithax.{name.removesuffix('.py').replace('/', '.')}" for name in CHILD_MODULES}
    importers = {
        path.relative_to(SRC).as_posix()
        for path in SRC.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text("utf-8")))
        if names & set(_imported(node))
    }
    assert importers <= CHILD_MODULES


def test_decoder_imports_finds_each_form() -> None:
    source = (
        "import pyarrow.parquet as pq\n"
        "import pyarrow as pa, pyarrow.compute as pc\n"
        "if TYPE_CHECKING:\n    import pandas\nelse:\n    import lxml.etree\n"
        "def read():\n    from pyarrow import ipc\n    from openpyxl.reader import excel\n"
        "async def later():\n    import pysd\n"
        "from . import pysd\n"
    )
    assert decoder_imports(source) == [
        ("<module>", "lxml"),
        ("<module>", "pyarrow.parquet"),
        ("later", "pysd"),
        ("read", "openpyxl"),
        ("read", "pyarrow.ipc"),
    ]


# One reference walker (#485): only ``ithax.model.references`` finds what a model names.
# A ``{"$param": id}`` key in code belongs to the walker and to the format reader that
# builds a ``ParamRef``; the expression parser's name lists, or the parser module itself,
# belong to the walker alone. In validation and the edits, reading a ``ParamRef``'s
# ``.parameter`` or a setting's ``.refers_to`` is walking references, except in the
# functions named below, which use a reference the walker found (review of PR #487).
REFERENCE_WALKER = SRC / "model" / "references.py"
PARAM_KEY_READERS = {
    REFERENCE_WALKER,
    SRC / "model" / "loading" / "building.py",
    SRC / "model" / "loading" / "formulas.py",
    SRC / "model" / "schema.py",  # which format a plan's parameter needs (#835)
}
NAME_LISTS = frozenset({"names", "parameters"})
PARSER_MODULE = "ithax.model.sd_expressions"
WALK_ATTRIBUTES = frozenset({"parameter", "refers_to"})
WALK_SCOPE = (
    SRC / "model" / "validation",
    SRC / "model" / "edits.py",
    SRC / "model" / "edit_index.py",
    SRC / "model" / "edit_parts.py",
)
#: The parser's tree nodes for names: walking them by hand is a second walker.
NAME_NODES = frozenset({"Name", "Param"})
#: (file, qualified function) -> (reads of ``.parameter`` and ``.refers_to``, why): the
#: functions that use a reference the walker found. The count is pinned: a reader that
#: reads more, or no longer reads at all, fails ``test_each_allowed_reader_is_exact``.
REFERENCE_READERS = {
    ("model/validation/_common.py", "_resolve"): (2, "the value a reference has in a case"),
    ("model/validation/_common.py", "_fits"): (1, "the type of a parameter a reference names"),
    ("model/validation/values.py", "_first_failure"): (
        1,
        "the parameters a failing case varies",
    ),
    ("model/validation/routing.py", "number"): (1, "the value a reference has"),
    ("model/validation/agent_steps.py", "LeavingRates._add"): (
        2,
        "the parameter that is a transition's rate",
    ),
}


def _in_walk_scope(path: Path) -> bool:
    return any(path == place or place in path.parents for place in WALK_SCOPE)


def _imports(node: ast.AST, scoped: bool) -> list[str]:
    if isinstance(node, ast.ImportFrom) and node.module == PARSER_MODULE:
        banned = NAME_LISTS | (NAME_NODES if scoped else frozenset())
        listed = sorted(alias.name for alias in node.names if alias.name in banned)
        return [f"imports {', '.join(listed)}"] if listed else []
    if isinstance(node, ast.ImportFrom) and node.module == "ithax.model":
        return ["imports sd_expressions"] * any(a.name == "sd_expressions" for a in node.names)
    if isinstance(node, ast.Import):
        return ["imports sd_expressions"] * any(a.name == PARSER_MODULE for a in node.names)
    return []


def attribute_reads(tree: ast.AST) -> dict[str, list[ast.Attribute]]:
    """The ``.parameter`` and ``.refers_to`` reads in ``tree``, by the qualified name of
    the innermost function holding each (``outer.inner``); ``""`` for module level."""
    found: dict[str, list[ast.Attribute]] = {}

    def visit(node: ast.AST, scope: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                visit(child, f"{scope}.{child.name}" if scope else child.name)
                continue
            if isinstance(child, ast.Attribute) and child.attr in WALK_ATTRIBUTES:
                found.setdefault(scope, []).append(child)
            visit(child, scope)

    visit(tree, "")
    return found


def _attribute_reads(tree: ast.AST, path: Path) -> list[str]:
    """Reads in functions not in ``REFERENCE_READERS``."""
    place = str(path.relative_to(SRC))
    return sorted(
        f"{node.lineno}: .{node.attr} in {scope or '<module>'}"
        for scope, nodes in attribute_reads(tree).items()
        if (place, scope) not in REFERENCE_READERS
        for node in nodes
    )


def second_walkers(path: Path, source: str) -> list[str]:
    """The places in ``source`` (the file ``path``) that walk references themselves."""
    tree = ast.parse(source)
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and node.value == "$param":
            if path not in PARAM_KEY_READERS:
                found.append(f'{node.lineno}: "$param"')
        elif path != REFERENCE_WALKER:
            scoped = _in_walk_scope(path)
            found += [f"{getattr(node, 'lineno', 0)}: {what}" for what in _imports(node, scoped)]
    if _in_walk_scope(path):
        found += _attribute_reads(tree, path)
    return found


def test_only_the_walker_finds_references() -> None:
    found = {
        f"{path.relative_to(SRC)}:{place}"
        for path in sorted(SRC.rglob("*.py"))
        # The grammar, and what it means for an item (#1168).
        if path.name != "sd_expressions.py" and path != SRC / "model" / "item_expressions.py"
        for place in second_walkers(path, path.read_text(encoding="utf-8"))
    }
    assert not found, f"references walked outside ithax.model.references: {sorted(found)}"


def test_each_allowed_reader_is_exact() -> None:
    """Each entry names one function by its qualified name, which reads exactly its pinned
    number of ``.parameter`` and ``.refers_to``: more is a new walk, none is a stale entry."""
    for (place, function), (count, reason) in REFERENCE_READERS.items():
        reads = attribute_reads(ast.parse((SRC / place).read_text(encoding="utf-8")))
        assert len(reads.get(function, [])) == count and reason, (place, function)


def test_the_second_walker_check_finds_each_form() -> None:
    other = SRC / "model" / "validation" / "values.py"
    assert second_walkers(other, 'x = v["$param"]\n') == ['1: "$param"']
    assert second_walkers(other, "from ithax.model.sd_expressions import names, parse\n") == [
        "1: imports names"
    ]
    assert second_walkers(other, "import ithax.model.sd_expressions\n") == [
        "1: imports sd_expressions"
    ]
    assert second_walkers(other, "from ithax.model import sd_expressions\n") == [
        "1: imports sd_expressions"
    ]
    read = "def f(v):\n    if isinstance(v, ParamRef):\n        return v.parameter\n"
    assert second_walkers(other, read) == ["3: .parameter in f"]
    assert second_walkers(other, "def g(spec):\n    return spec.refers_to\n") == [
        "2: .refers_to in g"
    ]
    assert second_walkers(other, "from ithax.model.sd_expressions import Name, parse\n") == [
        "1: imports Name"
    ]
    nested = "def _fits(m):\n    def inner(v):\n        return v.parameter\n"
    assert second_walkers(SRC / "model" / "validation" / "_common.py", nested) == [
        "3: .parameter in _fits.inner"
    ]
    outside = SRC / "runs" / "chain.py"
    assert second_walkers(outside, "from ithax.model.sd_expressions import Name\n") == []
    assert second_walkers(outside, read) == []
    assert second_walkers(REFERENCE_WALKER, 'x = v["$param"]\n') == []
    assert second_walkers(other, "from ithax.model.sd_expressions import parse\n") == []


#: The interface's copy of the largest data file (review of PR #488).
_UI_FILE_LIMIT = re.compile(r"const MAX_FILE_BYTES = (\d+) \* 2 \*\* (\d+);")


def test_the_interface_offers_a_re_read_only_below_the_service_s_file_limit() -> None:
    """The interface offers to read a refused CSV again only when it is not too large;
    its limit is the service's, so a file the service refuses for size never gets the
    offer (review of PR #488)."""
    from ithax.model.data_files import MAX_FILE_BYTES

    screen = REPOSITORY / "ui" / "src" / "data" / "ReadChoices.tsx"
    found = _UI_FILE_LIMIT.search(screen.read_text(encoding="utf-8"))
    assert found is not None, "ReadChoices.tsx no longer states MAX_FILE_BYTES"
    assert int(found[1]) * 2 ** int(found[2]) == MAX_FILE_BYTES


# A decoder of bytes a user supplies runs in a child process, and every bound of that child is
# set in one place (fourth review of PR #539, rule 8): ``ithax.model.bounded_child``. Any other
# module under ``src/ithax/model`` that starts a process or sets a resource limit is listed.
CHILD_HELPER = "bounded_child.py"
_STARTING = (
    r"fork|forkpty|system|popen|posix_spawnp?"
    r"|exec(l|le|lp|lpe|v|ve|vp|vpe)|spawn(l|le|lp|lpe|v|ve|vp|vpe)"
)
CHILD_MARKERS = re.compile(
    r"\b(subprocess|create_subprocess_(exec|shell)|subprocess_(exec|shell)|multiprocessing"
    r"|ProcessPoolExecutor|Popen|resource\.setrlimit|RLIMIT_\w+"
    rf"|os\.({_STARTING})|pty\.(fork|spawn))\b"
)
#: A name imported from ``os`` or ``pty`` that starts a process.
CHILD_IMPORTS = re.compile(rf"^({_STARTING}|spawn)$")


def child_starters(source: str) -> list[int]:
    """The lines of ``source`` that start a process or set a resource limit: a use the
    pattern names, or an import of such a name from ``os`` or ``pty``, on however many
    lines it is written (sixth review of PR #539)."""
    lines = {
        number
        for number, line in enumerate(source.splitlines(), start=1)
        if CHILD_MARKERS.search(line.split("#", 1)[0])
    }
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom) and node.module in ("os", "pty"):
            if any(CHILD_IMPORTS.match(alias.name) for alias in node.names):
                lines.add(node.lineno)
    return sorted(lines)


def test_only_the_bounded_child_helper_starts_a_decoding_process() -> None:
    model = Path(__file__).resolve().parents[1] / "src" / "ithax" / "model"
    found = {
        f"{path.name}:{line}"
        for path in sorted(model.rglob("*.py"))
        if path.name != CHILD_HELPER
        for line in child_starters(path.read_text(encoding="utf-8"))
    }
    assert not found, f"start the child through bounded_child.run_child: {sorted(found)}"


def test_child_starters_finds_each_form() -> None:
    assert child_starters("import subprocess\n") == [1]
    assert child_starters("x = 1\nresource.setrlimit(resource.RLIMIT_AS, (1, 1))\n") == [2]
    assert child_starters("# subprocess in a comment\nos.fork()\n") == [2]
    assert child_starters("run_child(module, [], data, limits)\n") == []
    # Review r539e: every other way to start a process.
    for start in (
        "import multiprocessing",
        "from concurrent.futures import ProcessPoolExecutor",
        "os.posix_spawn(path, argv, env)",
        "os.posix_spawnp(path, argv, env)",
        "os.system(command)",
        "os.popen(command)",
        "os.spawnv(os.P_WAIT, path, argv)",
        "os.execv(path, argv)",
        "os.forkpty()",
        "pty.spawn(argv)",
        "await asyncio.create_subprocess_exec(*argv)",
        "await asyncio.create_subprocess_shell(command)",
        "from os import system",
        "from os import execv, getpid",
        "from pty import fork",
    ):
        assert child_starters(f"{start}\n") == [1], start
    assert child_starters("from os import (\n    getpid,\n    system,\n)\n") == [1]
    assert child_starters("await loop.subprocess_exec(factory, *argv)\n") == [1]
    assert child_starters("await loop.subprocess_shell(factory, command)\n") == [1]
    assert child_starters("os.getpid()\nos.environ\nfrom os import path\n") == []
    assert child_starters("sys.executable\nsys.exec_prefix\nos.execute_later\n") == []


# The service never reads from, or writes to, a run's child directly: a child can stop
# half-way through a message, and the service would wait with it, past the run's limits and
# its cancel (review of PR #680, rule 8). ``ithax.runs.channel`` holds every such call.
CHANNEL = "channel.py"
PIPE_CALLS = {"Pipe", "recv", "recv_bytes", "recv_bytes_into", "send_bytes"}


def pipe_calls(source: str) -> list[int]:
    """The lines of ``source`` that make a pipe, or read or write one: a call of a name in
    ``PIPE_CALLS``, or of ``send`` on anything (``channel.send`` is called as a function)."""
    return sorted(
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and (
            (isinstance(node.func, ast.Attribute) and node.func.attr in {*PIPE_CALLS, "send"})
            or (isinstance(node.func, ast.Name) and node.func.id in PIPE_CALLS)
        )
    )


def test_a_run_s_child_is_read_and_written_only_through_its_channel() -> None:
    package = Path(__file__).resolve().parents[1] / "src" / "ithax"
    found = {
        f"{path.relative_to(package).as_posix()}:{line}"
        for folder in ("runs", "service")
        for path in sorted((package / folder).rglob("*.py"))
        if path.name != CHANNEL
        for line in pipe_calls(path.read_text(encoding="utf-8"))
    }
    assert not found, f"use ithax.runs.channel.ChildLink: {sorted(found)}"


def test_pipe_calls_finds_each_form() -> None:
    for call in (
        "context.Pipe(duplex=False)",
        "Pipe()",
        "connection.recv()",
        "connection.recv_bytes(10)",
        "connection.send((1,))",
        "connection.send_bytes(data)",
    ):
        assert pipe_calls(f"x = 1\n{call}\n") == [2], call
    assert pipe_calls("send(connection, report)\nlink.give(task)\nlink.take(0.1)\n") == []


# A process that cannot be read has not ended, unless the error says so (three findings of
# the class "a process left behind" in #686, rule 8). ``ithax.runs.proc`` holds every read of
# ``/proc``; asking a group or a process by signal 0 is ``ithax.runs.groups``' fallback.
# A line for a run's ``log.txt`` never decides the run: ``ithax.runs.run_log`` writes them all.
PROC_READER = "runs/proc.py"
SIGNAL_ZERO = "runs/groups.py"
RUN_LOG = "runs/run_log.py"
PROC_FILES = {"stat", "statm", "status", "cmdline"}


def _documentation(tree: ast.Module) -> set[int]:
    """The ids of the strings of ``tree`` that stand alone: docstrings."""
    return {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}


def process_reads(source: str) -> list[int]:
    """The lines of ``source`` that name ``/proc``, join a path with a file of a process in
    it, or import ``psutil``."""
    tree = ast.parse(source)
    documentation = _documentation(tree)
    found: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if re.match(r"/proc(/|$)", node.value) and id(node) not in documentation:
                found.append(node.lineno)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            if isinstance(node.right, ast.Constant) and node.right.value in PROC_FILES:
                found.append(node.lineno)
        elif isinstance(node, ast.Import | ast.ImportFrom):
            names = [getattr(node, "module", None), *(alias.name for alias in node.names)]
            if "psutil" in names:
                found.append(node.lineno)
    return sorted(found)


def signal_zero_calls(source: str) -> list[int]:
    """The lines of ``source`` that ask whether a process or a group is there by signal 0."""
    return sorted(
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and _called(node) in ("kill", "killpg")
        and any(isinstance(given, ast.Constant) and given.value == 0 for given in node.args[1:])
    )


def run_log_names(source: str) -> list[int]:
    """The lines of ``source`` that name ``log.txt`` as a file, not within a longer text."""
    return sorted(
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Constant) and node.value == "log.txt"
    )


@pytest.mark.parametrize(
    ("find", "helper"),
    [(process_reads, PROC_READER), (signal_zero_calls, SIGNAL_ZERO), (run_log_names, RUN_LOG)],
    ids=["/proc", "signal 0", "log.txt"],
)
def test_one_module_reads_processes_and_one_writes_a_run_s_log(
    find: Callable[[str], list[int]], helper: str
) -> None:
    found = {
        path.relative_to(SRC).as_posix(): lines
        for path in sorted(SRC.rglob("*.py"))
        if (lines := find(path.read_text(encoding="utf-8")))
    }
    assert found.pop(helper)  # it still finds what the helper does
    assert not found, f"use ithax.{helper.removesuffix('.py').replace('/', '.')}: {found}"


def test_the_process_and_log_checks_find_each_form() -> None:
    for read in (
        'Path("/proc").iterdir()',
        'Path(f"/proc/{pid}/statm").read_text()',
        'open("/proc/self/status")',
        '(proc / str(pid) / "stat").read_text()',
        "import psutil",
        "from psutil import pid_exists",
    ):
        assert process_reads(f"x = 1\n{read}\n")[:1] == [2], read
    assert (
        process_reads('"""Read from ``/proc``."""\npath.stat()\nlog("/process", status="status")\n')
        == []
    )
    assert signal_zero_calls("os.kill(pid, 0)\nos.killpg(group, 0)\nos.kill(0, 9)\n") == [1, 2]
    assert run_log_names('(folder / "log.txt").open("a")\nLOG = "log.txt"\n') == [1, 2]
    assert run_log_names('hint = "The details are in log.txt."\n') == []


# A model file with a key written twice is refused by every reader (#570; review of PR #688:
# a third reader kept the last value). So a module that names the model file says at each
# strict_json read whether it takes such a key, and reads the model file by no shorter form.
MODEL_FILE_NAMES = {"MODEL_FILE", "_MODEL_FILE", "read_model_file", "model_file", "chain_file"}


def _names(node: ast.AST) -> set[str]:
    """The names, attributes and parameters in ``node``, and a ``"model.json"`` in it as
    ``MODEL_FILE``."""
    found = set()
    for item in ast.walk(node):
        if isinstance(item, ast.Name):
            found.add(item.id)
        elif isinstance(item, ast.Attribute):
            found.add(item.attr)
        elif isinstance(item, ast.arg):
            found.add(item.arg)
        elif isinstance(item, ast.Constant) and item.value == "model.json":
            found.add("MODEL_FILE")
    return found


def undeclared_model_reads(source: str) -> list[int]:
    """The lines of ``source``, when it names the model file, that call ``read_json`` or
    ``parse_json`` without ``unique_keys``, that give a model file ``unique_keys=False``, or
    that read one with ``read_json_file`` or ``read_json_object_file``, which keep the last
    value."""
    tree = ast.parse(source)
    if not _names(tree) & MODEL_FILE_NAMES:
        return []
    lines = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        called = _called(node)
        of_model = bool(set().union(*map(_names, node.args)) & MODEL_FILE_NAMES)
        if called in {"read_json", "parse_json"}:
            given = [item.value for item in node.keywords if item.arg == "unique_keys"]
            refuses = [isinstance(value, ast.Constant) and value.value is True for value in given]
            if not given or (of_model and not all(refuses)):
                lines.append(node.lineno)
        elif called in {"read_json_file", "read_json_object_file"} and of_model:
            lines.append(node.lineno)
    return sorted(lines)


def test_every_reader_of_a_model_file_refuses_a_key_written_twice() -> None:
    found = {
        f"{path.relative_to(SRC).as_posix()}:{line}"
        for path in sorted(SRC.rglob("*.py"))
        if path not in HELPERS
        for line in undeclared_model_reads(path.read_text(encoding="utf-8"))
    }
    assert not found, f"give unique_keys (True for a model file): {sorted(found)}"


def test_undeclared_model_reads_finds_each_form() -> None:
    for call in (
        "read_json(read_model_file(path))",
        "strict_json.read_json(raw)",
        "parse_json(text)",
        "read_json(model_file, unique_keys=False)",
        "read_json_file(folder / MODEL_FILE)",
        'read_json_object_file(folder / "model.json")',
    ):
        assert undeclared_model_reads(f"MODEL_FILE = 1\n{call}\n") == [2], call
    for call in (
        "read_json(read_model_file(path), unique_keys=True)",
        "read_json(raw, unique_keys=False)",
        "read_json_file(folder / SUMMARY_FILE)",
    ):
        assert undeclared_model_reads(f"MODEL_FILE = 1\n{call}\n") == [], call
    assert undeclared_model_reads("read_json(raw)\n") == []


def test_every_caller_of_the_loader_outside_the_model_layer_passes_the_engines() -> None:
    """The model layer knows no engine, and without them a model of an engine that is not
    installed loads (#604)."""
    loaders = {"build_document", "load_document", "load_model", "load_text"}
    found = [
        f"{path.relative_to(SRC).as_posix()}:{node.lineno}"
        for path in sorted(SRC.rglob("*.py"))
        if path.relative_to(SRC).parts[0] != "model"
        for node in ast.walk(ast.parse(path.read_text("utf-8")))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in loaders
        and not any(keyword.arg == "engines" for keyword in node.keywords)
    ]
    assert found == []
