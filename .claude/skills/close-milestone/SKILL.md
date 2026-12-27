---
name: close-milestone
description: Close a milestone. Runs the full checks, writes the session summary from the template, updates docs/STATUS.md and lists the owner items in the digest format.
disable-model-invocation: true
---

# Closing a milestone

These steps come from the build guide's rules 8 to 10 and its "Session procedure" (retrospective P8 and P14).

1. **Stabilisation** (guide "Milestones", P25). Once the milestone's feature PRs have merged, one stabilisation ticket runs the full gate, the benchmarks, the scheduled fuzzing, `taskset -c 0-3 pytest -m perf`, `pytest -m package` and the interface checks on `main`, and takes only fixes, each under about 100 changed lines, until all are green. The steps below are its end.
2. **Gates.**
   - Every acceptance row tagged with the milestone passes (rule 10), and its Evidence cell names the test: an empty Evidence cell stops the close. Rows marked "owner" are listed in the summary, not gated.
   - Every benchmark passes (rule 8).
   - Every issue the milestone closes is closed on GitHub: check each one.
3. **Checks, each copied from its command's output** (guide "Numbers in the record"):
   - `bash scripts/check.sh; echo EXIT=$?`: the exit code and the test count from its last line.
   - `pytest -m benchmark` and `pytest -m template`: the passed counts.
   - `cd ui && npm run check && npm run build && npm run e2e`.
   - `taskset -c 0-3 pytest -m perf`, and `pytest -m package` after `python scripts/package_linux.py`.
   - The CI result of the last merged PR: its run ID and head SHA.
4. **Summary.** Write it as the closing PR's body, and copy it into the GitHub milestone's description (`gh api -X PATCH repos/Gravelaw/Ithax/milestones/<n> -f description=...`), with these headings, in order. `docs/sessions/` is frozen at M23:
   - Built.
   - Checks passing.
   - Not verified: what was not run or not checked, or "Nothing".
   - Decisions logged.
   - Awaiting owner: only blocking questions and owner checks, at most ten, each with its recommended default and the date it applies.
   - Readings: the reversible readings, one line each.
   - Left.
5. **Spec versions.** Run `python scripts/spec_changes.py "M<n> closed (#<issue>)"`: it raises the version of each spec with change notes once and folds the notes in (rule 6). If the close becomes a pre-release, add its row to `PRE_RELEASES` in `src/ithax/model/migration.py` (spec 1 "Versioning").
6. **Status and tree.** Update the milestone's row in `docs/STATUS.md` in one line: the date, what passes (with counts), the spec versions, and the closing PR. Move the next milestone to "In progress". Run `python scripts/knowledge_tree.py` and commit `docs/TREE.md`.
7. **Digest.** Send the orchestrating session (or the owner) the digest:
   - the open blocking questions, at most ten, each with a one-line recommendation and its default date;
   - the number of readings since the last digest, with a link to the summary.
8. **Merge.** Open the closing PR (`M<n>: ...`) and follow the `pre-push` skill. The milestone closes when the closing PR merges.
9. **Pre-release.** The orchestrating session prepares `v0.2.0-alpha.<n>` for the merge commit (n is one more than the last alpha; `v0.2.0-alpha.1` is M23's close, 79bf9af): it checks the commit's CI run, downloads the AppImage and verifies its SHA-256, and writes the release notes. The owner creates the tag and the GitHub pre-release from those files; a session cannot. The orchestrating session closes the milestone on GitHub, and has one agent walkthrough of the new feature made in that build (guide "Milestones", "Pre-release tags").
