# Solution architect

## Verdict
The layering, the run folder and the process isolation are good enough to carry the whole vision. The extension seam is not. An outside engine package can add an engine to an existing domain, but it cannot add a domain, a block or a result type, and installing one can stop existing models from running. The second weak point is composition: there are no sub-models, optimisation models cannot join a chain, and domains cannot feed back into each other. It will break first at M34, whose forecast-to-plan step is impossible in today's chain format, and in M26 and M31 to M33 if each adds another `if domain ==`. **Fix first:** turn #604 into a tested extension contract and move it before M23a's notation registry, not after M26.

## Keep
1. The model file is the single product core. It is plain JSON, strictly read, additively versioned and backed by compatibility tests.
2. Run folders are self-contained and immutable, with a manifest recording versions, seeds and digests. This is the right base for remote, Slurm and published work.
3. `translate`, `run` and `collect` happen in a child process under limits. That boundary will hold for native physics libraries.
4. "Wrap engines, never write a solver", including the refusal to write a co-simulation master.
5. Enforced import layers, and one edit path shared by the interface, MCP and scripts.

## Findings

The out-of-tree test is `/tmp/council/architect/site/acme_ithax` (three adapters in a separate distribution, found through entry points). It is run by `/tmp/council/architect/plug.py run` with `PYTHONPATH=/tmp/council/architect/site`, and over HTTP by `/tmp/council/architect/http.sh`.

