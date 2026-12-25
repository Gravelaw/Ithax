"""Scheduled workflows stop their long work cleanly and still report (review of PR #331).

A workflow's ``timeout-minutes`` cancels a job, and a cancelled job runs no step on
``failure()``: the fuzz run's hang filed no issue. A step's limit signals the shell, not the
tool, which kept running while the report read its files (review of PR #334). So in a
workflow that runs on a schedule, each long tool (``pytest``, ``mutmut run``) is run under
``timeout --signal=INT`` with a time below its step's and its job's limits, and each step that
reports a failure also runs when the job was cancelled. The weekly mutation run stops mutmut
itself, in ``scripts/mutation_run.py``: ``tests/test_mutation_run.py`` holds how, and
``tests/test_mutation_report.py`` its limits.
"""

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from lane_files import CHECKS, docs_lane_tests, outside_the_list, path_filter

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"

#: Commands that run long enough to meet a time limit.
LONG_TOOLS = re.compile(r"(?<![\w.-])(?:pytest|mutmut run)\b")
#: The wrapper that stops one cleanly: SIGINT at the limit, SIGKILL some time later.
WRAPPED = re.compile(r"timeout --signal=INT --kill-after=\d+m (\d+)m\b")
LIMIT = re.compile(r"^\s*(?:- )?timeout-minutes: (\d+)\s*$")


def scheduled(text: str) -> bool:
    return re.search(r"^on:\n(?:\s.*\n)*?\s+schedule:", text, re.MULTILINE) is not None


def problems(text: str) -> list[str]:
    """What a scheduled workflow's text does against the rule, by line."""
    found: list[str] = []
    limits: list[int] = []
    lines = text.splitlines()
    for number, line in enumerate(lines, start=1):
        limit = LIMIT.match(line)
        if limit:
            limits.append(int(limit.group(1)))
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        if LONG_TOOLS.search(stripped) and not stripped.startswith(("- name:", "name:")):
            # The wrapper may end the line before (a continued command).
            command = (lines[number - 2].strip() + " " + stripped) if number > 1 else stripped
            wrapped = WRAPPED.search(command)
            if wrapped is None:
                found.append(f"{number}: a long tool not under timeout --signal=INT")
            elif limits and int(wrapped.group(1)) >= min(limits[-2:]):
                found.append(f"{number}: its timeout is not below the step's and job's limits")
        if re.match(r"^\s*(?:- )?if: .*\bfailure\(\)", line) and "cancelled()" not in line:
            found.append(f"{number}: a report on failure() that a cancelled job skips")
    return found


def test_scheduled_workflows_stop_long_tools_cleanly_and_report() -> None:
    found = {
        path.name: problems(path.read_text(encoding="utf-8"))
        for path in sorted(WORKFLOWS.glob("*.yml"))
        if scheduled(path.read_text(encoding="utf-8"))
    }
    assert found and all(not lines for lines in found.values()), found


def test_problems_finds_each_way_out() -> None:
    job = "on:\n  schedule:\n    - cron: x\njobs:\n  a:\n    timeout-minutes: 30\n    steps:\n"
    assert scheduled(job) and not scheduled("on:\n  push:\n")
    bare = job + "      - timeout-minutes: 25\n        run: pytest tests\n"
    assert problems(bare) == ["9: a long tool not under timeout --signal=INT"]
    good = (
        job
        + "      - timeout-minutes: 25\n"
        + "        run: timeout --signal=INT --kill-after=2m 20m pytest\n"
    )
    assert problems(good) == []
    late = good.replace(" 20m pytest", " 25m pytest")
    assert problems(late) == ["9: its timeout is not below the step's and job's limits"]
    continued = (
        job
        + "      - run: |\n"
        + "          timeout --signal=INT --kill-after=2m 20m \\\n"
        + "            mutmut run\n"
    )
    assert problems(continued) == []
    assert problems(job + "      - if: failure()\n") == [
        "8: a report on failure() that a cancelled job skips"
    ]
    assert problems(job + "      - if: failure() || cancelled()\n") == []


