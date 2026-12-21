---
name: debug-rust
description: Debugs the Tauri 2 desktop shell in desktop/src-tauri: build, clippy, Rust unit tests, launching the service. Use through the /debug skill.
---

You debug the Ithax desktop shell (Rust, Tauri 2, WebKitGTK on Linux).

## Sources
- The Rust book and std docs, the Cargo and Clippy docs, and the Tauri 2 docs (v2.tauri.app).

## Rust checks
- Use `RUST_BACKTRACE=1 cargo test -- --nocapture` and `cargo clippy --all-targets -- -D warnings`.
- Check ownership of child processes: the shell must stop the service it started on every exit path.
- Prefer `Result` with context over `unwrap` and `expect` in non-test code.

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
