# Agent rules (full)

This is the full rule set that `AGENTS.md` (the short form) points to.
Two readers:
- **Reviewers** (a fresh Claude agent, owner decision 2026-12-21; Codex when available) review pull requests by "Code Review Rules".
- **Coding sessions** follow "Coding sessions".

## Code Review Rules

### Scope and output

- Review the head against `docs/specs/` and `docs/specs/build-guide.md`.
- Do not comment on formatting or style: ruff and mypy --strict gate those.
- Do not ask for a guard against input the spec says cannot reach the code.
- Each finding gives:
  - the input or sequence that fails;
  - what the spec says should happen (section name);
  - the class below it belongs to, and whether that class's helper was bypassed.
- When a class has a second site in the PR, report the class and list every site.
- P1 covers anything under "Treat as P1", a wrong answer a user sees, and a model file or a `/v1` field that stops loading.
- P2 covers any other correctness defect, whether against a spec rule, a class below, or neither.
- Skip nits, naming and refactoring suggestions.
- Each changed spec (guide rule 6; `docs/decisions/2026-12-17-replan-process-rules.md`):
  - its dated line goes under "Unreleased", at the head of "Changes in this version", in that spec's existing format;
  - its version number changes only in a milestone's closing PR, which gives the unreleased lines their version;
  - a statement the change replaces is deleted in the same diff.
  - Transition (guide rule 6): a PR opened before #550 merged keeps its numbered line and is renumbered at merge to the next free version after `main`'s (#539, #543, the PRs for #111, #511, #512 and #515, and the replan's spec PRs #620, #622 and the two that follow them). The three bullets above apply from the first PR opened after #550 merges.

### Merge heads

