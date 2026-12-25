---
name: pre-push
description: Check a branch before its first push or before reporting a PR ready. Runs the fast checks, then walks the review classes in docs/agents/rules.md against the diff from main. Use it before every first push of a branch and before reporting a PR ready.
---

# Before the first push

Retrospective P8 and its evidence item 5: a review round costs 7 to 25 minutes, and catching a known class before review saves one.

1. Merge the latest `main` into the branch. Merge, do not rebase: `git fetch origin main && git merge origin/main`. Keep the trailers on the merge commit.
   - `docs/DECISIONS.md` is frozen (#244): a branch never changes it. Decisions are files under
     `docs/decisions/`, `YYYY-MM-DD-<slug>.md`, so two branches never write the same file and a
     merge cannot conflict on them. If git reports a conflict there, a record was edited:
     take main's file whole and write the change as a new record.
   - Last, run `python scripts/decisions_append_only.py origin/main`: it fails when the frozen
     log gained a line, or a record at main was removed or had a line changed. CI runs it as
     the job `decisions`.
2. Run `bash scripts/fast.sh` and judge it by its exit code.
3. Read `git diff origin/main...HEAD` against each heading of `docs/agents/rules.md` "Code Review Rules". For each class the change could reach, name the shared helper it uses, or fix it:
   - numbers: `ithax.strict_json.real_in` and `whole_in`;
   - JSON: `read_json`;
   - paths: `ithax.service.paths.canonical`;
   - file writes: `ithax.files.atomic_write`;
   - loops and waits: a cancellation check and a time limit;
   - time and memory: a third-party decoder of an outside file runs in the decode worker (until M23h builds it, only #539's Parquet child, `ithax.model.bounded_child.run_child`), a reader counts what it scans, and a new file format has its decoder note (guide "Decoders of outside files").
4. Check the rest of the change:
   - New behaviour has a test.
   - A fix has a fixture or benchmark that fails before it and passes after.
   - A departure from a spec changes the spec in the same PR, with a dated line under "Unreleased" and the replaced statement deleted (guide rule 6). The version number is not changed, except in a milestone's closing PR, and except in a PR opened before #550 merged, which keeps its numbered line and takes the next free version at merge.
   - A new dependency has its licence in a decision record under `docs/decisions/`, and `uv lock` was run.
5. Run `bash scripts/check.sh; echo EXIT=$?`, plus `pytest -m benchmark`. When the branch changes documents only, run `bash scripts/check.sh docs; echo EXIT=$?` instead of both.
   - Also run `cd ui && npm run check` when `ui/` changed.
   - Never commit after a non-zero exit.
6. Count the product lines: `git diff --stat origin/main...HEAD -- src ui/src`. Keep it under about 400 (guide "Pull requests").
