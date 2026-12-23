---
name: debug
description: Hand a bug to a dedicated debug agent. Use when a failure survives two fix attempts, a test is flaky, or the cause is unclear. Picks the agent by language or area and gives it a reproduction.
---

# Debug

1. Check headroom with `headroom doctor --port 8787` (the `proxy` and `claude` rows must pass); if not, run `headroom install start` or tell the orchestrator.
2. Write the smallest command that reproduces the failure, with its full output; commit and push it on your branch, because a new worktree starts from `main`.
3. Pick the agent by where the failure is:
   - `src/`, `tests/`, `scripts/*.py`: `debug-python`.
   - `ui/`: `debug-typescript`.
   - `desktop/src-tauri/`: `debug-rust`.
   - A wrong number from an engine, a solver status, a tolerance or a seeded value: `debug-solvers`.
   - A failure that crosses layers (service and UI, engine and runs) or needs a design change: `architect`.
4. Start the agent with the command in `AGENTS.md` "Environment" and `--agent <name>`, and give it: the issue number, the branch and commit SHA to start from, the reproduction, what was tried, and the files in scope.
5. Apply the agent's fix only with its failing-then-passing test, then run `bash scripts/check.sh` (WSL) or `npm run check`.
6. If the same class of bug appears twice, add it to "Code Review Rules" in `docs/agents/rules.md`.
