# Drawbacks of the cloud sessions (M12 to M23), and what to do instead

Written on 2026-12-21, when development moved to the owner's PC. Evidence is from the
repository: `docs/STATUS.md`, `docs/sessions/`, `docs/agents/rules.md` and the open issues.
The cloud session transcripts themselves could not be read from this machine.

| # | Drawback | Evidence | Do instead |
|---|---|---|---|
| 1 | Three milestones ran in parallel (M21, M22, M23 from 2026-12-06). | Overlapping PRs (#488, #489, #490) each had to merge `main` and be reviewed again after every merge; M21 was paused and cut. | One milestone at a time, or up to three at once only when none depends on another and they change no file in common (since 2026-12-25, #942; release 1.0 may take all three since 2027-01-02, #1154); at most 3 agents inside each, each on its own files (`AGENTS.md` "Milestones"). |
| 2 | Process outweighed product. | `AGENTS.md` grew to 34 KB; `docs/STATUS.md` rows are paragraphs; spec version bumps and decision records in most PRs. | Short `AGENTS.md`; one-line status rows; process edits only where a rule changes. |
| 3 | Features shipped without a way to reach them in the app. | M22's remote target was "done" but Settings said "Not available" (#591); M23's domains cannot be drawn (#538). | A feature is done only when a user reaches it in the interface. |
| 4 | Status claims were corrected after the fact. | M22's STATUS row "Corrected 2026-12-17". | Testers walk a journey map every 4 milestones; summaries list what a user can do, checked in the app. |
| 5 | Engine-first, user-last. | The 2026-12-17 product review found first-use problems (#595 to #599). | Every 4 milestones, tester agents run a journey map and file issues. |
| 6 | Slow CI on every change. | `checks` job 16 to 30 minutes (#540), run for documentation-only PRs too; jobs once stopped for billing (M9). | Path filter: documentation-only changes run the light `docs` job. |
| 7 | Flaky tests under load. | #633, #634, #637. | `debug-python` agent; repeat 20 times under `-n auto`; never widen a bound. |
| 8 | Review capacity was a bottleneck. | Codex usage limits; a separate rule for Claude reviews when Codex is limited. | A second review by a fresh agent with `docs/agents/rules.md` "Code Review Rules" on every PR head (owner decision 2026-12-21). |
| 9 | Backlog and branch sprawl. | 121 open issues; 19 remote branches, including WIP backup branches. | Close or merge issues at each milestone close; list stale branches for the owner (agents never delete branches). |
| 10 | Close checks skipped. | M22 and M23: `pytest -m perf` and `pytest -m package` not run at the close. | Run both in WSL before a milestone's closing PR. |
| 11 | Cloud containers could not test the Windows path. | Windows deferred to M27; scripts assume `.venv/bin`. | Develop locally; run Python checks in WSL 2 (`AGENTS.md` "Environment"). |
| 12 | Bugs were retried in the same session instead of investigated. | Review rounds per class of bug (`docs/agents/rules.md` "Classes that recurred"). | After two failed fixes, hand the bug to a debug agent via `/debug`. |
