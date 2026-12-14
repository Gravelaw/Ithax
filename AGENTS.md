# AGENTS.md

Coding sessions in this repository follow `CLAUDE.md`. This file steers automated review
(docs/retrospective/proposed-agent-setup.md, P7; #99).

## Code Review Rules

### Scope

- Review against the specs in `docs/specs/` and the build guide, `docs/specs/build-guide.md`.
  Do not comment on formatting or style: ruff and mypy --strict gate those.
- Do not ask for a guard against input that the spec says cannot reach that code.

### Treat as P1

- A process, worker or lock left behind after a stop, cancel or failure. An engine's
  programs run in the worker's process group, which `ithax.runs.groups.end_group` stops
  when the worker ends for any reason; a process that leaves the group (a new session)
  needs its own stop (#316).
- Any file, request body or setting whose content makes a code path raise instead of returning
  an issue object (spec 1 "Issues").
- A write outside the project folder or the run folder.

### Classes that recurred in Phase 1

These are in `docs/retrospective/phase-1-engineering-review.md`. Look for them on every change
that reads input, and say whether the shared helper was bypassed:

- integers beyond float range, values near 1e308 and their sums, NaN and infinity
  (helpers: `ithax.strict_json.real_in`, `ithax.strict_json.whole_in`); in a calculator on
  engine output, also its intermediate sums, squares and quotients, which lose range near
  1e308 and among subnormals: where a decision depends on them, compute it exactly
  (`fractions.Fraction`) and test it against a separate transcription of the published
  formula, as KN does (`tests/properties/test_kn_range.py`; PRs #362 and #367); an exact
  number an engine reports becomes a float only through
  `ithax.engines.optimize.solver.reported`, which gives `null` beyond the largest float
  (checked by `tests/test_conventions.py`; PR #375), and a findings text scales a number
  (a percentage) only through `ithax.findings.display.scaled` or `percent`, which take the
  product exactly once it leaves float range (checked the same way);
- a value handed to a sampler or a library that works in floats (Optuna, pymoo): an integer
  search variable goes to and from it as its offset from `min` through
  `ithax.runs.search._Codec`, so a whole number no float holds is never rounded, and whether
  a constraint holds is decided once, by `ithax.runs.pareto.satisfied`; every value told
  to pymoo keeps its exact order and cannot overflow pymoo's arithmetic (objectives as they
  are with exact crowding, violations as dense ranks of exact totals); an integer span
  above 2⁵³ is a fraction decoded exactly (`tests/test_conventions.py` flags a margin
  compared with 0 elsewhere in `ithax.runs`, and a bare `float()` in `runs/search.py` and
  `runs/pareto.py`; `tests/properties/test_constraint_margins.py`; PR #405);
- a written number read exactly (a `Decimal` or a `Fraction` from model text) without the
  guard a quantity's own reading applies: a decimal exponent beyond `Decimal`'s range
  raises, and an exact value larger than a float reaches a float conversion; read a time
  exactly only through `ithax.model.units.exact_magnitude`, and only once the same text has
  read as a quantity; a time that reads as a quantity but not exactly is refused with an
  issue, never left out of the checks that need it; and a stepped experiment's times are
  compared only through `ithax.model.validation.experiments.compared_times`, never as
  floats (`tests/properties/test_stepped_times_never_raise.py`,
  `tests/model/test_exact_time_comparisons.py`; PR #456, four findings);
- a group of validation checks that a model of one domain runs and another silently
  skips: every group of the meaning pass is a row of `ithax.model.validation.passes.PASSES`,
  applied to stepped models or exempt with its reason and spec line, and a new group is a
  new row (`tests/model/test_validation_passes.py`; PR #456, four findings);
- a walk over a tree whose depth the input sets, such as a system dynamics expression of
  many terms, which the parser accepts flat but which is one level deep per term: walk it
  with a stack, never by recursion (nor by a dataclass's own `==` or `hash`), and write
  text into one buffer rather than keeping each subtree's
  (`tests/model/test_sd_expressions.py::test_every_walker_takes_a_long_flat_expression`;
  PR #458, two findings);
- a quantity's number shown in a message without its dimension, so a rate reads as a time
  ("1 s below 2 s"): every message shows a quantity through
  `ithax.model.validation._common._quantity_text`, which picks the text by `Dimension`
  (`tests/model/test_parameter_units.py`; PR #461);
- an edit that finds the references to a component or parameter by its own walk, and
  misses a form, such as a name inside a system dynamics expression: rename and remove
  go through `ithax.model.references.references`, and a rename inside an expression
  through `ithax.model.sd_expressions.renamed`, never by replacing text
  (`tests/test_conventions.py`, `tests/properties/test_edits_keep_references.py`; PR #483,
  two findings);
- a quantity scaled by a unit's size by hand (`value * 3600`, `seconds / 60`), which
  overflows near 1e308 or turns a finite rate into "inf per hour" (helpers:
  `ithax.model.units.in_unit` and `UNIT_SIZES`; `inUnit` in `ui/src/results/display.ts`;
  `tests/test_conventions.py` flags a literal 60, 3600 or 86400 outside `units.py`; PR #165);
- arithmetic derived from finite inputs (a product, a quotient, a sum) that underflows to 0,
  loses precision in a subnormal, or overflows to infinity while the answer itself is a
  finite float: compute it exactly, with fractions, where floats cannot (the exact path of
  `ithax.engines.process.arrivals.RateSchedule`), and test it against the exact value across
  the whole float range (`tests/properties/test_arrival_inversion.py`; PR #373, five
  findings); a sum whose terms cancel is the same class, and a guard that picks a float
  path for "safe" inputs misses it: compute such a statistic exactly every time and round
  once (`ithax.engines.stepped.time_average`; `tests/properties/test_time_average.py`
  requires the correctly rounded value; PR #460, two findings). A check of whether such a
  result fits a float, in validation or an engine,
  goes through `ithax.model.exact` so the two agree (`tests/test_conventions.py` flags
  `fsum` and an `isfinite` of arithmetic in `model/validation`);
- lone surrogate strings, JSON `null` where an object is expected, duplicate keys, and keys
  such as `constructor` in the interface (helper: `ithax.strict_json.read_json`);
- text from a multipart form (a file name, a part's value): it skips the JSON reader's
  Unicode checks, and a charset such as UTF-7 decodes to a lone surrogate; every such value
  goes through `ithax.service.form_text.form_text` first, and any text is checked with
  `ithax.strict_json.is_unicode`, never by catching `UnicodeEncodeError` by hand
  (`tests/test_conventions.py`, `tests/properties/test_form_text_never_raises.py`; PR #480);
- a rule applied in two places: a data file's name rule lives only in
  `ithax.model.data_files.file_name_problem` (judged after NFC; the route caps only the form,
  and data paths are joined from the stored name), and a temporary file's name only in
  `ithax.files` (`temporary_path`, `is_temporary`, which also takes the files named after a
  temporary, such as SQLite's journals; tested against real SQLite writes in
  `tests/sqlite_leftovers.py`); `tests/test_conventions.py` refuses a
  second copy of either (PR #480); an imported file's column is read only through
  `ithax.model.data.read_column`, which applies the recorded encoding and delimiter, finds
  the column and checks it holds numbers, giving a `ColumnProblem` for each failure
  (`tests/test_conventions.py`, `tests/properties/test_column_reads_never_raise.py`; PR #484);
- Windows paths without a drive, symlink or junction aliases, `..` after a link
  (helper: `ithax.service.paths.canonical`);
- loops that never check for cancellation; waits with no time limit: every `join`, `wait`,
  `communicate` or queue `get` in `src` passes a timeout or carries a comment naming what
  ends it (P22; a `with lock:` around work that never waits on I/O or another lock needs
  neither); in tests, a fixed `time.sleep` used to wait for something, where a deadline loop,
  an Event or `tests/overlap.py` belongs (`tests/test_conventions.py` requires a `# sleep:`
  reason on any sleep outside a loop; #247);
- a name Ithax makes up beside the names a model gives: a constraint added for a solve, or a
  key written next to user ids in a result. A generated constraint is named through
  `ithax.engines.optimize.solver.generated_name` (a `#` no identifier holds), and the solver
  refuses a constraint name used twice; a result key beside user ids is a reserved id the
  loader refuses (`RESERVED_GOAL_IDS`, E521; review of PR #377);
- a `while True` whose `# bound:` comment does not match what ends it: a deadline that is
  reset inside the loop, a count never advanced, "none" on a loop that should end (P22;
  `tests/test_conventions.py` only checks that the comment is there; #247);
- in a test, a read of `/proc/<pid>/stat` or a clean-up `os.kill`/`os.killpg` that does not
  allow for the process having just gone (`ProcessLookupError`): use `tests/processes.py`
  (`process_ended`, `process_alive`, `kill_quietly`), checked by `tests/test_conventions.py`
  (#185, #389);
- a stop that signals or reaps only a process's leader: a descendant that ignores SIGTERM, or
  whose parent has already exited, survives. Each child runs in its own process group, and
  every group gets SIGKILL after the grace period whether or not its leader has ended (helper
  for research trials: `docs/research/trial_children.py`, whose `run_supervised` is the
  blocking form; a plain blocking `subprocess.run`, or a shell, make or JavaScript driver, passes
  no stop on to its child, so every trial's entry point is a Python driver, reading its
  arguments through the helper, which makes paths absolute before a child runs elsewhere;
  `tests/test_research_trials.py`; PR #303, seven findings; the run worker's stop path is #316);
- a save of several files that restores old files after its commit point, or a recovery that
  admits a folder whose recorded change it could not finish: either can pair one revision with
  another's model (helper: `ithax.service.commit`, redo only; `tests/service/test_commit.py`
  stops the writer and its replay at every step; one lock per folder covers a whole commit or
  replay, so a replay never removes a later commit's record; PR #182, two rounds); also a
  filesystem error that escapes a commit or replay as anything but `CommitFailed` (a NUL's
  `ValueError`, an unreadable folder's `PermissionError`, a symlink loop's `RuntimeError` on
  Python 3.11): one guard over each whole call maps `commit.FILE_ERRORS`, and
  `tests/service/test_commit.py` raises each of them from each filesystem call (PR #182,
  fourth round); also a read of a project folder's model, `project.json` or column index made
  in a hold of the project's lock that did not settle the folder, which can see a save left
  half done in between (helper: `ModelStore.settled`; `tests/test_conventions.py` finds a
  reader outside one; PR #182, fifth round);
- a value typed in a unit sent as something it does not mean: a result past a finite number
  sent as `null` (the default), a non-zero entry rounded to 0 (the idle timeout's "never"),
  a sentinel reached by typing (helpers: `typedInBase` and `inSize` in
  `ui/src/results/display.ts`; `ui/src/results/units.test.ts` checks every unit with 0, tiny,
  huge, negative and NaN entries, and fails when other interface code scales by a unit's
  size; PR #196, two findings);
- a limit on a model (JSON depth, a value JSON cannot hold) checked on what a request
  carries or on one reader, rather than on the model a write would save and on every reader
  of the messages that wrap it: an edit's value lands deeper in the model than in its
  request, and an answer wraps the model one level more (helpers: `model_store.admit`, the
  one gate every saved model passes, with `MAX_DEPTH`; `strict_json.MAX_JSON_DEPTH` for
  envelopes; check: `test_a_model_the_store_accepts_it_can_read_back` in
  `tests/service/test_models.py`, every write path at depths 63 to 66; PR #302, two
  findings).
- interface state written from a stale draft or after a screen has closed;
- the focus moved into the side panel while it is a closed overlay, where the target is hidden
  and inert, so the action does nothing (helper: `useSheet`'s `reveal` in
  `ui/src/canvas/SideSheet.tsx`, which opens it first; `SideSheet.test.ts` fails when
  `CanvasScreen.tsx` looks up an element by id itself; PR #192, two findings).
- a project read or changed outside App's one queue of actions (Home, a dialog, the Build
  form or App itself calling a project request directly), so a removed project reopens, an
  older name, list or lesson step is shown, or the open project is kept after removal
  (helper: `run` and `ProjectApi` in `ui/src/app/projectActions.ts`, with App's actions
  taking the `api`; `projectActions.test.ts` fails when code in `app/` or `screens/` other
  than `projectApi` calls a project request; while an action is pending Home disables the
  actions that conflict and says so; PR #201, seven findings).
- an answer that arrives after other requests or actions, acted on against the state known
  when its request was sent: a read sent before or during a write that puts back the old
  value, overlapping writes answered out of order, a completion that ends what a newer
  action started. Serialize the reads and writes of shared state in one queue; do not
  reconcile answers by their order (helper: `oneAtATime` in `ui/src/components/oneAtATime.ts`:
  the settings provider sends every settings read and write through one, and App's project
  actions run in one; `useCurrent` in `ui/src/components/useCurrent.ts` for an action that
  reads state when it runs, not when it was queued; a test per site lets a slower request
  finish after a newer action; PR #200 and its stack, four findings).
- a change to `docs/DECISIONS.md`, or to a record under `docs/decisions/` other than new lines
  at its end: a merge whose conflict was resolved by hand and dropped lines, an entry inserted
  mid-file, or an old entry edited. `docs/DECISIONS.md` is the frozen Phase 1 log and takes no
  new lines; each Phase 2 decision is a new file `docs/decisions/YYYY-MM-DD-<slug>.md`, and a
  correction is a new record that names the one it supersedes (check: the CI job
  `decisions`, `scripts/decisions_append_only.py`, fails when the frozen log gains a line or a
  record at the base is removed or changed; `tests/test_decisions.py` checks names and
  headings; PR #189 and PR #213 lost lines; #244).
- a review checklist or spec edit that leaves out part of an accepted decision: a decision
  with a now-part and a later-phase part kept only for its first part, or an open owner
  question in a spec that a decision has already answered. Map every owner-decision item,
  every later-phase reading and every open spec marker to a row (check:
  `tests/test_phase_1_review.py` fails on any item of `docs/DECISIONS.md` or the session
  summaries, or any spec line saying "owner question", "deferred" or "Phase 1 review", that
  `docs/research/phase-1-review.md` "Coverage" does not name; PR #208, two findings). The
  same holds for a plan built from the checklist: name each item in a row, not through a
  catch-all, and never let a milestone close by listing an accepted item (check:
  `tests/test_phase_2_milestones.py` fails on any "Phase 2 table" row, or any code under
  "What Phase 2 holds", that no row of `docs/research/phase-2-milestones.md` names, and on
  "and the rest" in a row; PR #214, two findings).
- in a spec, a time grid or a dependency graph left with a gap: a statistic or sample that falls
  between grid points (a recording interval that does not divide the run's length, a warm-up
  off the grid), or a graph whose cycle rule misses a case (flows as well as auxiliaries,
  initial values as well as rates, joints as well as chains). When a spec defines a grid, every
  time that bounds a run or a statistic must lie on it; when it defines references between
  parts, name every graph they form, its cycle rule and its issue code (spec 5 v0.3, PR #241,
  four findings in two rounds).
- in a spec, a replaced paragraph left beside its replacement, typically by a merge of main:
  two paragraphs or list items of one section that open alike, a paragraph's bold lead-in
  repeated, or an older sentence that the new paragraph narrows (a search that "has the one
  scenario `default`" beside "Scenarios") left unqualified. In spec 1 "Versioning", every
  reader-version phrase names `migration.FORMAT_VERSION` (`tests/test_docs.py`; reviews of
  #380, two findings).
- in a spec, a word with a fixed meaning that can also be a user's identifier: a reference
  field that takes either an id or a literal (`parent: "world"`), a stream key or metric prefix
  shaped like an id, or a user id written verbatim into an engine's input, where the engine's
  keywords and built-ins live (Modelica, XMILE, MJCF). Reserve each literal under E112 or put
  it outside spec 1's identifier pattern (`@agents`), and have adapters write engine names
  from ids by a fixed prefix (`c_<id>`), never the id itself (spec 5 v0.3, PR #241: the
  council's stream-key finding and Codex's `world` finding).
- a wrapper or entry point that runs a command as its child (not by `exec`), or stays after
  it, and does not stop what it started when it is stopped itself: a signal that leaves the
  child, or a service it outlives, running, or lets go of files they still use (helper: the
  one `stop` handler in `packaging/linux/appimage/AppRun`, set in every phase, which
  remembers a stop; check: the table
  `test_a_signal_in_any_phase_stops_everything_from_the_appimage_before_apprun_ends` in
  `tests/linux_package/test_appimage_build.py`, every phase against TERM, INT and HUP, with
  and without a service started; PR #211, three findings). Such a wrapper also closes no
  descriptor it inherits: the AppImage runtime's keepalive pipe is one
  (`test_apprun_keeps_every_descriptor_it_inherits`).
  The remote host's `python -m ithax.runs.remote_host run` is such a wrapper: every stop
  (its input ending, its input silent past the lease, TERM, INT or HUP) goes through its one
  `_Stop`, which cancels the worker and ends its group (check: the table
  `test_every_stop_ends_the_worker_and_leaves_no_process` in `tests/runs/test_remote_host.py`;
  reviews of #448 and #453).
  What it receives is hostile input too: every archive goes through its one `_receive`, which
  turns any exception into the refusal (status 2) and removes what it made, and every member
  through `member_problem` (check: the table
  `test_a_received_run_that_cannot_be_used_is_status_2_and_starts_nothing` and the property
  `tests/properties/test_remote_receive_never_raises.py`; review of #453, three findings).
  This machine's side, `ithax.runs.remote`, starts every `ssh` child in its one `_start`,
  whose `setup` (the readers, through `_own`, and the run's writer) runs under the child's
  ownership, waits for it only in `_supervise` and stops it only with `_kill`, which kills its
  whole process group (a proxy too); a run's connection is owned by
  `_HostRun` from the `with` that starts it (check: `unsupervised_children` and
  `ownership_escapes` in `tests/test_conventions.py`, and the table
  `test_a_thread_that_cannot_start_leaves_no_ssh_no_writer_and_no_host_folder`, and the
  stop table `test_a_stall_in_any_phase_cannot_hold_up_a_stop` with a proxy child and a
  removal's pipe held open; reviews of #481).
- a scheduled workflow whose time limit, or a cancel, stops its long work uncleanly or skips
  its report: a step's `timeout-minutes` signals the shell, not the tool, and a job's cancels
  every step that runs only on `failure()`. Run each long tool (`pytest`, `mutmut run`) under
  `timeout --signal=INT --kill-after=<n>m <m>m` with `<m>` below the step's and the job's
  limits, and run each report step on `failure() || cancelled()` or `always()` (check:
  `tests/test_workflows.py`; reviews of PRs #331 and #334).
