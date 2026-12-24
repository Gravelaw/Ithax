"""The dependency audit and the monthly update (#572): ``scripts/audit.sh`` reports what each
tool found and fails, ``.github/workflows/audit.yml`` runs it weekly and files an issue, and
``.github/dependabot.yml`` puts every ecosystem in one pull request a month."""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "audit.yml"
DEPENDABOT = ROOT / ".github" / "dependabot.yml"


def audit(tmp_path: Path, **outcomes: str) -> tuple[int, str, list[str]]:
    """Run the script with stand-ins for its tools, each doing the shell line ``outcomes``
    gives it; the exit status, the report and each call as ``<folder> <tool> <arguments>``."""
    tools = tmp_path / "bin"
    tools.mkdir()
    calls = tmp_path / "calls"
    for tool in ("uv", "npm", "cargo"):
        stand_in = tools / tool
        stand_in.write_text(
            f'#!/bin/sh\necho "$(basename "$PWD") {tool} $*" >> "{calls}"\n'
            f"{outcomes.get(tool, 'exit 0')}\n",
            encoding="utf-8",
        )
        stand_in.chmod(0o755)
    done = subprocess.run(
        ["bash", str(ROOT / "scripts" / "audit.sh")],
        env={**os.environ, "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}"},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    return done.returncode, done.stdout, calls.read_text("utf-8").splitlines()


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_the_audit_covers_what_ships_and_passes_when_nothing_is_found(tmp_path: Path) -> None:
    status, report, calls = audit(tmp_path)
    assert status == 0 and report.count("nothing found") == 4
    python, ui, desktop, rust = calls
    assert "-r packaging/linux/requirements.lock" in python and "--require-hashes" in python
    assert ui == "ui npm audit --omit=dev --package-lock-only"
    assert desktop == "desktop npm audit --omit=dev --package-lock-only"
    assert rust.endswith("cargo audit --file desktop/src-tauri/Cargo.lock")
    for name in ("packaging/linux/requirements.lock", "desktop/src-tauri/Cargo.lock"):
        assert (ROOT / name).is_file()


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_a_finding_or_a_tool_that_fails_is_reported_and_the_rest_still_run(tmp_path: Path) -> None:
    status, report, calls = audit(
        tmp_path,
        uv="echo 'fastapi 0.1 CVE-2026-1'; exit 1",
        cargo="echo no such command >&2; exit 101",
    )
    assert status == 1 and len(calls) == 4
    assert "requirements.lock: exit status 1\n\n```\nfastapi 0.1 CVE-2026-1\n```" in report
    assert "Cargo.lock: exit status 101\n\n```\nno such command\n```" in report
    assert report.count("nothing found") == 2


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_a_distribution_that_could_not_be_audited_fails_the_run(tmp_path: Path) -> None:
    """The review of PR #673: pip-audit 2.10.1 exits 0 for a release PyPI no longer has, unless
    it is given ``--strict``; the stand-in does the same."""
    skipped = "gone-dist: Dependency not found on PyPI and could not be audited"
    status, report, _ = audit(
        tmp_path, uv=f"echo '{skipped}'; case \" $* \" in *' --strict '*) exit 1;; esac"
    )
    assert status == 1
    assert f"requirements.lock: exit status 1\n\n```\n{skipped}\n```" in report


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_four_long_outputs_fit_in_an_issue(tmp_path: Path) -> None:
    long = "head -c 100000 /dev/zero | tr '\\0' x; exit 1"
    _, report, _ = audit(tmp_path, uv=long, npm=long, cargo=long)
    assert 50_000 < len(report) < 60_000


def test_the_workflow_runs_weekly_and_files_an_issue() -> None:
    text = WORKFLOW.read_text("utf-8")
    on = text.split("\non:\n", 1)[1].split("\n\n", 1)[0]
    assert re.search(r'cron: "\d+ \d+ \* \* [0-6]"', on) and "workflow_dispatch:" in on
    assert "pull_request" not in on and "push" not in on
    assert "bash scripts/audit.sh" in text and "issues: write" in text
    assert "if: (failure() || cancelled())" in text


def test_the_updates_are_one_pull_request_a_month() -> None:
    text = DEPENDABOT.read_text("utf-8")
    ecosystems = re.findall(r"package-ecosystem: (\w+)", text)
    assert ecosystems == ["uv", "npm", "cargo"]
    assert text.count("multi-ecosystem-group: dependencies") == len(ecosystems)
    assert text.count("interval:") == 1 and "interval: monthly" in text
    for folder in ("ui/package-lock.json", "desktop/package-lock.json", "uv.lock"):
        assert (ROOT / folder).is_file()


def test_the_node_types_stay_on_the_node_that_ci_runs() -> None:
    """CI, the types and the update's ignored versions move together (#707)."""
    workflows = "".join(
        path.read_text("utf-8") for path in (ROOT / ".github" / "workflows").glob("*.yml")
    )
    versions = set(re.findall(r'node-version: "(\d+)"', workflows))
    assert len(versions) == 1
    node = int(versions.pop())
    package = (ROOT / "ui" / "package.json").read_text("utf-8")
    assert re.search(rf'"@types/node": "{node}\.', package)
    assert re.search(rf'"node": ">={node}\.', package)
    ignored = rf'dependency-name: "@types/node"\n\s+versions: \[">={node + 1}"\]'
    assert re.search(ignored, DEPENDABOT.read_text("utf-8"))


def test_every_fragile_pin_has_a_canary() -> None:
    for name in ("pysd", "pymoo", "mesa", "pyarrow"):
        assert (ROOT / "tests" / "canaries" / f"test_{name}.py").is_file()
