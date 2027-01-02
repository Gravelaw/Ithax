# AGENTS.md

Ithax is a low-code simulation and optimization app: Python engine service (`src/ithax`), React and TypeScript interface (`ui/`), Tauri and Rust desktop shell (`desktop/`).
A fresh Claude agent reviews each PR by "Code Review Rules" in `docs/agents/rules.md`, which also holds the full session rules.

## Environment
- Development runs locally on the owner's Windows PC, in `D:\Research\Ithax`.
- Run Python checks in WSL 2 (`wsl -d ithax-ci-ubuntu24`, folder `/mnt/d/Research/Ithax`), because the engine uses POSIX signals and process groups.
- In WSL, use the venv outside the repo: `export UV_PROJECT_ENVIRONMENT=/root/.venvs/ithax PATH=/root/.venvs/ithax/bin:$PATH`.
- Keep the clone on LF line endings (`git config core.autocrlf false`), so the bash scripts run in WSL.
- Start every agent, reviewers included, as a terminal Claude Code session through headroom, on the owner's chosen model and effort: `headroom wrap claude -- --bg --worktree <name> -n <name> --model <model> --effort <level> --permission-mode auto [--agent <.claude/agents name>] "<prompt>"`; first run `headroom doctor --port 8787` and check that its `proxy` and `claude` rows pass.

## Commands
- Project tree (phases, milestones, sub-milestones, backlog) without the GitHub API: read `docs/TREE.md`; refresh it with `python scripts/knowledge_tree.py`.
- Install: `uv sync --locked --extra dev`; a dependency change also needs `uv lock`.
- Fast loop: `bash scripts/fast.sh`; full gate before every push: `bash scripts/check.sh; echo EXIT=$?`; for a change to documents only, `bash scripts/check.sh docs` instead.
- Subsets: `pytest tests/<area> -n auto`, `pytest -m benchmark`, `pytest -m template`.
- Format and lint: `ruff format . && ruff check --fix .`; types: `mypy`.
- Interface: `cd ui && npm ci && npm run check && npm run build && npm run e2e`.
- Desktop shell: `cd desktop && npm ci && npm run build && npm test`; Rust: `cargo clippy --all-targets -- -D warnings`.
- GitHub: `gh issue list --milestone "<M>"`, `gh pr create --draft`, `gh pr checks <n> --watch`, `gh run view <id> --log-failed`.

## Milestones
- Build milestones in the order of `docs/STATUS.md`; start the next after the current one closes, or beside it (at most three milestones at once, release 1.0's first and, until it is out, at most one for a new domain) when they do not depend on each other or change the same files.
- Each milestone starts new agent sessions and never reuses a closed milestone's; at most 3 run in parallel inside each milestone, and no two edit the same file.
- Every piece of work has a GitHub issue in its milestone and appears on the GitHub project roadmap.
- After every 4 closed milestones, tester agents (`.claude/agents/tester.md`) walk the journey map in `docs/release/`, and a fix sub-milestone (`M<n>f`) closes what they file before the next milestone.
- A feature is done only when a user can reach it in the interface, not only through `/v1` or MCP.
- Each PR needs all CI checks green and a second review before merge.
- A spec's change note goes in `docs/specs/changes/<spec>/<issue>.md`. The closing PR folds those files in (`python scripts/spec_changes.py`), holds the milestone's summary (also in the GitHub milestone), its `docs/STATUS.md` row and a fresh `docs/TREE.md`; another PR changes `docs/STATUS.md` only to record a start or an owner's decision, and `docs/TREE.md` never.
- Licence questions, release tags and branch deletions go to the owner; agents never do them.

## Working rules
- Keep a PR small, scoped to one issue, and say which other open PRs share its files.
- Copy SHAs, counts and results from command output, never from memory.
- Never amend, rebase or force-push a pushed branch; bring in `main` by merge.
- Never widen a timeout or bound to get green; find what is slow.
- Spend effort on product code; keep process documents to the lines that change.

## Debugging
- When a bug survives two fix attempts, a development session must hand it to the matching debug agent through the `/debug` skill.
- Debug agents: `debug-python`, `debug-typescript`, `debug-rust`, `debug-solvers` (optimization and simulation numerics), `architect` (cross-layer design).
- Reproduce first with the smallest failing test, then change code.
- Find the root cause with evidence (a log, a bisect, a failing assertion) before writing the fix.
- Fix the class of bug, not just one site, and keep a test that catches the next one.
- Check a flaky test by running it 20 times under `-n auto` and report the worst case.

## CI
- Code changes run the full workflow; a change to documents only (`docs/` with the specs and the design, READMEs, root Markdown files, agent files) runs only the light `docs` job; `docs/design/tokens.json`, `templates/*/lesson.md` and `LICENSE` count as code, because the app ships them.
- `all-green` is the one required check, and it passes when skipped jobs were not needed.