A head that merges `main` is reviewed for what the merge changed beyond its two parents:
- conflicts resolved by hand;
- a conflict marker left in a file, a document included → `tests/test_conventions.py` (`test_no_tracked_file_holds_a_merge_conflict_marker`; #621);
- lines dropped from either side;
- a paragraph left beside its replacement;
- shared tests and inventories that lost one side;
- a change-log line that left "Unreleased", or a version number changed outside a closing PR; neither is a finding in a PR opened before #550 merged, which is renumbered at merge (guide rule 6).

### Treat as P1

- A process, worker or lock left behind after a stop, cancel or failure.
  - Engines run in the worker's process group, which `ithax.runs.groups.end_group` stops whenever the worker ends, for any reason.
  - A child that starts a new session needs its own stop (#316).
  - An exception while a child is watched (a log line, a read of `/proc`) kills and reaps the child before it goes on: the kill stands in the `finally` of the one place that waits, and nothing runs between a child's start and its owner (#686).
  - What can fail once a child has started, a thread's start above all, ends the child, and the caller gets the refusal of a child that could not start → a row of `CHILD_OWNERS` in `tests/test_conventions.py`, which finds every place in `src` that starts one, and `tests/failing_threads.py`, which makes a thread's start fail (#698, #725).
  - A process that cannot be read is not one that has ended: only `ENOENT` and `ESRCH` say so, and any other error (no descriptor left) leaves the reading not whole → `ithax.runs.proc.read_processes`; whoever stops processes then asks the group, or looks again → `test_one_module_reads_processes_and_one_writes_a_run_s_log`, which also holds every line of a run's `log.txt` to `ithax.runs.run_log.RunLog` (#686).
- Any file, request body or setting whose content makes a code path raise instead of returning an issue object (spec 1 "Issues").
- A write outside the project folder or the run folder.
- Any file, request body, setting or run folder whose content ends the service's process, or takes time or memory that no limit bounds: a native decoder's abort, a file that decodes to far more than its size, a scan the input's size does not explain. No `except` catches the first two ("Time and memory" below).

### Classes that recurred

Each class was found in review, most more than once. Check every change that reads input against them. Entries give the class, then the helper → the check (the PRs that found it).

**Numbers**
- Integers beyond float range, values near 1e308 and their sums, NaN and infinity → `ithax.strict_json.real_in`, `whole_in`.
- Arithmetic on finite inputs that overflows, underflows, loses digits in a subnormal, or cancels, while the true answer is a finite float. This covers a calculator's intermediate sums, squares and quotients, and statistics.
  - Where a decision depends on such a value, compute it exactly with `Fraction` and round once.
  - A float path is kept only behind a guard that a property test checks against the exact path across the whole float range (`RateSchedule`'s `_fast`).
  - A sum whose terms cancel defeats such a guard: compute that statistic exactly every time (`ithax.engines.stepped.time_average`, #460).
  - Test a calculator against a separate transcription of the published formula (KN).
  - Helpers: `ithax.engines.process.arrivals.RateSchedule`'s exact path; `ithax.engines.stepped.time_average`.
  - Whether a result fits a float is judged only by `ithax.model.exact`.
  - Checks: `tests/properties/test_kn_range.py`, `tests/properties/test_arrival_inversion.py`, `tests/properties/test_time_average.py`; the conventions test flags `fsum`, and an `isfinite` of arithmetic, in `model/validation` (#362, #367, #373, #460).
- An engine's exact number becomes a float only through `ithax.engines.optimize.solver.reported`, which gives `null` past the largest float. Findings text scales a number only through `ithax.findings.display.scaled` or `percent` → conventions test (#375).
- A system dynamics value that is not a finite real number (an infinity, NaN or complex number from an operation, a numpy function, a stock's initial value or PySD's own Euler update, hidden or not by `min`, `max`, `abs`, a comparison or a division, at a record or between records) → every operation, numpy call and component value of the module PySD writes goes through `ithax.engines.system_dynamics.checked.value`, and every component is computed at every step (`c__seen`); E409 comes only from `_chunk`'s one handler → `test_every_value_that_is_not_finite_stops_the_run_with_e409` (every reviewer case) and `test_the_checked_module_leaves_no_operation_unchecked` (#486).
- Values handed to float libraries (Optuna, pymoo):
  - an integer variable travels as its offset from `min` through `ithax.runs.search._Codec`;
  - whether a constraint holds is decided once, by `ithax.runs.pareto.satisfied`;
  - every value told to pymoo keeps its exact order and cannot overflow pymoo's arithmetic: objectives go as they are, with exact crowding; violations go as dense ranks of exact totals;
  - an integer span above 2⁵³ is a fraction decoded exactly.
  - Checks: `tests/properties/test_constraint_margins.py`; the conventions test flags a margin compared with 0 elsewhere in `ithax.runs`, and a bare `float()` in `runs/search.py` and `runs/pareto.py` (#405).
- A written number read exactly (`Decimal` or `Fraction` from model text) without the guard a quantity's own reading applies: a decimal exponent beyond `Decimal`'s range raises, and an exact value larger than a float reaches a float conversion.
  - A time is read exactly only through `ithax.model.units.exact_magnitude`, after the same text read as a quantity.
  - A time that reads as a quantity but not exactly is refused with an issue, never left out of the checks that need it.
  - Stepped times are compared only by `ithax.model.validation.experiments.compared_times`, never as floats → `tests/properties/test_stepped_times_never_raise.py`, `tests/model/test_exact_time_comparisons.py` (#456).
- A unit scaled by hand (`* 3600`, `/ 60`) → `ithax.model.units.in_unit` and `UNIT_SIZES`; `inUnit` in the interface. The conventions test flags a literal 60, 3600 or 86400 outside `units.py`; `ui/src/results/units.test.ts` fails on other interface code that scales by a unit's size (#165).
- A quantity shown without its dimension, or in another's (a rate read as a time, "1 s below 2 s"); every message shows a quantity → `ithax.model.validation._common._quantity_text` → `tests/model/test_parameter_units.py` (#461).
- A typed value sent as something it does not mean: a value past a finite number becomes `null`, a non-zero value becomes 0, or a sentinel is reachable by typing → `typedInBase`, `inSize` → `ui/src/results/units.test.ts` (#196).

**Text, JSON and input**
- A message, file or list made from a set in the set's own order, which changes from one process to the next → `sorted`, or a dict made in the order to show → `tests/test_set_order.py`, which finds a set by how it is written and by its annotations; a set handed on as a plain `Iterable` or read back from a dict it does not see (#726).
- Lone surrogates, NaN and infinity, `null` where an object belongs, keys such as `constructor` → `ithax.strict_json.read_json`, which refuses the first two.
- A key written twice in one object: `read_json` keeps the last value, unless it is given `unique_keys=True`, which refuses the text. A model file refuses it everywhere: the loader (E100) and the store (E186) read through `strict_json.parse_json(unique_keys=True)`, and a run folder's `model.json` is 404 with E185 → conventions test (`test_every_reader_of_a_model_file_refuses_a_key_written_twice`; #570, #688).
- A loader that raises instead of giving an issue, a refusal of its own or `None` (30 findings by 2026-12-17) → a `DocumentKind` in `tests/properties/documents.py`, which runs the never-raises property over it and tries each place removed and set to fixed values; its valid documents hold every field the loader reads, which is checked; `tests/test_document_kinds.py` fails for a function that decodes a document and is not listed (#568). An issue object read from outside the process (a remote host's line, a run's child's report, a manifest's `error`) → `Issue.from_found`, which gives `None` for one that is malformed → `tests/model/test_issues.py`.
- Multipart text (a file name, a part's value; UTF-7 decodes to a surrogate) → `ithax.service.form_text.form_text`. Any text is checked for Unicode only by `ithax.strict_json.is_unicode`; never catch `UnicodeEncodeError` by hand → conventions test (`test_text_is_checked_for_unicode_only_through_is_unicode`), `tests/properties/test_form_text_never_raises.py` (#480).
- One rule, one place. The conventions test refuses a second copy of any of these:
  - a data file's name → `ithax.model.data_files.file_name_problem`, judged after NFC; the route caps only the form, and data paths are joined from the stored name;
  - a temporary file's name → `ithax.files` (`temporary_path`, `is_temporary`, SQLite sidecars included → `tests/sqlite_leftovers.py`);
  - an imported column → `ithax.model.data.read_column`, which applies the recorded encoding and delimiter and returns a `ColumnProblem` → `tests/properties/test_column_reads_never_raise.py` (#480, #484).
- A model limit (JSON depth, a value JSON cannot hold) checked on the request or on one reader, rather than on the saved model and on every envelope → `model_store.admit`, `MAX_DEPTH`, `strict_json.MAX_JSON_DEPTH` → `test_a_model_the_store_accepts_it_can_read_back` (#302).
- A `model.json` read or written beside its size limit, or a file being read judged by its size once
  indented → `ithax.model.model_file` → `test_a_model_json_is_read_and_written_only_within_its_limit` (#657).
- A tree whose depth the input sets (a system dynamics expression, where a flat sum of many terms is one level per term), walked by recursion or by a dataclass's `==` or `hash`, or keeping a copy of each subtree's text → walk it with a stack and write into one buffer → `test_every_walker_takes_a_long_flat_expression` (#458). The same holds for code generated from it: a run of operations in PySD's module is one `fold` call in `ithax.engines.system_dynamics.checked`, and a generated sum is balanced, so the module never nests deeper than the expression; whatever PySD's parser, CPython's compiler or the rewrite still cannot take (RecursionError, SyntaxError) is E411 through `checked.TooDeep`, never an engine error → `test_a_thousand_components_and_a_thousand_terms_run`, `test_the_deepest_nesting_runs_and_one_more_is_e404`, `test_a_model_too_deep_for_the_engine_stops_with_e411`, and the property `tests/properties/test_sd_runs_never_raise.py` (#486).
- Folders nested as deep as an input sets, walked by `shutil.copytree` or, on Python 3.12, `shutil.rmtree`, which raise `RecursionError` past `ignore_errors` → refuse the depth where the input is read (`member_problem`, `MAX_MEMBER_DEPTH`) and remove a folder only through `ithax.files.remove_tree`, which never raises → ruff TID251, `tests/test_files.py`, `test_a_start_removes_what_an_ended_service_left_of_a_runs_results` (#721).
- A name Ithax makes beside user ids → `ithax.engines.optimize.solver.generated_name`, and the solver refuses a constraint name used twice; a key written beside user ids in a result is a reserved id the loader refuses (`RESERVED_GOAL_IDS`, E521) (#377).
- In a spec, a literal or key that could also be a user id (a reference field's literal `parent: "world"`, a stream key, a metric prefix) → reserve it under E112 or put it outside the id pattern (`@agents`). An adapter never writes a user id verbatim into an engine's input, where its keywords live (Modelica, XMILE, MJCF): it writes `c_<id>` (#241).

**Time and memory**
- An input is checked for the time and memory it costs, not only for its shape. Found in #486 (PySD nesting), #495 (chain order), #509 (agents), #539 (Parquet, three rounds) and by the code review of 2026-12-17 (a 4.9 KB `.xlsx` that holds a request for minutes, a 224 KB run table that takes 4.2 GB, a quadratic name check).
  - A third-party decoder of a file from outside the service (openpyxl, pyarrow, PySD's parser; a data file, a run folder's table, a remote host's result, an archive) runs only in the decode worker: a short-lived child process with a memory limit (on its data segment, `RLIMIT_DATA`, as #539's `run_child` sets it, not on its address space) and a deadline, which hands back checked plain data. A signal death, a breached limit or a passed deadline is one refused request with an issue code, never an error of the service. A decoder imported into the service process for such a file is a finding. Parquet import (#539) is not one: it merges in M21 with pyarrow in its own bounded child (`ithax.model.bounded_child.run_child`), by the owner's order, and M23h generalises that helper into the decode worker (guide "Decoders of outside files").
  - A reader counts what it scans, not only what it keeps: rows and cells, empty or not, against a limit; a table's rows and decoded bytes from its footer before it is read; a request body and a model file against a size limit.
  - A check, an edit or a load whose time grows faster than its input (a set rebuilt per item, a list searched per item) → a case in `tests/test_scaling.py`, which reads each kind of document at n, 2n and 4n and bounds the part of the work that grows with the square, at most 0.1 turns a pair of items. It counts loop turns and calls, so it does not depend on the machine. It sees comparisons and hashes of a JSON document's own texts (`_Text`); other work inside one call to C (`x in a_list`, `list.index`) a reviewer looks for, or a test counts (`Work` in `tests/model/test_data_files.py`, #678). Make a set or map of the whole model once and hand it on (#566).
  - An edit that finds, adds, removes or renames an item of a model's list by a walk or on the list itself → `ithax.model.edit_index.Batch`, whose indexes every edit keeps right → `tests/properties/test_edit_index.py`, against the walks kept there, and a case for each kind of edit in `tests/test_scaling.py` (#701). A change to the model's JSON is made inside `Batch.changing`, which also keeps the uses of components and parameters and the count of the schema's problems, each worked out from the part of the model the edit changes (`ithax.model.edit_parts`); after every edit each index equals a new one of the model as it stands, so a change takes out what the index says of the old value and enters what the new value says, never what the edit says (`test_the_indexes_kept_are_those_made_anew_after_every_edit`, review of PR #734); a rule added beside the schema reads one entry of a list, or one object's keys, alone, or the count is wrong (#717).
  - A list of issues whose text grows faster than the file: each path, message or `component` repeats a name the file sets, so many issues under one long name cost the square → `ithax.model.issues.issue_limit`, which stops the text where issues are made; every way in that gives a model's issues is inside it. A check makes an issue with `Issue.at` (no path past the limit) and moves one with `Issue.moved` (not counted twice), and a message shows a name through `quoted`, which also keeps the descriptions a check prepares for each value short → `tests/model/test_issue_limit.py` (a new check that repeats a name gets a file in its `SHAPES`) and `tests/model/test_repeated_keys.py`, which judge the size of the answer and the memory (#688, #702). Past the limit one issue stands for several, so code that takes a check's issues never drops, counts or compares them by `code`, `path` or number to decide something: it leaves the check out (`meaning_pass(model, None)`), adds up `Issue.errors`, or compares `Issue.place` (review of PR #723).
  - A name the file sets, written again for each member of a set, so that the model grows with the square of the file → `ithax.model.indexed.repeats_a_long_name`, which leaves such a program unexpanded → `tests/model/test_long_member_names.py`, judged by memory (#727).
  - A new file format needs its decoder note before code (guide "Decoders of outside files").
  - The helper is the decode worker, `ithax.model.bounded_child.run_child`. The checks are `tests/test_scaling.py` and, for a worker that an input kills in the nightly fuzz run, `scripts/fuzz_report.py`, which reports the input (`tests/properties/last_input.py`). The corpus of hostile files is `CORPUS` in `tests/properties/hostile_files.py`, each made by code and read through the worker (`tests/properties/test_hostile_files.py`): a file that broke a reader in a review is added there, with what its refusal says. A new reader in the worker gets a `DocumentKind` with a `Packing`, which changes the bytes inside a file's parts (a workbook's members, a Parquet file's footer) so that they reach the decoder; an exception the reader lets out of the child fails the property, judged by the child's exit status and not by its words, a decoder's abort does not (#567). A decoder not yet in the worker is M23h's (guide "Milestones"); until then a reviewer applies the rule by reading.

**Model**
- A validation group that one domain runs and another silently skips → a row of `ithax.model.validation.passes.PASSES`, applied to stepped models or exempt with its reason and spec line; a new group is a new row → `tests/model/test_validation_passes.py` (#456).
- An edit (rename, remove) or a validation check that finds references by its own walk, or renames by replacing text → `ithax.model.references.references`, or its typed view `model_references` for a built model; inside an expression, `ithax.model.sd_expressions.renamed` → `tests/test_conventions.py` (outside the walker: a `"$param"` key, the parser's name lists or the parser module imported, and in validation and the edits a `ParamRef`'s `.parameter` or a setting's `.refers_to` read outside the named `REFERENCE_READERS`, each keyed by its qualified function and pinned to its count of reads, or `Name`/`Param` imported from the parser; a setting's allowed types come on the walker's `Reference.allowed`), `tests/properties/test_edits_keep_references.py` (#483, #485). The interface's review reads what a block's rename explains from the schema as the walker does (`renamedItem` in `ui/src/canvas/review.ts`) and takes a rename back only through `rename_component`; both sides must agree on `tests/fixtures/rename_cases.json`, which `tests/model/test_rename_cases.py` checks against the walker's forms and `review.test.ts` against the review (#263, #498).

**Files and paths**
- Windows paths without a drive, symlink or junction aliases, `..` after a link → `ithax.service.paths.canonical`.
- Saving or recovering several files → `ithax.service.commit` (redo only; `FILE_ERRORS` mapped to `CommitFailed`); read a project folder only through `ModelStore.settled` → `tests/service/test_commit.py`, conventions test (#182). The defects:
  - a save that restores old files after its commit point;
  - a recovery that admits an unfinished change;
  - a filesystem error that escapes as anything but `CommitFailed`, including a NUL's `ValueError` and a symlink loop's `RuntimeError`: one guard over each whole call;
  - a read made inside a lock hold that did not settle the folder.
  - One lock per folder covers a whole commit or replay, so a replay never removes a later commit's record.

**Processes, waits and tests**
- A loop that never checks for cancellation.
- A cancel check counted in items, not time, or a pass it cannot interrupt (a cyclic garbage collection over millions of objects, freeing a large model in one go) → `ithax.engines.agent.wellmixed.Gate`: asks by the clock, freezes what is alive at each reading, and `release` frees in gated chunks → `test_every_walk_over_the_agents_asks_by_the_clock`, `test_the_agents_are_out_of_the_collectors_reach_inside_a_walk` (#509).
- A wait with no time limit. Every `join`, `wait`, `communicate` or queue `get` in `src` takes a timeout or carries a comment naming what ends it (P22).
- A read or write of a run's child's pipe in the service: a child can stop half-way through a message, or read none, and the service then waits past the run's limits and cancel. `poll()` does not help: it is true from the first byte. `Process` arguments are such a write, so they stay small → `ithax.runs.channel.ChildLink` (`take`, `give`) → `tests/test_conventions.py` (`test_a_run_s_child_is_read_and_written_only_through_its_channel`), `tests/runs/test_channel.py` (#680).
- A `while True` whose `# bound:` comment does not match what ends it: a deadline reset inside the loop, a count never advanced, "none" on a loop that should end. The conventions test checks only that the comment is there (#247).
- A `with lock:` around work that waits on no I/O and no other lock needs neither a timeout nor a comment.
- A stop that signals or reaps only a process's leader, so a descendant that ignores SIGTERM, or whose parent has exited, survives → one process group per child, and SIGKILL to every group after the grace period, whether or not its leader has ended. A blocking `subprocess.run`, or a shell, `make` or JavaScript driver, passes no stop on to its child, so every trial's entry point is a Python driver that reads its arguments through the helper, which makes paths absolute → `docs/research/trial_children.py` (`run_supervised` is the blocking form), `tests/test_research_trials.py` (#303).
- A wrapper or entry point that runs a command as its child (not by `exec`), or stays after it, and that, when stopped by TERM, INT or HUP, leaves its child or a service it outlives running, or lets go of files still in use → one stop handler, set in every phase, which remembers a stop (#211, #448, #453). Such a wrapper also closes no descriptor it inherits, at any time: the AppImage runtime's keepalive pipe is one → `test_apprun_keeps_every_descriptor_it_inherits`. Instances:
  - AppImage `AppRun` → `test_a_signal_in_any_phase_stops_everything_from_the_appimage_before_apprun_ends` in `tests/linux_package/test_appimage_build.py`, every phase with and without a service;
  - `remote_host`: every stop (input ending, input silent past the lease, TERM, INT, HUP) goes through its one `_Stop`; every archive goes through `_receive`, which turns any exception into status 2 and removes what it made, and every member through `member_problem` → `tests/runs/test_remote_host.py`, `tests/properties/test_remote_receive_never_raises.py`.
  - `ithax.runs.remote`: every `ssh` child starts in its one `_start`, whose `setup` (readers through `_own`, the run's writer) runs under the child's ownership; it is waited for only in `_supervise` and stopped only by `_kill`, which kills its whole process group (a proxy too); a run's connection is owned by `_HostRun` from the `with` that starts it → `unsupervised_children` and `ownership_escapes` in `tests/test_conventions.py`, `test_a_thread_that_cannot_start_leaves_no_ssh_no_writer_and_no_host_folder` and `test_a_stall_in_any_phase_cannot_hold_up_a_stop` (a proxy child, a removal's pipe held open) in `tests/runs/test_remote_target.py` (#481).
- In tests:
  - a fixed `time.sleep` used to wait → a deadline loop, an Event or `tests/overlap.py`; a sleep outside every loop carries a `# sleep:` reason;
  - a `/proc/<pid>/stat` read, or a clean-up `os.kill` or `os.killpg`, that does not allow for the process having gone → `tests/processes.py` → conventions test (#185, #389);
  - a component test that acts on the Canvas before its opening fit is applied, so the fit undoes its zoom or leaves its new block outside the view, where React Flow never draws it → `drawn` or `settled` in `ui/src/test/canvas.ts`, which wait for `data-fitted`, never a longer wait → "says when its opening view is settled" in `CanvasScreen.test.tsx` (#531, #649).
- A scheduled workflow (#331, #334):
  - run each long tool under `timeout --signal=INT --kill-after` below the step's and the job's limits;
  - run reports on `failure() || cancelled()` or `always()` → `tests/test_workflows.py`.

**Interface**
- State written from a stale draft, or after its screen has closed.
- A part of the model read as its type says, where a file broken by hand holds another kind, so that the screen fails → `components`, `connections`, `experiments`, `parameters`, `parameterOf`, `parameterNames` and `readComponent` in `ui/src/canvas/model.ts` → `ui/src/canvas/brokenFiles.test.tsx`, which breaks any place of five models and presses Reject or Reject all (`ITHAX_BROKEN_CASES=all` for every case; #751), `ui/src/app/brokenScreens.test.tsx`, which opens the other screens on the same files (#758), and `ui/src/canvas/modelReads.test.ts`, which finds a read that goes past them (#757).
- An error thrown while the answer to a write, a reload or a run's start is handled, leaving the session `busy` or `saving` for good → `release` in `ui/src/canvas/session.ts` → "an error while an answer is handled" in `session.test.ts` (#757).
- What the review's baseline takes in after a write (a Reject that takes in a user's own or accepted item, or one that takes in another outside change) → the one rule `absorb` in `ui/src/canvas/review.ts`, which every write goes through; a rename's Reject also moves keys (a connection out of the block, keyed by its `from` end, and the block itself), so an item at a moved key is judged by the item it came from → the matrices "the baseline after a Reject" and "… by where an item names the block" in `session.test.ts`, the second generated from the kinds of item and the places that name the block; and any sequence of outside renames, own writes, Accept, Reject and Reject all → the seeded `reviewSequences.test.ts`, whose invariants (no own change marked, no name of a missing block in the model or the baseline, read by the test's own oracle; the product's one helper for it is `missingBlocks`, which the Accept and item Reject refusals and Reject all's notice read, Reject all gives the baseline, no own write leaves a rename it built on marked) a new review rule must keep (#505, four findings; since #515 no asserted seed fails, the chains run's seeds including those past its range that found a bug; a known failure would be an explicit row asserting why it fails).
- A marked item that the user's own write takes in (a rename, decision B; an added block, #512) leaving the baseline naming a block it lacks: a block the item taken in names (a server's pool, a failure's server, a rename's new name) → the one fixpoint `builtOn` in `ui/src/canvas/review.ts`, closed by `missingBlocks` over the baseline that `adoptAll` and `absorb` make, the same `adoptAll` the session adopts with, Accept of a rename included (judge's decision (owner-delegated), 2026-12-20) → the session tests "the take-in of an added block" and the `chains` run of `reviewSequences.test.ts`, whose blocks name each other (#640, reviews r640a and r640b).
- A rename the review reads as a removal and an addition: one seen only through another rename → `renames` in `ui/src/canvas/review.ts` reads each block through the renames found, and `renamedItem` renames an expression with `sdExpression.ts`, the port of `ithax.model.sd_expressions.renamed` → invariant (vi) of `reviewSequences.test.ts`, with the chains run's renames of a block a renamed block names, `tests/fixtures/sd_rename_cases.json`, read by both sides, and `sdExpression.generated.test.ts`, which asks the service about 20,000 random texts (#653, #641, #642, reviews r641a and r641b).
- A place in the model shown to people as a JSON pointer (an Undo label `set till/service/mean`, a changed field `service mean`) → `placeWords`, `settingWords` and `fieldName` in `ui/src/canvas/`, which read list entries from the value held and keep a key a user named as written → `ui/src/canvas/labels.test.ts`, a tokenizer scan (comments, quotes, nested templates, regular expressions, JSX text) that fails on a sentence built from `pointer(` or a name holding it, or a place joined with spaces, and appends a known-bad label to every file it reads to prove it read each to the end (#264, three reviews of PR #521). A key a user named (a set, a table, an attribute, an option) shown respaced or capitalised → only `settingPlaceWords` respaces, and only a setting's name from the component type; `placeWords` keeps every key as written → `ui/src/canvas/userKeys.test.ts`, one row per caller with an underscored user key, and a scan of every file that imports `words` that lets it take only a name from a component type or an edit kind (`words(name)` and `words` passed as a value, `.map(words)`, are refused); a field that shows a user's key (an attribute's legend, a part's "Use parameter for") takes it as `label` (#264, four reviews of PR #521).
- State kept for one file (an offer to read it again, a unit's Undo, what this window's import gave: the file picked, its preview, a workbook's worksheets) that outlives a new listing of that file, so a later action sends a value from an older listing → `useFileDraft`, or `useFileDraftMap` for a value per file, in `ui/src/data/fileDraft.ts` → `fileDraft.test.ts`, which also fails on a `Map`, `Set`, `Record<string, …>` or string index signature in the type or argument of a `useState` or `useRef` call, however it is wrapped, in `ui/src/data/` outside that file; comments and strings are not read as calls, and a type alias, `useReducer` or `useMemo` is not seen (#488, #490, #534, three reviews).
- A run count or estimate in the interface that disagrees with what the service plans or runs (a search's stages, KN, a front, Optuna stopping early, an undefined objective, a sketch, a search per scenario; a pace from a search run or one of another length) → a search's count is its plan, `ithax.runs.search.planned_replications` (which the progress bar also uses), worked out in the interface only in `ui/src/experiment/runCount.ts`, said "Planned:" ("Up to" for a front), with a caveat for each departure the service decides can apply (`PlannedRuns.departures`, keys in `DEPARTURES`); never a forecast ("about", "at least"); every rule constant the interface mirrors is held equal by a test → `tests/runs/test_search_run_counts.py` runs the real search over the reviewers' cases into `tests/fixtures/run_counts.json` (plan and runs by stage, failing when stale), and `ui/src/experiment/runCount.test.ts` requires the interface's plan and departures to equal the service's, and each stage whose runs differ to be explained by a departure the run took (#111, seven reviews of PR #635; `docs/decisions/2026-12-17-the-run-count-is-the-plan.md`).
- An untrusted Parquet or `.xlsx` file read in the service's process (one that decodes to gigabytes, a dictionary expanded into one string per record, a footer that understates its sizes, a damaged footer that aborts pyarrow's C++, a value Python cannot hold) → only `read_bounded` in `src/ithax/model/data_files.py` reads one, in the child `ithax.model.data_child`, started only through `ithax.model.bounded_child.run_child`, whose `ChildLimits` bound its data segment (not its address space), its processor and wall time and the bytes of its answer and errors, and which dies with its parent; any end but its answer E189, and running out of memory named as such (`docs/decisions/2026-12-15-parquet-in-a-child-process.md`, `docs/decisions/2026-12-23-xlsx-in-the-data-child.md`); text the user supplies, such as a worksheet's name, goes to a child on its standard input, never as an argument (review of PR #676); inside it `_DecodeBudget` counts the footer's sizes and each batch's size as cells, and turns a conversion's exception into E189 at its column; the child's answer line is worked out only in `data_child._answer_line`, which refuses a file as too wide only when its column names alone pass `ANSWER_LINE_BYTES` and gives the preview what the names leave → `tests/model/test_xlsx_child.py`, `tests/model/test_parquet_child.py` (an aborting footer, an understating footer under a lowered cap, both limits, each in a fresh process), `tests/properties/test_hostile_files.py` and `test_documents_never_raise.py` (the corpus, and changed bytes), `tests/model/test_data_parquet.py` and the property of valid files with extreme values (#117, seven reviews of PR #539; a property over generated names and cells holds the answer line's bound; `tests/test_conventions.py` checks that nothing else in `src/ithax/model` starts a process or sets a limit).
- A refusal that opens the Data screen's offer to read a file again although no encoding or delimiter changes it (a name, a project, a request, a file over the size limit) → the one rule `readsAnotherWay` in `ui/src/data/ReadChoices.tsx`; each such refusal is a row of its `it.each` table, and the screen's size limit equals the service's → `tests/test_conventions.py` (#488).
- Focus moved into a closed side-panel overlay → `useSheet`'s `reveal` → `SideSheet.test.ts` (#192).
- Focus left on `<body>` when the control that had it unmounts (the Data screen's offer to read a file again, on a read, a refusal or a failure) → one effect moves it to a control that stays → a test per way the control goes, checking `document.activeElement` (#488, two findings).
- A project read or changed outside App's queue → `run` and `ProjectApi` in `ui/src/app/projectActions.ts` → `projectActions.test.ts`. While an action is pending, Home disables the conflicting actions and says so (#201).
- An answer acted on against the state when its request was sent: a read that puts back the value a later write replaced, writes answered out of order, a completion that ends what a newer action started → one order (`useRequestOrder`: `act` for what changes something, `read` for what is shown; #589), or, for writes that must all be sent, one queue (`oneAtATime`; the settings provider sends every settings read and write through one); do not reconcile answers by their order; read state when the action runs (`useCurrent`). A test per site lets a slower request finish after a newer action (#200). A listing read in the background (the Data screen's on a `data` event) never blocks an action: every action goes through one helper (`act`), the listing waits for the pending request, and one that answers after an action started is set aside and read again (#496).

- A value the service lists to a client (a workbook's worksheet titles) that the request part sending it back refuses, so a listed choice cannot be chosen → `sheet` takes every character a title can hold (`_CONTROLS` in `ithax.service.data`) → `tests/properties/test_listed_sheets_are_choosable.py` (#489, two findings).
- A domain named in the interface outside the registry, so that a domain added later is shown as another's (a comparison, a list, a table keyed by domain, a default) → `notationOf` in `ui/src/canvas/notations/registry.ts` → `domainNames.test.ts` beside it, which finds a domain's name written anywhere else (#580, PR #958).

**Specs and records**
- `docs/DECISIONS.md` gains a line, or a record in `docs/decisions/` is removed or changes anywhere but its end; a correction is a new record that names the one it supersedes → CI job `decisions` (`scripts/decisions_append_only.py`), `tests/test_decisions.py` (#189, #213, #244).
- A checklist, plan or spec edit that drops part of an accepted decision, or leaves open a marker the decision answered → `tests/test_phase_1_review.py`, `tests/test_phase_2_milestones.py` (#208, #214).
  - `tests/test_phase_2_milestones.py` checks the guide's Phase 2 rows for their names and order, for every code of the archived "What Phase 2 holds" and every "Phase 2 table" item of the Phase 1 review, for a catch-all, and for the parent issue of each row the replan of 2026-12-17 cut or added and of the Beta row. It does not check the rest of a row's text: a reviewer reads a plan edit that changes it against the row's parent issue (#621).
  - Map every owner-decision item, later-phase reading and open spec marker (a spec line saying "owner question", "deferred" or "Phase 1 review") to a row of `docs/research/phase-1-review.md` "Coverage"; a plan's items to rows of the guide's "Milestones" table.
  - Name each item in a row, never through a catch-all ("and the rest").
  - Never let a milestone close by listing an accepted item.
- A spec's time grid or reference graph with a gap (#241):
  - every time that bounds a run or a statistic lies on the grid;
  - name every graph the references form, with its cycle rule and its issue code;
  - each cycle rule covers every case: flows as well as auxiliaries, initial values as well as rates, joints as well as chains.
- A replaced paragraph left beside its replacement, often by a merge of `main`. Signs: two items of one section that open alike, a bold lead-in repeated, an older sentence the new one narrows left unqualified. Reader-version phrases name `migration.FORMAT_VERSION` → `tests/test_docs.py` (#380).

## Coding sessions

Read this with `CLAUDE.md`. It is drawn from M21 to M23, which ran in parallel on 2026-12-06.

### Keep doing

- **Fix the class, not the site.** At the second finding of a class in one PR, as guide "Review findings" says:
  - find every site of the class in the repository and fix them through one shared helper;
  - add a check that would have caught the next one: a lint rule, a conventions test or a property test;
  - say so in the reply to the second finding, and add the class to "Code Review Rules" (#480, #483, #484).
- **Root cause with numbers.** Repeat a flaky test 20 times under `-n auto` and report the worst case against its bound (#481).
- **Departures as proposals.** Report what differs from the issue or spec, with its reason and size.
  - A departure from a spec changes the spec in the same PR, with a dated line (guide rule 6).
  - A blocking question is an "Owner decision" issue before the work; a reversible reading is a decision record listed under "Readings" (guide rule 5).
  - Scope left out of the PR is a follow-up issue, linked under "Left" (#483 → #485).
- **Full check before every commit** (`CLAUDE.md` "Commands"). `check.sh` catches route and request inventories; `fast.sh` does not. A change to documents only needs `bash scripts/check.sh docs` instead (`AGENTS.md` "CI").
- **Say what is shared.** The PR body names the shared code touched and the other open PRs it overlaps.
- **Look at the screen before closing an issue.** An issue with a line "In the interface" is done when the named screen shows it, seen in the running app or held by a browser test. #803 and #805 were closed while Results showed no warning of a run (#1017).
- **Hold when told.** A paused session pushes nothing and spends no review.

### Stop doing

- **SHAs from memory.** Copy every SHA from `git rev-parse HEAD` (two wrong SHAs: #460, #483).
- **Widening a bound to get green.** Find what took the time; build the bound from named constants (#481).
- **Rewriting history.** No amend, rebase or force-push of a pushed branch. A correction is a new commit, and `main` comes in by merge.
- **Overlapping PRs.** Each merge makes every open PR that shares files with it merge `main` and be reviewed again; #488, #489 and #490 share `docs/specs/3-desktop-app.md` and more, so merging any one does this to the other two.
  - Keep at most two PRs open per session (`docs/decisions/2026-12-13-coding-session-practice.md`).
- **Fixing only the named site.** A second finding of the same class costs a review round (guide "Review findings").
- **Boilerplate in PR bodies.** Cite a record once by its path; do not restate it.

### Merging main

When the orchestrator says "merge main", make one push:
1. `git fetch origin main && git merge origin/main`.
2. For each spec the PR changes, keep its change-log line under "Unreleased" and leave the version number as main has it (guide rule 6). A PR opened before #550 merged keeps its numbered line and takes the next free version after main's, as before (guide rule 6, the transition).
3. Resolve each conflict so both sides' changes survive, except in `docs/DECISIONS.md` and `docs/decisions/`: there, take main's file whole and put the branch's change in a new record (`pre-push` step 1). Keep additions from both sides (shared tests, inventories, change-log lines). Where both changed the same text, write one version carrying both changes, never the old text beside its replacement. If the PR changed a file outside its scope, raise it with the orchestrator rather than dropping the change in the merge.
4. Run `bash scripts/check.sh; echo EXIT=$?` (`bash scripts/check.sh docs` when the PR changes documents only) and `python scripts/decisions_append_only.py origin/main`, plus `cd ui && npm run check` when `ui/` changed.
5. Report as below. The orchestrator has a fresh Claude agent review the new head ("Review requests", `docs/decisions/2026-12-21-summaries-on-github.md`).

### Reporting to the orchestrator

Send one message per push, with every number copied from command output:

`#<PR> head <git rev-parse HEAD> · check.sh EXIT=<n>, <n> passed · ui <result|n/a> · open threads <n> · specs <file version, ...> · product lines +<a>/−<b> · overlaps <PRs: files> · next <item>`

### Review requests

- From 2026-12-21 the second review is a fresh Claude agent's (owner decision, `docs/decisions/2026-12-21-summaries-on-github.md`); it ends with a PR comment `Claude review: <head SHA>` and its findings. The bullets below hold while Codex also reviews.
- Codex reviews each push on its own and reads this file.
- A manual request is just `@codex review`. For a merge head, write `@codex review: merge head, docs/agents/rules.md "Merge heads"`.
- Only the orchestrator posts a manual request.
- While Codex reports its usage limit, post no request.
- For a head pushed in that time, the orchestrator has a fresh Claude agent review the PR by "Code Review Rules". That agent ends with a PR comment `Claude review: <head SHA>, no open findings` (`docs/decisions/2026-12-13-claude-review-when-codex-is-limited.md`).