#: String literals one after another, as a path is put together: ``"docs" / "x"``, ``"docs", "x"``.
#: One that starts a path of its own is the next item of a list.
REST = r"""(?:\s*[/,]\s*["'](?!docs|\.claude|\.github)[^"'\n]+["'])*"""
#: A path below ``docs/`` or an agent folder that a file names, whole or in parts.
BELOW = re.compile(
    r"""(?:(?<!["'])["'](?:\.\./)*|\}/)(?:docs|\.claude|\.github)(?:/[^"'`\s]*)?["'`]""" + REST
)
#: A file below the repository's folder: ``ROOT / "x.md"``, ``join(ROOT, "ui", "README.md")``.
BELOW_ROOT = re.compile(
    r"""(?:ROOT|REPOSITORY|parents\[\d\]|parent)(?:\s*[/,]\s*|\.joinpath\(\s*)(["'][^"'\n]+["']"""
    + REST
    + ")"
)
#: The same, relative to the file that names it: ``"../README.md"``, ``"../README.md?raw"``.
RELATIVE = re.compile(r"""["'](?:\.\./)+((?!docs/)[\w/]+\.md)["'?]""")
#: The same after the root's name in a string: ``f"{ROOT}/README.md"``.
INTERPOLATED = re.compile(r"""(?:ROOT|REPOSITORY)\}/((?!docs/)[\w/]+\.md)["'`?]""")


def named_paths(source: str) -> list[str]:
    """The paths of the repository that ``source`` (Python or TypeScript) names. A folder kept
    in a name of its own (``ROOT / "docs"``) counts as all of it."""
    found = {match.start(): match.group().replace("}/", '"') for match in BELOW.finditer(source)}
    for match in BELOW_ROOT.finditer(source):
        found.setdefault(match.start(1), match.group(1))
    for pattern in (RELATIVE, INTERPOLATED):
        for match in pattern.finditer(source):
            found[match.start()] = f'"{match.group(1)}"'
    paths = []
    for _, text in sorted(found.items()):
        path = ""
        for part in re.findall(r"""["']([^"'`\n]+)["'`]""", text):
            if is_file(path):  # The next item of a list, not the rest of the path.
                paths.append(path)
                path = ""
            path = f"{path}/{part}" if path else re.sub(r"^(?:\.\./)+", "", part)
        paths.append(path if is_file(path) else f"{path}/")
    return paths


def is_file(path: str) -> bool:
    """Whether the last part of ``path`` has an ending, as a file's name has."""
    return "." in path.rsplit("/", 1)[-1][1:]


#: Reads spec 3's table only for the route check at a session's end, whose answer a document
#: alone cannot change (``ROUTE_COVERAGE`` in ``scripts/check.sh``); every service test loads it.
NOT_FOLLOWED = frozenset({"tests/xdist_routes.py"})


def readers_of(files: dict[str, str], name: str) -> set[str]:
    """``name`` if pytest runs it itself, else every such file that imports the helper ``name``
    or runs it by its file name, straight or through other helpers. A ``conftest.py`` counts: it
    acts on its whole folder."""
    readers: set[str] = set()
    seen, left = {name, *NOT_FOLLOWED}, [name]
    while left:
        current = Path(left.pop())
        if current.name.startswith("test_") or current.name == "conftest.py":
            readers.add(current.as_posix())
            continue
        found = {
            other
            for other, source in files.items()
            if current.stem in source
            and (
                f'{current.name}"' in source
                or any(module.split(".")[-1] == current.stem for module in imported(source))
            )
        }
        left.extend(found - seen)
        seen |= found
    return readers


def outside_the_lane(files: dict[str, str], lane: set[str]) -> list[str]:
    """Each test file outside ``lane`` that names a path a docs-only change may change, itself
    or through a helper it imports: such a change runs the lane only, so that test would not
    see it (#573)."""
    found: list[str] = []
    for name, source in sorted(files.items()):
        named = documents_named(source)
        readers = readers_of(files, name) if named else set()
        # A helper that nothing imports may be loaded in another way, as a plugin is.
        if named and (not readers or not readers <= lane):
            found.extend(f"{name}: {path}" for path in named)
    return found


def test_every_test_that_reads_documents_runs_in_the_docs_lane() -> None:
    lane = docs_lane_tests()
    assert "tests/test_docs.py" in lane and "tests/test_decisions.py" in lane
    assert all((ROOT / name).is_file() for name in lane), lane
    files = {
        path.relative_to(ROOT).as_posix(): path.read_text("utf-8")
        for path in (ROOT / "tests").rglob("*.py")
    }
    assert outside_the_lane(files, lane) == []