| id | sev | finding | evidence | status | fix | size | where |
|---|---|---|---|---|---|---|---|
| ARC-1 | P1 | **"A new engine needs no change to the core" (spec 1) is false for a new domain or a new block.** Discovery accepts the package and `GET /v1/engines` advertises it. The loader then ignores its component types and uses its own constant table. A new domain makes the loader raise, which breaks the rule that no input makes a loader raise. | `model/loading/building.py:431` reads `COMPONENT_TYPES[domain]`. Reproduction: `new domain 'thermal' -> LOADER RAISED KeyError('thermal')`; over HTTP, `PUT .../model` is 500 E187. New block `kiln` is E120, though the schema describes it. `POST /v1/projects` refuses the domain, a fixed `Literal` (`service/projects_store.py:62`). | TRACKED BUT WRONG (#604: scoped to in-tree domains, and too late) | Widen #604's "Done when": an out-of-tree test package adds a domain and a block, then loads, validates, edits, runs and shows in the Outline with no core edit. Until then, reject an adapter with unknown domains or types at discovery. | L (guard: S) | Before M23a step 1; guard now |
| ARC-2 | P1 | **Installing a second engine for a domain stops every existing model of that domain that names no engine, shipped templates included.** The default engine is a constant that covers only `optimization`. | `model/validation/engines.py:18`. Reproduction: with the package installed, unchanged `coffee_shop` and `drug_infusion` both become E102. A package reusing the name `simpy` (`/tmp/council/architect/site2`) removes both engines, so no process model loads. | TRACKED BUT WRONG (`default_for` is in spec 6, Phase 3) | Give every built-in domain a default. Reserve built-in names, so only the outside package is left out. | S | M23a; needed before a second scheduling or physical engine |
| ARC-3 | P1 | **An optimisation model cannot be a member of a chain.** Every member needs an `experiment`, and optimisation models have none. M34 says "a chain passes a forecast to a plan as scalars, one link for each period's value, which is what spec 5's chaining allows". It does not. "Plan, then simulate the plan", the best reason to have both engines in one tool, is also impossible. | `model/loading/chain.py:147`; `/tmp/council/architect/chain_opt.py`: without `experiment`, E100; with it, E422 "it has no experiments". | TRACKED BUT WRONG (M34) | Make `experiment` optional for domains without experiments. Let a link read a solution value (`variables.<id>`, the objective). Add a "plan, then stress-test it" template. | M | A chain milestone before M30 |
| ARC-4 | P1 | **There is no reuse or hierarchy: no sub-model, component library or parameterised copy.** The owner confirmed "grouping and sub-models first in line after Phase 1" (`docs/DECISIONS.md:1115`). No milestone or open issue delivers it. The format is flat, so a hospital with 20 similar wards is 20 hand copies. JaamSim, which is free, has cloned and nested SubModels ([release 2026-01, 24 Feb 2026](https://groups.google.com/g/jaamsim-users/c/sGcEQC-HDXQ)). | `canvas-interactions.md:209`; `canvas-redesign.md:355` says sub-models "still need a place in the model file". No match in `open_issues.txt` or the milestone table. | NEW (a decided item was dropped) | Add `definitions` (components, ports, exposed parameters) and an instance component. Expand to a flat model at load, with stable ids `ward_3.triage`, so engines do not change. A definition file is then a shareable library. | L | Format design with M23a; build after beta, before M25 (Modelica also needs hierarchy) |
| ARC-5 | P1 | **Links between domains carry only means, one way, one scenario.** They pass no distribution, half-width, series or table, so a downstream result looks more certain than it is. AnyLogic's core claim is agents, process and system dynamics in one model ([page](https://www.anylogic.com/use-of-simulation/multimethod-modeling/), opened 2026-12-25). | Spec 5 "Combining engines"; `runs/chain.py` writes `mean` only. Feedback is E421. | Series TRACKED loosely; uncertainty NEW; feedback TRACKED (Phase 3 backlog) | Three steps: (a) links that pass a column by reference to the upstream run's table, as `data` references do; (b) replication-to-replication pairing, so uncertainty flows through; (c) co-simulation through libcosimpy only between FMUs. Say openly that a process model inside a feedback loop is not planned. | M, M, L | (a) and (b) before M34; (c) after M25 |
| ARC-6 | P1 | **The result contract is closed to two table names, so any new result type fails the whole run.** Gantt operations, routes, spectra, convergence and body poses all need a table. | `runs/tables.py:30,44`, `service/run_table.py:53`. Reproduction: the same model with one extra table ends `failed`, "'field' is not a table spec 1 names". | TRACKED BUT WRONG (#606 is in M25a, after M21a, which already adds a `convergence` table) | Split #606. First, a manifest list `artefacts: [{name, kind, path, schema, rows, bytes}]` with adapter-declared tables. Paging and downsampling later. | M | Contract in M21a; paging in M25 |
| ARC-7 | P2 | **There is no escape hatch for logic the blocks lack.** Expressions exist in system dynamics and nonlinear optimisation, not in process blocks, whose nearest item is a future `assign` block (#616, no milestone). A user who meets one missing rule must leave the product. AnyLogic and JaamSim both provide code or expressions. | `model/catalogue.py:87,595` (EXPRESSION used only by the system dynamics types); #616. | #616 TRACKED without a milestone; the rest NEW | First, one safe expression language shared by all domains, for process settings, routing and custom metrics. Second, installed block packages (ARC-1). Python text inside a model file only by owner decision: a shared model would then run code. | M | Expressions after beta, before M29 |
| ARC-8 | P2 | **The desktop package has no way to install an engine.** The launchers ignore user site-packages, and an AppImage is read-only. Plugins therefore work only from a source checkout. M25 (OpenModelica) and Phase 3 (Gmsh, CalculiX) need the same installer. | `packaging/linux/bin/ithax:9-10` sets `PYTHONNOUSERSITE`; spec 6 "Engine installation" is still Proposed. | TRACKED BUT WRONG (Phase 3) | One user-level engines folder with one environment per engine, an "Engines" page, a licence prompt, and a trust statement: an adapter is code that runs in the service. | L | Design before M25, which should be its first user |
| ARC-9 | P2 | **`/v1` is not yet usable as a public contract for scripts.** The product serves no OpenAPI document, most routes declare no response model, and there is no Python client or headless run command. The brief promises researchers scripting access. | `service/app.py:154` (`openapi_url=None`); 6 of about 33 routes name `response_model` by grep. | Typing TRACKED (M28); client and command NEW | Ship a static `openapi.json` per release, a small `ithax-client`, and `ithax run model.json --experiment base --out dir`, which reuses `LocalTarget`. The command also gives CI use and the Slurm job body. | M | M28; the command earlier, it is small |
| ARC-10 | P2 | **Model history stops at undo.** A project keeps one `model.json` and a revision number. Each run stores the file that ran, but no screen compares two runs' models or restores one. The compare-by-id logic already exists for outside edits. | Spec 3 "Project folder"; `service/model_store.py` `_commit` replaces the file. No matching open issue. | NEW | "Compare with this run's model" and "Restore as a new revision" on Results, reusing the review. Add named snapshots. Document the folder as Git-friendly. Do not build live collaboration. | M | M29 |
| ARC-11 | P2 | **The shared stepped result path is slow and copies names per sample.** 42 measures of 30,000 records, a 60 s trajectory at 2 ms, take 6.5 s in statistics and 1.3 s in the table, before the engine runs. The mean uses Python fractions: 100,000 samples take 0.49 s, and `math.fsum` gave the same digits in the one case tried. | `engines/stepped.py` `time_average`, `timeseries_table`; `/tmp/council/architect/scale.py`. | NEW (#605 would move this code unchanged) | In #605, write batches as the engine records, use dictionary-encoded names, and compute statistics in numpy with an error-bounded sum (keep the overflow tests). | S | #605 |
| ARC-12 | P2 | **`Capabilities.hardware` and `parallel_modes` do not affect scheduling.** The queue counts runs, not cores, memory or GPUs. Two memory-heavy or two GPU runs start together. | `runs/queue.py` (`max_concurrent` only); `hardware` is read only by `service/engines.py:140`; `parallel_modes` also at `runs/targets.py:846`, for timing. | NEW (spec 6's estimator refuses one run, it does not schedule) | A resource claim per run (cores, memory, GPU) that the queue admits against. Slurm needs the same claim. | M | With M25; required by P3-2 |
| ARC-13 | P2 | **A long run cannot resume.** A service restart fails it with E191, and a chain fails with it. That is acceptable at 10 minutes, not for overnight studies or CFD. | `runs/targets.py:1069` `recover_interrupted`. | NEW for studies; engine restart files are not mentioned in spec 6's adapter contract | Studies first: finished evaluations are already separate folders, so continue from them as a new run. Later, an optional adapter `restart` capability. Detached runs with re-attach belong to Slurm (#128). | M | M26 for studies; Phase 3 for engines |
| ARC-14 | P2 | **Data by reference covers one case.** Only an `empirical` distribution column can point at a file. Indexed tables live inline in `model.json`, capped at 8 MiB. | `model/model.py` `DataRef`; `model/model_file.py:29`. | TRACKED (M32, optimisation only) | Design one general reference (`file`, `column`, `sha256`, or `run` and `table`) for tables, schedules, lookups and chain links together. | M | Design with ARC-5(a), before M32 |
| ARC-15 | P3 | **Each edit reloads the whole model.** Loading takes 0.34 s at 2,000 servers and 0.85 s at 5,000. | `/tmp/council/architect/edit.py` | TRACKED (#590), rightly placed | Cache by revision. Do not change the response shape yet: sub-models reduce visible size more. | S | M23a |

The very large files do not block extension by themselves. `building.py` does, through its domain branches (`:297`, `:341`, `:431`). `blocks.py` does only because its block set is closed. Splitting `search.py` can wait.

## Future state

**Where it breaks first, by milestone**

| Addition | Fits today's seams? | What is missing |
|---|---|---|
| Studies and surrogates (M26) | Mostly | Search is `process` only; needs a domain-neutral "metrics and parameters" description, which is #604's job |
| Physical, FMU (M25) | Yes, after #604 and #605 | Installer (ARC-8), hierarchy (ARC-4) |
| Multibody (M25a) | Partly | Artefacts and paging (ARC-6) |
| Scheduling, routing (M31, M33) | Needs a new domain and result tables | ARC-1, ARC-6 |
| Forecasting (M34) | No | ARC-3, series links (ARC-5) |
| CFD and FEA (Phase 3) | Process isolation fits; spec 6's prepare job, VTU fields and file references are the right shape | Resource claims, restart, installer |

**Order of the planned refactors.** The four are the right four, but the order is wrong.

1. #604 is placed at the start of M25, after M23a builds a notation registry, M24 adds model extensions and M26 adds studies across domains. All three want "one description per domain". Do it first. It costs least now, with four domains plus `chain`.
2. #606 should be split: the artefact contract before M21a's new table, paging before M25a.
3. #605 stays before M25's adapter, and should absorb ARC-11.
4. #590 stays in M23a, limited to the cache.

**Recommended sequence:** M23i; a short "seams" milestone (#604 widened, ARC-2, the artefact contract); M23a; M21a to beta; sub-models and shared expressions; M24; M26; M25; M25a; M27 to M29; a chain milestone (ARC-3, ARC-5a and b, ARC-14); M30 to M34. This challenges the owner's order of 2026-12-17. The reason is that every later domain pays for the missing seam once more. The cost is a later beta, probably by one milestone. If the beta date matters more, ship only the two guards (ARC-1 and ARC-2, small) before beta and place the seams directly after it.

**On the ambition.** Being best in every domain is not realistic. AnyLogic has a single multi-method runtime, and dedicated CFD and FEA products have far deeper pre-processing. What is realistic, and which I did not find elsewhere in this limited search, is a free tool where one readable file goes from plan to simulation to study to report, with recorded evidence. ARC-3, ARC-4 and ARC-5 decide whether that is true.

**Drop or refuse:** a home-made feedback loop across whole runs, live multi-user editing, and unsandboxed Python inside model files.

## Packages

| Package | Advice | Licence and source |
|---|---|---|
| libcosimpy 0.0.6 (30 Jun 2026) | Keep as the planned co-simulation wrapper; it loads SSP files. It is a 0.0.x release, so pin it and keep it in the run worker | MPL-2.0, [PyPI](https://pypi.org/project/libcosimpy/) |
| SSP 2.0 | Consider as an import and export format for FMU systems, not as Ithax's own format | Open standard; licence text not read, [announcement](https://ssp-standard.org/news/2024-12-20-ssp-2-0-release/) |
| VTKHDF (format 2.8) | Keep VTU for the first annex; revisit before transient CFD, where one file per time step becomes heavy. The page confirms temporal data; partial reading was not confirmed | [Format page](https://docs.vtk.org/en/latest/vtk_file_formats/vtkhdf_file_format/index.html) |
| pyarrow and Parquet | Keep; row groups and dictionary columns are enough for paging, so no new store is needed | Already recorded in the repository |

## Journeys

| Persona | Task | Done when |
|---|---|---|
| Engine developer | Ship a package that adds a domain with one block | It installs, appears, validates, runs and shows results with no core edit, and existing models are unaffected |
| Hospital analyst | Build one ward, use it 12 times with different staffing, then change its logic once | All 12 change, and each keeps its own numbers |
| Production planner | Solve a plan, then simulate it with breakdowns | One chain runs both, and the result states how often the plan is missed |
| Researcher | Run a published model from a terminal and compare with the paper | One command gives the same numbers, and the manifest proves the versions |
| Consultant | Ask what changed between last month's run and today's | The two models are compared in words, and the old one can be restored |
| Engineer | Close the laptop during an overnight study | The study continues from its finished evaluations |

## Not checked
- A real run on the remote target with a third-party adapter, and whether the host verifies it has the same one.
- The interface with an unknown domain; I read the design but did not open the app.
- The AppImage with an added package; ARC-8 rests on the launch scripts.
- libcosimpy, OpenModelica and MuJoCo were not run. SSP and VTKHDF tool support was not verified.
- Whether AnyLogic or JaamSim offer every feature in their current free editions.
- Timings come from a shared 4-core machine and are indicative.
