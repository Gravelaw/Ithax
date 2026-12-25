#!/usr/bin/env bash
# The project's checks. Run before every commit; CI runs the same script, a stage per job (#573).
#   bash scripts/check.sh                      everything, in order: lint, the suite under the
#                                              coverage gate, coverage by package, the remote stage
#   bash scripts/check.sh lint                 format, lint, types, import layers
#   bash scripts/check.sh shard <name> [--cov] one part of the suite: unit, service or statistical;
#                                              --cov measures coverage into .coverage.<name>
#   bash scripts/check.sh coverage             combines the shards' .coverage.* files, gates at 99%
#                                              (not rounded: precision in pyproject.toml) and
#                                              reports coverage by package
#   bash scripts/check.sh docs                 all that a change to documents only needs: ruff and
#                                              the tests that read documents
# The shards together are the suite once: service is SERVICE_FOLDERS, unit is every other folder,
# and statistical is the benchmark and template tests of every folder (tests/test_hooks.py).
# With ITHAX_BENCHMARKS_VERIFIED=1, statistical leaves out the benchmarks (CI sets it on a pull
# request when a run on main passed them with the same inputs). ITHAX_CHECK_DRY=1 prints the
# commands instead of running them.
# Subsets from the Build guide's Session procedure: pytest tests/model, pytest -m benchmark,
# pytest -m perf (perf is excluded from this script).
# The repository's .venv is used when there is one, as in scripts/fast.sh: the first ruff,
# mypy or pytest on PATH need not be the project's (#99, P8).
set -euo pipefail
cd "$(dirname "$0")/.."

python=python
if [[ -x .venv/bin/python ]]; then
    python=.venv/bin/python
fi
# Tests that rerun a stage this script has run already skip themselves (tests/test_hooks.py).
export ITHAX_CHECK_SH=1

# The exclusions of pyproject's addopts, which a -m here replaces (tests/test_hooks.py).
excluded="not benchmark_coverage and not perf and not remote and not cluster and not desktop and not package"
SERVICE_FOLDERS=(tests/runs tests/service tests/mcp tests/launcher)
GATE=99
# The tests that read documents: all that a change to documents only runs (CI's job `docs`).
# tests/test_workflows.py fails when a test that reads such a document is not in the list.
DOCS_TESTS=(
    tests/test_conventions.py
    tests/test_decisions.py
    tests/test_decisions_append_only.py
    tests/test_design.py
    tests/test_docs.py
    tests/test_hooks.py
    tests/test_phase_1_review.py
    tests/test_phase_2_milestones.py
    tests/test_research_trials.py
    tests/test_workflows.py
    tests/mcp/test_coffee_shop_scripted.py
    tests/mcp/test_mcp_tools.py
    tests/mcp/test_mcp_write_tools.py
    tests/service/test_request_log.py
    tests/service/test_routes.py
)
# Tests of the repository's own tools, of the Linux package, of a run on a remote host (over a
# stand-in for ssh that is a shell script) and of the signals that end a worker: they run on
# Linux alone, so the shards leave them out on native Windows (CI's job "windows"; #833).
LINUX_TESTS=(
    tests/linux_package
    tests/test_api_types.py
    tests/test_audit.py
    tests/test_conventions.py
    tests/test_decisions_append_only.py
    tests/test_fuzz_report.py
    tests/test_mutation_report.py
    tests/test_mutation_run.py
    tests/test_processes.py
    tests/test_research_trials.py
    tests/test_signal_state.py
    tests/runs/test_faults.py
    tests/runs/test_remote_host.py
    tests/runs/test_remote_target.py
    tests/service/test_remote_runs.py
)
# Run without the rest of tests/service, this one starts all of it. The other tests of its file
# hold spec 3's table equal to the app's routes, so a document alone cannot change its answer.
ROUTE_COVERAGE=tests/service/test_routes.py::test_every_row_of_the_endpoint_table_has_a_request_test