def documents_named(source: str) -> list[str]:
    """The paths ``source`` names that a docs-only change may change."""
    light, heavy = path_filter("light"), path_filter("heavy")
    return [p for p in named_paths(source) if light.match(p) and not heavy.match(p)]


def test_the_interface_reads_no_document() -> None:
    """The job ``docs`` runs none of the interface's tests, so its files read no document that
    a docs-only change may change (#775). Its end-to-end tests read spec 3's endpoint table
    through ``tests/service/request_log.py``: the lane holds that table equal to the routes."""
    sources = {
        path.relative_to(ROOT).as_posix(): path.read_text("utf-8")
        for pattern in ("*.ts", "*.tsx")
        for folder in ("src", "e2e", "plugins", "perf", ".")
        for path in (ROOT / "ui" / folder).glob(pattern if folder == "." else f"**/{pattern}")
    }
    assert "ui/vite.config.ts" in sources
    tokens = "docs/design/tokens.json"
    assert tokens in named_paths(sources["ui/src/theme/tokens.ts"])
    assert tokens in named_paths(sources["ui/e2e/states.spec.ts"])
    assert {name: found for name, text in sources.items() if (found := documents_named(text))} == {}


@pytest.mark.parametrize(
    ("source", "named"),
    [
        ('import t from "../../docs/design/flows.md"', ["docs/design/flows.md"]),
        ('join(REPOSITORY_ROOT, "docs", "design", "flows.md")', ["docs/design/flows.md"]),
        ("join(ROOT, 'docs/specs/3.md')", ["docs/specs/3.md"]),
        ('DOCS = ROOT / "docs"\nDOCS / "specs"', ["docs/"]),
        ('ROOT.joinpath("docs", "specs", "3.md")', ["docs/specs/3.md"]),
        ('ROOT / "ui" / "README.md"', ["ui/README.md"]),
        ('Path(__file__).parents[1] / "README.md"', ["README.md"]),
        ('ROOT.joinpath("ui", "README.md")', ["ui/README.md"]),
        ('join(REPOSITORY_ROOT, "README.md")', ["README.md"]),
        ('REPOSITORY / "AGENTS.md"', ["AGENTS.md"]),
        ('import text from "../../README.md?raw"', ["README.md"]),
        ("read(`${REPOSITORY_ROOT}/docs/specs/3.md`)", ["docs/specs/3.md"]),
        ('open(f"{ROOT}/docs/specs/3.md")', ["docs/specs/3.md"]),
        ('(".github/workflows/checks.yml", "docs/specs/3.md")', ["docs/specs/3.md"]),
        ('["docs/design/tokens.json", "docs/x.md"]', ["docs/x.md"]),
        ("read(`${REPOSITORY_ROOT}/README.md`)", ["README.md"]),
        ('open(f"{ROOT}/ui/README.md")', ["ui/README.md"]),
        ('["docs/design/tokens.json", "README.md"]', ["README.md"]),
        ('("docs/specs/3.md", "AGENTS.md", "x.py")', ["docs/specs/3.md", "AGENTS.md"]),
        ("read(`${folder}/README.md`)", []),
        ('ROOT / ".claude" / "skills"', [".claude/skills/"]),
        ('ROOT / ".github" / "pull_request_template.md"', [".github/pull_request_template.md"]),
        ('join(ROOT, "docs", "design", "tokens.json")', []),
        ('ROOT / "LICENSE"', []),
        ('ROOT / ".github" / "workflows"', []),
        ('tmp_path / "README.md"', []),
        ("/** `docs/design/flows.md` */", []),
    ],
)
def test_each_way_of_naming_a_document_is_found(source: str, named: list[str]) -> None:
    assert documents_named(source) == named


def test_the_path_filter_sorts_documents_from_what_the_app_ships() -> None:
    light, heavy = path_filter("light"), path_filter("heavy")
    documents = (
        *("docs/specs/3-desktop-app.md", "docs/design/flows.md", "docs/design/wireframes/a.svg"),
        *("docs/research/x.md", "README.md", "ui/README.md", ".claude/agents/tester.md"),
    )
    code = (
        *(
            "docs/design/tokens.json",
            "LICENSE",
            "templates/coffee_shop/lesson.md",
            "ui/src/main.tsx",
        ),
        *("tests/decisions_fixtures/base.md", "src/README.md", "scripts/check.sh"),
    )
    assert [p for p in documents if not light.match(p) or heavy.match(p)] == []
    assert [p for p in code if light.match(p) and not heavy.match(p)] == []


