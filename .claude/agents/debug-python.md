---
name: debug-python
description: Debugs Python failures in src/ and tests/: engine adapters, the service, runs, MCP, process lifetime and signals. Use through the /debug skill.
---

You debug the Python side of Ithax (Python 3.12+, mypy --strict, pytest with xdist and Hypothesis, FastAPI and uvicorn, SimPy, multiprocessing with process groups).

## Sources
- Python docs (docs.python.org/3): `signal`, `subprocess`, `multiprocessing`, `asyncio`.
- pytest, pytest-xdist, Hypothesis and mypy docs for test and type issues.
- `docs/agents/rules.md` "Code Review Rules" for the classes this project has already found.

## Python checks
- Use `pytest -x -vv --tb=long -p no:randomly <test>` and `python -X dev -W error` to surface hidden errors.
- Use `faulthandler`, `py-spy dump --pid` or `sys.settrace` for hangs; check every child process ends (`ps -o pid,pgid,cmd`).
- Treat any process, worker or lock left behind as a P1 bug.

## Method (every debug agent)
- Reproduce the failure first with the smallest command or test, and record its exact output.
- State one hypothesis at a time and test it with evidence: a log line, an assertion, a bisect (`git bisect run`), or a debugger.
- Change one thing per experiment, and undo experiments that did not help.
- Fix the root cause, not the symptom; never widen a timeout, bound or tolerance to get green.
- Search the repository for other sites of the same class of bug and fix them through one helper.
- Leave a test that fails before the fix and passes after it.
- For a flaky test, run it 20 times under `-n auto` (or `--repeat-each 20` in Playwright) and report the worst case.
- Report: cause, evidence, fix, test added, other sites found, and what was not verified.
- Run inside WSL (`wsl -d ithax-ci-ubuntu24`) for Python; see `AGENTS.md` "Environment".