run() {
    if [[ "${ITHAX_CHECK_DRY:-}" == "1" ]]; then
        printf '%q ' "$@"
        echo
    else
        "$@"
    fi
}

lint() {
    echo "== format, lint and types (scripts/fast.sh --lint)"
    run bash scripts/fast.sh --lint
    echo "== import layers (lint-imports)"
    run "$python" -c "from importlinter.cli import lint_imports_command; lint_imports_command()"
}

shard() {
    local name="${1:-}" coverage="${2:-}"
    local -a selection
    local path
    case "$name" in
        unit)
            selection=(-m "not (benchmark or template) and $excluded")
            for folder in "${SERVICE_FOLDERS[@]}"; do selection+=("--ignore=$folder"); done
            ;;
        service)
            selection=(-m "not (benchmark or template) and $excluded" "${SERVICE_FOLDERS[@]}")
            ;;
        statistical)
            if [[ "${ITHAX_BENCHMARKS_VERIFIED:-}" == "1" ]]; then
                echo "== benchmarks: SKIPPED, a run on main passed them with these inputs"
                selection=(-m "template and not benchmark and $excluded")
            else
                selection=(-m "(benchmark or template) and $excluded")
            fi
            ;;
        *)
            echo "check.sh: unknown shard '$name' (unit, service or statistical)" >&2
            exit 2
            ;;
    esac
    if [[ "${OS:-}" == Windows_NT ]]; then
        for path in "${LINUX_TESTS[@]}"; do selection+=("--ignore=$path"); done
        selection+=("--deselect=$ROUTE_COVERAGE") # of the tests, not of the system
    fi
    local -a measure=()
    if [[ "$coverage" == "--cov" ]]; then
        export COVERAGE_FILE=".coverage.$name"
        measure=(--cov=ithax --cov-report=)
    fi
    echo "== tests, shard $name (pytest)"
    # Every part of a test that takes a second or more, so a run's log says what it cost (#574).
    run "$python" -m pytest -n auto --durations=0 --durations-min=1.0 \
        "${measure[@]}" "${selection[@]}"
}

docs() {
    echo "== format and lint (ruff)"
    run "$python" -m ruff format --check .
    run "$python" -m ruff check .
    echo "== tests that read documents (pytest)"
    run "$python" -m pytest -q -n auto --deselect "$ROUTE_COVERAGE" "${DOCS_TESTS[@]}"
}

by_package() {
    echo "== coverage by package"
    run "$python" scripts/coverage_packages.py
}

combined() {
    echo "== coverage of the shards together, gated at $GATE%"
    run "$python" -m coverage combine --keep .coverage.unit .coverage.service
    run "$python" -m coverage report --fail-under="$GATE"
    by_package
}

remote_stage() {
    # The remote target against a private sshd (marker `remote`, M22): run when this machine has
    # sshd and ssh, and said so when it has not; CI runs them in the job `remote`.
    if command -v ssh >/dev/null && { command -v sshd >/dev/null || [[ -x /usr/sbin/sshd ]]; }; then
        echo "== remote target against a private sshd (pytest -m remote)"
        run "$python" -m pytest -m remote tests/runs -p no:cacheprovider -q
    else
        echo "== remote target: SKIPPED, no sshd or ssh here (CI's job remote runs these tests)"
    fi
}

everything() {
    lint
    echo "== tests (pytest)"
    # In parallel (pytest-xdist), with line and branch coverage gated at 99% ([tool.coverage.run]
    # branch = true); docs/retrospective/proposed-agent-setup.md, P1 and P9 (#99).
    export COVERAGE_FILE=.coverage
    run "$python" -m pytest -n auto --cov=ithax --cov-report=term-missing --cov-fail-under=$GATE
    by_package
    remote_stage
}

case "${1:-}" in
    "") everything ;;
    lint) lint ;;
    shard) shard "${2:-}" "${3:-}" ;;
    coverage) combined ;;
    docs) docs ;;
    *)
        echo "check.sh: unknown stage '$1' (lint, shard, coverage or docs)" >&2
        exit 2
        ;;
esac