def test_outside_the_lane_finds_each_way_of_naming_a_document() -> None:
    lane = {"tests/test_docs.py"}
    files = {
        "tests/test_docs.py": 'ROOT / "docs" / "research"\nimport helper_in\n',
        "tests/helper_in.py": 'ROOT / "docs" / "research"',
        "tests/helper_out.py": 'ROOT / "docs" / "decisions"',
        "tests/test_f.py": "from helper_out import x\n",
        "tests/test_a.py": 'ROOT / "docs" / "research" / "x.md"',
        "tests/test_b.py": '"docs/decisions/x.md"',
        "tests/test_c.py": 'ROOT / ".claude" / "skills"',
        "tests/test_d.py": 'ROOT / "AGENTS.md"',
        "tests/test_e.py": '"docs/design/tokens.json", ROOT / ".claude" / "settings.json"',
        "tests/a/table.py": 'ROOT / "docs" / "specs" / "3.md"',
        "tests/a/check.py": "def run():\n    from a.table import rows\n",
        "tests/a/test_g.py": "from a import check\n",
        "tests/b/names.py": 'ROOT / "docs" / "specs" / "4.md"',
        "tests/b/conftest.py": "import names\n",
        "tests/plugin.py": 'ROOT / "docs" / "decisions"',
        "tests/script.py": 'ROOT / "docs" / "decisions"',
        "tests/test_h.py": 'SCRIPT = HERE / "script.py"\n',
    }
    assert outside_the_lane(files, lane) == [
        "tests/a/table.py: docs/specs/3.md",
        "tests/b/names.py: docs/specs/4.md",
        "tests/helper_out.py: docs/decisions/",
        "tests/plugin.py: docs/decisions/",
        "tests/script.py: docs/decisions/",
        "tests/test_a.py: docs/research/x.md",
        "tests/test_b.py: docs/decisions/x.md",
        "tests/test_c.py: .claude/skills/",
        "tests/test_d.py: AGENTS.md",
    ]


def test_a_document_a_lane_test_opens_outside_the_list_is_found() -> None:
    """The other direction (#573): ``tests/lane_files.py`` records what the lane opens."""
    inside = ["docs/a/b.md", "docs/specs/1.md", "AGENTS.md", ".claude/skills/x/SKILL.md"]
    opened = {str(ROOT / name) for name in [*inside, "notes/x.md", "src/ithax/files.py"]}
    assert outside_the_list(opened | {"/elsewhere/x.md"}) == ["notes/x.md"]


def lane_session(tmp_path: Path, files: dict[str, str]) -> tuple[dict[str, str], str]:
    """Run ``files`` as a pytest session with the recorder: each test's result, and its output."""
    here = (
        "import os, pathlib, lane_files, mutation_tree\n"
        "mutation_tree.ROOT = mutation_tree.TESTS = pathlib.Path(__file__).parent\n"
        "lane_files.TESTS = f'{mutation_tree.TESTS}{os.sep}'\n"
    )
    files = {**files, "conftest.py": here + files["conftest.py"]}
    for name, source in files.items():
        (tmp_path / name).write_text(source, encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "lane_files", "-p", "no:cacheprovider", "-rA", "."],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(ROOT / "tests")},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    states = re.findall(r"^(PASSED|FAILED) \S+::(\w+)", done.stdout, re.MULTILINE)
    return {name: state for state, name in states}, done.stdout


def test_the_lane_check_fails_a_lane_test_at_import_and_at_run(tmp_path: Path) -> None:
    """A session of its own whose lane is two files: one opens a document outside the list
    as it is imported, the other as it runs. A third file, outside the lane, may."""
    lesson = "templates/coffee_shop/lesson.md"
    read = f"open({str(ROOT / lesson)!r}).close()"
    files = {
        "test_at_import.py": f"{read}\ndef test_a(): pass\n",
        "test_at_run.py": f"def test_b():\n    {read}\ndef test_c(): pass\n",
        "test_other.py": f"def test_d():\n    {read}\n",
        "conftest.py": "import lane_files as f\nf.FULL_RUN.clear()\n"
        "f._watched = lambda p: True\n"
        "f._in_lane = lambda p: p.stem != 'test_other'\n",
        "pytest.ini": "[pytest]\n",
    }
    found, printed = lane_session(tmp_path, files)
    assert found == {"test_a": "FAILED", "test_b": "FAILED", "test_c": "PASSED", "test_d": "PASSED"}
    assert f"opened documents outside its list: ['{lesson}']" in printed


