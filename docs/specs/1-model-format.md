# Spec 1: Model Format and Engine Contract

> Version 1.58 · working copy in the repository (the source of truth) · changes are listed under "Changes in this version".

A model is one JSON file that passes a published schema.
Every engine is a plugin that implements the same five functions.
The interface, the engines and any AI assistant all work through these two contracts.

> **Warning: partly tested.** A prototype ran this format on three models.
> The `weibull` and `empirical` with `values` distributions passed the sampling test at M2, and `empirical` with `data` at M6 (AKS-113); the `remote` run target runs from M22, against a local sshd (#433); the `cluster` target has never run and is built in Phase 4 (owner decision A1 of 2026-11-09).
> Scenarios run from M3 in the experiment manager, and objectives and constraints from M5 in the simulation-based search (AKS-109).
> Verify each when its milestone arrives, and update this spec.
> See "Known gaps" in the Build guide.

## Scope

- **In:** the model file, units, validation, the engine plugin interface, run targets, the results format, versioning.
- **Out:** any specific engine (specs 2, 5, 6), the interface (spec 3).

## Model file

| Key | Holds |
| --- | --- |
| `format_version` | Version of this format, for migrations |
| `meta` | Name, description, author, template of origin |
| `domain` | Which engine family the model targets, for example `process` |
| `components` | The blocks: each has an id, a type and parameters |
| `connections` | Directed links between component ports |
| `parameters` | Named values that experiments and optimizers may change |
| `experiments` | Run length, replications, warm-up, scenarios |
| `objectives`, `constraints` | What to optimize and within what limits |
| `sets`, `tables` | For an indexed optimization model: named lists, and numbers given for their members (format 0.2) |
| `run` | Run target and fidelity level |

A minimal example:

```json
{
  "format_version": "0.1",
  "meta": {"name": "Coffee shop"},
  "domain": "process",
  "parameters": {
    "tills": {"value": 1, "type": "integer", "min": 1, "max": 5}
  },
  "components": [
    {"id": "arrivals", "type": "source",
     "params": {"interarrival": {"dist": "exponential", "mean": "2 min"}}},
    {"id": "till", "type": "server",
     "params": {"capacity": {"$param": "tills"},
                "service": {"dist": "exponential", "mean": "1.5 min"}}},
    {"id": "exit", "type": "sink", "params": {}}
  ],
  "connections": [
    {"from": "arrivals.out", "to": "till.in"},
    {"from": "till.out", "to": "exit.in"}
  ],
  "experiments": [
    {"id": "base", "length": "210 h", "warmup": "10 h",
     "replications": 30, "seed": 12345}
  ],
  "run": {"target": "local", "fidelity": "standard"}
}
```

## Units

- Every physical quantity is written with its unit, as in `"2 min"`.
- Values are converted to SI on load.
  A dimension mismatch is a validation error.
- Library: pint, confirmed by the M1 research note `docs/research/spec-1-schema-and-units.md`.
  It is declared as `pint>=0.25.3`: pint 0.26 needs Python 3.12, so Python 3.11 installs the 0.25 series.
  pint accepts much more than the grammar under "Quantities" (for example `2min`, `2 minutes`, `2 * min`, `nan s`), so the loader checks the grammar first and uses pint only to convert.

## Validation

Two passes, both run before any engine starts:

1. **Schema:** structure, types and required keys, checked against the JSON Schema (draft 2020-12, validated with the `jsonschema` package; the schema uses no `format` keyword).
2. **Meaning:** no dangling connections, no unknown component types, units of the right dimension, parameters within allowed ranges.

The JSON Schema checks only the top-level keys, the JSON type of each top-level value, and that every component, connection, parameter and experiment entry is an object with its required keys of the right JSON type.
Identifiers and names (`domain`, a component's `type`, `metric`, `run.engine`) are typed as plain strings and component settings (`params`) as a plain object, with no patterns and no per-type required lists; quantities, plain numbers and the enumerated words (a parameter's or variable's `type`, `sense`, `op`, `run.target` and `run.fidelity`) may be any JSON value in the schema.
This is so that the meaning-pass codes in the table below (E102, E110 to E171, E174 to E179, E198, W200 to W204, W206 to W209, W213 to W216, W500, W520, W521, and E525 (#1158)) and the run codes E172 and E173 are reported with their specific codes.
The schema is `src/ithax/model/schema.json` with the part of each installed domain added ("Domains"); `GET /v1/schema` serves it (spec 3).
Component type descriptions (settings, ports) come from the adapter's `Capabilities`; the model layer carries a type catalogue for each domain that has components (`process` from spec 2's block reference, the others from spec 5), and the adapter's `capabilities()` must equal it (tested).
Flow rates for W201 are propagated from sources: a probability branch multiplies by weight/total, a batch divides by `size`, an unbatch multiplies by it, merges add; where a rate cannot be propagated (branches by `least_busy`, `shortest_queue` or an attribute, stores, timeouts, and loss points: a `queue` with `on_full: discard`, or a source whose next block has a finite capacity, since either admits less than the offered rate) the check is skipped for every server downstream.
In detail (AKS-91): a source's rate is 1 / the mean of its `interarrival`, also with `max_items`; a block with a finite capacity is a `queue` or a server with `queue_capacity`; a server under a schedule or a failure passes its rate on and is checked against its mean available capacity, the time average of E[min(scheduled capacity, capacity − failed units)] (E[max(scheduled capacity − failed units, 0)] with `crew` `stays`; #809): the scheduled capacity averaged over the first `period` of the run, or over the longest experiment when that is shorter, each failure block down a share mean repair time / (mean time to failure + mean repair time) of the time, independent of the schedule and of each other (a server with two schedules is not checked) (#73); a pool is checked too: the loads (rate times mean service time) of the servers that name it, added up, against the pool's mean available capacity, when at least one of them has an unlimited queue; an unbatch multiplies each batch it receives by the size of that batch, undoing one level of batching; a block on a loop of connections, or after one, is skipped, since a rate on a loop needs the traffic equations solved; so is everything after a value that cannot be read (a reference with E150 or E152, inconsistent fields, an `empirical` `data` column, an interarrival mean not above zero).
A block no source reaches gets rate zero, and a server or pool that no item reaches (rate zero, for example behind a route of weight 0) is not checked: no queue forms, even where a schedule leaves no unit on shift (review of PR #159).
Only the first connection from an output port, with both ends valid, carries items.
The mean of a distribution is its theoretical mean from the sampling test under "Distributions", except that a `normal` is sampled clipped at zero, so its mean is mean·Φ(mean/sd) + sd·φ(mean/sd), which equals `mean` to within one part in 10⁷ when `mean` ≥ 5 `sd`.
Rates are compared with the capacity exactly.
The warnings W201, W202, W206, W208, W213 to W216 are checked with each parameter at its `value` and in each scenario (W214 in those of its own experiment), and name the first case that fails; not at `min` and `max`, since a search tries values the modeller may expect to be poor.

Errors name the component and the key, in plain language.

Before the schema pass the file is read as UTF-8 JSON (a leading byte order mark is accepted).
Text that is not JSON, `NaN` or `Infinity`, a whole number with more digits than Python reads (4,300 by default), nesting deeper than 64 levels (each object or array is one level, and the top-level value is level 1; #290), and a key written more than once in one object are E100, because the file cannot be read unambiguously.
Each key written twice is an E100 at its place, for the first 100 (proposed); the others are counted with the issues left out (below; a key inside a value that a later repeat replaced is not counted: it is not in the document read).
A file with a schema issue is not loaded further.
Loading then converts every value (see "Units") and reports, with its own code, each value it cannot convert; the checks across the model (identifiers, references, the connection graph, ranges, metric names, warnings) follow on a model that loads.
When some components of a `process` model cannot be converted, the checks of single values still run on the components that can, so every error shows at once: parameters (E151), setting ranges (E123), distribution fields (E160) and clipping (W202), each at its place in the file; the checks across the model wait until every component converts, since a connection to a component that could not be converted would read as a connection to nothing (#92).

The issues of one model are bounded together, whichever checks make them (#702): their `component`, `path`, `message` and `hint` hold at most 1,048,576 characters.
The issues listed are the first, those of the schema pass sorted by `path` and the others in the order the checks make them, with none missing between them; from the first that does not fit on, issues are counted, not listed.
One last issue then stands at the whole file (`""`, `component` `null`) and says how many were left out, and how many of them are errors.
Its code is E100 when an E100 or E101 was left out, so a file that does not match the schema is never saved; else E199 when an error was, so a model with an error never passes for one with warnings only; else W205.
When the first issue alone is over the limit, the last issue stands alone and says so.
A message shows at most the first 200 characters of a name from the file, then "…"; the `path` and `component` hold it in full.
A model whose issues are within the limit, some 3,000 of the usual length, gets every one.

## Engine contract

Each engine adapter is a Python class with five methods:

| Method | Does |
| --- | --- |
| `capabilities()` | Declares domains, component types, hardware needs and parallel modes |
| `validate(model)` | Engine-specific checks beyond the common ones |
| `translate(model, experiment_id, workdir)` | Writes the engine's own input files |
| `run(workdir, on_progress, cancel, workers)` | Executes, reports progress, honours cancel |
| `collect(workdir)` | Reads engine output into the common results format |

Adapters are discovered as plugins, so a new engine needs no change to the core.

Discovery mechanism, confirmed by the M2 research note (`docs/research/spec-1-plugin-mechanisms.md`): Python entry points in group `ithax.engines`, each naming a class that implements `EngineAdapter`; the product's own adapters are registered the same way in its `pyproject.toml`.
The entry-point name is the adapter name that `run.engine` refers to and equals the class's `name`.
Entry points are listed without importing them; each is then loaded inside a guard, and one that is refused is left out and logged, never fatal, with an E103 issue that names its package and says why, which Settings > Engines shows (#816, `GET /v1/engines/problems`).
The names of the product's engines (`highs`, `mesa`, `pysd`, `scip`, `simpy`) are reserved: an entry point of another package that takes one is refused without importing it, and the product's engine stays.
Two other entry points with the same name are both left out, without importing either.
An adapter that gives a domain Ithax does not have, a component type that none of its domains has, or a type described otherwise than Ithax's catalogue describes it is refused: a model of it would fail while it loads, and `GET /v1/schema` describes the types by name alone (#580, #816).
Two engines of one domain describe the same types, and both stay, so that `run.engine` can choose between them.
The guard covers the whole load: importing the entry point, creating the class with no arguments, and calling `capabilities()`.
One of the product's adapters imports its engine only where it runs, so the service does not load the engines (#658): an engine that is not installed is found at discovery, by its missing package metadata, and one that is installed but does not import fails its run with E190 and is reported by the package's installation check.
An entry point that fails any of these, whose object does not provide the `EngineAdapter` methods, whose `capabilities()` does not return `Capabilities`, or whose class `name` differs from the entry-point name is left out and logged in the same way, since `run.engine` could not name it reliably.
The installed adapters are discovered once per process, when they are first needed; an engine installed later is found after a restart.
The product's process adapter is named `simpy` (entry point `simpy = ithax.engines.process.adapter:ProcessAdapter`) and its optimization adapter `highs` (entry point `highs = ithax.engines.optimize.adapter:HighsAdapter`, AKS-108, owner to confirm); the `version` of each is its engine's own version, SimPy's and HiGHS's as their installed distributions (`simpy`, `highspy`) report them, since the engine decides the results a repeat must reproduce; the product's own version is the manifest's `product_version` (#78).
The product's version follows owner decision F7: semantic versions, written to PEP 440 in the package (`0.1.0.dev0` until v0.1.0 is tagged).
The group name follows the package name, `ithax` (owner decision C8; it was `lcsim.engines` while the package was the placeholder `lcsim`, and no release used that group, so it is not read).

### Domains

A domain is one `Domain` object (`src/ithax/model/domain.py`; #604): its name and words, its default engine, its component types, the top-level keys its model file must and may have, how its experiments run, what a new model starts with, its own checks, its reserved ids and the measures of its whole model.
The loader, the schema pass, the meaning pass, the edits, the run summary, the service and the interface ask that object, and none has a list of domains of its own.
A domain is found as an engine is, by a Python entry point in group `ithax.domains` that names the object; the product's own (`process`, `optimization`, `system_dynamics`, `agent`, `routing`) are in `src/ithax/model/domains/`, one module each.
`chain` is not one: it is a file of several models (spec 5 "Combining engines").
The names of the product's domains, and `chain`, are reserved.
A domain that does not load, whose object is no `Domain` or holds a value of another type than its description says, or that names a top-level key the format does not have or a component type another domain has, is left out with E103, as an engine is.
A domain of another package may have the keys `parameters`, `components`, `experiments`, `objectives`, `constraints` and `time_unit`; one that asks for `connections` or the keys of a program is left out too, since those are written for Ithax's own domains.
A domain without experiments is solved once: a run of it names no experiment, and its `summary.json` holds what its engine gives as the solution.
The JSON Schema's part for each domain (the keys it needs, those it may not have, and the keys of its experiments) is derived from the object.
A domain's own checks run in the meaning pass beside the common ones, which read its component types: identifiers, settings, parameters, ranges, distributions and their data, experiments and metrics.
One that raises, or gives something else than issues, gives E104 at `/domain`, and the model does not load, since it was not checked.
A new domain brings its spec, `docs/specs/domains/<domain>.md`; `docs/specs/domains/README.md` lists the steps.

**Engine licence rule.** The product is AGPL-3.0-only (owner decisions B4 and C7, 2026-11-13).
An adapter drives its engine as a separate process through the engine's own input and output files; it does not import the engine into the service process unless the engine's licence is recorded in a decision record (`docs/decisions/`; for the Phase 1 engines, the frozen `docs/DECISIONS.md`) as compatible with AGPL-3.0 for a combined work (Phase 1 engines SimPy, HiGHS via highspy and Optuna are MIT or BSD per PyPI metadata read on 2026-11-05 and may be imported).
Engines are installed by the environment manager, not compiled into the product.
`capabilities()` reports the engine's licence identifier and how it is invoked (`process` or `in-process`).
Because an adapter drives its engine as a separate process that exchanges files, engines under GPL-2.0-only, such as CalculiX, can be used; engine code is never copied into Ithax or linked with it (owner decision F4, 2026-11-13).
A separate process is either the engine's own program, driven through its files or command line, or a driver that lives in its own directory with its own licence file, is licensed apart from Ithax's AGPL under permissive terms compatible with every licence loaded in its process, imports nothing from `ithax`, talks to Ithax only through files, pipes or sockets, and loads no module whose licence conflicts with the engine's.
A check enforces the driver's form: no `ithax` import, a licence file present, and imports limited to a recorded list (owner decision #307, 2026-12-04).
This is not legal advice; further legal review is deferred (F4), and a lawyer confirms the rule before the first public release.

## Run targets

| Target | How |
| --- | --- |
| `local` | A process on this machine |
| `remote` | Another machine reached over SSH |
| `cluster` | A job submitted to a Slurm queue |

Job states are `queued`, `running`, `done`, `failed` and `cancelled`.
The same model file and the same results format apply to all three targets.

Where each method runs:

| Method | `local` | `remote` | `cluster` |
| --- | --- | --- | --- |
| `validate`, `translate`, `collect` | The service's worker process on this machine (`translate` and `collect` in a child process of it: "Division of labour") | The same | The same |
| `run` | In the worker process | The run's manifest and workdir are sent as an archive over SSH to `python -m ithax.runs.remote_host run` on the host, which runs the worker there; the workdir is brought back the same way (Ithax and the engine are installed there, which the service checks first; see "How the `remote` target runs a run") | Phase 4: the folder is synced to the host, the worker is started through `sbatch` and cancelled through `scancel` |

`local` and `remote` run; `cluster` is refused with E172 until it is built in Phase 4 (owner decision A1, 2026-11-09, `docs/DECISIONS.md`).
A file naming `cluster` still loads; starting it is refused and no run is created (spec 3: `POST .../runs` returns 422).
The `remote` target runs from M22 (#433) as "How the `remote` target runs a run" says, and is refused with E172 when no host is set or the host fails its check.
The `cluster` column of the table above is the contract for Phase 4.

The worker entry point (AKS-103, proposed default, owner to confirm): `python -m ithax.runs.worker <workdir> [--workers N]` (`N` defaults to 1).
`<workdir>` is `runs/<run_id>/engine/`, into which `translate` has already written the engine's input.
The worker reads the adapter's name from `engine.name` in `<workdir>/../manifest.json`, creates that installed adapter with no arguments and calls `run(workdir, on_progress, cancel, N)`, with `cancel` reading as set once a file named `CANCEL` exists in `<workdir>`.
It prints one line per progress report to standard output, `{"type": "progress", "fraction": ..., "message": ..., "live": ...}`, whose `live` is there only when a replication has just finished: `{"scenario", "metrics", "measures"}`, its first 300 metrics as `{<metric>: [value, unit]}`, a value that is not defined `null`, and how many it has (#116; spec 3 "Progress events"); and ends with exit status 0 when `run` returned, 3 when it was cancelled, 1 when the adapter raised (the traceback on standard error), 2 when its arguments or the manifest cannot be used, and 4 when the model stopped the run with a `RunIssue` (#74): it then prints the issue as one more line, `{"type": "issue", "issue": {...}}` with the issue object of "Validation issues", the traceback on standard error, so the model's own issue crosses SSH rather than becoming E190 (M22, #432).
It writes nothing itself; time and memory limits are enforced by the side that started it.

The remote host's side (M22, #433; `docs/decisions/2026-12-06-remote-target-readings.md`, a reading): the service reaches the host with the system's `ssh` and runs `python -m ithax.runs.remote_host <command>` there.
`check` prints one JSON line, `{"product_version", "code_sha256", "engines", "cores"}`: the host's Ithax version, the digest of its code (as in the manifest), its installed adapters with their versions, and its processor count.
`run <folder> [--workers N] [--grace S] [--lease L] [--deadline D]` reads from standard input an archive's length in bytes as decimal digits and a newline, then a tar archive of that length holding the run's `manifest.json` and the workdir as `engine/`, extracts it into `<folder>` (which must not exist yet), takes only files and folders under relative, printable UTF-8 names without `..` (stricter than `tarfile`'s `data` filter, which it also applies, so nothing is rewritten), checks that `engine/` is a folder and `manifest.json` a file, neither a link (otherwise, as for an archive that cannot be read, status 2 before anything starts, and the folder it made is removed; review of #453), and runs `python -m ithax.runs.worker <folder>/engine --workers N` in a process group of its own, its lines and exit status passed through (128 plus the signal's number for a worker a signal ended, 137 for one that outlived SIGKILL; 2 when the archive or the folder cannot be used); when standard input ends while the worker runs (a cancel, a lost connection or a stopped service), when it stays silent for longer than `L` seconds (default 60; the service writes a line to it every 5 s, so a connection that dropped without closing is noticed, as sshd's own keep-alive is off by default), when `D` seconds have passed since it started (the service's time limit plus a margin, so a service that is wedged but still writing cannot keep a run going; default 8 days), or when the helper gets SIGTERM, SIGINT or SIGHUP, it creates `CANCEL` in the workdir, gives the worker `S` seconds (default 5) and then kills it, and the worker's group is ended whenever the worker ends (reviews of #448 and #453), and when anything fails once it has started (#698).
Unless the worker finished (status 0), `run` then removes the `<folder>` it made, since nobody fetches the results (#666); status 2 says that nothing of the run is on the host.
`send <folder>` writes `<folder>/engine/` to standard output as a tar archive under `engine/` and removes `<folder>`; `remove <folder>` removes a folder if it exists, and ends with status 1 when something of it stays.
Archives are extracted with Python's `tarfile` `data` filter, once every header has been read: at most 16 MiB of headers (about 10,900 files), no path of more than 32 names, no sparse file, no header that speaks for every member, no member whose stated size is not what the archive holds for it, and nothing but the end after the last one (#561); and `~` in a folder is the remote user's home.
Each numeric option is spelled in ASCII digits with an optional fraction and exponent (no sign, space or other script's digits; at most 18 digits for `N` and 32 characters otherwise) and is a finite number in its range, checked with `strict_json.whole_in` or `real_in` before anything is received: `N` a whole number from 1 to 1,024, `S` from 0 s to a day, `L` above 0 s and at most a day, `D` above 0 s and at most 8 days; anything else is status 2 (review of #453).

## Results

| File | Holds |
| --- | --- |
| `summary.json` | Key numbers, warnings, fidelity label |
| `manifest.json` | Engine name and version, random seeds, run target, timings |
| Tables | Time series and statistics, as Parquet |
| Fields | Spatial results for physics engines, as VTK-family files |

A run is reproducible from the run folder: the model, its manifest and any copied data.

## Versioning

`format_version` is `MAJOR.MINOR` as a string.
Within major version 0 the format changes only additively (owner decision F7, 2026-11-13), and the behaviour of format 0.x as built is accepted as its current behaviour, not frozen (E1).
A minor increase is additive: a reader accepts any file with its own major and a minor no higher than its own, filling defaults in memory.
A major increase ships a migration that rewrites the file after asking the user.
E101 is raised for an unknown major or a minor above the reader's, and for a string that is not two ASCII decimal integers without leading zeros joined by a dot (`"0.1.0"`, `"v0.1"`, `"0.01"`); a `format_version` that is not a string is E100.
A file with E101 gets no other schema issue, because it may follow another version's schema.
This reader is version 0.23, so it opens 0.0 to 0.23 (AKS-123, #77, #258, #348, #108, #347, #352, #349, #350, #353, #354, #357, #356, #355, #358, #437, #443, #781, #782, #809, #818, #819).
Format 0.23 adds `wait_target` on a server and a queue and `time_target` on a sink (#819, spec 2 "Percentiles"), a time above 0 (E123 otherwise).
It also adds the component type `opening_hours` (#823, spec 2 "Opening hours").
It also adds `types` on a server and a sink (#1164, spec 2 "Item types").
It also adds expressions on items (#1168, spec 2 "Item expressions"): the component type `assign`, a server's `service_factor`, a delay's `time_factor`, and a branch's `rule` `condition` with its `conditions`.
It also adds the component type `measure` (#1172, spec 2 "Measures").
It also adds `pools`, `keep`, `give_back` and `release_at_end` on a server, and `give_back` on a delay (#924, spec 2 "Pool"), `interrupts` on a server (#1180, spec 2 "Discipline"), and `repair_pool` and `repair_first` on a failure (#922, spec 2 "Repair by a person").
It also adds the domain `routing` (#627, `domains/routing.md`); that domain in a file of an older minor is E100 at `domain`.
Format 0.22 adds a stock's `can_be_negative` (#818, spec 5 "System dynamics"), true or false (E123 otherwise).
Format 0.21 adds a failure's `crew`, the word `moves` or `stays`, and `stop_at_failed`, a whole number of at least 1 (#809, spec 2 "Failure"; E123 otherwise).
Format 0.20 adds a pool's `absenteeism` (#782, spec 2 "Absenteeism"), an object `{probability, shift}`: `probability` at least 0 and below 1, and an optional `shift` above 0 s, 24 h when absent, which is E123 beside a schedule that targets the pool.
Format 0.19 adds a server's `learning_rate` (#781, spec 2 "Learning curve"), a number above 0 and at most 1 (E123 otherwise).
From format 0.23 a chain's model that is solved once, such as a plan, has no `experiment`, and a link's `from` may name a plan's decision as `variable` (spec 5 "Combining engines"; #1159); either in an older file is E100.
Format 0.18 adds the domain `chain` with its keys `models` and `links` (spec 5 "Combining engines"; #443); `domain: "chain"` in a file of an older minor is E100 at `domain`, with a hint to set `format_version` to `"0.18"`.
Format 0.17 adds the domains `system_dynamics` and `agent` (spec 5 "Model file for the new domains"; #437), with the top-level `time_unit` and an experiment's `time_step`; a file of an older minor whose `domain` is one of them is E100 at `domain`, with a hint to set `format_version` to `"0.17"`.
Format 0.11 adds `patience` on a server and a queue (spec 2 "Reneging").
Format 0.12 adds the component type `assemble` (#354); that type in a file of an older minor is E100 at its `type`, with a hint to set `format_version` to `"0.12"` or use another type.
Format 0.13 adds a failure's `per_unit` and `preventive` (#357); a setting that is true or false takes only JSON `true` or `false` (E123 otherwise).
Format 0.14 adds a failure's `speed` (#356), a number at least 0 and below 1 (E123 otherwise).
Format 0.15 adds a store's `review_period`, `order_up_to` and `multiples` (#355, spec 2 "Store"); `order_up_to` takes the place of `order_quantity` and, if it is left out, of `reorder_point`.
Format 0.16 adds item attributes (#358, spec 2 "Attributes"): a source's `attributes`, whose names are identifiers (E111 otherwise), a branch's `attribute` and `matches`, and `priority_attribute` on a server and a queue; the words `attribute` (a `rule`) and `priority` (a `discipline`) need those settings, so a file of an older minor that uses one has E100 at its setting, or E122 when the setting is missing.
A minor is a number: 0.10 is newer than 0.9.
Format 0.8 adds component settings (spec 2 "Block reference"), the first a source's `arrival_rate` (#352); such a setting in a file of an older minor is E100 at the setting, with a hint to set `format_version` to the minor that added it or remove the setting.
A new setting, type or key takes the format's next minor when it is the first one since the last pre-release, and the current minor otherwise, so each pre-release has one number (#903).
Files that a build between two pre-releases wrote keep loading: a minor's additions only grow.
Format 0.10 adds a search's `objectives` ("Experiments"); a file of 0.0 to 0.9 with it is E100 at it, with a hint to set `format_version` to `"0.10"`.
Format 0.9 adds `trade_off` ("Top-level keys"); a file of 0.0 to 0.8 with `trade_off` is E100 at it, with a hint to set `format_version` to `"0.9"`.
Format 0.6 adds a search's `indifference_zone` ("Experiments"); the key in a file whose `format_version` is 0.0 to 0.5 is E100 at that key, with a hint to set `format_version` to `"0.6"` or remove it.
Format 0.7 adds the `solver` settings ("Top-level keys"); a file of 0.0 to 0.6 with `solver` is E100 at it, with a hint to set `format_version` to `"0.7"`.
Format 0.5 adds a nonlinear `expression` in the objective or a constraint ("Nonlinear expressions").
Format 0.4 adds set aliases, a term's `index` and a table as a variable's bound ("Indexed optimization"); a file whose `format_version` is 0.0 to 0.3 that uses one is E100 at it (the alias set, the `index`, the bound), with a hint to set `format_version` to `"0.4"`.
Format 0.3 adds the rate units of "Quantities" in a `process` constraint's `value`; such a value in a file whose `format_version` is 0.0 to 0.2 is E100 at that `value`, with a hint to set `format_version` to `"0.3"` or write the rate as a plain number of items per second.
Format 0.2 adds the indexed optimization keys of "Top-level keys" (`sets`, `tables`, a variable's `over`, a constraint's `for`, `terms` in a constraint or the objective, and a `linear` that may then be left out); a file whose `format_version` is 0.0 or 0.1 and holds one of them is E100 at that key, with a hint to set `format_version` to `"0.2"`, since a reader of that minor would not know the key.
A file written by the service (a new project) gets the reader's version, 0.23; a file of an older minor keeps its version when edited (owner to confirm), except that an edit bringing in a key, component type or setting of a later minor raises the file to the lowest minor that has everything it uses (review of PR #387, `docs/decisions/2026-12-05-an-edit-raises-the-format-minor.md`).
Each new major version ships a migration that upgrades older files.
The app never opens a file it cannot migrate without saying so.
A migration is a function from one major version to another, registered for that pair of majors; a file is migrated through the fewest registered steps, and a file of the reader's major with a minor above the reader's is never migrated.
The model layer never migrates on its own and never writes the file: a file of another major is E101 when loaded even when a migration exists, and the hint then says that the program can convert it.
The caller (the service, the interface) asks the user, migrates, and saves the rewritten file only after the user agrees.
Format 0 ships no migration; the M1 test registers a test-only one from the test itself.

## Detailed specification

The sections below are binding.
Where they differ from the summary above, these win.
The example above is one of three model files that a throwaway prototype ran successfully.
The prototype script was not retained; the other two files were written fresh at M1, and the owner accepted them (2026-11-09, B1).
This spec, not the prototype, defines the format.

### What the prototype changed

Running three example models against the first draft of the format forced four changes:

1. **Component settings are nested under `params`.** This keeps `id`, `type` and interface data apart from engine settings.
2. **Connections name ports.** A branch block has several outputs, so `["a", "b"]` pairs were not enough.
3. **Parameters are referenced with `{"$param": "name"}`.** Experiments and optimizers change the parameter, and every use follows.
4. **Experiments carry a `seed`.** Without it a run cannot be repeated.

### Identifiers

- Pattern: `^[a-z][a-z0-9_]{0,63}$` (E111), for the id of every component, parameter, experiment, scenario, objective, constraint, variable, set and table, for each member of a set, and for each route of a branch (a route names an output port).
- Unique within their list (E110): components, parameters, experiments, the scenarios of one experiment or of a plan, objectives, constraints, variables, the members of one set, the routes of one branch (set and table ids are object keys, so a repeat is already E100).
  Lists are separate: a component and an experiment may share an id.
  E110 is reported at each later use.
- Used unchanged in metric names, error messages and results.
- `model` is reserved as a metric prefix (`model.wip.mean`) and `optimizer` as the random-stream key of the simulation-based search (spec 2); neither may be a component id.
  `default` is reserved as the scenario id of the implicit scenario.
  Using a reserved identifier is E112.

### Top-level keys

| Key | Type | Required | Default |
| --- | --- | --- | --- |
| `format_version` | string | yes |  |
| `meta` | object with `name` (required), `description`, `author`, `template` (the id of the template the project was created from, set by spec 3's `POST /v1/projects`; AKS-122) | yes |  |
| `domain` | string; Phase 1 values `process` and `optimization`; from format 0.17 also `system_dynamics` and `agent` (spec 5 "Model file for the new domains"; #437) and, from format 0.18, `chain` (spec 5 "Combining engines"; #443); `routing` from format 0.23 (`domains/routing.md`; #627) | yes |  |
| `models`, `links` | a chain's member models and the links between them (format 0.18; spec 5 "Combining engines", #443); a link's optional `unit`, one of the units under "Quantities", reads a plain-number metric as a quantity, and is E152 on a metric with its own unit or of a dimension its parameter does not take | yes for `chain`; not allowed for the other domains, and a chain has none of the other domain keys |  |
| `parameters` | object keyed by parameter id | no | empty |
| `components` | array of component objects | yes for `process`, `system_dynamics`, `agent` and `routing`; not allowed for `optimization` |  |
| `connections` | array of connection objects | yes for `process`; not allowed for the other domains |  |
| `experiments` | array of experiment objects | yes for `process`, `system_dynamics` and `agent`; not allowed for `optimization` and `routing` |  |
| `objectives` | array of `{id, metric, sense}` | `process` only; no | empty |
| `constraints` | `process`: array of `{id, metric, op, value}`; `optimization`: array of `{id, for?, linear?, terms?, op, rhs}`, with `linear` or `terms` or both, and from format 0.23 `where?`, `soft?` and `when?` ("Planning words"; #1158) | no | empty |
| `variables` | array of `{id, type, lower?, upper?, over?}`, and from format 0.23 `or_zero?` ("Planning words"; #1158) | yes for `optimization`; not allowed for `process` |  |
| `objective` | object `{sense, linear?, terms?}`, with `linear` or `terms` or both | yes for `optimization`; not allowed for `process` |  |
| `sets` | object keyed by set id; each value an array of member ids (format 0.2), or `{"alias": <set id>}` (format 0.4), or a filter `{"over": [<set id>, ...], "members": [[<member id>, ...], ...]}` (format 0.23; "Planning words", #1158) | `optimization` only; no | empty |
| `tables` | object keyed by table id; each value `{over, values}` (format 0.2) | `optimization` only; no | empty |
| `solver` | object with `time_limit` (a time above zero) and `mip_gap` (a plain number from 0 to 1), both optional (format 0.7; #347): HiGHS stops at the time, or once its plan is within the gap of the best possible; spec 2 "Status" | `optimization` only; no | no limits |
| `time_unit` | `s`, `min`, `h` or `d` (format 0.17; spec 5): the unit of a system dynamics model's `time` and of its flows' rates; another word is E123 | yes for `system_dynamics`; not allowed for the other domains |  |
| `scenarios` | array of `{id, set: {parameter id: value}}`, both keys required (format 0.23; #835): a run solves the plan as written and then once for each, with the parameters set so; spec 2 "Parameters and scenarios" | `optimization` only (an experiment holds its own in the other domains); no | none |
| `trade_off` | object `{method, objectives, points?}` (format 0.9; #349): `method` `weighted_sum` or `epsilon_constraint`; `objectives`, the goals weighed against `objective`, each `{id, sense, linear}`; `points` along each, a whole number from 2 to 101 (default 5); spec 2 "Several objectives" | `optimization` only; no | none |
| `run` | object with `target` and `fidelity` (both required when `run` is present) and optional `engine` (adapter name) | no | `local`, `standard` |

Which keys are required, and the shape of `constraints`, depend on `domain`.
A key that belongs to the other domain is an E100 error.
When `domain` is not an installed domain, the schema pass checks every key as above but requires and forbids no domain-specific key; the meaning pass reports E102.
Phase 1 process and optimization engines accept only `fidelity: standard`; the fidelity ladder of spec 6 applies to physics domains.
Another value is E173.
The service selects the one installed adapter whose capabilities include the model's `domain`; if there are several and `run.engine` is absent, the domain's default adapter runs it (`simpy` for `process`, `highs` for `optimization`, `pyvrp` for `routing`, `pysd` for `system_dynamics`, `mesa` for `agent`; #348, #816), and if there is none, or several and no default among them, the issue is E102.
When `run.engine` is present, the adapter of that name is chosen, and E102 is raised if no installed adapter of that name handles the `domain`.
The E102 `path` is `/domain` when no adapter handles the domain, and `/run/engine` otherwise.
The caller gives the loader the installed engines, so that the model layer does not look for them itself (#604); a caller that gives none asks only whether the domain is installed.
The loader checks this before building, since a model of a domain no engine runs cannot be built.
Until an adapter existed for a Phase 1 domain (M2 for `process`, M5 for `optimization`), the model layer stood in for it, with no adapter name.
From M5 both Phase 1 domains are checked against the discovered adapters and the stand-in is gone, so `run.engine` must name one of them (the product's are `simpy` for `process` and `highs` for `optimization`), and a domain no installed adapter handles is E102 at `/domain` (AKS-108).

Unknown keys are an error, except under any `ui` key, which engines ignore.
In this version only a component has a `ui` key; a top-level `ui` is an unknown key.

**Nonlinear expressions** (format 0.5; #348, owner decision B1, M20).
The objective and each `optimization` constraint may hold an `expression`, added to its `linear` and `terms` (a constraint may have only an `expression`).
An expression is a number, `{"variable": "<name>"}` (a variable's id, or an expanded name such as `ship[north,city]`), `{"sum": [<expression>, ...]}` or `{"product": [...]}` (at least one), `{"divide": [<a>, <b>]}`, `{"power": [<a>, <number>]}` (a plain number as the exponent), or one of `{"exp" | "log" | "sqrt" | "abs" | "sin" | "cos": <expression>}`.
From format 0.23 (#853) a node may also be:

- `{"$param": "<parameter id>"}` and `{"$table": "<table id>"}`, a number as in "A number of a plan", also as the exponent of a `power`;
- `{"variable": "<id>"}` for a variable with an `over`, which reads the member that each of its sets has at that place, and `{"variable": "<id>", "index": [...]}`, whose `index` is a term's ("Indexed optimization");
- `{"sum_over": {"sets": [...], "of": <expression>}}`, the sum of `of` over each combination of the sets' members: `{"sum_over": {"sets": ["parts"], "of": {"product": [{"$table": "price"}, {"variable": "share"}]}}}` is the price of a mix.

A set has a member where the constraint's `for` or a `sum_over` around the node names it.
A variable or a table over a set that has none, a `sum_over` of a set that has one already, or an `index` that does not fit is E178; a set or a table that does not exist is E176, a variable with an `index` that does not exist E175, and a parameter E150 or E152.
A formula that comes to more than 500,000 numbers, variables and operations once its sums are written out, in all the limits that the `for` makes of it, is E178.
A part with no variable in it that has no value, as a division by a table's 0 or the logarithm of a parameter of 0, is E123 at the `expression`, in any format, and at a scenario's `set` when only its values make it so.
In an older file these nodes are E100, with a hint to set `format_version` to `"0.23"`.
A constraint with a `for` repeats an expression with none of these in each constraint it declares; one that names a single member's variable, where its own member's may be meant, is W521.
A node of no known form, a wrong number of arguments or an exponent that is not a number is E520 at the node (at its `variable` when that is not text); a variable that does not exist is E175 at the node's `variable`; a number is read as any coefficient (E123).
HiGHS refuses a model with an expression (E523 at its first `expression`, with a hint to set `run.engine` to `scip`); the `scip` adapter solves it (spec 2 "Nonlinear optimization").
A file of format 0.0 to 0.4 with an `expression` is E100 at it, with a hint to set `format_version` to `"0.5"`.

**Indexed optimization** (format 0.2; AKS-123, owner to confirm).
An `optimization` model may declare one variable or constraint per member of one or more sets, as a transport plan has one amount per route; spec 2 "Mathematical optimization in the model file" gives the meaning and an example.
The keys:

- `sets`: `{"<set id>": ["<member>", ...]}`.
  Set ids and members are identifiers ("Identifiers"); a set has at least one member (E177), and its members are unique within it (E110).
- An alias (format 0.4; #258): `"<set id>": {"alias": "<set id>"}` is a set with the members of the set it names, under its own id, so that one variable or table can be over a set twice (`"over": ["nodes", "to"]`).
  The set it names lists its members; an alias of a set that is not in `sets`, or of another alias, is E176 at `/sets/<id>/alias`.
  Its members are not checked again ("Identifiers").
- `tables`: `{"<table id>": {"over": [<set id>, ...], "values": ...}}`, both keys required.
  `values` nests one object per set of `over`, in order, keyed by exactly that set's members, down to a number: `{"over": ["plants", "markets"], "values": {"north": {"city": 4, ...}, ...}}`.
  With an empty `over` the values are one plain number.
  A member missing from a level, a key that is not a member, or a level that is not an object where one is due (or is one where the number is due) is E177; a value that is not a number ("A number of a plan") is E123.
- A variable's `over` (array of set ids; empty or absent for one variable) declares one variable per combination of members.
  Its `lower` and `upper` may each be a `{"$table": "<table id>"}` whose sets are all in its `over`, one bound per member (format 0.4; #258); a table over another set is E178, and a member whose `lower` is above its `upper` is E123 at `lower`, naming the first such member.
- A constraint's `for` (array of set ids; empty or absent for one constraint) declares one constraint per combination of members.
- `terms` (in the objective or a constraint): an array of `{"variable": "<variable id>", "coefficient": <number or {"$table": "<table id>"}>}`, `coefficient` optional, default 1.
  A term adds the variable times the coefficient, summed over the sets of the variable's `over` that the constraint's `for` does not name; a set the `for` names takes the member of the constraint it is in.
  A `{"$table": "id"}` is exactly that one key with a text id, as `$param` is.
  A term may also have `index` (format 0.4; #258): an array of set ids, one for each set of the variable's `over` in its order, each that set or one with its members (an alias of it, or the set it aliases).
  The term then reads the variable with each place filled by the set named there, bound by the constraint's `for` or summed as above: in a constraint for `nodes`, `{"variable": "flow", "index": ["to", "nodes"]}` adds `flow[j,i]` over every `j` for the constraint's node `i`.
  A set not in `sets` is E176, and a set named twice, a count other than the variable's sets, or a set whose members differ from its place's is E178, at `/…/terms/<j>/index` (at the set for the first two).
- A constraint's `rhs` is a plain number or a `{"$table": "<table id>"}` whose sets are all in its `for`.
- `linear` keeps its 0.1 meaning: coefficients keyed by variable name, where an indexed variable's names are those of spec 2's expansion (`ship[north,city]`).

**A number of a plan** (format 0.23; #835, `docs/decisions/2027-01-02-plans-you-can-vary.md`).
A coefficient in `linear`, a term's `coefficient`, an `rhs`, a `lower` and an `upper` are each a plain number, `{"$table": "<table id>"}` where the keys above take one, `{"$param": "<parameter id>"}`, or `{"product": [...]}` of at least one of these: `{"product": [{"$table": "demand"}, {"$param": "growth"}]}` is each demand times the growth.
A cell of a table is a plain number, a `{"$param": ...}` or a product of these.
The parameter is an `integer` or a `number`; a `quantity` is E152 where it is named, since a plan's numbers have no units.
A product of tables has the sets of all of them, each once, and those must fit its place as one table's do (E178).
A result too large for a float is E123 at the product.
In an older file a parameter, a product or `scenarios` is E100 there, with a hint to set `format_version` to `"0.23"`.

**Planning words** (format 0.23; #1158, `docs/decisions/2027-01-02-plans-you-can-vary.md`).
They say in one key what a plan otherwise needs tables of 0 and 1, extra decisions and numbers chosen by hand for; spec 2 "Planning words" says what each means to a solver.

- **A filter** is an entry of `sets`, `{"over": ["depots", "customers"], "members": [["north", "city"], ...]}`: the combinations of its sets' members that count, each with one member of each set of `over`, in that order.
  A combination of another length, or with a name that its set lacks, is E177 at `/sets/<id>/members/<n>`; a filter with no combination is E177 at `/sets/<id>/members`.
  It is no set of members, so an `over`, a `for` or an alias that names it is E176.
- **`where`**, a filter's id, in a term, a `sum_over` or a constraint takes only the combinations that the filter has: a term and a sum add up those, and a constraint is made for those of its `for`.
  The filter's sets each have a member there: they are in the constraint's `for`, in the sets the term's variable is read over, or summed (E178 otherwise).
  A `where` that names no filter is E176.
- **A lag** is an entry `{"set": "<set id>", "lag": <whole number>}` in the `index` of a term or of a variable in an `expression`: it reads the member that many places before, in the order in which the set lists its members; a number below 0 reads one after.
  A `lag` that is not a whole number is E123.
  Beside `index`, `outside` is the number read in place of the variable where there is no such member, before the first or after the last; 0 when it is left out, and E178 beside no lag.
  A `where` beside a lag looks at the member that the limit or the sum is at, not at the earlier one that is read.
  It is a number of a plan, and a table's sets each have a member there (E178).
- **A soft limit** has `soft`, `{"penalty": <number>}`: it may be missed, and each unit missed costs the penalty in the goal.
  The penalty is a number of a plan above 0 (E123 at `/constraints/<i>/soft/penalty`), and a table's sets are in the `for` (E178).
- **A limit that depends on a yes/no decision** has `when`, `{"variable": "<variable id>", "is": 0 or 1}`, and holds only when that decision has that value.
  The decision is one of type `binary` (E175 at `/constraints/<i>/when/variable`), named as in `linear`, as `open[north]`, or by its id, which reads the members that the `for` chooses (E178 for a set that it does not name); `index` names other sets, as a term's does.
  An `is` other than 0 and 1 is E123.
- **A decision that is 0 or within its bounds** has `or_zero`, true: a lot that is not made, or is made at its smallest size or more.

A limit with `when` must give way when it does not hold, and how far is worked out from the bounds of its decisions, as the bounds of an `or_zero` decision are needed when it is 0: a decision without the bound this takes is E525, at `/constraints/<i>/when` or `/variables/<i>/or_zero`, and never a guess; so is a limit that would have to give way by more than the largest float.
A limit with an `expression` takes no `when` (E525), since the most that a formula can be is not worked out.
What is wrong only with a scenario's values is E123 at its `set`.
In an older file each of these is E100 at it, with a hint to set `format_version` to `"0.23"`.

What is checked, and with which code: a term naming no variable is E175 at `/…/terms/<j>/variable`; an `over`, a `for` or a table's `over` naming a set that is not in `sets`, or a `$table` naming a table that is not in `tables`, is E176; a table's `values` that do not match its sets, or a set with no members, is E177; a set named twice in one `over` or `for`, a `$table` coefficient whose table has a set that is neither in the constraint's `for` nor in the term variable's `over`, and a `$table` `rhs` whose table has a set not in the `for`, are E178.
These are found while building, since a declaration with any of them cannot be expanded (as E150 is for a scenario); the expanded model then goes through the meaning pass, which checks `linear` keys against the expanded names (E175).
Ids of sets and tables follow "Identifiers"; sets and tables are separate lists, so a set and a table may share an id.

### Quantities

- Grammar: a number, one space, a unit.
  Example: `"1.5 min"`.
  - The number follows the JSON number grammar, `-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?`; `nan`, `inf`, `+2` and `.5` are not numbers.
  - Exactly one space (U+0020) separates number and unit, with nothing before or after.
  - The unit is one of the Phase 1 units below, written exactly as listed; case matters.
  - A unit that the units library knows, but whose dimension differs from the one the setting expects (`"5 m"` for a time), is E140.
    Any other string that breaks these rules (`"2min"`, `"2 minutes"`, `"2 ms"`, `"nan s"`) is E141.
    A unit name with several readings is E140 only when no reading has the expected dimension: `"2 cd"` (candela, or centi-day) for a time is E141.
  - A number whose value in SI units is not a finite float (`"1e400 s"`, `"1e308 d"`) is E141.
    The SI value is the exact product of the written number and the unit's size, so a written number beyond a float can still be read in a unit below 1: `"1e309 1/h"` is about 2.8e305 per second (review of PR #165).
- Phase 1 time units: `s`, `min`, `h`, `d`.
  Internal time is seconds, as a float; `"-0 s"` is stored as 0.0.
- Phase 1 rate units (format 0.3, #77), for a constraint on a rate ("Metric names") and, from format 0.8, for the `rate` of a piece of a source's `arrival_rate` (spec 2; #352): `1/s`, `1/min`, `1/h`, `1/d`, written exactly so.
  Internal rate is items per second, as a float: `"30 1/h"` is 30/3600.
  A rate unit where a time is expected (`"30 1/h"` for a service time) is E140; a constraint's `value` is read as a time or a rate by its unit, and one of the wrong kind for its metric is E123 ("Metric names").
- Counts, probabilities and capacities are plain JSON numbers with no unit.
- A quantity where a plain number is expected, or the reverse, is an error (E123).
  Where a plain number is expected, any value other than a finite JSON number (a quantity, any other string, `true`, `false`, `null`, an array or an object) is E123.
  Where a quantity is expected, a value that is neither a string nor a number (`true`, `false`, `null`, an array, or an object other than a `{"$param": "id"}` reference) is E141.

### Parameters

Each entry has `value` and `type` (both required; `type` is `integer`, `number` or `quantity`), and optional `min`, `max`, `unit`, `description`.
`value`, `min`, `max` and a scenario's value for the parameter are written as its `type` says: an `integer` is a whole number (`2.0` reads as 2), a `number` a plain number, a `quantity` a time quantity, or, when the parameter names a `unit` (format 0.17; spec 5, #437), a quantity of that unit's dimension: `"unit": "1/d"` makes it a rate.
`unit` is one of the units of "Quantities" (E123 for another word, and for a `unit` on a parameter that is not a `quantity`).
A `{"$param": "id"}` object may appear anywhere a component setting takes a number or quantity, including a distribution's fields and the values inside an object setting; it is exactly that one key with a text id, and any other object is not a reference.

- A reference to an id that is not in `parameters` is E150.
- The parameter's `type` must fit the place that refers to it: `integer` where a whole number is taken, `integer` or `number` where a plain number is taken, and `quantity` where a time is taken, or, with a `unit`, where a quantity of that unit's dimension is taken (a rate parameter where a time is taken, or the reverse, is E152; #437).
  Otherwise E152.
- A `value`, or a scenario's value, below `min` or above `max` is E151, at that value; a `min` above `max` is E151 at `min`.
- In a plan, a number may name a parameter ("A number of a plan"; format 0.23), and the plan is checked at each parameter's `value` and in each of its `scenarios`: a `lower` above its `upper`, or a number too large, is E123, in a scenario at its `set`.
- A setting or distribution field that refers to a parameter is checked, by the error rules for that setting or field, against every value the model gives the parameter: its `value`, its `min` and `max` (the range a search explores), and each scenario's value.
  Where several parameters feed one check (two weights, a `min` and a `max`), every combination of their bounds is also checked, since a search varies them together.
  An issue names the first case that fails.
  Warnings W201, W202, W206, W208, W213 to W216 are checked only at the `value` and each scenario's value (see "Validation").

### Components and ports

Each component has `id`, `type`, `params`, and optional `label` and `ui`.
The `ui` object holds canvas position and is never read by an engine.

The keys the interface's Canvas writes under `ui` (spec 3 "Canvas behaviour", Positions; #538, from M23a for the keys beyond `x` and `y`), so that another client can place what it adds: `x` and `y`, numbers, the component's place in canvas pixels at 100% zoom; for a `population`, also `width`, `height` and `states`, an object from state name to `{"x", "y"}` inside the population; for a `flow`, also `from_at` and `to_at`, each `{"x", "y"}`, the place of the cloud at an end that is `null`.
Every key is optional, a client may add its own, and a file without any is laid out when it is opened.
Spec 3's `set_ui` edit replaces `ui` whole, so a client that moves a component sends back every key it means to keep.
A key that names a state the population no longer has, or a value of another kind, is ignored.
This list is informative: no key of `ui` is checked, and it changes no format version.

- Each component type declares its ports.
  Most have `in` and `out`; a source has only `out`; a sink has only `in`; a branch has one output port per entry of its `routes` setting, named by that entry.
- A connection is `{"from": "<id>.<port>", "to": "<id>.<port>"}`.
  Each end is split at its first dot; an end without a dot, or with nothing before or after it, is E130.
- Every output port connects to exactly one input port.
  An input port accepts any number of connections.
- A `from` end must name an output port of its component and a `to` end an input port; an unknown component or port is E130, except that a `from` end on a branch naming a port that is not in its `routes` is E161.
  An output port that no connection names is E131, at the component (`/components/<i>`), or for a branch at the route's entry in `routes`.
  A second connection from the same output port is E132, at that connection's `from`.
  A connection whose `from` end is valid connects that port even when its `to` end is wrong, so a wrong `to` end gives one issue.

### Distributions

| `dist` | Fields | Notes |
| --- | --- | --- |
| `constant` | `value` |  |
| `exponential` | `mean` | `mean` is 1/rate; sampled as the scale |
| `uniform` | `min`, `max` |  |
| `triangular` | `min`, `mode`, `max` |  |
| `normal` | `mean`, `sd` | Negative samples are set to zero, which raises the sample mean; W202 warns when more than 1% of samples are below zero (`mean` < 2.326 × `sd`) |
| `lognormal` | `mean`, `sd` | Mean and standard deviation of the variable itself, not of its logarithm. Sampled with σ² = ln(1 + sd²/mean²), μ = ln(mean) − σ²/2 |
| `weibull` | `shape`, `scale` | Mean is scale × Γ(1 + 1/shape); not exercised by the prototype |
| `empirical` | `values` (array of plain numbers or quantities of one dimension, inline) or `data` = `{"file": "<name in data/>", "column": "<column>"}` | Sampled with equal probability and replacement. `values` must hold at least one value (E160). With `data`, values are read as numbers or as quantities per the column index's declared unit; the run copies the column to `runs/<run_id>/data/<component id>.<setting>.parquet`, where `<setting>` is the name of the setting that holds the distribution (for example `time_to_repair`), so two `data` references on one component never share a file (never under `tables/`, which holds only the tables listed in "Run folder and results") and the manifest's `data_files` records, per reference, the component, the setting, the source file name, the column, the SHA-256 and, for a CSV, the encoding and delimiter it was read with, or for an Excel file the worksheet ("Run folder and results"); a missing or changed file is E162. Not exercised by the prototype; `data` arrived with the import endpoint at M6 (AKS-113) |

Fields that must agree (E160): `sd`, `shape`, `scale`, and the `mean` of the positive distributions (`exponential` and `lognormal`) are greater than zero; a `constant` `value` and a `uniform` or `triangular` `min` are not below zero (#69), so with the order of the fields no bound of those three is below zero; a `min` is not above its `max`, and a triangular `mode` lies from `min` to `max`.
A `min` equal to the `max` is allowed.
A `normal` `mean` may be zero or negative; W202 warns when it clips more than 1% of its samples.

Negative times are clipped (proposed default, owner to confirm): every distribution setting in Phase 1 is a time, and every sampled time below 0 s is set to 0 s, whatever the distribution, as the `normal` row already says.
A `constant`, `uniform` or `triangular` with a bound below zero is E160 (#69), so of those only a `normal` (W202 when more than 1% of its samples are below zero) and an `empirical` value below 0 s, which gives 0 s when drawn, still reach below 0 s.
W201 still uses the theoretical mean of the written distribution, with the clipped mean only for the `normal`, so it underestimates the load of a server whose service distribution reaches below 0 s.

How a `data` column is read and sampled (AKS-113, owner to confirm): the column index (spec 3 "Project folder") records each column's `type` (`number`, `text` or `empty`), its declared `unit`, a Phase 1 time unit or `null`, and for a `number` column its `largest` absolute value.
An empty cell is not a value; a column of `type` `number` holds at least one value and every other cell is empty.
When a run is created, every `data` reference is read from the bytes of its file, whose SHA-256 must be the one the index recorded (otherwise E162, and the run is refused), a CSV in the encoding and at the delimiter the index records for it (UTF-8 and a comma for an entry that records none; one the index names that is not in spec 3's lists is E189 at `column`, and the file is never read with another; an Excel file from the worksheet the index records, not the first, and a worksheet the workbook no longer has is E162 at `column`, whose hint is to import the file again, review of PR #489; #260); each value is multiplied by its unit's size in seconds, so a time is sampled in seconds; the values are written to the run's snapshot and are sampled from there, through the component's stream like `values`.
The file is decoded in spec 3's decode worker ("Service rules", Outside files are decoded outside the service; a Parquet file since M21, #539, the other kinds from M23h), as an import decodes it, and a decoder that is stopped at its memory limit or its deadline, or ends by a signal, is E189 at `column`: the run is refused and nothing is created.
A snapshot `runs/<run_id>/data/<component id>.<setting>.parquet` (for a distribution nested in an object setting, `<setting>` is its path joined by dots, such as `preventive.duration`; review of PR #388) has the columns `value` (float64, the column's values as the file holds them, empty cells left out, in row order) and `unit` (string: the declared unit, `1` for none).
A distribution whose column has not been read this way cannot be sampled: asking for its sampler raises a condition with code E162, which the adapter reports as an issue object; only a run made by a run target reads columns, so a model loaded without one never reaches a sampler with `data`.

A `data` reference is checked against the column index of the project's `data/` folder (spec 3 "Project folder"), which records each imported file's name, its columns with the declared unit of each, and the SHA-256 of the file at import.
E162 is raised for a `file` not in the index, a file in the index that is now missing from the folder or whose SHA-256 differs, a `column` the file does not have, a column whose `type` is not `number`, a column whose declared unit does not fit the setting: every distribution setting in Phase 1 is a time, so a column without a unit (plain numbers) is E162 at `column` (AKS-113, owner to confirm), and a column with a value that is not a finite number of seconds in its unit, by the check an inline quantity goes through ("Quantities": `"1e308 min"` is E141): validation applies it to the index's `largest`, and a run to the values it copies, so `1e308` in a column of minutes is E162 at `column` before any run exists (review of PR #37, owner to confirm).
A project with nothing imported has an empty index, so every `data` reference is E162.
Validation reads no values; the run reads them, as above.


Sampling test (M2, every distribution): 20,000 samples from one stream; the sample mean lies within four standard errors of the theoretical mean, standard error = theoretical standard deviation / √20000.
Theoretical mean and sd: constant: value, 0 (so the samples must equal the value exactly); exponential: mean, mean; uniform: (min+max)/2, (max−min)/√12; triangular: (min+mode+max)/3, √((a²+b²+c²−ab−ac−bc)/18); normal: tested with mean ≥ 5 sd so clipping is negligible, plus an assertion that no sample is negative; lognormal: the given mean and sd; weibull: scale·Γ(1+1/shape), variance scale²·[Γ(1+2/shape) − Γ(1+1/shape)²]; empirical: mean and population sd of `values`, or, with `data`, of the copied column in seconds (the snapshot's `value` times its unit's size; AKS-113).

### Experiments

| Field | Type | Default |
| --- | --- | --- |
| `id` | identifier | required |
| `length` | time quantity | required |
| `warmup` | time quantity, less than `length`; not allowed in `system_dynamics` (E100); in `agent` a whole multiple of `record_interval` (E401) | `0 s` |
| `replications` | integer, at least 2; not allowed in `system_dynamics` (E100), whose run is deterministic and has one replication, numbered 0 (spec 5) | 30 |
| `seed` | integer | chosen at random when the file is loaded (from 0 to 2⁶³ − 1, from the operating system's generator) and recorded in the manifest |
| `scenarios` | array of `{id, set: {parameter id: value}}`, both keys required | one scenario with the reserved id `default` and an empty `set`, also when the array is empty; a user scenario may not use that id (E112) |
| `confidence` | number in (0, 1) | 0.95 |
| `record_interval` | time quantity | `length` / 200, at least the smallest positive float (about 5e-324 s) when `length` is above 0 s, so a very short run is not refused for the default's rounding (#394); in a stepped domain, a whole number of time steps that divides `length` (E401), by default k × `time_step` for the smallest divisor k of `length` / `time_step` with k × `time_step` at least `length` / 200 (spec 5) |
| `time_step` | time quantity above 0 s (E170), format 0.17: required in the stepped domains `system_dynamics` and `agent`, not allowed in `process` (E100); `length` is a whole multiple of it (E407). Spec 5's step checks compare the written decimals and the units' sizes, never floats | in a stepped domain, required |
| `search` | object `{objective, objectives, budget, variables, replications, indifference_zone}`; `process` only (E100 in `system_dynamics` and `agent`, spec 5) | absent: a plain experiment |

`search.objective` (required unless `objectives` is given) names an id in top-level `objectives`.
`search.objectives` (format 0.10; #350, owner decision B1) lists two or more such ids in its place, for a Pareto search (spec 2 "Simulation-based optimization"), the first also taken as the search's objective; giving both, listing fewer than two, listing one twice (at the repeat) or adding an `indifference_zone` is E522, an id that is not an objective E171 at it, and a search with neither key E100 at `objective`; `search.budget` is an integer at least 1, default 50; `search.variables` is an array of parameter ids, default every parameter with both `min` and `max`; `search.replications` (integer at least 2, default 10) is the replications per candidate during the search, while the experiment's own `replications` is used for the confirmation stage of spec 2.
`search.indifference_zone` (optional, format 0.6; #108) is the smallest difference in the objective worth telling apart, δ of spec 2's ranking and selection: above 0, written in the same forms as a constraint's `value` (a plain number, a time quantity or a rate quantity) and of the kind the objective's metric is measured in, converted to SI units at load; absent, the search states no correct-selection guarantee.
E171 covers a `search` that names an unknown objective or a parameter without `min` and `max`, and a search with no variables (an empty `variables`, or none listed and no parameter with both `min` and `max`).
It also covers a parameter named twice in `variables`, at the repeat.
A `search` in an experiment that lists scenarios runs within each scenario (spec 2, #254); until #254 that was E171, a case now retired and not reused.
A variable that is not a parameter is E150.

E170 covers a value outside the ranges in the table: a `length` not above 0 s, a `warmup` below 0 s or not less than `length`, `replications` below 2, `confidence` outside (0, 1), a `record_interval` not above 0 s, a `search.budget` below 1, `search.replications` below 2, and a `search.indifference_zone` not above 0 or of another kind than the objective's metric (#108).
Each is reported at its own key.
Running an experiment that has `search` runs the simulation-based search of spec 2; the run id, states and events are those of any run.
Verified at M5 (AKS-109): `tests/runs/test_search.py` runs searches through the experiment manager and `tests/runs/test_local_search.py` through the local target, where a search run is `queued`, `running`, then `done`, `failed` or `cancelled` like any other, with one `run_id`, one manifest and one time limit for the whole search (owner to confirm).

### Random streams

Each component gets its own random stream in each replication.
The stream key is the UTF-8 string `<seed>:<replication>:<component id>` (replication numbered from 0; a search's confirmation numbers its replications from `search.replications`, so it draws streams the search stage never used, #79).
Its SHA-256 digest, read as a big-endian integer, seeds `numpy.random.SeedSequence`, which seeds a PCG64 `numpy.random.Generator`.
Python's built-in `hash()` is salted per process and must never be used.
Scenario and search candidate do not enter the key, so every scenario of an experiment and every candidate of a search faces the same random events (common random numbers).
The search itself takes exactly one draw from the reserved key `<seed>:0:optimizer`, the seed of Optuna's sampler (spec 2 "Simulation-based optimization"; AKS-109).
The generator name and the numpy version are written to `manifest.json`; a repeat is promised only on the same versions.
Adding or removing one component therefore leaves every other component's random numbers unchanged.
The prototype used this scheme and gave identical results on repeat runs.
A component that samples several values draws them all from its one stream, in the order of the events that need them: a source draws each interarrival time after creating an item (with an `arrival_rate`, one exponential(1) at time 0 and one after creating each item, judge decision on #359), a server draws each service time when that service starts (and, with `patience`, an item's patience when it joins the waiting line, interleaved in event order, #353), a `store` draws each `lead_time` when it places the order (AKS-106), and a component with two distributions (a `failure` block's `time_to_failure` and `time_to_repair`) interleaves them in event order: a `failure` block draws its first `time_to_failure` at time 0, a `time_to_repair` at each failure and the next `time_to_failure` at each repair (AKS-107).
A `schedule`, an `opening_hours` and a `resource_pool` draw nothing.
Proposed default (AKS-98), owner to confirm.

### Metric names

`<component id>.<measure>` with an optional `.<statistic>`, for example `till.wait.mean` or `exit.throughput`.
Objectives and constraints refer to metrics by these names:

```json
{"objectives": [{"id": "cost", "metric": "till.wait.mean", "sense": "minimize"}],
 "constraints": [{"id": "util", "metric": "till.utilization", "op": "<=", "value": 0.85}]}
```

An objective's `sense` is `minimize` or `maximize`.
A constraint's `op` is `<=` or `>=` (an equality on a simulated mean is never met exactly), and its `value` is a plain number, or a time quantity for a metric measured in time (a statistic of `wait`, `cycle_time` or `time` but `within_target`).
A rate (`throughput`, `rate`, `orders`, `discarded`, `reneged`, `interrupted`: spec 2 defines each as a count divided by the period) is a rate quantity, from format 0.3 (#77): 30 items per hour is `"30 1/h"`; or a plain number of items per second, the SI unit in which results store it, as before 0.3: 30 items per hour is `0.008333`.
A `value` of the wrong kind for its metric is E123.
A metric name is `<component id>.<measure>[.<statistic>]` exactly as spec 2 lists it for the component's type, or `model.wip.mean`, `model.wip.start` or `model.wip.end`; `till.wait` without `.mean` is not one.
Metrics whose names are defined in spec 2 "Statistic definitions" are the only ones objectives and constraints may name; naming any other is E174.
Item attributes, the `attribute` branch rule and the `priority` discipline came in format 0.16 (M19, #358; spec 2 "Attributes").

### Validation issues

Every issue is one object:

```json
{"code": "E131", "severity": "error", "component": "till",
 "path": "/components/1",
 "message": "The 'out' port of 'till' is not connected to anything.",
 "hint": "Connect it to another block or to a sink."}
```

`severity` is `error` or `warning`: `error` for an E code, `warning` for a W code.
`path` is a JSON Pointer (RFC 6901) to the key or value concerned; for a missing key it is where the key belongs, and `""` is the whole file.
`component` is the id of the component the path lies in, or `null`.
In every text people read, issues and other messages, a count has thousands separators ("1,048,576 records"); a value of the model file is shown as the file holds it (#748).

| Code | Pass | Meaning |
| --- | --- | --- |
| E100 | schema | File does not match the schema: wrong JSON type, missing required key, or an unknown key at top level or in a component, connection, parameter or experiment, including a key that belongs to the other `domain`; also an `optimization` constraint or objective with neither `linear` nor `terms`, and a key added in format 0.2 in a file of an older minor ("Versioning"), or a constraint `value` with a rate unit (format 0.3, #77) in a file of a minor below 0.3; a key inside an experiment that its domain does not allow (`time_step` in `process`, `replications`, `warmup` or `search` in `system_dynamics`, `search` in `agent`), and the domain `system_dynamics` or `agent` in a file of a minor below 0.17 (spec 5; #437), or `chain` below 0.18 (#443) |
| E101 | schema | Unsupported `format_version` |
| E102 | meaning | No single engine for this `domain` |
| E103 | service | An installed engine or domain extension is refused when it is found ("Engine contract"); `path` is `""`, since it is about the installation and not a model |
| E104 | domain | A domain extension's own check raised, so the model was not checked ("Domains"); `path` is `/domain` |
| E110 | meaning | Duplicate identifier |
| E111 | meaning | Identifier does not match the pattern; also a name in an `assign`'s `set` that an expression could not read, as `time`, `and` or `or` (#1168) |
| E112 | meaning | Reserved identifier used (`model` or `optimizer` as a component id, `default` as a scenario id; in `system_dynamics` also `time` and the expression functions `min`, `max`, `exp`, `ln`, `abs` and `if_then_else`, spec 5) |
| E120 | meaning | Unknown component type |
| E121 | meaning | Unknown setting for this component type (an unknown key inside `params`, or inside an object setting such as a shift); also a key of a branch's `weights`, `matches` or `conditions` (#1168) that is not one of its `routes`, or of a `setup_after` that is not another of the `types` (#1164); and a pool in a server's `keep` of which it takes no unit (#924) |
| E122 | meaning | Required setting missing (also a required key of an object setting); also a route of a branch with `weights` that has no weight, and one before the last with no condition under the rule `condition` (#1168); and the `since` of a `measure` that has a `time_target` (#1172); the `discipline` `priority` of a server with `interrupts` (#1180), and the `repair_pool` of a failure with `repair_first` (#922) |
| E123 | meaning | Setting has a quantity where a number is expected, or the reverse; also a pool that both `pool` and `pools` of a server name (#924), and any value that is not of the kind its place takes: a non-whole number where a whole number is expected, a word outside its list (a parameter's or variable's `type`, `sense`, `op`, `discipline`, `on_full`, `rule`), a setting that should be text, an array or an object and is not, a number or time below the smallest value its setting takes (spec 2 "Ranges"), a branch with no `routes`, an `assign` with nothing in `set`, a parameter whose value no float holds in an expression on an item (#1168), `weights` that are all zero (`matches` may be, #358), a plain number in a `process` component's settings beyond the largest float, about 1.8e308, for some value of a parameter (a `capacity`, a weight, a match, a field of a dimensionless distribution; the engine computes with floats, reviews of PR #402), a shift that does not end after it starts or ends after `period`, the `shift` of a pool's `absenteeism` when a schedule or opening hours target the pool (#782), an `optimization` variable whose `lower` is above its `upper` (at its `lower`; #81), a `solver` `time_limit` not above zero or a `mip_gap` outside 0 to 1 (#347), or a constraint `value` of the wrong kind for its metric; also, in an indexed optimization model, a term's coefficient that, added to the other coefficients of the same expanded variable, gives a number too large for a float (a whole number beyond about 1.8e308 plus a float), at that term's `coefficient` (review of PR #53) |
| E124 | meaning | Setting names an unknown component or one of the wrong type (`pool`, `target`, an entry of `targets`), also as a key of an object setting keyed by components (`distance_to`, `pools`) |
| E125 | meaning | A source, server or pool is the target of more than one `schedule` or `opening_hours`, or named twice in the `targets` of one `opening_hours` (#823), or a server is the target of more than one `failure` |
| E130 | meaning | Connection names an unknown component or port |
| E131 | meaning | Output port not connected |
| E132 | meaning | Output port connected more than once |
| E140 | meaning | Quantity has the wrong kind of unit |
| E141 | meaning | Quantity cannot be parsed |
| E150 | meaning | Reference to an unknown parameter (a `$param`, a `$name` in an expression on an item (#1168), a scenario's `set` or a search variable) |
| E151 | meaning | Parameter value outside its `min` and `max` (its `value` or a scenario's value), or a `min` above the `max` |
| E152 | meaning | Parameter type does not fit the setting that references it, including a `quantity` parameter whose `unit` is of another dimension (format 0.17), or any `quantity` parameter in an expression on an item (#1168); in a chain (format 0.18, spec 5 "Combining engines"), a link whose metric does not fit its parameter, or whose `unit` is not one of the units, is on a metric with its own unit, or is of a dimension the parameter does not take |
| E160 | meaning | Distribution fields inconsistent: `min` above `max` (or a triangular `mode` outside `min` to `max`); `sd`, `shape`, `scale` or the `mean` of a positive distribution not greater than zero; a `constant` `value` or a `uniform` or `triangular` `min` below zero (#69); empty `values`. Also a distribution that cannot be read: not an object, no `dist` or an unknown one, a missing or unknown field, both or neither of `values` and `data`, `values` not an array, or `data` not `{file, column}` with text values |
| E161 | meaning | Connection names a branch route that is not in `routes` |
| E162 | meaning | Data reference names a file or column not in the project's `data/` folder, the file is missing or its hash has changed, or the column does not hold numbers, has no unit where a time is taken, or has a unit where plain numbers are taken (an attribute's distribution; the setting's dimension in the catalogue decides, #358) |
| E170 | meaning | Experiment invalid, such as `warmup` not less than `length`, `confidence` outside (0, 1) or a `time_step` not above 0 s (spec 5); every case is listed under "Experiments" |
| E171 | meaning | `search` names an unknown objective or a parameter without `min` and `max`, has no variables, or names a parameter twice (its case "in an experiment that lists scenarios" is retired in format 0.x, #254) |
| E172 | run | Run target not available on this build, not configured, or not reachable |
| E173 | run | Fidelity not offered by this engine: the chosen adapter's `Capabilities.fidelities` (the process adapter offers `standard` and `sketch`, the optimization adapter `standard`; #253) |
| E174 | meaning | Objective or constraint names a metric that does not exist: an unknown component, or a measure or statistic that spec 2 does not define for that component's type |
| E175 | meaning | A coefficient in an `optimization` model's `objective` or in a constraint's `linear` names no variable in `variables` (for an indexed variable, none of its expanded names); reported at the coefficient's key, such as `/constraints/0/linear/desks` (AKS-108, owner to confirm). Also a term whose `variable` names no variable, at `/…/terms/<j>/variable`, found while building (AKS-123, owner to confirm). Also a `when` whose `variable` is no variable or not one of type `binary` (#1158) |
| E176 | meaning | An indexed optimization model names a set or table that does not exist: in an alias (or an alias names another alias), a term's `index`, a variable's table bound, a variable's `over`, a constraint's `for`, a table's `over`, or a `{"$table": ...}`; found while building (AKS-123, owner to confirm). Also a `where` that names no filter, and a filter where a set of members is due (#1158) |
| E177 | meaning | A set with no members, or a table's `values` that do not match its `over`: a member missing, a key that is not a member, or nesting deeper or shallower than its sets; found while building (AKS-123, owner to confirm). Also a filter with no combination, or one that does not match its `over` (#1158) |
| E178 | meaning | An index that cannot be bound: a term's `index` that names a set twice, names a set for each place of the variable's `over` in another count, or puts a set whose members differ in a place; a table bound over a set the variable's `over` does not name; a set named twice in one `over` or `for`, a `$table` coefficient whose table has a set that is neither in the constraint's `for` nor in the term variable's `over`, or a `$table` `rhs` whose table has a set not in the constraint's `for`; found while building (AKS-123, owner to confirm). Also a `where` whose filter has a set with no member there, and an `outside`, a `penalty` or a `when` over a set that has none (#1158) |
| E179 | meaning | An `optimization` model with nothing to decide: `variables` is empty (at `/variables`), or a constraint as the file declares it has an empty `linear` and no `terms` (at its `linear`). A new optimization project starts this way and shows the issue until a variable is added (#80; owner decision 2026-11-07, item 14; D2) |
| E199 | all | More issues than a model's issues may hold, at least one of those left out an error, none of them E100 or E101 ("Validation"); at the whole file (#702) |
| E500 | meaning | A store has `order_up_to` and also `order_quantity`, or `multiples` true: an order lifts the position to `order_up_to`, so it has no fixed quantity (#355, M19's block); at the other setting |
| E501 | meaning | A store's `order_up_to` is at or below its `reorder_point`, for some value the model gives a parameter: an order must lift the position above the reorder point (#355, M19's block); at `order_up_to` |
| E502 | meaning | The largest stock a store can reach, the larger of `initial` and `reorder_point` + `order_quantity` (or `order_up_to`), is beyond the largest float, for some value the model gives a parameter, so its stock cannot be recorded (#355, review of PR #398, M19's block); at the setting that sets it |
| E503 | run | An expression on an item has no finite number for some item, as a division by 0, or a `service_factor` or `time_factor` is below 0: the run fails, naming the block, the setting, the scenario, the replication and the time (#1168, spec 2 "Item expressions") |
| E520 | meaning | A node of a nonlinear `expression` of no known form: not a number, `variable`, `sum`, `product`, `divide`, `power` or a function SCIP takes; a `sum` or `product` with no arguments, a `divide` or `power` without two, a `power` whose exponent is not a plain number, or a `variable` that is not text (#348, M20's block) |
| E521 | meaning | A `trade_off` that cannot be run: no goal in its `objectives` (at `objectives`), a goal id used twice or named `objective` or `variables` (at the `id`), more than 1,000 solves for its objectives and `points` (at `points`), or a variable whose coefficients in the objective and the goals sum, in absolute value, beyond the largest float (at `objectives`; review of PR #377). A wrong `method`, `sense` or `points` is E123; a goal coefficient naming no variable E175 (#349, M20's block) |
| E522 | meaning | A search's `objectives` given with `objective` or an `indifference_zone`, listing fewer than two, or naming one twice (#350, M20's block) |
| E523 | engine | The model uses a feature its engine does not solve: an `expression` on `highs`, a `trade_off` on `scip` (spec 2 "Features an engine supports"); at the feature's first place, with a hint naming an engine that solves it (review of PR #381, M20's block) |
| E524 | run | The solver has no plan that meets the model's own limits within the tolerance, so none is reported (spec 2 "Plan check"); at `/constraints`, with a hint about very large numbers in a limit (#787, M20's block), or at `/objective` for a goal that has no value or no end near some plan (#853); also a `routing` plan that breaks a limit of its model, at `/components` |
| E525 | meaning | A planning word needs a bound that a decision does not have: an `or_zero` variable without a `lower` or an `upper`, or a constraint with `when` whose decisions have no bound on the side it must give way to; also a `when` beside an `expression` (#1158, M26a, M20's block) |
| E550 | meaning | A `routing` model without a depot, a stop or a vehicle, as a new one is; at `/components` (#627, M33's block, as the next five; `domains/routing.md` "What is refused") |
| E551 | meaning | More than 1,000 stops in a `routing` model; at the first beyond them |
| E552 | meaning | A stop's `latest` before its `earliest`, or a vehicle's not after its own; at `latest` |
| E553 | meaning | No vehicle costs anything, so every plan is as good as another; at the first vehicle's `distance_cost` |
| E554 | engine | No way leads from a place to another, given or through other places, within 10¹²; at the place's table |
| E560 | run | A disk is full: one that the run writes to, the project's or that of temporary files, so the run stopped; or the project's, so the run was not started, because its folder could not be written or less than 64 MiB is free (#812, M21c's block) |
| E180 | service | Edit cannot be applied (spec 3 "Model edits" lists the cases: 400, at `/edits/<n>`) |
| E181 | service | Model changed since the stated revision |
| E182 | service | Token missing or wrong (spec 3: 401, or a WebSocket closed with 1008) |
| E183 | service | Request refused by the hardening rules: a `Host` other than the service's own address, or a WebSocket `Origin` other than the interface's (spec 3: 403) |
| E184 | service | Request malformed: a body that is not JSON, a field missing, unknown or of the wrong kind, or an unknown `X-Client` (spec 3: 400) |
| E185 | service | Not found: no such project, template, component type or path (spec 3: 404), or a method a path does not take (405) |
| E186 | service | Project folder cannot be used: not a project folder, not empty when a project is created there, a copy of a registered one opened without saying as what, or not writable, by a run's start too (#812); its `data` or `runs` a link that leads out of it; a zip that is not a project's, is damaged, over a limit or not safe to unpack; also a project that a later Ithax saved in a layout this one does not know; a `model.json` that is not JSON, cannot be stored as it is (a number JSON cannot hold, or text that is not valid Unicode), or fails the schema pass when edits are sent (spec 3: 400) |
| E187 | service | The service failed while answering; the details are in its log (spec 3: 500); or it cannot answer just now, as while it stops for another build of Ithax (#815; 503) |
| E188 | service | Action not allowed in the run's current state: cancelling a run that has ended, or a chain's member, whose chain run is cancelled instead (spec 3, #444), or reading the summary or a table of a run that is not `done` and has no `partial` (spec 3: 409); or removing a project that has a run queued or running (#97, review of PR #200) |
| E189 | service | An uploaded data file cannot be imported (not CSV text in a found or chosen encoding or an Excel workbook, unreadable, too large, no usable header row, or a row longer than the header), or a column cannot be fitted (not numbers, or its file has changed since it was imported), or the file's decoder was stopped at its memory limit or its deadline or ended by a signal (for a Parquet file since M21, #539; for the other kinds from M23h; spec 3 "Service rules", Outside files are decoded outside the service), or a CSV's column index entry records an encoding or delimiter outside spec 3's lists, at `column`, when a fit or a run reads it (#260) (spec 3: 400; AKS-113, owner to confirm) |
| E190 | run | Engine exited with an error (details in `log.txt`). A solve stopped by its limit with a good solution is not E190 but a `feasible` status with its gap (E1, M5-1 and M5-10; from M20, #347; spec 2) |
| E191 | run | Run interrupted by a service restart |
| E192 | run | Run exceeded its time or memory limit, its results hold more than a `summary.json` may to be read (#1104), or a solver reached a time limit before it found a plan (spec 2 "Time") |
| E193 | mcp | The MCP server cannot reach the engine service: it cannot be started, does not answer, or sends an answer that is not JSON the service's strict reader takes, or another build's service is busy and cannot be replaced (#815) (spec 4 "How the server runs and answers"; AKS-115, owner to confirm) |
| E194 | mcp | The MCP server has already started two runs of this project that are not finished (`queued` or `running`), the most spec 4 "Limits" allows; the result lists their `run_ids` (AKS-134, owner to confirm) |
| E195 | template | A template package cannot be used: a file missing or unreadable, `template.json` or `expected.json` not of the layout spec 4 "Template package" gives, a lesson that breaks its rules (a step without a `Component:` line or naming nothing in the model, more than 80 words, an exercise without its three parts or its one right choice), an exercise whose edits cannot be applied or leave a model with an error, an expected `metric` the model does not report, a `benchmark` reference that does not start `benchmarks/<case>` (or, where the loader is given the cases, names none), no row for the exercise, no `theory` or `benchmark` row, or a process template whose experiment has no `seed` or a zero `warmup`. `path` points into the package, its first segment the file's name (`/template.json/minutes`); the model's own issues keep their codes with `/model.json` before their `path` (AKS-122, owner to confirm) |
| E196 | run | A run stopped because more than 1,000,000 events happened at one instant of a replication without time passing: items circle blocks that take no time, or a time that a block repeats, which the message names, is too short for the clock of the run (spec 2 "Zero-time loops"; #74, #1057) |
| E197 | meaning | A whole number in an `optimization` model that a float cannot hold exactly: in a coefficient (`linear` or a term's), a bound, an `rhs`, a table value or a number in an `expression`, such as 2**53 + 1 or 10**400, at that value; or the coefficients of one expanded variable that add up to such a number, at the term's `coefficient`. HiGHS solves in floats, so the model would not be the one written. A whole number a float holds exactly, such as 2**60, loads; numbers in a `process` model are not checked, since SimPy counts in Python integers (#259; AKS-108 "Left", M20) |
| E198 | meaning | Two shifts of one `schedule`, two of the `hours` of an `opening_hours` (#823), or two pieces of one `arrival_rate` (#352), overlap: one starts before the other ends and ends after it starts, for some value the model gives a parameter; reported at the later shift's `start`, against the first earlier shift it overlaps. Shifts that touch do not overlap, and a shift with its own E123 is not compared (spec 2 "Schedule"; M4-29, #256) |
| W200 | meaning | Component with an `in` port cannot be reached from any source (over connections whose two ends are valid, the first from each output port) |
| W201 | meaning | Mean arrival rate at a server (from a source with an `arrival_rate`, its expected arrivals per period over the period, or over the longest experiment when shorter, #352, and from one that `opening_hours` close, the share of the time that it is open, #823) times its mean service time, and for a pool times the units each item takes, nothing being said of a pool whose units items keep, and units left over where an item needs several at once not taken off, so that an overload can be missed (#924) (with `types` the shortest of the means, #1164; with a `service_factor` as 0, for itself and for its pool, as its items decide it, #1168) is at least its mean available capacity (its capacity, or under a schedule, opening hours or a failure its time average, a pool's less the units its `absenteeism` keeps away, times 1 − `probability` (#782); a failure with `per_unit` is one process per unit, and with `preventive` a cycle ends at a failure or at the replacement age, judged for a constant, uniform or exponential `time_to_failure` and not judged otherwise, #357; under a schedule `per_unit` is judged for up to 100 units whose crew moves, as if the units failed at times that have nothing to do with each other, so an overload is missed when constant times make them fail together, and a block that `stop_at_failed` can stop is not judged, since the items in service then finish, #809; a unit slowed by a failure with `speed` gives that fraction of a unit, not judged under a schedule or with `preventive`, #356; a server with a `learning_rate` below 1 counts with a mean service time of 0, which its times fall towards, for itself and for its pool, #781), and its queue is unlimited, so the queue will grow without limit; or the servers that use a pool together need at least its mean available capacity, one of them with an unlimited queue (#73). The hint names the setting to raise: the target's `capacity`, that of the shifts, or both together, since the units on shift are the smaller of the two (#803) |
| W202 | meaning | Normal distribution will clip more than 1% of its samples at zero (`mean` < 2.326 × `sd`; #69) |
| W203 | meaning | A `failure` targets a server whose `capacity` is above 1: one failure takes one unit down at a time, so the other units keep working while it is down; checked at each parameter's `value` and in each scenario (#84; D13, M4-34); silent for a failure with `per_unit` `true`, which runs one process per unit (#357), or with `stop_at_failed` 1, which stops the other units too (#809) |
| W204 | meaning | A `process` model with no components, or a `chain` with no `models` (at `/models`; #445): it loads, and a new project of either starts this way, but a run has nothing to simulate. A warning, so a run of it is not refused; for a process model the Canvas disables Run instead (spec 3), and the interface does not open a chain. W204 is not in the run response; carrying warnings there is deferred to #191 (Phase 3) (#95; owner decision #188, option A) |
| W205 | all | More warnings than a model's issues may hold, none of those left out an error ("Validation"); at the whole file (#702) |
| W206 | meaning | A `schedule` and its target disagree on how many units there are: the target's `capacity` is above that of every shift, so some units never work (silent when a failure's crew moves to them, #809), or a shift's is above the target's, so the shift gets fewer than it asks for (spec 2 "Schedule"); at the schedule's `shifts`, with both numbers (#803). Silent when the fullest shift uses exactly the target's `capacity`; how long an experiment runs is not read |
| W207 | meaning | An `agent` experiment's `time_step` is long for the model's rates: the rates out of a state, added up with the share of one `contact` state at 1, times the step can pass 0.1 with the values at `value` or in a scenario the experiment runs; at `/experiments/<n>/time_step`, with a shorter step to use (spec 5 "Agent-based models", Steps that are too long; #806) |
| W208 | meaning | A failure's `stop_at_failed` is more units than it can have down at once, so its target never stops: 1, or with `per_unit` the target's `capacity` (spec 2 "Failure"; #809); at `stop_at_failed` |
| W209 | meaning | A scenario or a search changes a parameter that no component uses, so every option is the same model; at the parameter, once for each, naming the first scenario or search that changes it. For a `process`, `system_dynamics` or `agent` model (#887), and for the `scenarios` of a plan (#835) |
| W210 | run | Results were still changing after warm-up: `warmup` is too short, or a queue keeps growing (#1017) |
| W211 | run | An optimization's plan is one of several that reach the same objective: the HiGHS adapter found a second (spec 2 "Mathematical optimization in the model file", alternate optima; #176, owner option B) |
| W212 | run | A `system_dynamics` run repeated at half its step moved a key number by more than 1% of its measure's size, or stopped, or no step falls in a stretch of time that an expression gives a value of its own (#1024): the step is too long, at `/experiments/<n>/time_step`; both values, or the two times, are given (spec 5 "System dynamics", Steps that are too long; #805). Or an `agent` run, with chance left out, moved one by more than 3% (spec 5 "Agent-based models", Steps that are too long; #1033) |
| W213 | meaning | A pool can lock the model for ever (#810): a server keeps its unit of the pool while a finished item waits for room, and a later server that needs the same pool is reached only through blocks that can refuse an item (a blocking `queue`, or a server with a `queue_capacity`, neither with a `patience` that empties its line). Silent when the pool has enough units: those that the servers that can keep them have, and the most that one item asks for (#924), or, in a plain line, where one block alone feeds each block on the way, the server waited for asks for no other pool and no server elsewhere for several units of this one, less than that by the places of the smallest server waited for, each with the units an item had before it; units are the `capacity`, or the fullest shift's when that is fewer. It can warn of a line of several servers whose times never bring the lock about, and it looks at most 50 blocks on; one for each pool, at the first such server's `pool` or its place in `pools`. Also, at the `keep` of a server (#924), items that keep units of that pool and wait, at some step on the ways they can take, for what others can hold as they wait for such units: more of the same pool, units of another pool, or a place at a server or queue that such items fill, also where the step that gives the units back is held up by the next one. Also, at the `repair_pool` of a failure (#922), a repair that waits for a person of that pool, when all of them can be with items that wait, over any number of steps, for what the failed server holds until it is repaired: its place, where it serves nobody new once all the units that can fail at once have (the failure stops its last unit, or the last one on shift with `crew` `stays`, or `stop_at_failed` units), or the units of an item in service that the failure stops. Silent where the pool has a unit more than the items that the model has room for can hold, since a repair ends and its person is free again, and where the item in service has such a person, who then does the repair. Silent where a pool has units for every item that the model has room for. A `batch` or `assemble` that waits for more items than can keep units, and absent units, are not looked at |
| W215 | meaning | Units that an item keeps and no step gives back (#924): an item that keeps units of a pool can reach a sink with them, at the `keep` of each server it has them from; or a `give_back` names a pool that no item coming there keeps, at that entry. Both follow the ways an item can take from the sources, and say nothing where there are more than 5,000 places with different units kept |
| W216 | meaning | A server whose `pools` ask for more units of a pool than its `capacity`, or than its fullest shift has when that is fewer, so that no item is ever served there (#924) |
| W214 | meaning | An experiment does not measure whole repeats (#823): the time it observes, its `length` less its `warmup`, is not whole periods of a `schedule`, of an `opening_hours` or of a source's `arrival_rate`, so some hours of the day count more often in the results than others; at the experiment's `length`, with the shortest longer one that covers whole periods of them all (of the one, when that would be over 366 d). Silent when the schedule or the rate stays level all the time |
| W220 | service | A finding threshold in `settings.json` cannot be used: a value that is not a number in its range, a key that is not one of the five thresholds, `finding_thresholds` that is not an object, or a `settings.json` that is not a JSON object the service can read; or the idle timeout `idle_timeout_minutes` cannot be used: a value that is not a whole number from 1 to 10,080 (M11, AKS-141). The default is used for what is refused, and `GET /v1/settings` lists the issue in `issues`, as `GET .../summary` does for a threshold, with `path` the place in `settings.json` (spec 3 "Service rules"; AKS-135, AKS-119, owner to confirm) |
| W500 | meaning | A source's `arrival_rate` has every `rate` 0, so it creates no items (#352; judge decision on #359) |
| W501 | meaning | No source, and no `assign`, gives the attribute that a `priority_attribute`, a branch's `attribute`, that of `types` (#1164) or an expression or condition on an item (#1168) names, so every item reads it as 0 (#358, M19's block); at that setting |
| W521 | meaning | The `expression` of a constraint with a `for` names one member's variable, `w[a]`, where the variable is over a set of that `for`: every constraint declared reads `w[a]`, not its own member's; at the first such `variable`, once for each constraint the file declares (#853, M20's block) |
| W520 | meaning | A constraint of an `optimization` model whose largest coefficient is 10⁷ times its smallest one that is not 0, or more, or is 10¹⁵ or more, in size: too large or too far apart for a solver, which may find no plan that meets it (E524) or miss a better one; at the constraint's `linear`, or its `terms` when it has them, once for each constraint the file declares, with the first member that does so; numbers inside an `expression` are not judged (#787, M20's block); also, at a constraint's `when`, a limit that must give way by 10⁷ or more when it does not hold (#1158) |
| W550 | meaning | A stop's `demand` is more than any vehicle's `capacity` (at `demand`), or all the demands more than all the vehicles carry in one route each (at `/components`), so no plan exists (#627) |

Codes E400 to E449 are spec 5's model-layer codes, listed in spec 5 "Issue codes" (E401 and E407 for a stepped experiment's grid from format 0.17; #437).
Codes E300 to E399 are reserved for engine-specific issues from `validate(model)`; each adapter documents its own.
Codes E500 to E599 and W500 to W599 take the Phase 2 additions once E1xx and W2xx are full, in blocks given to each milestone so that milestones built at the same time never take the same code: E500 to E519 and W500 to W519 for M19, E520 to E539 and W520 to W539 for M20, E540 to E549 for M18, E550 to E559 and W550 to W559 for M33, E560 to E569 and W560 to W569 for M21c; the rest is free (`docs/decisions/2026-12-04-validation-code-blocks.md`).
A block's unused codes stay reserved for its milestone until it closes.
Errors block a run.
Warnings do not.
Run and service codes are raised by the experiment manager or the service, E193 and E194 by the MCP server, and E195 by the template loader; they are tested at their milestones, not by validation fixtures.
A service code's `path` points into the request, or for W220 into `settings.json`, rather than into the model file.

### Engine adapter interface

```python
class CancelToken(Protocol):
    def is_set(self) -> bool: ...


class EngineAdapter(Protocol):
    name: str
    version: str

    def capabilities(self) -> Capabilities: ...
    def validate(self, model: Model) -> list[Issue]: ...
    def translate(self, model: Model, experiment_id: str | None, workdir: Path) -> None: ...
    def run(self, workdir: Path,
            on_progress: Callable[[Progress], None],
            cancel: CancelToken,
            workers: int) -> None: ...
    def collect(self, workdir: Path) -> Results: ...
```

- `Capabilities` lists domains, component types with their settings and ports, hardware needs, parallel modes, the engine's licence identifier and how it is invoked.
  Fields: `domains` (the `domain` values it runs), `component_types` (type name to its description: settings, ports, metrics and a one-sentence `description` summarising its Behaviour in spec 2's "Block reference", as the model layer's `process` catalogue describes a type; `GET /v1/schema/components/{type}` serves it, spec 3), `hardware` (what the engine needs beyond a CPU and memory, such as `gpu`; empty for none), `parallel_modes` (drawn from `replications`, `threads`, `processes`, `gpu`; see "Division of labour"), `licence` (an SPDX identifier, such as `MIT`), `invocation` (`process` or `in-process`; see "Engine licence rule") and `distribution` (the installed Python distribution that provides the engine, whose authors the licences page names; empty, the default, when the engine is not one; #89).
  The process adapter reports `domains` `process`, the twelve types of the `process` catalogue, no hardware, `replications`, `MIT`, `in-process` and `simpy`.
  The optimization adapter `highs` reports `domains` `optimization`, no component types, no hardware, no parallel modes (one solve per run), `MIT` (HiGHS's licence), `in-process` (AKS-108, owner to confirm) and `highspy` (#89).
- `translate` is given the id of the experiment to run for a `process` model, and `None` for an `optimization` model, which has no experiments (spec 3 `POST .../runs`); a process adapter given `None`, or an optimization adapter given an id, raises `ValueError` (AKS-108, owner to confirm).
- `Progress` has `fraction` (0 to 1), `message`, and `metrics`: with the report of a replication that finished, its `scenario` and its rows of the `replications` table (`FinishedReplication`), from which the runs layer makes the key numbers so far (#116); an adapter that gives none has none shown.
  An adapter reports 0 when an experiment's first replication starts, its engine loaded, its workers started and its input read, and 1 when the last one ends: the two reports time the replications apart from the run's start and end ("Manifest values", `replicating`; #739).
  An adapter that never reports 0 still runs; its runs then have no such times.
- `run` checks `cancel` at least once a second and stops cleanly when it is set.
- `CancelToken` is supplied by the run target, never by the adapter.
  `local`: a `multiprocessing.Event`.
  `remote` and `cluster`: a file named `CANCEL` in `workdir`, created over SSH or alongside `scancel`.
- An adapter never writes outside `workdir`.
- When the model itself makes a run impossible, `run` raises `RunIssue(issue)` with a spec 1 issue, such as E196 for items circling blocks that take no time; the run fails with that issue rather than E190, and the traceback goes to `log.txt` (#74).

#### Division of labour

`workdir` is `runs/<run_id>/engine/`; the manager owns everything else in the run folder.
Where the methods run on this machine (`docs/decisions/2026-12-17-input-bounds-and-decode-worker.md`): `translate` and `collect` call an engine's own parser and read what an engine, or another machine, wrote, so they run in a child process of the service, never in the service process, for every target: under the run's time and memory limits (E192), in the run's process group, and ended with it.
An engine's abort or a result that decodes to more than the limit then fails that run (E190, or E192 at a limit) and nothing else.
The service gives the child its work, the loaded model included, by Python's pickle; nothing comes back that way.
The child answers in messages of plain JSON of at most 1 MiB, which the service reads with the strict reader and checks against the few shapes there are (progress, a request to run a folder of `engine/`, finished, an error's text, an issue); any other message fails the run with E190.
The service never waits for a child to finish a message or to read one: the limits and a cancel hold throughout, from the moment the child starts.
The service process itself reads only `manifest.json` and `summary.json`, through the strict reader, and a table only as spec 3 `GET .../tables/{name}` bounds it.
`validate` stays in the service: it reads the built model and no engine file.
`translate`, `run` and `collect` are called once per run; a search run (spec 2) calls them once per candidate evaluation, each in its own subfolder of `engine/`: `search-<n>` for candidate n's search stage and `confirm-<n>` for its confirmation, n from `000`, the baseline (AKS-109, owner to confirm).
Each evaluation is given the experiment with one `default` scenario holding the candidate's values and the stage's replications, numbered from the experiment's `first_replication`: 0 at the search stage, `search.replications` at confirmation (#79).
`first_replication` is never in the model file (the loader sets 0); an adapter draws the streams of replications `first_replication` to `first_replication + replications − 1` and reports those numbers in its tables.
The adapter runs every scenario and replication inside `run`, using at most `workers` processes; it must honour `warmup`.
`Table` is a pyarrow Arrow table (pyarrow, Apache-2.0, confirmed from the wheel's `LICENSE.txt` by the M2 research note `docs/research/spec-1-plugin-mechanisms.md`).
A process adapter reports per-replication values and sampled time series only, in the `replications` and `timeseries` table layouts of "Run folder and results"; the manager computes means, half-widths and paired scenario differences.
An optimization adapter has no replications: it returns `Results.solution`, a dict in the `summary.json` layout of spec 2 "Optimization model layout" (`status`, `objective`, `variables`, `constraints`), and the manager computes no statistics for it.
`Results(tables: Mapping[str, Table], warnings: list[Issue], solution: dict | None = None)`; `solution` is set for a model solved once ("Domains").
`tables` may leave each table in the file `run` wrote and read it when it is asked for (`RunTables`); the manager then copies the file into `tables/` and reads it a part at a time, so a table larger than the run's memory limit is never held whole (#813).
The manager writes `tables/*.parquet`, `summary.json` (adding the fidelity label and warnings to `solution` for an optimization run) and `manifest.json`.
`Capabilities.parallel_modes` is drawn from `replications`, `threads`, `processes`, `gpu`; an adapter listing `replications` runs them in parallel up to `workers`, with the same results for any number (the process and, since M21a, the agent adapter).
The processes of an agent run hold at most a million agents together, a limit set when each agent took about 300 bytes, so a larger population runs in fewer of them (#821).

The process adapter (AKS-98): `translate` writes `engine/input.json`, holding the experiment's `id`, `length`, `warmup`, `replications`, `seed` and `record_interval` (times as SI floats), the connections, and for each scenario every component's `id`, `type` and settings, with parameters resolved for that scenario, quantities as SI floats and the catalogue's defaults filled in.
It leaves out `ui`, `label` and `meta`, so changing them leaves the file byte-equal.
`run` runs each scenario and replication from its own streams, in the calling process (the run target's worker process) when `workers` is 1 and otherwise in up to `workers` separately started (spawned) processes; the results do not depend on `workers`.
It writes `engine/output/replications.parquet` and `engine/output/timeseries.parquet` as the replications finish, in scenario and replication order, each part of a file holding whole replications; both are put in place once every replication has finished, and neither when it is cancelled (#813); `collect` returns both tables.
A cancelled `run` leaves the tables of the replications that had finished in `engine/output/finished/`, and `collect_finished(workdir) -> Results | None`, which an adapter may add to the interface (`KeepsFinished`), returns them (#813).
Proposed default, owner to confirm.

The optimization adapter (AKS-108): `translate` writes `engine/input.json`, the model's `variables`, `objective` and `constraints` in the model file's layout with every number as a float (no `meta` or `run`, so changing them leaves the file byte-equal; a whole number too large for a float fails the run with E190).
`run` solves it once with HiGHS in the calling process, on at most `workers` threads (#1156), and writes `engine/output/solution.json`: the spec 2 `summary.json` layout (`status`, `objective`, `variables`, `constraints`), with the duals of a program whose variables are all `continuous` and the solver's name and version beside it; it writes nothing when `cancel` is set before or after the solve.
HiGHS asks for the cancel while it searches, so a cancel ends a solve that is under way (#1156).
Its presolve and the first linear program of a whole-number one do not ask: a cancel during a long one of these takes effect after it, or when the run target terminates the worker after the cancel grace.
`collect` returns the layout as `Results.solution` and no tables.
Proposed default, owner to confirm.

### Run folder and results

`run_id` is `<UTC time YYYYMMDDTHHMMSS>-<6 random base32 characters>`, unique across projects; the service resolves a `run_id` through the `index.sqlite` of each project listed in `projects.json` (spec 3).

```text
runs/<run_id>/
  model.json      the exact model that ran
  manifest.json   engine name and version, seed, target, start and end times, host
  summary.json    key numbers and warnings
  tables/         one Parquet file per table
  data/           copied empirical columns, present only when the model uses `data`
  engine/         the engine's own input and output files
  log.txt
```

`manifest.json` fields: `run_id`, `project_id`, `experiment_id`, `scenario_ids`, `state`, `created`, `started`, `ended` (ISO 8601 UTC), `target`, `host`, `client` (`ui`, `mcp` or `script`), `engine` `{name, version}`, `generator` `{name, numpy_version}`, `product_version`, `code_sha256` (the SHA-256 of the Python files of Ithax and of its SCIP driver by path, line ends as line feeds; absent from a manifest written before #1019), `format_version`, `seed`, `fraction`, `data_files` (array, one entry per `empirical` `data` reference in component order and, within a component, its type's setting order: `{component, setting, file, column, sha256, encoding, delimiter, sheet, unit}`, where `component` and `setting` name the snapshot `data/<component>.<setting>.parquet`, `sha256` is the file's at the run's creation, `encoding` and `delimiter` are what a CSV was read with (spec 3 "Endpoints", the data notes), both `null` for an Excel file, `sheet` is the worksheet an Excel file was read from, `null` for a CSV, and `unit` is the column's declared unit it was read with (`null` for plain numbers; a unit can change without the file changing, #261), so two runs with equal entries read the same values (a manifest written before #260 has none of the four, one written from #260 until #261 has `encoding` and `delimiter` only, review of PR #490, and one written from #261 until the worksheet was recorded has no `sheet`, review of PR #489); empty when the model uses no `data`; AKS-113, owner to confirm), `fidelity` (the run's `run.fidelity`; absent from a manifest written before #253), on a chain's member `chain_inputs` (each fed parameter's `{parameter, run_id, model_sha256, member, metric, variable, statistic, value, unit}`, with `metric` or `variable` `null`, and `statistic` `null` for the answer of a model that is solved once; spec 5 "Combining engines", #444, #1159), on a chain run, whose `engine` is `{name: "chain", version}` and `experiment_id` `null`, `chain` `{members: [{id, experiment_id, run_id, reused, inputs}]}`, with `experiment_id` `null` for a model that is solved once and `inputs` what the links gave it, each `{parameter, member, metric, variable, value, unit}` (#1159), on a search run `optimizer` `{name, version}` (`optuna` with the Optuna version, `pymoo` with the pymoo version for a sampled search with several objectives (#401), or `exhaustive` with `null`, since a seeded search repeats only on the same Optuna or pymoo version; AKS-109, owner to confirm), optional `replicating` `{started, ended, at_once}` ("Manifest values"; absent from a manifest written before #739), optional `partial` `{finished, planned}` (a stopped run's, "What a stopped run keeps", #813), optional `note` (what the user wrote about the run once it had ended, #1144), optional `replications` (how many each scenario is to have, counted when the run is made; `null` for a deterministic run, absent for one with no experiment and from a manifest written before #592), optional `error`.
`manifest.json` is rewritten atomically (temp file and rename) on every state change and at most once a second on progress.
A rewrite that the folder does not take (a full disk) does not change how the run goes or ends: the run goes on, and the next rewrite holds what was missed (#812).
It is the source of truth; `index.sqlite` is a cache.
`error` is an issue object with E190, E191, E192, E196, E524 or E560 (E172 never reaches a manifest: the run is refused before it is created); a chain run's may also be E422 (spec 5: a link with no value to pass, or a member's experiment refused) or the issue that refused or failed a member, at its place under `/models/<i>/model` (#444).
On start the service marks every run whose manifest says `queued` or `running` and whose worker is not alive as `failed` with E191.
A service that stops while runs are unfinished stops their workers and marks each `failed` with E191 itself, as it does a queued run (spec 3 "Runs outlive the interface"; AKS-112, owner to confirm).
On start, and when it first uses an opened project, the service checks every run folder of the project in this way; a folder whose `manifest.json` cannot be read (by the service's strict reader, which also refuses `NaN`, infinities such as `1e999` and text that is not valid Unicode; review of PR #36), or does not hold a `state` of the five, a `created` text, `project_id`, `experiment_id`, `started` and `ended` as text or `null`, a `fraction` from 0 to 1 and a `seed` that is `null` or a whole number from 0 to 2⁶³ − 1 (review of PR #36), is not a run: it is left as it is and listed nowhere (AKS-112, owner to confirm).

Results are stored in SI units with the unit named.
The interface chooses display units.
A `summary.json` for the coffee shop run:

```json
{"model": "Coffee shop", "experiment": "base", "fidelity": "standard",
 "fidelity_label": "Standard: 30 replications of 210 h, 95% confidence",
 "replications": 30, "confidence": 0.95, "length": 756000.0, "warmup": 36000.0,
 "scenarios": {
   "default": {
     "set": {},
     "metrics": {
       "till.wait.mean":   {"mean": 273.3, "half_width": 13.0, "unit": "s", "n": 30},
       "till.utilization": {"mean": 0.752, "half_width": 0.006, "unit": "1", "n": 30}
     }
   }
 },
 "differences": [],
 "warnings": []}
```

`fidelity_label` is the text the interface shows (principle 4): the fidelity capitalised, then the replications actually run, the length and the confidence.
A `sketch` run (spec 2 "Fidelity for process models", #253) is labelled "Sketch (preview): <n> replications of <length>, <c>% confidence" with the n it ran, and its `summary.json` adds `replications_requested`, the file's `replications`, after `replications`.
A run that was stopped and kept its finished replications (#813) is labelled "Standard, stopped early: 12 of 30 replications of 200 h, 95% confidence", with the fewest and the most ("4 to 12 of 30") when the scenarios differ.
Its `summary.json` adds `partial`, `{"finished": {<scenario>: <replications>}}` with every scenario, after `replications`, which stays the count asked for; a scenario with none finished is left out of `scenarios` and `differences`, and a pair is compared over the replications both have.
A search run adds a `search` object, defined in spec 2; the rest of its `summary.json`, and its `tables/`, are those of the best candidate's confirmation, with the one scenario `default` (spec 2 "Simulation-based optimization"; AKS-109, owner to confirm).
In the stepped domains (spec 5), the adapter's `Results.method`, when it gives one, follows the fidelity ("Standard: step 1/10 d, 100 replications of 200 d, 95% confidence"), and a deterministic run (`system_dynamics`) states only its length: "Standard: Euler, step 1/64 d, 200 d"; its metrics have `n` 1 and `half_width` `null`.
The warm-up check (W210) runs on `process` runs only (#440).

How the experiment manager fills `summary.json` for a process run (AKS-102, proposed default, owner to confirm):

- **Metrics.** Each scenario's `metrics` holds every metric of the `replications` table, in its row order, as `{mean, half_width, unit, n}`: the mean and half-width across replications of spec 2 "Statistic definitions", the table's `unit`, and `n`, the number of replication values they are over (a NaN value is left out, spec 2).
  An undefined `mean` or `half_width` is `null`, since JSON has no NaN.
- **Length.** `length` and `warmup` are the experiment's run length and warm-up in seconds, as the run used them, so the interface can tell whether a later experiment runs as long before it takes the run's pace for an estimate (spec 3 "Screens" 4; #111).
  A run whose load comes and goes, by a `schedule`, an `opening_hours` or an `arrival_rate`, adds `load_period`, the seconds after which the whole load begins again (whole periods of each of them; the longest of the scenarios', and at most 10^300; #1141).
- **Scenarios.** `scenarios` follows the experiment's scenario order.
  A scenario's `set` gives each parameter value in SI units: a `quantity` parameter as seconds.
  A scenario of a `system_dynamics` run in which stocks fell below zero without `can_be_negative` also has `below_zero`, `{stock: time}`: the first such step, in seconds from the run's start (#818).
- **Differences.** `differences` holds the paired scenario differences of spec 2 "Between scenarios": one entry for each pair of scenarios, in the experiment's order (the first with the second, the first with the third and so on, then the second with the third), written `{"scenario": <later id>, "against": <earlier id>, "metrics": {<metric>: {mean, half_width, unit, n, separated}}}`.
  Each difference is `scenario` minus `against`; `separated` is `true` when the interval excludes zero.
  With one scenario, `differences` is empty.
- **Warnings.** `warnings` holds issue objects: the warnings found when the model was loaded (W200 to W204, W206 to W209, W213 to W216, W500, W520 and W521; AKS-103, owner to confirm), then the adapter's `validate` warnings, then those `collect` returned, then the manager's W210.
- **Fidelity label.** "<fidelity, capitalised>: <replications> replications of <length>, <confidence × 100>% confidence".
  The length is written as a whole number in the largest Phase 1 time unit that gives one (`d`, `h`, `min`, `s`), and otherwise in seconds; `200 h` is "200 h" and `48 h` is "2 d".
  The percentage drops a trailing `.0` ("95%", "97.5%").
- **Optimization.** For an optimization run, `summary.json` is `model` (the model's name), then the adapter's `solution`, then `fidelity_label` (the fidelity capitalised, "Standard", since nothing is replicated) and `warnings`.

Job states and allowed moves: `queued` to `running`; `running` to `done`, `failed` or `cancelled`; `queued` to `cancelled`; and `queued` to `failed`, used by E191 for a queued run whose process is gone (AKS-103, owner to confirm: the E191 rule above names queued runs, which no other move could fail) and by E190 for a run that the run queue could not start a thread for (#729).
No other moves.

How the `local` target runs a run (AKS-103, proposed default, owner to confirm):

- **Before a run exists.** A run is started from the model file's bytes and, for a `process` model, an experiment id; an `optimization` model has no experiments and is started without one (spec 3 `POST .../runs`; AKS-108, owner to confirm).
  An experiment id the model does not have, an id given for an optimization model, or none for a process model is refused before anything is created (the service answers 400 from M6).
  The file is loaded; then a `run.target` of `cluster`, or of `remote` with no host set, is E172 at `/run/target` (a `remote` host that fails its check is E172 too, after every other check: "How the `remote` target runs a run"); then the adapter is chosen (E102); then the adapter's `validate` and the fidelity check (E173) run.
  Any error refuses the run: no `run_id` is issued and no folder is created.
  Last, the disk that holds `runs/` must have at least 64 MiB free (proposed; a disk whose free space is not known passes), else the run is refused with E560, and a folder that cannot be written refuses it with E186, or E560 when the disk is full; what was made of the run's folder is removed (#812; `docs/decisions/2027-01-02-a-full-disk-ends-a-run.md`, a reading).
  Otherwise `runs/<run_id>/` is created in state `queued` with `model.json`, `manifest.json`, `log.txt` and an empty `engine/`.
  The `runs/` folder is given by the caller (the project folder's `runs/` from M6).
- **`run_id`.** The time is `created`, in UTC.
  The six characters are RFC 4648 base32 (`A` to `Z`, `2` to `7`) from the operating system's generator (Python's `secrets`); they are an identifier, not simulation randomness, so the stream scheme does not apply.
  A clash with an existing folder draws again.
- **`model.json`** is the file's bytes exactly as given, not a re-serialised model, so a repeat started from the same file is byte-equal.
  A seed the file leaves out is chosen at load and recorded in the manifest's `seed` only.
- **Where the methods run.** `validate` runs in the process that drives the run (the service's worker from M6; the caller before then).
  `translate`, `run` and `collect` run in one worker process, which also computes the summary and writes the tables.
  So does a search on this machine, for every candidate: the processes its replications run in are started once and kept from one candidate to the next (#821; `docs/decisions/2026-12-26-a-search-runs-in-one-worker.md`).
  A run on the `remote` target has a driver in place of that worker: it does the search itself, if there is one, every `translate` and `collect`, the summary and the tables, and asks the driving process for each `run`, which that process starts on the host, so `ssh` stays with it.
  The run's time limit covers all of it; the memory limit applies to the worker, or the driver, with what it started, and the driver's memory and its end are watched while a `run` it asked for goes on too: a driver over the limit (E192), or one that ends (E190), is ended with that `run` at once.
  The worker is started with the `spawn` method, never `fork`; the worker creates the adapter's class with no arguments, and is not a daemon, so an adapter may start its own processes.
  The worker stops by itself, its token reading as set, if the process driving it ends.
- **Manifest values.** `project_id` is `null` and `client` is `script` when a run is started outside the service; the service sets `project_id` to the project's id and `client` to the request's `X-Client` (`script` when absent) (AKS-112); `target` is `local`, the file's `run.target` or the `target` of `POST .../runs`, which overrides it (spec 3; a `target` there that cannot run, as `run.target` cannot, is E172 at `/target`, the request field, AKS-112, owner to confirm); `host` is the machine's host name; `started` and `ended` are `null` until reached; times are ISO 8601 UTC to the millisecond, ending in `Z`.
  An optimization run has no experiment and draws no random numbers, so its `experiment_id` and `seed` are `null` and its `scenario_ids` is empty; it writes no tables, so its run folder has no `tables/` (AKS-108, owner to confirm).
  `fraction` is the run's progress from 0 to 1: 0 when queued, then each `Progress.fraction` the adapter reports, 1 at `done`; a cancelled or failed run keeps its last value.
  The progress `message` is not written to the manifest.
  `replicating` is written for an experiment's run that is not a search, at the adapter's first report of 0: `started` is that time, `ended` the time of its first report of 1 after it (`null` until then), and `at_once` how many replications can run at once where the run goes, however few it has: the service's workers, or a remote host's cores, or `at_most` when that is fewer; `null` for an engine whose `Capabilities.parallel_modes` does not name `replications`, which runs them one after another; and `at_most` the most its engine runs at once of this model however many workers there are, written only by an engine that has such a limit (`FewerAtOnce`: an agent run of a large population, #821).
  A search has many candidate evaluations and an optimization has no replications, so neither has it (#739).
  `error` is present only on a failed run.
  The manifest is written through a temporary file in the run folder and `os.replace`.
- **Cancel** sets the `multiprocessing.Event`.
  A queued run moves to `cancelled` at once and never starts.
  A running worker that has not stopped 5 s after the first cancel, or later while it has results to keep (below), is terminated; cancelling again does not move that deadline.
  A run whose token was set ends `cancelled`, unless it has failed (below), and no `summary.json` or `tables/` is written, even when the cancel arrives while `collect` runs, except those of the replications that had finished; no other step starts after a cancel.
- **What a stopped run keeps** (#813; `docs/decisions/2026-12-26-a-stopped-run-keeps-what-had-finished.md`, a reading).
  A plain experiment's run on the `local` target that ends `cancelled`, or `failed` with E192, keeps the results of the replications that had finished, when the engine keeps them (`KeepsFinished`: the process adapter) and at least one had.
  The worker makes the folder `.partial` of the run folder when the engine's run has ended and leaves them there, `summary.json` last; from then on it is given up to 30 s more after the cancel grace or, for the time limit, the limit grace, so a run stopped while its results are worked out keeps them too.
  Past the memory limit it is given none.
  The driving process moves them into place before the run is final, and the manifest then has `partial`, `{"finished", "planned"}`, the replications over every scenario; the run's state and `error` are as without them.
  A fault while they are kept goes to `log.txt` and changes nothing else; a run ended any other way (E190, E191, an engine's own issue), a search, an optimization and a run on the `remote` target keep nothing.
  The worker leaves its results in the folder `.results` of the run folder, and the driving process moves them into place or removes them: that with the move to `done`, and the cancel, are taken in turn, so an accepted cancel is never lost.
  A cancel does not hide a failure: a run ends `failed` when its worker has reported an issue or an error, also one raised as it stops, when a limit passes before it has ended (but not the time limit while a cancelled run keeps its results), or when `log.txt` already says that the worker has ended without a result.
- **E190.** An exception from `translate`, `run` or `collect`, a worker process that cannot be started, a worker that ends without reporting, or an exception in the process driving the run while it is `running` (such as the service's own progress or state handling; AKS-112, owner to confirm), fails the run with E190 (`component` `null`, `path` `""`).
  The traceback, or the worker's exit status, goes to `log.txt`; the issue's message names the engine and never holds exception text.
  A run whose turn in the run queue has come and for which the service cannot start a thread goes from `queued` to `failed` with E190, whose message says so and names no engine; its `started` stays `null` (#729; `docs/decisions/2026-12-24-a-run-without-a-thread-fails.md`, a reading).
- **E560.** An error that a full disk or a used-up quota raised, in the worker or in the process driving the run, fails the run with E560 in place of E190 (#812).
  The disk may be another than the project's (`/tmp`, `/dev/shm`), which the error does not say, so the message names neither alone.
  The free space is looked at again as the run leaves the queue, and with less than 64 MiB it fails with E560 before its worker starts.
  A full disk of a remote host stays E190, since it is not the project's.
- **E191.** The process driving a run holds an exclusive lock on `worker.lock` in the run folder from creation until the run reaches a final state, then removes the file (`fcntl.flock` on Linux and macOS, `msvcrt.locking` on Windows; the operating system releases the lock when the process ends, whatever the platform).
  On start, the service tries that lock for each run whose manifest says `queued` or `running`; when the lock can be taken, or the file is gone, the worker is not alive and the run is failed with E191.
  A chain run (spec 5 "Combining engines") holds its own folder's `worker.lock` the same way, from creation until it is final, besides each member run's (review of PR #519).
- **E192.** The time limit (default 10 min, spec 4 "Limits") counts from `started` and is checked every 0.1 s while the worker runs.
  The memory limit (default half of the machine's physical memory) is compared once a second with the resident memory of the worker and every process it started, read from `/proc`, or on Windows of the processes in the worker's job; where that or the machine's memory size cannot be read (macOS), the memory limit is not enforced and `log.txt` says so.
  On either, the token is set, the worker has 2 s to stop, and more past the time limit when it has results to keep ("What a stopped run keeps"), and is then terminated, and the run is failed with E192.
- **Watching and stopping the worker.** The worker is watched until its process has ended, not only until its report pipe closes, since its interpreter may still wait for threads or processes it started; the limits and the cancel deadline apply throughout.
  Terminating is `Process.terminate()` (SIGTERM on Linux and macOS, which a worker can ignore), then `Process.kill()` if the worker has not ended 2 s later.
  A worker that is terminated is ended together with every process it started, found through `/proc` before it is terminated; while a process cannot be read there for any reason but its having ended (no descriptor left), it is looked for again for up to 2 s, and `log.txt` then says that some may be left (third review of #686); on Windows the worker and what it started are in one job object, which ends them together (#833); on macOS only the worker itself is ended, and its own processes must notice that it has gone.
  The process driving the run blocks SIGINT in its thread while it starts the worker, and the worker gives SIGINT the system's default action and unblocks it first thing, so a SIGINT, even one that arrives while the worker is still starting, ends it as SIGTERM does, never as a `KeyboardInterrupt` that code could swallow (#459; POSIX only).
- **Search.** A search run (AKS-109, owner to confirm) runs every candidate evaluation where "Where the methods run" says, each in its subfolder of `engine/` ("Division of labour").
  Progress is each evaluation's fraction weighted by its replications against the planned total (`ithax.runs.search.planned_replications`, the plan the Experiment screen shows, spec 3 "Screens" 4; #111), never falling, and below 1 until `done`.
  A cancel stops the evaluation that is running and starts no other; the time limit counts from `started` over the whole search.
  An exception or a failed worker in any evaluation fails the run with E190 (or E192), and `log.txt` names the evaluation's folder: the one that raised, or the last one started when the worker ended or passed a limit.
- **Finishing order** (CI on PR #36, owner to confirm).
  A run finishes on disk in one order: `tables/`, whole, in one rename, and then `summary.json` (for `done`, and for a stopped run that keeps results), then the manifest with the final state, then `worker.lock` removed; E191 depends on the manifest turning final before the lock goes.
  A final state that cannot be written is the run's all the same, and the lock goes: the service keeps it in memory, shows it, and writes it at a later use of the run or when it stops, within the stop's time limit (#812).
  The end of a run whose folder was deleted is dropped.
  A service that ends before it could leaves the run to the next start, which marks it E191; an E191 that cannot be written is kept in the same way.
  The service makes a final state visible (spec 3: the run endpoints, the run's events, the project's events) only after that and after the run's place in the run queue is free; until then its run endpoints show the run as it last published it, though the manifest already says final.
- **Files.** The manager's own files are `model.json`, `manifest.json`, `summary.json`, `tables/`, `log.txt` and, while the run is unfinished, `worker.lock`; every file an adapter writes is inside `engine/`.
  A line that cannot be written to `log.txt` (a full disk, no descriptor left) does not change how the run goes or ends; the next line that can be written says how many were lost.
  This holds for every line, a chain run's and a restart's (E191) included (second and third reviews of #686; `docs/decisions/2026-12-23-a-log-line-never-decides-a-run.md`).

How the `remote` target runs a run (M22, #433; `docs/decisions/2026-12-06-remote-target-readings.md`, a reading):

- **Before a run exists.** As for `local`, except that `remote`, from the file's `run.target` or the request's `target`, passes the target check when the target has a remote host (the service's setting, #434; E172 "not configured" otherwise).
  After every other check, and after the `data` columns are read, the host is checked with `remote_host check` over SSH: E172 (at `/run/target`, or at `/target` when the request's `target` chose the target, as for "not configured") when `ssh`, or a thread that reads it, cannot be started, when `ssh` fails (status 255: unreachable, an unknown or changed host key, no key that logs in without a prompt) or does not answer within 30 s, when the answer is not Ithax's or is over 1 MiB, or when the host's Ithax version or the run engine's version differ from this machine's.
  Nothing is created on a refusal.
- **SSH.** The system's `ssh` (`docs/decisions/2026-12-06-remote-target-through-openssh.md`) with `BatchMode=yes`, `StrictHostKeyChecking=yes`, `ConnectTimeout=10`, `ServerAliveInterval=15` and `ServerAliveCountMax=4`, then `--`, the destination and the remote command, whose arguments are quoted for the host's shell.
  No credential is stored by Ithax or in the model file.
- **Where the methods run.** `validate`, `translate` and `collect` run here as for `local`; each call of `run` (one per run, one per candidate evaluation of a search) sends the run's `manifest.json` and the workdir with `remote_host run <folder>/<run_id>/<n>` (`n` from 1), reads its progress and issue lines (a progress line whose fraction is not a number from 0 to 1 is left out, and so is a line over 1 MiB; a host that sends lines faster than they are followed waits), and when the worker finished brings `engine/` back with `remote_host send` into the workdir, through `received.tar` and the folder `received` in the run folder and at most 4 GiB (a cancel and the time limit are looked at while they are read and moved, and what a service that ended has left of them is removed at the next start, which goes on when something cannot be removed); otherwise the host's folder is removed with `remote_host remove`, unless the host refused the run (status 2: nothing of the run is there, and a folder of that name that was there already is not the run's).
  `workers` is the host's processor count, from the check, at most 1,024 (what `remote_host run` takes).
- **Manifest values.** `target` is `remote` and `host` is the SSH destination.
- **Cancel and limits.** A cancel, or the time limit (counted here from `started`, E192), closes the run connection's standard input, which the host reads as a cancel (`CANCEL`, the cancel grace, then the worker killed); `ssh` itself is ended when the connection has not closed a cancel grace later.
  While the run runs, this side writes a line to that input every 5 s (the host's lease, `--lease`) and gives the host `--deadline`, the time limit left plus 60 s, so the host stops the worker by itself if this side goes silent or is wedged.
  The memory limit is not enforced on the host's worker (#617); it is on the run's driver, on this machine ("Division of labour").
  `log.txt` says both.
- **Failures.** The worker's issue line with status 4 fails the run with that issue; status 1 (the adapter raised), an SSH failure (status 255), any other status, or results that cannot be brought back fail it with E190, `ssh`'s standard error and the reason in `log.txt`.
  A cancel that comes once `ssh` has ended and `log.txt` says so does not turn such a failure into `cancelled`.
  Whatever fails on this side while a remote run is followed (a hook, the manifest), `ssh` is ended before the run fails, and a stop never waits for a write to a host that does not read: the input is written in chunks with no lock held, and the grace kill of `ssh` ends a blocked write (review of #481).
  Each call of `run` has one owner from the moment `ssh` starts, entered in the same statement that starts it, and whatever is set up after the start (the threads that read and write the connection) is set up under it, so a setup that fails ends `ssh` and removes the host's folder too: leaving it by any way ends the connection and its writer, and the host's folder is removed (within 30 s; a failure is logged, and the next run on the host removes it: see "What a run leaves on the host") on every way out that has not already removed it by sending the results back, whether the run finished, failed, was cancelled, hit its time limit or met an exception.
  Bringing the results back is supervised as the run is: a cancel ends the download and the run ends `cancelled`, the time limit ends it with E192, and a download longer than 600 s fails the run with E190, `ssh` killed and reaped each time (review of #481).
  However the wait for an `ssh` child ends, an error on this side included (`/proc` that cannot be read, say), the child and its group are killed and the child reaped before the run goes on (second review of #686).
  Each `ssh` child leads a process group of its own, and every stop kills the whole group, so a ProxyCommand (or the `ssh -W` of a ProxyJump) never outlives it (second review of #481).
  Every `ssh` child is started in one place and waited for in one place, which a cancel, the time limit and its own limit end; so a stop (a cancel or the time limit) ends a remote run within the cancel grace, three kill graces, 5 s for removing the host's folder (which, while the run stops, is given 5 s instead of 30 s, and a stop that comes during a removal cuts it to 5 s from the stop) and two more kill graces for that removal's kill and its readers, whichever phase the host stalls in.
- **What a run leaves on the host** (#666; `docs/decisions/2026-12-24-a-remote-run-s-folder-is-written-down.md`, a reading).
  Before `ssh` starts, the service writes the host's folder and the destination down in its own configuration folder (spec 3 "Remote host"), and deletes that record only when the host has said that the folder is gone.
  A folder with a record that no run of the service uses, also after a restart, is a leftover.
  The next remote run on the same destination, in any project, removes the leftovers with `remote_host remove` before it starts, while it is still `queued`: at most 30 s for all of them, ended by a cancel, and outside its time limit.
  `log.txt` of both runs says so; one that still stays is tried again by the run after, and fails no run.
  Nothing else is ever removed: only a folder ending in the `<run_id>/<n>` that its record is named after.

#### Tables for the `process` domain

- `replications`: columns `scenario` (string), `replication` (int: the replication's number in its stream key, from 0, or from `search.replications` in a search's confirmation, #79), `metric` (string), `value` (float64), `unit` (string: SI symbol or `1`).
  The unit is `s` for a time (a statistic of `wait`, `cycle_time` or `time` but `within_target`), `1/s` for a rate (`throughput`, `rate`, `orders`, `discarded`, `reneged`, `interrupted`; see "Metric names") and `1` for counts, fractions and numbers of items.
  Rows follow the experiment's scenario order, then replication, then the model's component order with each component's metrics in spec 2 order, and `model.wip.mean`, `model.wip.start` and `model.wip.end` last.
  A mean over no items (a `wait.mean` when no service started after warm-up, a `cycle_time.mean` when no item reached the sink after warm-up) is undefined: its row is written with `value` NaN, so every replication has the same rows.
  Proposed default (AKS-98), owner to confirm.
- `timeseries`: columns `scenario`, `replication`, `metric`, `time_s` (float64 from run start), `value`, `unit`; time-persistent statistics sampled every `record_interval`.
  The metrics and sample times are those of spec 2 "Statistic definitions" (`<server>.queue_length`, `<server>.utilization`, `<queue>.queue_length`, `<store>.stock`, `<store>.queue_length`, `<pool>.utilization`, `model.wip`, from 0 s to before the end); `value` is float64 and `unit` is `1`.
  Rows follow the experiment's scenario order, then replication, then metric (the model's component order with each server's `queue_length` before its `utilization`, each store's `stock` before its `queue_length`, and `model.wip` last), then time.
  Proposed default (AKS-99; the queue's series AKS-105, the store's AKS-106, the pool's AKS-107), owner to confirm.

Units are a column, not Parquet metadata; `summary.json` repeats them per metric.
`GET .../tables/{name}` accepts only these names and `convergence`, which is computed from `replications` when asked and never stored (#269; `docs/decisions/2026-12-17-a-convergence-table-from-the-service.md`).

- `convergence`: columns `scenario`, `metric`, `replications` (int64: how many of the scenario's first replications the row is over, from 2 to all of them), `n` (int64: those of them whose value is defined), `mean`, `half_width` (float64, at the run's confidence level) and `unit`.
  Rows follow the order of scenarios and metrics in `replications`, then `replications`.
  The last row of a metric is its estimate in `summary.json`.

A run folder may be outside input (M23h; `docs/decisions/2026-12-17-input-bounds-and-decode-worker.md`): one that came with a project folder from someone else, or back from a remote host.
So no reader takes a table's size on trust.
Whatever reads a table of `tables/` or a snapshot of `data/` reads the Parquet file's footer first, checks the columns and their types against the layout above, and refuses a file whose row count or uncompressed size is over the reader's limit before decoding a row; it runs outside the service process (spec 3 "Service rules").
An adapter's `collect` reads its own files under `engine/` without that check (#770): it runs in the run's process, so the run's time and memory limits bound it, and a file that ends it fails only its run.
A table that is refused this way does not change the run's state: the run stays `done` with its `summary.json`, and the table cannot be read (spec 3: 404 with E185).

#### Identical runs

Identical means: `summary.json` metrics equal to full floating-point precision, every table under `tables/` equal row for row, and `model.json` byte-equal.
`manifest.json` may differ only in `run_id`, `created`, `started`, `ended`, `replicating`, `host`.
The comparison is made on the same machine, Python and library versions.
Tables are compared as tables, not as file bytes: the same columns with the same types, and the same rows in the same order, each float equal to the last bit; a NaN cell (a mean over no items) equals a NaN cell in the same place.
The results do not depend on `workers` or on which process runs a replication.
Proposed default (AKS-104), owner to confirm.

## Research before building

Complete these and record the findings, with sources, in a short note in the repository before writing code.
If a finding contradicts this spec, update the spec first.

- **M1 · Existing model formats.** What can be borrowed from System Structure and Parameterization, the FMI model description, Modelica, SysML v2 and the DEVS formalism?
- **M1 · How existing tools save models.** JaamSim configuration files, CalculiX input files, OpenModelica.
- **M1 · Schema and units.** Current JSON Schema version and tooling; unit-handling libraries and their limits.
- **M2 · Plugin mechanisms.** How mature Python projects discover and load plugins.
- **Phase 2 · Remote submission.** Libraries for SSH job handling from Python (moved from M11 by owner decision A1).
  Done at M22: `docs/research/spec-1-remote-target.md`; the system's OpenSSH client, no library (`docs/decisions/2026-12-06-remote-target-through-openssh.md`).
- **Phase 4 · Cluster submission.** Libraries for Slurm job handling from Python (moved from M11 by owner decision A1).

## Acceptance tests

| Test | Milestone | Checked by | Evidence |
| --- | --- | --- | --- |
| The three example models in `examples/` load with zero issues | M1 | agent | `tests/model/test_examples.py` |
| One deliberately broken file per issue code with Pass `schema` or `meaning`, in `tests/model/fixtures/issues/<code>_<slug>.json`, yields that code as its only issue of that severity, with `path` filled and `component` filled where the code concerns a component; every `message` names the component id or key concerned and contains no exception text | M1 | agent | `tests/model/test_issues.py` |
| Every distribution passes the sampling test | M2 | agent | `tests/model/test_distributions.py` |
| A dummy adapter passes through all five methods on the local target | M3 | agent | `tests/runs/test_dummy_adapter.py` |
| The same on remote and cluster, markers `remote` and `cluster`, against a local sshd and a local Slurm test queue or stub scheduler | Phase 2 (remote), Phase 4 (cluster) | agent | remote: `tests/runs/test_remote_sshd.py` (M22, #433; CI job `remote`) |
| A run folder whose `tables/` holds a Parquet file over the read limits, or one that makes its decoder abort, leaves the service answering: the table is refused, the run stays `done`, and a `collect` that an `engine/` file makes abort fails only its run | M23h | agent | `tests/service/test_hostile_files.py::test_a_hostile_run_table_is_one_404_with_e185`; `tests/service/test_run_table_child.py::test_a_table_past_the_row_limit_is_refused_from_its_footer`, `::test_a_table_past_the_stated_size_is_refused_from_its_footer`; `tests/runs/test_local_target.py::test_a_collect_that_aborts_fails_only_its_run` |
| A repeated run is identical as defined above | M3 | agent | `tests/runs/test_repeat.py` |
| Two separately started worker processes produce `replications` tables equal row for row for the same model and seed | M3 | agent | `tests/runs/test_cross_process.py` |
| A test-only migration rewrites a 0.1 file to a test version and back; the first real format change replaces it with the real migration and a 0.1 fixture that must still open | M1 | agent | `tests/model/test_migration.py`; the 0.2 minor (AKS-123, M10), which needs no migration: the 0.1 examples and benchmarks still open under the 0.2 reader, and a 0.1 file holding a 0.2 key is E100 (`tests/model/test_migration.py`, `tests/model/test_indexed.py`) |

## Changes in this version

2026-12-28, version 1.58, M21c closed (#1107):

- 2026-12-27, results over their limit (#1104, M21c): E192 is also the end of a run whose `summary.json` could not be read back.
- 2026-12-27 (#810): W213, for a shared pool that can lock a process model for ever; "Validation" and "Validation issues" name it.
- 2026-12-27 (#823): W214, for an experiment that does not measure whole periods of its shifts or arrivals; "Validation" and "Validation issues" name it.
- 2026-12-27, opening hours (#823, M21c; `docs/decisions/2026-12-27-one-setting-for-opening-hours.md`): "Versioning" names the component type `opening_hours`, format 0.23; E123, E124, E125, E198, W201 and W214 cover it.
- 2026-12-27, open and export a project's zip (#825, M21c): the E186 row adds a copy opened without saying as what, a zip that cannot be opened, and a folder whose `data` or `runs` is a link out of it.
- 2026-12-27, the rule `least_busy` (#827, M21c; `docs/decisions/2026-12-27-a-rule-that-counts-items-in-service.md`, a reading): "Validation" names it among the branches whose flow is not known.

2026-12-27, version 1.57, M33 closed (#627):

- 2026-12-27 (#627): the domain `routing` in format 0.23, with E550 to E554 and W550 (M33's block, E550 to E559 and W550 to W559); E124 also covers the keys of a setting keyed by components, and E524 a routing plan.

2026-12-27, version 1.56, M35 closed (#901):

- 2026-12-26, one `Domain` object for each domain (#604, M35; `docs/decisions/2026-12-26-one-domain-object.md`): "Domains" is new; "Top-level keys" says that the caller gives the loader its engines; "Validation issues" adds E104 and widens E103 to domains.
  No format change.
- 2026-12-26, a broken engine extension (#816, M35): "Engine contract" refuses an extension with a product engine's name, an unknown domain or type, or a type described otherwise, as the new E103; "Top-level keys" gives every domain a default engine.
- 2026-12-26, one minor for each pre-release (#903, M35; `docs/decisions/2026-12-26-one-format-number-for-each-pre-release.md`): "Versioning" says that the first addition after a pre-release takes the next minor and later ones share it.
- 2026-12-25, runs on native Windows (#833; `docs/decisions/2026-12-25-windows-limits.md`): "How the `local` target runs a run", E192 and Watching and stopping the worker, say that the memory limit holds there and that a job object ends the worker with what it started.

2026-11-05, version 0.3, spec review council:

- C1 (SIM-1, ARCH-20, TEST-4, SIM-8): random stream key and generator named; "identical run" defined.
- C2 (ARCH-1, ARCH-16, ARCH-17, ARCH-18): top-level keys split by domain; `variables`, `objective`, `run.engine`; fidelity `standard` only in Phase 1; `MAJOR.MINOR` versioning rule.
- C3 (ARCH-2, ARCH-12, SIM-11, SIM-16, SIM-7, TEST-7): `default` scenario, `confidence`, `record_interval`, `search` in experiments; `summary.json` keyed by scenario with `fidelity_label`.
- C4 (SIM-15, TEST-16, ARCH-14, PRD-12): distribution parameterisations, `empirical` `data` reference, `data/` in the run folder, the M2 sampling test.
- C5 (ARCH-10, SIM-13, ARCH-11): branch ports from `routes`; reserved identifiers; metrics limited to spec 2 definitions; attributes and priority deferred to Phase 2.
- C6 (TEST-3, ARCH-10, SIM-12, SIM-15, SIM-17, ARCH-2, ARCH-4, ARCH-5, ARCH-8, ARCH-13, ARCH-14, ARCH-16, ARCH-18, TEST-11, PRD-12): schema pass scope, W201 propagation, issue codes allocated to passes.
- C7 (ARCH-3, ARCH-4, ARCH-16, ARCH-19, PHY-2): adapter signatures, `CancelToken`, `workers`, discovery by entry points, engine licence rule, division of labour.
- C8 (ARCH-4, TEST-11, PRD-3): where each adapter method runs per target; remote and cluster before M11.
- C9 (ARCH-5, ARCH-6, ARCH-11, SIM-11, PRD-12, ARCH-7): `run_id`, manifest fields, `replications` and `timeseries` tables.
- C10 (TEST-1, TEST-3, TEST-11, TEST-12, PRD-1, TEST-2, PRD-15, TEST-13): version line, prototype status, research items tagged, acceptance table.
- Verifier follow-up: a new minor version needs no migration; E172 refuses a run before it is created; `run_id` lookup goes through `projects.json`; meaning-pass codes listed exactly.

2026-11-06, version 0.4, M1 closed (AKS-94); the lines below were added after version 0.3, during the review of PR #1 and the M1 build:

- 2026-11-06, review of PR #1: the adapter contract scopes "per-replication values only" to process adapters; optimization adapters return `Results.solution` (status, objective, variables, constraints), which the manager writes to `summary.json`.
- 2026-11-06, review of PR #1: an `empirical` `data` snapshot is named `data/<component id>.<setting>.parquet`, so a component with two data-driven distributions (such as a `failure` block) keeps both; the manifest records file, column and hash per reference.
  The duplicate `Results(...)` signature left by the previous change is removed.
- 2026-11-06, review of PR #1: W201 rate propagation stops at loss points (a discarding `queue`, or a source feeding a finite-capacity block), so a stable server downstream of a loss system is not flagged.
- 2026-11-06, M1 research notes (AKS-85): "Units" confirms pint (was "Proposed library"), declared as `pint>=0.25.3` because pint 0.26 needs Python 3.12, with the grammar checked before pint converts (`docs/research/spec-1-schema-and-units.md`); "Validation" names JSON Schema draft 2020-12, the `jsonschema` package and no `format` keyword; "Quantities" states the exact grammar for the number, the single space and the unit symbol, and which strings are E140 and which E141.
- 2026-11-06, units and quantities (AKS-86): "Quantities" adds what the grammar left open, found while building `src/lcsim/model/units.py`: a unit name with several readings is E140 only when no reading has the expected dimension; a number that is not finite in SI units is E141; `"-0 s"` is stored as 0.0; where a plain number is expected, any value other than a finite JSON number is E123; where a quantity is expected, `true`, `false`, `null`, an array or a non-`$param` object is E141.
- 2026-11-06, issue objects and the schema pass (AKS-87), found while building `src/lcsim/model/schema.json` and `schema.py`: "Validation" says quantities, plain numbers and enumerated words take any JSON value in the schema (it said "plain strings or objects", which would have made `"length": true` E100 instead of the E141 that "Quantities" requires, and `run.target` E100 instead of E172); "Top-level keys" says what the schema pass checks for an unknown `domain`, that `run` needs `target` and `fidelity` when present, and that only a component has `ui`; "Parameters" makes `type` required (spec 3 already rejects a new parameter without `value` and `type`); "Experiments" makes both keys of a scenario and `search.objective` required; "Versioning" says which strings are E101, that a non-string is E100, and that E101 stops the schema pass; "Validation issues" defines `severity`, `path` and `component`.
- 2026-11-06, model loading (AKS-88), found while building `src/lcsim/model/loading.py`, `model.py` and `catalogue.py`: "Validation" says how the file is read before the schema pass (UTF-8 with an optional BOM; non-JSON text, `NaN`, `Infinity`, over-long whole numbers, too-deep nesting and duplicate keys are E100) and that loading reports values it cannot convert; "Parameters" says how `value`, `min`, `max` and scenario values follow the parameter's `type` (a `quantity` parameter is a time in Phase 1; `2.0` is a whole number) and that `$param` also works inside distribution fields and object settings; "Components and ports" names a branch's output ports by their routes and says how a connection end is split; "Experiments" says the missing `seed` is chosen at load, from 0 to 2⁶³ − 1, and that an empty `scenarios` array also gets the `default` scenario; "Metric names" lists the `sense` and `op` words and the kinds of a constraint's `value`; the E123 and E160 rows of "Validation issues" name the further cases loading reports with them.
- 2026-11-06, meaning pass A (AKS-89), found while building `src/lcsim/model/validation.py`: "Identifiers" lists every id the pattern and uniqueness apply to (objectives, constraints, variables and a branch's routes added; scenarios unique within one experiment); "Top-level keys" says how `run.engine` chooses an adapter, where E102 points, and that until an adapter exists the model layer stands in for it without a name, so `run.engine` is not checked before then; "Components and ports" says which end is E130 and which E161, and where E131 and E132 point; the E121 and E122 rows of "Validation issues" cover a branch's `weights` keys against its `routes`.
- 2026-11-06, meaning pass B (AKS-90), found while building the value checks of `src/lcsim/model/validation.py` and the data index `src/lcsim/model/data.py`: "Parameters" says where E150, E151 and E152 apply, which parameter types fit which places, and that a setting fed by a parameter is checked for its `value`, `min`, `max`, scenario values and, with several parameters, every combination of their bounds (added after review of PR #9); "Distributions" lists the fields that must agree (adding a triangular `mode` outside `min` to `max`, and allowing `min` equal to `max`) and how a `data` reference is checked against the column index, which is empty until M6; "Experiments" lists every E170 case (adding `length`, a negative `warmup`, `record_interval` and the search's `budget` and `replications`), adds a search with no variables to E171 and a search variable that is not a parameter to E150; "Metric names" says which metrics are times and which rates, that a rate constraint is a plain number per second (owner to confirm), and that a wrong kind of `value` is E123; the E123, E150, E151, E160, E162, E170 and E171 rows of "Validation issues" follow.
- 2026-11-06, warnings W200 to W202 (AKS-91), found while building them in `src/lcsim/model/validation.py`: "Validation" details the W201 propagation (a source's rate with `max_items`, which blocks have a finite capacity, that a schedule or failure stops the rate at the server it changes and skips that server, how an unbatch undoes one level of batching, that loops and values that cannot be read stop the rate, that an unreached block has rate zero, which connections carry items, the clipped mean of a `normal`, exact comparison) and says that W201 and W202 are checked at each parameter's `value` and each scenario's value, not at `min` and `max`; "Parameters" says its bounds rule is for errors; the W200 row says which connections count.
- 2026-11-06, format versioning and the test-only migration (AKS-92), found while building `src/lcsim/model/migration.py`: "Versioning" says how a migration is registered and chained, that a newer minor of the reader's major is never migrated, that a file of a major with a migration is still E101 when loaded (with a hint that it can be converted) because the model layer never migrates on its own, that the caller asks the user before the rewritten file is saved, and that format 0 ships no migration.

2026-11-06, version 0.5, M2 closed (AKS-101); the lines below were added after version 0.4, during the M2 research notes and the M2 build:

- 2026-11-06, M2 research note `docs/research/spec-1-plugin-mechanisms.md`: entry points in `lcsim.engines` confirmed; the entry-point name is the adapter name, a plugin that fails to import is left out and logged, duplicate names are left out (E102 if no single engine remains), and the group is renamed with the placeholder package.
  pyarrow's Apache-2.0 licence confirmed from the wheel's `LICENSE.txt`.
- 2026-11-06, random streams and distribution sampling (AKS-96), a rule-5 reading of M1 owner item 9: "Distributions" says every sampled time below 0 s is set to 0 s for every distribution, not only the `normal`, with no new issue code (owner to confirm); that W201 keeps the written mean except for the `normal`; and that an `empirical` with `data` cannot be sampled until M6, which raises a condition with code E162.
- 2026-11-06, engine adapter interface and discovery (AKS-97), found while building `src/lcsim/engines/adapter.py`, `registry.py` and the process adapter's `capabilities()`: "Engine adapter interface" names the fields of `Capabilities` (`hardware` as a list of words, empty for none, was left open; owner to confirm); "Engine contract" says the guard also covers creating the class and calling `capabilities()`, that an entry point whose class `name` differs from its entry-point name is left out and logged (the spec required them equal but did not say what happens otherwise; owner to confirm), that duplicate names are left out without importing either, that adapters are discovered once per process, and that the product's process adapter is named `simpy` with the product version (owner to confirm); "Top-level keys" says `run.engine` is checked for `process` from M2 and the `optimization` stand-in applies only while no installed adapter handles that domain.
- 2026-11-06, SimPy adapter core (AKS-98), found while building `src/lcsim/engines/process/`: "Random streams" says a component draws all its samples from its one stream in event order, and when a source and a server draw (owner to confirm); "Tables for the `process` domain" names the `unit` of times (`s`), rates (`1/s`) and the rest (`1`), fixes the row order, and writes a mean over no items as NaN (owner to confirm); "Division of labour" describes the process adapter's `engine/input.json` (no `ui`, `label` or `meta`), its worker processes, and `engine/output/replications.parquet` (owner to confirm).
- 2026-11-06, SimPy adapter delay, branch, blocking and time series (AKS-99), found while building the `timeseries` table: "Tables for the `process` domain" names the time-series metrics, their unit (`1`) and the row order, pointing to spec 2 for the sample times (owner to confirm); "Division of labour" adds `engine/output/timeseries.parquet` and says `collect` returns both tables.
- 2026-11-06, M2 close (AKS-101): the warning line says that `weibull` and `empirical` with `values` passed the sampling test at M2 (`tests/model/test_distributions.py`), closing that known gap of the Build guide; `empirical` with `data` still waits for M6.

2026-11-06, version 0.6, M3 closed (AKS-104); the lines below were added after version 0.5, during the M3 build:

- 2026-11-06, experiment manager (AKS-102), found while building `src/lcsim/runs/`: "Run folder and results" says how the manager fills `summary.json` for a process run, which the example left open: each metric adds `n`, the number of replication values its mean is over, and an undefined mean or half-width is `null`; `differences` holds the paired scenario differences, one entry per pair in scenario order with `scenario`, `against` and per-metric `separated`; a scenario's `set` is in SI units; the order of `warnings`; the wording of `fidelity_label`; and the layout for an optimization run (owner to confirm).
- 2026-11-06, local run target (AKS-103), found while building `src/lcsim/runs/targets.py`, `worker.py`, `manifest.py`, `states.py`, `ids.py`, `limits.py` and `lock.py`: "Run folder and results" adds how the `local` target runs a run: the checks made before a run exists, the `run_id` characters, `model.json` as the file's bytes, which process runs which method, the manifest's values (`fraction` as the progress, null `project_id`, `client` `script`), cancel, E190, how E191 knows a worker is gone (a lock on `worker.lock`), how E192 measures time and memory, and the manager's own files; the job states add `queued` to `failed` for E191 only; `summary.json` `warnings` start with the load-time warnings W200 to W202; "Run targets" defines what `python -m lcsim.runs.worker` reads, prints and returns (all owner to confirm).
- 2026-11-06, review of PR #24 (AKS-103): "How the `local` target runs a run" says that a cancel arriving while `collect` runs still ends the run `cancelled` without results, that the worker is watched until its process ends rather than until its pipe closes, and that a terminated worker's own processes are ended with it where `/proc` finds them, and that a worker still running 2 s after it is terminated is killed; the 5 s cancel grace counts from the first cancel; and a worker that cannot be started is E190 (owner to confirm).
- 2026-11-06, identical runs (AKS-104), found while writing `tests/runs/test_repeat.py` and `tests/runs/test_cross_process.py`: "Identical runs" says how tables are compared (as tables, not file bytes; floats to the last bit; a NaN cell equal to a NaN cell in the same place, since pyarrow's `Table.equals` treats NaN as unequal to itself) and that results do not depend on `workers` or on the process that runs a replication (owner to confirm); the acceptance table names the evidence for the two M3 reproducibility rows.

2026-11-07, version 0.7, M4 closed (AKS-107); the lines below were added after version 0.6, during the M4 build:

- 2026-11-07, `queue`, `batch` and `unbatch` blocks (AKS-105), found while building them in `src/lcsim/engines/process/blocks.py`: "Tables for the `process` domain" adds `<queue>.queue_length` to the `timeseries` metrics, in component order (owner to confirm).
  The W201 propagation of "Validation" (a batch divides by `size`, an unbatch multiplies by the size of what it receives, a discarding `queue` and a source feeding a `queue` or a server with `queue_capacity` stop the rate) is unchanged: with the blocks running, deterministic models in `tests/engines/process/test_flow_rates.py` pass exactly the rates it computes, and a loss point lets less through than it is offered.
- 2026-11-07, `store` block (AKS-106), found while building it in `src/lcsim/engines/process/blocks.py`: "Random streams" says a store draws each `lead_time` from its own stream when it places the order, and "Tables for the `process` domain" adds `<store>.stock` to the `timeseries` metrics, in component order (owner to confirm).
  The W201 rule of "Validation" (a store stops the rate, so every server downstream is skipped) is unchanged: `tests/engines/process/test_flow_rates.py` now runs a model where the source's rate would load the server below a store at 1.5, while the store's orders let through one item per lead time and the server keeps up.
- 2026-11-07, `resource_pool`, `schedule` and `failure` blocks (AKS-107), found while building them in `src/lcsim/engines/process/blocks.py`: "Random streams" says when a `failure` block draws (its first `time_to_failure` at time 0, a `time_to_repair` at each failure, the next `time_to_failure` at each repair) and that a `schedule` and a `resource_pool` draw nothing; "Tables for the `process` domain" adds `<pool>.utilization` to the `timeseries` metrics, in component order (owner to confirm).
  E124, E125 and the W201 rule of "Validation" (a schedule or failure stops the rate at the server whose capacity it changes, and a schedule on a pool at every server of that pool, none of them checked) are unchanged: `tests/engines/process/test_flow_rates.py` now runs a scheduled server whose nominal load is 2/3 but which passes 17 of 20 items, and a pooled server on a scheduled pool feeding a server with a failure.

2026-11-07, version 0.8, M5 closed (AKS-109); the lines below were added after version 0.7, during the M5 build:

- 2026-11-07, HiGHS adapter (AKS-108), found while building `src/lcsim/engines/optimize/` and replacing the optimization stand-in: "Top-level keys" and "Engine contract" say that from M5 both Phase 1 domains are checked against the discovered adapters, that the stand-in is gone, and that the product's optimization adapter is `highs` with the product version; "Validation issues" adds E175 for a coefficient that names no variable (the M1 leftover; spec 1 had no code), and "Validation" lists it among the meaning-pass codes; "Engine adapter interface" makes `translate`'s `experiment_id` `None` for an optimization model, which has no experiments, and gives the optimization adapter's `Capabilities`; "Division of labour" describes the optimization adapter's `engine/input.json`, `engine/output/solution.json` and cancel; "How the `local` target runs a run" says that an optimization model is started without an experiment id, that a missing or unwanted id is refused before a run exists, and that its manifest has `null` `experiment_id` and `seed`, no `scenario_ids` and no `tables/` (all owner to confirm).
- 2026-11-07, search validation (AKS-109; M1 leftover), found while building the search: "Experiments" and the E171 row of "Validation issues" add two cases: a parameter named twice in `search.variables` (at the repeat; the search varies each parameter once), and a `search` in an experiment that lists scenarios (at `scenarios`; a search runs its own candidates, and spec 2's result has one set of metrics per candidate).
  Both owner to confirm.
- 2026-11-07, simulation-based search (AKS-109), found while building `src/lcsim/runs/search.py` and running it through the manager and the local target: the warning line says scenarios run from M3 and objectives and constraints from M5; "Experiments" replaces "Proposed; verified at M5" with what was verified (a search run has the states, `run_id`, manifest and time limit of any run); "Random streams" says the search takes one draw from `<seed>:0:optimizer`; "Run folder and results" adds the manifest's `optimizer` (`{name, version}`: the search method and the Optuna version, which a repeat needs, research note decision 8) and says that a search run's `summary.json` and `tables/` are the best candidate's confirmation with `search`; "Division of labour" names the evaluation subfolders `search-<n>` and `confirm-<n>`; "How the `local` target runs a run" adds how a search runs there (all owner to confirm).

2026-11-07, version 0.9, M6 closed (AKS-114); the lines below were added after version 0.8, during the M6 build:

- 2026-11-07, service skeleton (AKS-110), found while building `src/lcsim/service/`: "Validation issues" adds the service codes E182 to E187 (token, hardening, malformed request, not found, project folder, internal failure), which spec 3 "Status codes and errors" puts in `error.code` and which had no spec 1 code; "Engine adapter interface" adds a one-sentence `description` to a component type's description, which `GET /v1/schema/components/{type}` serves and spec 3 names (owner to confirm).
- 2026-11-07, model endpoints (AKS-111), found while building the model edits of spec 3: the E186 row adds a project whose `model.json` is not JSON, or fails the schema pass when edits are sent (the file was changed outside the service), and the E180 row points to spec 3 "Model edits" for its cases (owner to confirm).
- 2026-11-07, review of PR #35 (AKS-111): the E186 row adds a `model.json` holding a number JSON cannot hold (`NaN`, `Infinity`, or `1e400`, which reads as an infinity) (owner to confirm).
- 2026-11-07, review of PR #35 (AKS-111), third round: the E186 row adds a `model.json` holding text that is not valid Unicode, which cannot be written back either (owner to confirm).
- 2026-11-07, run endpoints (AKS-112), found while building `src/lcsim/service/runs.py`, `src/lcsim/runs/queue.py` and `src/lcsim/runs/index.py`: "Validation issues" adds E188 for an action the run's state does not allow (spec 3's 409 for runs had no code); "Manifest values" says the service sets `project_id` and `client`, and that a request's `target` overrides `run.target` (E172 at `/target` when it is not `local`); "Run folder and results" says a service that stops with unfinished runs marks them E191 itself, that runs are recovered on start and when an opened project is first used, that a folder whose manifest cannot be read is not a run (`recover_interrupted` raised on one, so a service with such a folder in a project could not start), and that an exception in the process driving a running run fails it with E190 instead of leaving it `running` (owner to confirm).
- 2026-11-07, review of PR #36 (AKS-112): "Run folder and results" says a manifest is read by the service's strict reader, so one holding `NaN`, an infinity (`1e999`) or a lone surrogate is not a run (it made the run endpoints answer 500) (owner to confirm).
- 2026-11-07, review of PR #36 (AKS-112), third finding on numbers read from disk: "Run folder and results" gives the kinds and ranges a manifest's fields must have to be a run (`fraction` 0 to 1, `seed` `null` or 0 to 2⁶³ − 1, the timestamps and ids text or `null`) (owner to confirm).
- 2026-11-07, CI on PR #36 (AKS-112): "How the `local` target runs a run" adds the finishing order: tables and summary, the final manifest, `worker.lock` removed, and only then, with the run's queue place free, the final state made visible by the service (a test saw `done` with the lock still present) (owner to confirm).
- 2026-11-07, data import (AKS-113), found while building `src/lcsim/model/data.py`, `data_files.py`, `fit.py`, `src/lcsim/runs/snapshots.py` and the data endpoints of spec 3: "Run folder and results" and "Distributions" disagreed on `data_files` (`{file, sha256}` against file, column and SHA-256 per reference); both now say one entry per reference, `{component, setting, file, column, sha256}`.
  "Distributions" says how a `data` column is read (types and declared units in the column index, empty cells, the bytes hashed at run creation, values converted to seconds), the snapshot's columns, that only a run made by a run target reads columns, and that E162 also covers a column that does not hold numbers or has no unit for a time; the sampling test names the copied column; the warning line says `empirical` with `data` passed it.
  "Validation issues" adds E189 for a data file that cannot be imported or a column that cannot be fitted (owner to confirm).
- 2026-11-07, review of PR #37 (AKS-113): "Distributions" says the column index records a `number` column's `largest` absolute value, and that E162 covers a column with a value that is not a finite number of seconds in its unit, checked as inline quantities are (E141), by validation on `largest` and by a run on the values it copies (`1e308` minutes passed validation and failed only when the engine input was written) (owner to confirm).

2026-11-08, version 1.0, M7 closed (AKS-116); the lines below were added after version 0.9, during the M7 build:

- 2026-11-08, MCP server (AKS-115), found while building `src/lcsim/mcp/`: "Validation issues" adds E193, raised by the MCP server when the engine service cannot be started, does not answer, or sends an answer the strict reader refuses; the MCP server has no other code of its own, and an input problem in a tool call reuses E184 with `path` at the input (spec 4) (owner to confirm).
- 2026-11-08, MCP run limit (AKS-134), found while building the write and run tools of `src/lcsim/mcp/`: "Validation issues" adds E194, raised by the MCP server when a project already has two unfinished runs it started (spec 4 "Limits"), and the sentence on run and service codes names it beside E193 (owner to confirm).

2026-11-08, version 1.1, M8 closed (AKS-135); the lines below were added after version 1.0, during the M8 build:

- 2026-11-08, findings in the run summary and user-adjustable thresholds (AKS-135), found while building `src/lcsim/service/finding_settings.py`: "Validation issues" adds W220, a finding threshold in `settings.json` that cannot be used (spec 3 "Service rules"), whose default is then used; the sentence on run and service codes says a service code's `path` points into the request or, for W220, into `settings.json`.
  A warning, not an error, since nothing is refused but the value: the summary is still answered (owner to confirm).

2026-11-08, version 1.2, M9 closed (AKS-121); the lines below were added after version 1.1, during the M9 build:

- 2026-11-08, settings endpoint (AKS-119): "Validation issues" says `GET /v1/settings` also lists W220 issues (spec 3 "Endpoints").
  A `PUT /v1/settings` value that cannot be used is refused as E184 at its place in the request, since the request is malformed; W220 stays the code for a value read from the file.
  Owner to confirm.

2026-11-09, version 1.3, M10 closed (AKS-125); the lines below were added after version 1.2, during the M10 build:

- 2026-11-09, template packages (AKS-122): "Validation issues" adds E195, a template package that cannot be used (spec 4 "Template package"), raised by the template loader, with a `path` into the package; the sentence on who raises the codes that validation fixtures do not test names it.
  "Top-level keys" says `meta.template` is the id of the template a project was created from, set by `POST /v1/projects`.
  Owner to confirm.
- 2026-11-09, indexed optimization layout (AKS-123), for the transport plan template: "Model file", "Top-level keys" and the new paragraph "Indexed optimization" add `sets`, `tables`, a variable's `over`, a constraint's `for` and `terms` in a constraint or the objective (with `linear` then optional) and the `{"$table": ...}` reference; "Versioning" makes this reader 0.2, a minor and additive change with no migration, a 0.2 key in a 0.1 file E100, and a new project 0.2; "Identifiers" covers set and table ids and set members; "Validation issues" adds E176, E177 and E178, extends E175 to terms and E100 to the 0.2 keys and to a constraint or objective with neither `linear` nor `terms`; "Validation" lists E174 to E178 among the meaning-pass codes; the acceptance row for migrations names the 0.2 evidence.
  Owner to confirm.
- 2026-11-09, review of PR #53 (AKS-123): the E123 row adds a term's coefficient that, summed with the other coefficients of the same expanded variable, is too large for a float (loading raised an exception).
  Owner to confirm.
- 2026-11-09, review of PR #53 (AKS-123): "too large for a float" in the E123 row also covers a sum of floats that overflows to infinity, which raises no error in Python and is checked to be finite.
  Owner to confirm.

2026-11-09, version 1.4, M11 closed (AKS-127); the lines below were added after version 1.3, during the M11 build:

- 2026-11-09, owner decision A1 (AKS-81, part of AKS-127): the warning line and "Run targets" say the `remote` target is built in Phase 2 and the `cluster` target in Phase 4, not at M11; the contract stays as written, and E172 refuses both until each is built.
  The research item "M11 · Cluster submission" is split into "Phase 2 · Remote submission" (SSH) and "Phase 4 · Cluster submission" (Slurm); the acceptance row for remote and cluster is tagged Phase 2 (remote) and Phase 4 (cluster), its text unchanged.
- 2026-11-09, owner decision B5 (AKS-78; part of AKS-127): the W220 row adds the idle timeout `idle_timeout_minutes` in `settings.json` (spec 3 "Lifetime"), a value that is not a whole number from 1 to 10,080, listed by `GET /v1/settings`; the summary still lists only the thresholds' W220 issues.
  Owner to confirm.
- 2026-11-09, M11 closed (AKS-127): no further change to spec 1 at the close.
  Version 1.4.
- 2026-11-14, the package renamed (#70, owner decision C8): the Python package is `ithax`, so the entry-point group is `ithax.engines`, the product's adapters are `ithax.engines.process.adapter:ProcessAdapter` and `ithax.engines.optimize.adapter:HighsAdapter`, and the worker is `python -m ithax.runs.worker`; the old group `lcsim.engines` is not read, since no release used it.
  The distribution, command and folder names follow in the next change.
- 2026-11-14, real version numbers (#78): "Engine contract" says the product's adapters carry their engine's version (SimPy's, HiGHS's), not the product's, which stays in the manifest's `product_version`; the product's version is `0.1.0.dev0`, the development version of v0.1.0 (owner decision F7).
- 2026-11-14, M12 closed (#100, #99, #135, #70, #78): no further change to this spec at the close.
  Version 1.5.
- 2026-11-14, negative samples (#69; M2-1, M1-9): "Distributions", E160 and W202 say that a `constant` `value` or a `uniform` or `triangular` `min` below zero is E160 (it was clipped to 0 s without an issue), and that W202 warns when a `normal` puts more than 1% of its samples below zero (`mean` < 2.326 × `sd`; it was `mean` < 2 × `sd`, about 2.3%).
- 2026-11-14, W201 under a schedule, a failure and a pool (#73; M4-39, M4-40): "Validation" says a server under a schedule or failure passes its rate on and is checked against its mean available capacity (the scheduled capacity averaged over a period, or over the run when shorter, less each failure's share of down time), and that a pool is checked against its servers' added loads; the W201 row follows.
  Before, such a server stopped the rate and was not checked, and a pool was never checked, so an overloaded system got no warning.
- 2026-11-14, review of PR #159 (#73): "Validation" says a server or pool that no item reaches is not checked, so a zero load against a schedule of zero units is not reported as a growing queue.
- 2026-11-14, zero-time loops (#74; M2-5, M4-14): "Validation issues" adds E196, a run stopped after more than 1,000,000 events at one instant of a replication without time passing; "Engine adapter interface" says an adapter raises `RunIssue` with a spec 1 issue when the model makes the run impossible, and the run fails with that issue instead of E190.
- 2026-11-14, fresh random numbers for confirmation (#79; owner decision 2026-11-07, item 6): "Random streams", the `replications` table's `replication` column and the adapter contract say that a search's confirmation numbers its replications from `search.replications` through the experiment's `first_replication`, which is never in the file.
- 2026-11-14, crossed variable bounds (#81): the E123 row adds an `optimization` variable whose `lower` is above its `upper`, reported at its `lower`; such a model was answered `infeasible`.
- 2026-11-14, a failure on a server of capacity above 1 (#84; D13, M4-34): "Validation issues" adds W203, and the meaning-pass and summary warning ranges read W200 to W203.
- 2026-11-14, nothing to decide (#80; owner decision 2026-11-07, item 14; D2): "Validation issues" adds E179, an `optimization` model with no variables or a constraint with an empty `linear` and no `terms`; such a model was answered `optimal` at 0.
  A new optimization project still starts empty and shows E179.
- 2026-11-14, rate units (#77; M1-7): format 0.3.
  "Quantities" adds the rate units `1/s`, `1/min`, `1/h` and `1/d` for a constraint on a rate, and a rate unit where a time is expected is E140; "Metric names" lets a rate constraint take `"30 1/h"` as well as a plain number of items per second; "Versioning" makes this reader 0.3, a minor and additive change with no migration, a rate unit in an older file E100, and a new project 0.3; the E100 row follows.
- 2026-11-14, review of PR #165 (#77): "Quantities" says the SI value is the exact product of the written number and the unit's size, so `"1e309 1/h"` is read as about 2.8e305 per second, not E141.
- 2026-11-14, the coffee shop measures 200 h (#86, D9): the minimal example's `base` experiment has `length` 210 h, since `length` includes the 10 h warm-up, and the `summary.json` example's fidelity label reads 210 h.
- 2026-11-14, alternate optima (#176, owner option B): "Validation issues" adds W211, a run warning that the plan shown is one of several that reach the same objective; it is listed among the `warnings` of an optimization `summary.json`, so no field is added.
- 2026-11-14, M13 closed (#69, #72, #73, #74, #75, #76, #77, #79, #80, #81, #84, #85, #86, #132, #176 and the two hints of #83): no further change to this spec at the close.
  Version 1.6.
- 2026-11-15, a process model with no blocks (#95; owner decision #188, option A): "Validation issues" adds W204, and the meaning-pass and summary warning ranges read W200 to W204.
  W204 is not in the run response; carrying warnings there is deferred to #191 (Phase 3).
- 2026-11-15, every error at once (#92, Reviewer B finding 3): "Validation" says the checks of single values (E151, E123, E160, W202) also run on the components that convert when others cannot, each at its place in the file; the checks across the model still wait for a model that loads.
- 2026-11-15, review of PR #200 (#97): the E188 row adds removing a project that has a run queued or running.
- 2026-11-15, the open source licences page (#89; owner decisions B4, C7 and F4): "Engine adapter interface" adds `Capabilities.distribution`, the Python distribution that provides the engine (default empty), `simpy` and `highspy` for the product's adapters, so the licences page names each engine's authors.
  Owner to confirm.
- 2026-11-16, the Phase 1 review (#101; the owner approved the checklist `docs/research/phase-1-review.md` on 2026-11-16): the version line drops "owner to confirm" (2026-11-09 B2); the engine licence rule says AGPL-3.0-only (B4, C7) and states F4, that separate engine processes make GPL-2.0-only engines usable and engine code is never copied or linked, and drops "Proposed default, owner to confirm"; "Versioning" says format 0.x changes only additively (F7) and its behaviour as built is current, not frozen (E1); `search.objective` says several objectives come in Phase 2 additively (B1; 2026-11-09 B7 item 2); the E190 row says a solve stopped with a good solution becomes a `feasible` status with its gap in Phase 2 (E1, M5-1, M5-10).
  Version 1.7.
- 2026-12-03, JSON nesting limit (#290, judge decision; M17, #247): "Validation" names the limit, 64 levels, counted with the top-level value as level 1; deeper nesting is E100 with a hint naming the limit, where it was whatever the JSON reader allowed (about 1,000 levels).
  The same limit bounds a model however it arrives (a file, a `PUT` body, a stored `model.json`, the model an edit batch would leave, which is E180 at `/edits` as spec 3 says for a result that is not admitted) and the body of `POST .../model/edits`; any other JSON the product reads or writes (a response envelope, an engine input, a manifest) may wrap a model in up to 8 more levels, 72 in all (`ithax.strict_json.MAX_DEPTH` and `MAX_JSON_DEPTH`; review of PR #302).
- 2026-12-04, owner decision #307 (spec 6 research, #121): "Engine licence rule" defines a separate process as the engine's own program or a separately licensed driver, with a check of the driver's form.
  The check lands with the first driver; that session applies it to the #291 SCIP worker and the planned OpenSim worker (`docs/decisions/2026-12-04-physics-library-imports.md`).
- 2026-12-04, set aliases, a term's `index` and bounds per member (#258, M10-30, M10-31; M20): "Top-level keys" and "Indexed optimization" add them as format 0.4; "Versioning" makes the reader 0.4; the E176 and E178 rows add their cases.
  Version 1.8.
- 2026-12-04, overlapping shifts (#256; M4-29, M19): "Validation issues" adds E198 (from M19's range, E198, E199 and E500 to E519, which the orchestrator gave the parallel milestones on 2026-12-04), two shifts of one schedule that overlap, where they added up (spec 2 "Schedule").
  A file with overlapping shifts that loaded before now has this error; the M19 row of the build guide asks for it, and no file of the compatibility corpus has one.
  Version 1.9.
- 2026-12-04, nonlinear expressions and a default engine per domain (#348, B1; M20): "Nonlinear expressions" adds `expression` to the objective and constraints (format 0.5, the next minor after #371's 0.4) and E520; "Versioning" makes the reader 0.5; "Top-level keys" lets a domain's default adapter run a model when several are installed and `run.engine` names none.
  Version 1.10.
- 2026-12-04, solver settings (#347, E1 M5-1 and M5-10; M20): "Top-level keys" adds `solver` with `time_limit` and `mip_gap` (format 0.7); "Versioning" and E123 name them.
  Version 1.14.
- 2026-12-04, E197 and the E500 to E599 blocks (#259, M20; the orchestrating session's allocation for M18 to M20): "Validation issues" adds E197, a whole number a float cannot hold exactly in an `optimization` model, and reserves E500 to E599 and W500 to W599 in blocks per milestone.
  Version 1.11.
- 2026-12-04, a store's queue (#255; M4-20, M19): "Tables for the `process` domain" adds `<store>.queue_length` to the `timeseries` metrics, after the store's `stock`.
  A metric name is not a key, so the format minor is unchanged (`docs/decisions/2026-12-04-new-metric-names-keep-the-format-minor.md`).
  Version 1.12.
- 2026-12-04, M18 (#108; judge decision on #300, `docs/decisions/2026-12-03-ranking-and-selection-rule.md`, condition 1): format 0.6 adds the optional `search.indifference_zone` ("Experiments", its E170 cases, "Versioning": the reader is 0.6, the key below 0.6 is E100 with a hint, a new project is written at 0.6).
  Files at 0.0 to 0.5 load as before (`tests/compat`).
  The judge's record named format 0.4; M20's #258 and #348 took 0.4 and 0.5 first, so this takes 0.6 (`docs/decisions/2026-12-04-indifference-zone-format-minor.md`).
  Version 1.13.
- 2026-12-04, arrival rates (#352; D10; judge decision on #359, `docs/decisions/2026-12-04-m19-format-shapes.md`): format 0.8 (the orchestrator's fixed merge queue of 2026-12-04; 0.6 and 0.7 go to #367 and #375).
  "Versioning" makes this reader 0.8 and adds E100 for a setting of a newer minor; "Quantities" allows rate units in an `arrival_rate` piece's `rate`; E198 covers overlapping pieces, and "Validation issues" adds W500, a source whose rates are all zero.
  A setting given with one it excludes (`interarrival` or `first_arrival` with `arrival_rate`) and a parameter as a piece's `rate` are E123.
  Version 1.15.
- 2026-12-04, several objectives (#349, B1; M20): "Top-level keys" adds `trade_off` (format 0.9, the merge queue's number) and "Validation issues" E521, including coefficients that sum beyond a float.
  Version 1.16.
- 2026-12-04, features an engine supports (review of PR #381; M20): "Validation issues" adds E523, which an optimization adapter raises for a feature it does not solve; "Nonlinear expressions" says HiGHS refuses an `expression` with it, in place of E300.
  Version 1.17.
- 2026-12-04, M18 (#254; M5-21): a `search` in an experiment that lists scenarios runs within each scenario (spec 2); E171's case for it is retired, not reused ("Experiments", "Validation issues").
  A file that was E171 for it now loads (`tests/compat/test_widened.py`).
  Version 1.18.
- 2026-12-04, M18 (#253; judge decision on #364, `docs/decisions/2026-12-04-sketch-fidelity.md`): `sketch` is offered for `process` models (E173 reads the adapter's `Capabilities.fidelities`); "Run folder and results" gives a sketch's label with the replications it ran and `summary.json`'s `replications_requested`; `manifest.json` gains `fidelity`.
  No format change.
  Version 1.19.
- 2026-12-04, a Pareto search (#350, B1; M20): "Experiments" adds `search.objectives` (format 0.10, the merge queue's number) and E522; "Versioning" makes the reader 0.10 and says a minor compares as a number.
  Version 1.20 (the merge queue's number).
- 2026-12-04, reneging (#353; D11; judge decision on #359): format 0.11 (the orchestrator's fixed merge queue of 2026-12-04).
  "Versioning" makes this reader 0.11, whose addition is `patience` on a server and a queue; "Random streams" says when a patience is drawn; `<server|queue>.reneged` is a rate ("Metric names").
  Version 1.21.
- 2026-12-04, assembly (#354; D11; judge decision on #359): format 0.12 (the orchestrator's fixed merge queue of 2026-12-04).
  "Components and ports" gives an `assemble` one input port per key of `parts`; "Versioning" makes this reader 0.12, whose addition is that type.
  An empty `parts` or a part named `out` is E123, a part name that is not an identifier E111.
  An edit that brings in a key, component type or setting of a later minor raises the file to the lowest minor that has it (review of PR #387).
  Version 1.22.
- 2026-12-04, failure per unit and preventive replacement (#357; D13, #239; judge decision on #359): format 0.13 (the orchestrator's fixed merge queue of 2026-12-04).
  "Versioning" names the two settings, and the W203 row says it is silent for a failure with `per_unit`.
  W201 counts both, and a `data` `duration` is snapshotted as `<component>.preventive.duration.parquet` (review of PR #388).
  Version 1.23.
- 2026-12-04, partial availability (#356; D11; judge decision on #359): format 0.14 (the orchestrator's fixed merge queue of 2026-12-04).
  "Versioning" makes this reader 0.14, whose addition is a failure's `speed`; a `speed` outside [0, 1) is E123; W201 counts a slowed unit at its speed.
  Version 1.24.
- 2026-12-05, a store's policy (#355; D11, M4-15): format 0.15 (the orchestrator's numbers).
  "Versioning" makes this reader 0.15, whose additions are a store's `review_period`, `order_up_to` and `multiples`; `reorder_point` and `order_quantity` are required unless `order_up_to` takes their place (E122 says so); "Validation issues" adds E500, E501 and E502, a reachable stock beyond the floats (review of PR #398) (`docs/decisions/2026-12-05-a-store-s-policy-follows-its-settings.md`).
  Version 1.25.
- 2026-12-05, item attributes (#358; C5, D11): format 0.16 (the orchestrator's numbers).
  "Versioning" makes this reader 0.16, whose additions are a source's `attributes`, a branch's `attribute` and `matches` and `priority_attribute`; "Validation issues" adds W501, makes E123 cover a plain number beyond the floats and E162 a column whose unit does not fit the setting's dimension (reviews of PR #402) (`docs/decisions/2026-12-05-item-attributes.md`).
  Version 1.26.
- 2026-12-05, a default `record_interval` that rounded to 0 s (#394; M19 stabilisation, #408): "Experiments" says the default `length` / 200 is at least the smallest positive float when `length` is above 0 s, so a very short run without `record_interval` gets no E170.
  No format change.
  Version 1.27.
- 2026-12-05, pymoo's NSGA-II (#401, owner decision #233; M20): `manifest.json`'s `optimizer` may name `pymoo` with its version, for a sampled search with several objectives (spec 2).
  Version 1.28.
- 2026-12-06, the command-line worker reports a run-time issue (#432; M22): "Run targets" says `python -m ithax.runs.worker` prints a `RunIssue` as an `issue` line and exits with status 4.
  Version 1.30.
- 2026-12-06, the remote target's research (#431; M22): "Research before building" says the Phase 2 remote submission item is done, with the research note and the decision record that chose the system's OpenSSH client over an SSH library.
  Version 1.31.
- 2026-12-06, the remote host's side (#433; M22): "Run targets" describes `python -m ithax.runs.remote_host` and its commands `check`, `run`, `send` and `remove`.
  Version 1.32.
- 2026-12-06, the stepped domains (#437; spec 5, owner decision #234 items 1 and 4; M23): format 0.17 (the orchestrating session's number).
  "Top-level keys" adds the domains `system_dynamics` and `agent` and `time_unit`; "Experiments" adds `time_step`, spec 5's exact step checks (E401, E407) and default `record_interval`, and says which keys a domain does not allow; "Versioning" makes this reader 0.17.
  "Validation issues" widens E100 (a key inside an experiment its domain does not allow, and the new domains in an older minor) and E170 (a `time_step` not above 0 s), and points to spec 5 for E400 to E449.
  Version 1.33.
- 2026-12-06, a SIGINT to a worker (#459; M22): "How the `local` target runs a run" says the worker starts with SIGINT held and takes it with the default action, so it ends by the signal.
  Version 1.34.
- 2026-12-06, the method in the label (#440; spec 5 "New engine adapters", owner decision #234 item 5; M23): "Run folder and results" says how a stepped run's `fidelity_label` reads, with the adapter's optional `Results.method`, and that W210 runs on `process` runs only.
  Version 1.35.
- 2026-12-06, a parameter's unit (#437; spec 5 "Parameters", owner decision #234 item 2; M23): format 0.17.
  "Parameters" adds a `quantity` parameter's optional `unit`, any unit of "Quantities", so a rate can be a parameter; E152 covers a unit of the wrong dimension, E123 a word that is not a unit or a `unit` on another type; a `unit` in a file of an older minor is E100.
  Spec 5's physical units come with the domains that take them (M25; `docs/decisions/2026-12-06-parameter-units.md`).
  Version 1.36.
- 2026-12-06, system dynamics types (#438; spec 5 "System dynamics"; M23): no format change beyond 0.17, whose `domain` gate covers the new types.
  "Validation issues" widens E112 to `time` and the expression function names in `system_dynamics`; E124 covers a flow's `from` or `to` that names no stock, and E123 an expression that is not text; E403 to E405 are spec 5's.
  Version 1.37.
- 2026-12-06, a CSV's encoding and delimiter (#260; M21): "Distributions" says a run reads a CSV in the encoding and at the delimiter the column index records, UTF-8 and a comma for an entry that records none, and that one outside spec 3's lists is E189 at `column`, never read with another; "Run folder and results" adds `encoding` and `delimiter` to each `data_files` entry, `null` for an Excel file and absent from a manifest written before; the E189 row follows.
  An additive change; no format change.
  Version 1.38.
- 2026-12-06, a unit changed without importing again (#261; M21): "Run folder and results" adds `unit` to each `data_files` entry, the declared unit the column was read with (`null` for plain numbers), since the same bytes can be read in another unit after a change (spec 3 `PATCH .../data/{file}`); absent from a manifest written before, including one from #260 that records the encoding and delimiter.
  An additive change; no format change.
  Version 1.39.
- 2026-12-06, a workbook's worksheet (#260; M21): "Run folder and results" adds `sheet` to each `data_files` entry, the worksheet an Excel file was read from (`null` for a CSV, absent from a manifest written before, including one that records the encoding, delimiter and unit), and "Distributions" says a run reads the worksheet the index records (E162 at `column` for one the workbook lacks, whose hint is to import the file again).
  An additive change; no format change.
  Version 1.40.
- 2026-12-06, the remote target (#433; M22): "Run targets" says `remote` is built and `cluster` still refused; "Run folder and results" adds "How the `remote` target runs a run" (the check before a run and its E172 cases, the `ssh` options, the transfers, the manifest's `target` and `host`, cancel, limits and failures); the acceptance row for the remote target names `tests/runs/test_remote_sshd.py`.
  Review of #481 (2026-12-14): a failed check of a target the request chose is E172 at `/target`; `workers` is at most 1,024; a progress fraction outside 0 to 1 is left out; what is set up after `ssh` starts is owned with it; a stop during a removal cuts it to 5 s; each `ssh` leads its own process group, which a stop kills whole; the stop bound counts the removal's kill and readers (five kill graces).
  Version 1.41.
- 2026-12-14, chain files (#443; spec 5 "Combining engines", owner decision #235; M23): format 0.18, the next minor after 0.17.
  "Top-level keys" adds the domain `chain` and its keys `models` and `links`, whose rules are spec 5's, and a link's `unit`; E100 covers `domain: "chain"` in an older file; E421 and E422 are spec 5's codes, and E152 covers a link whose metric does not fit its parameter (`docs/decisions/2026-12-06-chain-files.md`).
  Version 1.42.
  The E152 row in "Validation issues" names the link cases (review of PR #495).
- 2026-12-15, chain runs (#444; spec 5 "Combining engines"; M23): "Run folder and results" adds a member's `chain_inputs` and a chain run's `chain` record to `manifest.json`, a chain run's `error` codes, and that a chain run holds its `worker.lock` as a run does (review of PR #519).
  Version 1.43.
- 2026-12-15, a chain member's cancel (#444; M23, review of PR #525): the E188 row adds cancelling a chain's member, which is refused naming its chain run.
  Version 1.44.
- 2026-12-15, an empty chain (#445; M23, review of PR #529): W204 covers a `chain` with no `models`, as a new chain project starts; the Canvas sentence holds for a process model, since the interface does not open a chain.
  Version 1.45.
- 2026-12-17, stale sentences on the run targets (replan, spec drift; no behaviour changes): the warning says the `remote` target runs from M22; "Run targets" says `local` and `remote` run and `cluster` is refused with E172 until Phase 4, in place of "At M3 only `local` can run" beside its replacement, and the `remote` cell of its table describes `remote_host run` and the archive over SSH, as built; "Before a run exists" and "Manifest values" say which targets are E172, where they said any target other than `local`.
  Version 1.46.
- 2026-12-17, bounds on what an input costs (the code review of 2026-12-17; `docs/decisions/2026-12-17-input-bounds-and-decode-worker.md`; planned for M23h; in place for a Parquet data file since M21, #539, and nothing else built yet): "Division of labour" runs `translate` and `collect` in a child process of the service, under the run's limits; "Run folder and results" says a run folder may be outside input and that a Parquet file's footer is checked against the layout and the read limits before a row is decoded; a `data` column is decoded in spec 3's decode worker, with E189 when the decoder is stopped; the E189 row and the run-target table say so; one acceptance row.
  Version 1.47.
- 2026-12-17, the Canvas for every domain (#538; `docs/decisions/2026-12-17-canvas-notations.md`): "Components and ports" lists the `ui` keys the Canvas writes, for clients that place what they add (informative; no key is checked and the format version does not change), and says `set_ui` replaces `ui` whole; "Engine contract" makes one component type name in two installed adapters a load error of the registry, from M23a.
  Version 1.48.
- 2026-12-17, a run's length in its summary (#111, M21; review of PR #635): "Run folder and results" adds `length` and `warmup`, in seconds, to a run's `summary.json`, after `confidence`, so the Experiment screen's estimate is taken only from a run of the same length and warm-up.
  Version 1.49.
- 2026-12-17, a search's plan (#111, M21; review of PR #635): "Run targets" says a search's progress is weighed against `planned_replications`, the plan the Experiment screen shows (`docs/decisions/2026-12-17-the-run-count-is-the-plan.md`).
  Version 1.49.
- 2026-12-24, thousands separators in counts (#748, M23h): "Validation issues" says that a count in a text people read has them; some messages said "1048576 records".
  Version 1.50.
- 2026-12-24, a decided limit (#578, M23h; `docs/decisions/2026-12-24-the-size-of-a-models-issues.md`): "Validation" no longer calls the limit on the text of a model's issues proposed.
  Version 1.50.
- 2026-12-24, the time of a run's replications (#739, M23h; `docs/decisions/2026-12-24-a-run-s-start-is-timed-apart.md`): "Engine contract" says that an adapter reports 0 when the first replication starts and 1 when the last ends; `manifest.json` gains the optional `replicating`, and "Identical runs" lets it differ.
  Version 1.50.
- 2026-12-24, stale sentences (#577, M23h; the plan review of 2026-12-17, "Spec fixes"; no behaviour changes): "Validation" says the model layer holds a type catalogue for each domain; the engine licence rule names decision records; "Detailed specification" says the owner accepted the two fresh example files; "Metric names" no longer defers item attributes and priority (built at M19), nor do E190 and W203 the `feasible` status (M20) and `per_unit` (M19).
  Version 1.50.
- 2026-12-24, a run that the service cannot start a thread for (#729, M23h; `docs/decisions/2026-12-24-a-run-without-a-thread-fails.md`): "How the `local` target runs a run" says that it fails with E190 from `queued`, a move only E191 made; it stayed `queued` and kept its place in the run queue.
  Version 1.50.
- 2026-12-23, an engine's files are read outside the service process (#565, M23h; `docs/decisions/2026-12-17-input-bounds-and-decode-worker.md`, item 2): for a `local` run that is not a search, "Division of labour" and "How the `local` target runs a run" run `translate`, `run` and `collect` in the run's one worker, under its limits and in its process group, with the summary and the tables; the service pickles to the worker only, and reads its answers as checked JSON; the service never waits on the pipe itself, so the limits and a cancel hold whatever a child does with it; the worker's results wait in `.results` until the service moves them into place, `tables/` before `summary.json` before the final manifest.
  A search and a run on the `remote` target have one driver process each, for every step but `run`; the driver's memory (E192) and its end (E190) are watched while a `run` goes on too, and "How the `remote` target runs a run" says that the memory limit holds for the driver and not on the host.
  Version 1.50.
- 2026-12-23, a service start does not load the engines (#658, M23h; `docs/decisions/2026-12-23-an-engine-is-imported-by-its-run.md`): "Engine contract" says that a product adapter imports its engine where it runs, so an installed engine that does not import is found by its run (E190) and by the installation check, where discovery left it out.
  Version 1.50.
- 2026-12-23, what ends the watching of a run's processes (second review of #686; `docs/decisions/2026-12-23-a-log-line-never-decides-a-run.md`): "How the `remote` target runs a run" says that an error on this side kills and reaps the `ssh` child too; "Files" says that a line `log.txt` cannot take is dropped and counted, and does not end the run.
  Version 1.50.
- 2026-12-23, a process that cannot be read (third review of #686): "Watching and stopping the worker" says that it is looked for again, not taken as ended; "Files" names a chain's and a restart's lines; "Cancel" and "Failures" say when a cancel is too late to hide a failure.
  Version 1.50.
- 2026-12-23, the issues of a key written twice (#570, M23h; review of PR #688; `docs/decisions/2026-12-23-repeated-json-keys.md`): "Validation" names the first 100, within 65,536 characters, and counts the rest; each was named, so a file of 237 KB with one long key gave an answer of 381 MiB.
  Version 1.50.
- 2026-12-24, the size of a model's issues (#702, M23h; `docs/decisions/2026-12-24-the-size-of-a-models-issues.md`): "Validation" bounds the text of all of them together at 1,048,576 characters, in place of the 65,536 for keys written twice, and says which are listed, what the last one says and how a long name is shown; "Validation issues" adds E199 and W205.
  Every issue was listed, so a file of 109 KB with one long name gave an answer of 196 MB.
  Version 1.50.
- 2026-12-24, what a remote host sends is bounded (#561, M23h; `docs/decisions/2026-12-24-no-decoder-in-the-service.md`): "Run targets" gives the limits on an archive's headers, and "How the `remote` target runs a run" those on the results brought back (4 GiB, on disk), a line and the answer to `check`; a member's stated size must be its own in the archive and its path at most 32 names, a cancel and the time limit hold while the results are unpacked, and a start removes what an ended service left of them and goes on when it cannot (reviews of PR #721).
  Version 1.50.
- 2026-12-24, what a stopped remote run leaves on its host (#666, M23h; `docs/decisions/2026-12-24-a-remote-run-s-folder-is-written-down.md`): "Run targets" says that `remote_host run` removes the folder of a run that did not finish, that its status 2 means nothing of the run is there, and that `remove` gives status 1 when something stays; "How the `remote` target runs a run" gains "What a run leaves on the host", and E172 also when a thread that reads `ssh` cannot start (#698, #725).
  Version 1.50.
- 2026-12-24, M23h closed (#748): "Run folder and results" no longer calls a run folder as outside input planned, since its bounds are built; it says that `collect` reads its `engine/` files under the run's limits, without the check of the footer (#770); the acceptance row on a run folder's Parquet files says the same and names its tests.
  Version 1.50.
- 2026-12-25, no plan that breaks its own limits (#787, M23i; `docs/decisions/2026-12-25-a-plan-meets-its-own-limits.md`): "Validation issues" adds E524, and "Manifest values" names it among the issues a run fails with.
  Version 1.51.
- 2026-12-25, a capacity and its shifts (#803, M23i; `docs/decisions/2026-12-25-what-holds-a-station-back.md`): "Validation issues" adds W206, and W201's hint names the setting that holds the block back; its arrivals are averaged over the run when that is shorter than a period, as the capacity already was.
  Version 1.51.
- 2026-12-25, numbers too far apart for a solver (#787, M23i; `docs/decisions/2026-12-25-a-warning-for-numbers-far-apart.md`): "Validation issues" adds W520.
  Version 1.51.
- 2026-12-25, a server's learning curve (#781; spec 5 "People in models" (a), M24; `docs/decisions/2026-12-25-learning-curve-counts-services-started.md`): format 0.19, the next minor after 0.18; "Versioning" makes this reader 0.19, whose addition is a server's `learning_rate`, above 0 and at most 1; the W201 row says how a server that learns is counted.
  Version 1.52.
- 2026-12-25, absenteeism (#782; spec 5 "People in models" (a), M24; `docs/decisions/2026-12-25-absenteeism-is-drawn-per-shift.md`): format 0.20, the next minor after 0.19; "Versioning" makes this reader 0.20, whose addition is a pool's `absenteeism`; the E123 row adds its `shift` beside a schedule; the W201 row takes the mean capacity of such a pool less its absent units.
  Version 1.52.
- 2026-12-25, a component type's name in two domains (#580, M23a): "Engine contract" says that the registry leaves both adapters out, as built, and that two engines of one domain may describe the same types.
  Version 1.53.
- 2026-12-25, a stock that falls below zero (#818, M23a; `docs/decisions/2026-12-25-a-stock-below-zero.md`): format 0.22; "Versioning" names `can_be_negative`; "Run folder and results" adds a scenario's `below_zero`.
  Version 1.53.
- 2026-12-25, an agent step that is long for its rates (#806, M23f; `docs/decisions/2026-12-25-the-step-of-an-agent-model.md`): "Validation issues" adds W207.
  Version 1.54.
- 2026-12-25, a step that is too long (#805, M23f; `docs/decisions/2026-12-25-a-run-at-half-the-step.md`): "Validation issues" adds W212.
  Version 1.54.
- 2026-12-25, a failure's crew and stop (#809, owner decision; `docs/decisions/2026-12-25-the-crew-moves-to-working-machines.md`): format 0.21; "Versioning" names `crew` and `stop_at_failed`; "Validation issues" adds W208; W201 counts the crew and judges `per_unit` under a schedule, and W206 is silent for spare units a crew moves to.
  Version 1.54.
- 2026-12-26, a pulse no step sees (#1024, M23f): "Validation issues", W212 also names a stretch of time no step falls in.
  Version 1.54.
- 2026-12-26, an agent run's step (#1033, M23f): "Validation issues", W212 is also for an `agent` run, from 3%.
  Version 1.54.
- 2026-12-26, which code made a result (#1019, M23f; `docs/decisions/2026-12-26-the-digest-of-the-code.md`): "Run folder and results": `manifest.json` gains `code_sha256`, and so does the line of the remote host's `check`, where another digest is refused as another version is.
  Version 1.54.
- 2026-12-26, a parameter that changes nothing (#887, M23f): "Validation issues" adds W209.
  Version 1.54.
- 2026-12-26, how much a run is (#592, M21a; `docs/decisions/2026-12-26-when-a-model-has-changed-since-a-run.md`): "Run folder and results", the manifest holds `replications`, those each scenario is to have, `null` for a deterministic run.
  Version 1.55.
- 2026-12-26, a derived table (#548, M21a; `docs/decisions/2026-12-17-a-convergence-table-from-the-service.md`; no behaviour changes yet): "Tables for the `process` domain" names `convergence`.
  Version 1.55.
- 2026-12-26, a plan that runs out of time (#814, M21a): "Validation issues", E192 also names a solver's time limit reached with no plan.
  Version 1.55.
- 2026-12-26, a large process run (#813, M21a; `docs/decisions/2026-12-26-tables-written-as-replications-finish.md`): "Division of labour" says that `Results.tables` may stay in files, and that the process adapter writes each replication as it finishes.
  Version 1.55.
- 2026-12-26, a stopped run keeps its finished replications (#813, M21a; `docs/decisions/2026-12-26-a-stopped-run-keeps-what-had-finished.md`, a reading): "Division of labour" adds `collect_finished`, "Run folder and results" the label, `partial` in `summary.json` and in the manifest, and "What a stopped run keeps".
  Version 1.55.
- 2026-12-26, a search's processes (#821, M21a; `docs/decisions/2026-12-26-a-search-runs-in-one-worker.md`): "Where the methods run" and "Search" say that a search on this machine runs in one worker and starts its processes once; "Division of labour" that the agent adapter runs its replications in parallel.
  "Manifest values" adds `at_most` to `replicating`.
  Version 1.55.
- 2026-12-26, live numbers (#116, M21a; `docs/decisions/2026-12-17-live-numbers-from-finished-replications.md`): "Engine adapter interface" says what `Progress.metrics` holds, and "Run targets" that the worker's line carries it.
  Version 1.55.
- 2026-12-26, more metrics (#819, M21a; `docs/decisions/2026-12-26-percentiles-and-unfinished-items.md`): format 0.23; "Versioning" names `wait_target` and `time_target`; "Metric names" and the order of the replications table name `model.wip.start` and `model.wip.end`.
  Version 1.55.
- 2026-12-26, how an estimate narrows (#269, M21a; `docs/decisions/2026-12-17-a-convergence-table-from-the-service.md`): "Tables for the `process` domain" gives the columns of `convergence`, now built.
  Version 1.55.