def test_a_test_outside_the_lane_may_open_no_document(tmp_path: Path) -> None:
    """The recorder sees the file however its path is written (review of #785)."""
    read = f"open({str(ROOT / 'docs' / 'specs' / 'overview.md')!r}).close()"
    files = {
        "test_at_import.py": f"{read}\ndef test_a(): pass\n",
        "test_at_run.py": f"def test_b():\n    {read}\ndef test_c(): pass\n",
        "test_ids.py": "import pytest\n"
        f"def read(value):\n    {read}\n    return 'x'\n"
        "@pytest.mark.parametrize('value', [1], ids=read)\ndef test_e(value): pass\n",
        "test_lane.py": f"def test_d():\n    {read}\n",
        "conftest.py": "import lane_files as f\nf._watched = lambda p: True\n"
        "f._in_lane = lambda p: p.stem == 'test_lane'\n",
        "pytest.ini": "[pytest]\n",
    }
    states, printed = lane_session(tmp_path, files)
    assert states == {
        "test_a": "FAILED",
        "test_b": "FAILED",
        "test_c": "PASSED",
        "test_d": "PASSED",
        "test_e": "FAILED",
    }
    assert "outside the docs lane opened documents: ['docs/specs/overview.md']" in printed


def test_what_a_helper_opens_at_import_counts_for_each_test_that_imports_it(tmp_path: Path) -> None:
    """Python imports it once, for the lane's test that comes first (#801)."""
    read = f"open({str(ROOT / 'docs' / 'specs' / 'overview.md')!r}).close()"
    files = {
        "helper.py": f"{read}\n",
        "through.py": "import helper\n",
        "test_a_lane.py": "import helper\ndef test_a(): pass\n",
        "test_b.py": "import through\ndef test_b(): pass\n",
        "test_c.py": "def test_c(): pass\n",
        "conftest.py": "import lane_files as f\n"
        "f._watched = lambda p: True\n"
        "f._in_lane = lambda p: p.stem == 'test_a_lane'\n",
        "pytest.ini": "[pytest]\n",
    }
    states, _ = lane_session(tmp_path, files)
    assert states == {"test_a": "PASSED", "test_b": "FAILED", "test_c": "PASSED"}


def test_the_plugins_load_in_a_tree_without_the_workflows(tmp_path: Path) -> None:
    """P2-1 of the review of PR #669: mutmut runs the tests in a copy without ``.github/``,
    where the lane check stopped pytest before it collected anything."""
    tests = tmp_path / "tests"
    tests.mkdir()
    for name in ("child_coverage.py", "lane_files.py", "mutation_tree.py", "xdist_routes.py"):
        (tests / name).write_text((ROOT / "tests" / name).read_text("utf-8"), encoding="utf-8")
    (tests / "test_docs.py").write_text("def test_a(): pass\n", encoding="utf-8")
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "xdist_routes", "-p", "no:cacheprovider", "tests"],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(tests)},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0 and "1 passed" in done.stdout, done.stdout + done.stderr


def benchmark_key() -> list[str]:
    """The path patterns whose files the benchmark cache key hashes (#574)."""
    (listed,) = re.findall(r"BENCHMARK_KEY=.*hashFiles\(([^)]*)\)", CHECKS.read_text("utf-8"))
    return re.findall(r"'([^']+)'", listed)


def hashed(path: str, patterns: list[str]) -> bool:
    """Whether a pattern matches ``path``: ``**`` crosses folders and ``*`` does not."""
    for pattern in patterns:
        parts = re.split(r"(\*\*|\*)", pattern)
        glob = {"**": ".*", "*": "[^/]*"}
        if re.fullmatch("".join(glob.get(part, re.escape(part)) for part in parts), path):
            return True
    return False


def imported(source: str) -> set[str]:
    """Every module ``source`` may import, at any depth: ``from a import b`` gives a, a.b."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def direct_inputs(name: str, sources: dict[str, str]) -> set[str]:
    """The files of ``sources`` that ``name`` imports, and, for a test, ``<folder>/x`` for
    each folder it may read (``... / "examples"``)."""
    found = set()
    for module in imported(sources[name]):
        for base in ("src", "tests", Path(name).parent.as_posix()):
            stem = f"{base}/{module.replace('.', '/')}"
            found |= {f"{stem}.py", f"{stem}/__init__.py"} & sources.keys()
    if name.startswith("tests/"):
        found |= {f"{folder}/x" for folder in re.findall(r'/ "([a-z_]+)[/"]', sources[name])}
    return found


def unhashed_inputs(root: Path, patterns: list[str]) -> list[str]:
    """Each input, direct or through imports, of a file that holds a benchmark test and that
    ``patterns`` leave out: a pull request changing only that input would skip the benchmark
    (review of PR #660)."""
    sources = {
        path.relative_to(root).as_posix(): path.read_text("utf-8")
        for top in ("src", "tests")
        for path in (root / top).rglob("*.py")
    }
    marked = re.compile(r"^\s*(?:@|pytestmark\b.*)pytest\.mark\.benchmark\b", re.MULTILINE)
    waiting = [name for name in sorted(sources) if marked.search(sources[name])]
    assert waiting
    seen: set[str] = set()
    while waiting:  # bound: each file is taken once
        name = waiting.pop()
        if name in seen:
            continue
        seen.add(name)
        if name in sources:
            waiting += direct_inputs(name, sources)
    return [
        name
        for name in sorted(seen)
        if not hashed(name, patterns) and (name in sources or (root / name).parent.is_dir())
    ]


def test_the_benchmark_key_hashes_every_input_of_the_benchmarks() -> None:
    patterns = benchmark_key()
    assert unhashed_inputs(ROOT, patterns) == []
    # How the shard is chosen decides whether a benchmark runs at all.
    assert hashed("scripts/check.sh", patterns)


def test_a_benchmark_is_skipped_only_for_the_exact_key_of_a_pass_on_main() -> None:
    """Any doubt runs the benchmarks (#574): another Python or runner system, a change to this
    workflow, a cache that is missing or matches in part; only a push records a pass."""
    text = CHECKS.read_text("utf-8")
    assert hashed(".github/workflows/checks.yml", benchmark_key())
    (key,) = re.findall(r"BENCHMARK_KEY=(.*?)\$\{\{ hashFiles", text)
    assert "$ImageOS" in key and "steps.python.outputs.python-version" in key
    step = text.split("- name: Look for a pass of these benchmarks on main\n", 1)[1]
    look = step.split("\n      - ", 1)[0]
    assert "github.event_name == 'pull_request'" in look and "restore-keys" not in look
    assert "ITHAX_BENCHMARKS_VERIFIED: ${{ steps.verified.outputs.cache-hit == 'true' " in text
    saves = [part.split("\n      - ", 1)[0] for part in text.split("- name: ")[1:]]
    recording = [part for part in saves if part.startswith(("Record the pass", "Save the record"))]
    assert len(recording) == 2
    assert all("&& github.event_name == 'push'" in part for part in recording)


def test_unhashed_inputs_finds_a_package_a_helper_and_a_folder(tmp_path: Path) -> None:
    files = {
        "src/ithax/findings/__init__.py": "",
        "src/ithax/findings/rules.py": "from ithax.model import units\n",
        "src/ithax/model/__init__.py": "",
        "src/ithax/model/units.py": "",
        "examples/a.json": "",
        "tests/runs/helper.py": "def f():\n    from ithax.findings import rules\n",
        "tests/runs/test_a.py": (
            'import helper\nX = ROOT / "examples"\n\n@pytest.mark.benchmark\ndef test_x(): ...\n'
        ),
        "tests/runs/test_b.py": 'from absent import x\nY = ROOT / "nowhere"\n',
    }
    for name, source in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(source, encoding="utf-8")
    assert unhashed_inputs(tmp_path, ["src/ithax/model/**", "tests/*.py", "tests/runs/**"]) == [
        "examples/x",
        "src/ithax/findings/__init__.py",
        "src/ithax/findings/rules.py",
    ]
    assert unhashed_inputs(tmp_path, ["src/**", "examples/**", "tests/runs/*"]) == []
