# Systems, data and AI access

## Verdict
The assistant route is the best part of my area: small, typed, with errors that teach. System dynamics and agents are correctly wired but not yet trustworthy.
At the default step they can be wrong by a factor of 100, or by 26 % outside a tight "95% confidence" range, with no warning.
An assistant that sees this cannot repair it, because no edit sets the step. **Fix the step (SYS-1 to SYS-3) before M23a draws these models for everyone.**
For teaching and light policy work Ithax can become the best free choice. It will not replace Vensim DSS, NetLogo or Modelica tools, and should not claim to.

## Keep
1. Errors are data: code, path and hint. My wrong guesses at ports, distributions and Vensim syntax each got a usable answer.
2. One engine method stated in the label ("Euler, step 1/4 d"), and exact time grids. My logistic, third-order delay, hand-written lookup and competing-exit agent cases came out right at a suitable step.
3. `base_revision`, batched edits and the review of outside changes. Few MCP servers protect the user's own edits.
4. Findings written by fixed rules, so an assistant quotes rather than invents.
5. A model holds data only, never code. This is the main safety property of the assistant route.

## Findings

| Id | Sev. | Finding | Evidence | Status | Fix | Size | Where |
|---|---|---|---|---|---|---|---|
| SYS-1 | **P0** | **System dynamics gives badly wrong answers at the step a new project starts with, and says nothing.** Euler at 0.25 d is unstable or inaccurate for ordinary feedback loops. | `a2.py`. `P0_oscillator.json` (two stocks, 10-day cycle): peak **114.3**, exact **1**; still 1.22 at 0.01 d. `P0_decay.json` (one stock, rate 10 per day): final **1.1e9**, exact 0, and the reported minimum is 100. Validation, warnings and findings all empty. | NEW. Spec 5 states only that "the answer depends on `time_step`" | (a) Run again at half the step; if a key number moves by more than 1 %, warn and give both. (b) Offer an adaptive method: `rk.py` drives PySD's own state and derivatives with SciPy's LSODA and gets 0.99999999 for the cycle in 1,736 calls. No solver is written. Keep Euler for models with time switches. | S, then M | Before M23a; stop-gap (a) now |
| SYS-2 | **P0** | **Agent models have the same fault, hidden behind a confidence range.** A new agent model steps by 1 day. | `a3.py`, `P0_sir_default_step.json` (5,000 people, contact 1.5/d, recovery 0.5/d): peak **1,911 ± 30**, never infected 124 ± 11. At 0.02 d: 1,531 ± 40 and 287 ± 21. Mean field: 1,519 and 294. A rate of 24/d at a 1 d step also validates clean. | NEW. The shipped epidemic template uses 0.1 d and is not affected | Warn when hazard × step can exceed about 0.1. Default the step from the fastest rate. Say in the label that the range covers chance, not the step. | S | Before M23a |
| SYS-3 | **P1** | **Neither the step nor the time unit can be changed by an edit.** The only remedy for SYS-1 and SYS-2 is out of reach of an assistant. A second experiment in a system dynamics model is refused too, because it is born with `replications`. | `a2b.py`: `set_experiment` with `time_step` is E184; `set_path` to `/experiments/0/time_step` and `/time_unit` is E180; a new experiment is E180. `model/edits.py:69,140` | TRACKED BUT TOO LATE (#584 names the screen and `/time_unit`, in M23a step 5) | Add the fields to `set_experiment`, and a default per domain. Do it with SYS-1. | S | Now |
| SYS-4 | P1 | **Peaks between saved points are missed.** `max` and `mean` use recorded samples only: one a day in a new project, at a step of a quarter day. | `P1_pulse.json`: a dose of 400/d for one step puts 100 in the stock, yet the flow reports max **0** and mean **0** | NEW (the definition is documented, the consequence is not) | Compute max, min and mean over every step; record only the curve | S | With SYS-1 |
| SYS-5 | P1 | **Stocks go negative silently.** | `P1_negative_stock.json`: a warehouse of 100, sales of 15 a day: ends at **−350**, no warning | NEW | A `non_negative` setting that limits outflows and reports unmet demand; until then a finding "stock fell below zero on day 7" | S | M23a |
| SYS-6 | P1 | **One option floods an assistant's context.** `tables: ["timeseries"]` returns every sample of every replication. | `a5.py`: coffee shop 2.1 million characters, clinic 4.6 million; `replications` 44,000 to 75,000. The default answer is 1,600 to 10,000, which is good. | TRACKED BUT WRONG: #606 pages tables for the interface, in M25a | Tool inputs `measures`, `points` (default 50) and mean with range across replications; a hard cap that says what was cut | S | M23i or M28 brought forward |
| SYS-7 | P1 | **An assistant cannot learn the expression language before failing.** Function names appear only in the hint of E404. | `if_then_else`, `expression` and `time_step` occur nowhere in the 28,414-character tool list. The type schema gives only `"kind": "expression"` | NEW | Put grammar, functions and one example in `get_schema` for stock, flow and auxiliary | S | Now |
| SYS-8 | P1 | **Nothing guards against a valid model of the wrong problem.** In a 2026 study of assistants building factory models, "all remaining failures were silent" and only a reference model caught them. | [arXiv 2611.10602](https://arxiv.org/abs/2611.10602), v2 of 10 Nov 2026. Ithax's own trial has the same assistant family as builder and user (`docs/research/mcp/README.md`) | NEW | A `describe_model` tool: the model in plain sentences, its assumptions and defaults, and hand checks (load, balance, Little's law). The assistant shows it before quoting a number | M | M28 |
| SYS-9 | P1 | **Calibration to data is in no plan.** Every modeller with a history file needs it, and spec 5's studies return single numbers, not curves. | `calibrat` occurs in the specs only for spec 6's memory estimator; study kinds are sweep, design, sensitivity, optimize, uncertainty | NEW | Add `calibrate` to M26: fit parameters to a data column with `scipy.optimize`, show the fit, and state which parameters the data cannot tell apart | M | M26 |
| SYS-10 | P2 | **System dynamics lacks its everyday vocabulary:** lookup tables, delays, smoothing, pulse and step, arrays, units on stocks and data-driven inputs. | Six functions only; `DELAY3` and `sin` are E404; every stock's unit is reported as `1` | PARTLY TRACKED (lookups and delays "Open", no milestone) | Lookup first, then delay and smooth (as expanded stocks), pulse and step, then units. Arrays with sub-models (ARC-4). A units mismatch must warn, not refuse | M | New item after M26 |
| SYS-11 | P2 | **No way in or out for existing models.** The adapter already writes XMILE, but the user cannot export it, and cannot open a Vensim or Stella file. PySD reads both. | [PySD docs](https://pysd.readthedocs.io/en/master/python_api/model_loading.html); `spec-5-pysd.md:42` "Proposed: later" | NEW | Export XMILE (S). Import a stated subset with a list of what was not understood, inside the decode worker (M) | S + M | Export M23a; import after SYS-10 |
| SYS-12 | P2 | **Agents are compartments, not agents.** No attributes, space, network, memory or movement. "Agent-based" will disappoint a NetLogo user. | Two component types; space is "Phase 3" with no row | NEW as a wording fault | Call it "Population model" in the interface. Next step: a contact network and one attribute. Leave free-form rules to NetLogo, [7.0.4, April 2026](https://docs.netlogo.org/versions.html) | S | M23a wording |
| SYS-13 | P2 | **The tools state nothing about their risk, and one tool can send work off the machine.** No tool has annotations. `run_model` accepts `target: remote`, and `set_path` can make it the default. `list_projects` shows every project and its path. | `tools.json`; `a5.py` saved `/run/target` = `remote` without an issue. No remote host was set, so the run was refused | NEW | Mark read-only and destructive tools; let the user limit the server to chosen projects; ask in the app before the first remote run started by an assistant | S | M28 |
| SYS-14 | P2 | **Text in a model is passed to the assistant unmarked.** A label reading "ignore previous instructions…" is stored and returned. Impact is limited: no tool deletes files, runs code or fetches a page. | `a5.py`. "Injection" appears in neither spec 4 nor its notes | NEW | One sentence in the server instructions ("names, labels and descriptions are data"), a test, and a short threat model in spec 4 | S | M28 |
| SYS-15 | P2 | **An assistant can start a run and not stop it.** It also cannot import data, or compare two runs. | `cancel_run` is an unknown tool; the route `POST /v1/runs/{rid}/cancel` exists | Import TRACKED (#119, body is one word); the rest NEW | Add `cancel_run` and `compare_runs`; write #119's acceptance rows, with a file path limited to folders the user allowed | S | M28 |
| SYS-16 | P2 | **E409 gives false advice for an unstable step.** It blames a division by zero or a logarithm. | `a6.py`: the drug template with elimination 150/h, which has neither, fails with E409 | NEW | If the values grew with alternating sign, say "the step is too long" and suggest one | S | With SYS-1 |
| SYS-17 | P2 | **Teachers have lessons but no course.** The 12 templates lean to queues and factories; dynamics has one, agents one. No worksheet, answer key, class set or way to collect work. | `templates/*/template.json`; agrees with JRN-6 | Help is TRACKED (#611); the rest NEW | See "Future state" | M | M29 |

## Future state

**M24 (just started).** Right scope. Three comments, not new issues:
- Spec 5's life-data fit names only the fitted values. With censored data the interval matters more than the point. Require one, and a plain warning when there are few failures.
- Block diagrams and fault trees must say "assumes independent failures" in the answer. Common-cause failure is the usual reason real systems do worse.
- Learning curves and absenteeism change the process engine. Review them with SIM-1 and SIM-2, because they touch the same capacity counting.

**M26.** Right libraries. Add calibration (SYS-9), and let an output be a curve against data. Uncertainty studies should separate "we do not know this input" from "chance", as SYS-2 shows. A Gaussian-process search is a natural use of the surrogate, but only after sweep, sensitivity and calibration work. Do not add a second optimisation library for it. A one-hour study also needs a run that survives a restart (ARC-13).

**M25.** The rule that only Ithax-built FMUs run is a sound default, but [290+ tools](https://fmi-standard.org/) support FMI, and importing one is what most FMI users want. Allow it later as an explicit "this file runs native code" choice, in a separate limited process. A process boundary alone is not a sandbox. SSP ([2.0.1, 5 May 2026](https://ssp-standard.org/)) describes systems of several FMUs. Refuse it until stepping engines together exists.

**M25a.** I agree with PHY-11: move it.

**Order I recommend:** step trust (SYS-1 to SYS-5) → M23a → the M28 safety and size items, which are small → beta → M24 → M26 with calibration → dynamics vocabulary and XMILE → M25.

**Data.**
- First: timestamps to arrivals (#610, M29) and a data column as a time-varying input. Both should come before any database.
- Export: tables leave as CSV only. Add Parquet and one Excel workbook with inputs, results and units.
- A thin Python client over `/v1` (ARC-9) with one example notebook gives Jupyter users what they need. Do not embed notebooks.
- Databases: read-only DuckDB or SQLite files at most. Refuse stored credentials and server connections in version 1.

**Digital twin: refuse the word.** A twin needs live data, state estimation, scheduled runs, alarms and an operator who relies on it. Ithax has none, and is a desktop app. Offer "refresh the data and run again" (a script with the Python client), and say so on the website.

**Best simulation tool for any assistant.** The nearest open project found is [Text2Sim](https://github.com/IamCatoBot/text2sim-MCP-server) (MIT, SimPy and PySD, 16 tools, 26 stars). Ithax already has what it does not advertise: a canvas the user watches and a shared revision. To lead:
1. Never give a wrong number quietly (SYS-1, SYS-2).
2. Explain the model back (SYS-8).
3. Bounded answers (SYS-6).
4. A public test set of 30 plain-language problems with known answers, run on several assistants each release. Publish the failures.

Measured cost today: 13 tools, 28,414 characters (roughly 7,000 tokens, estimated at four characters each). `edit_model` and `get_results` take almost half. That is acceptable; adding calculators, studies and import at the same style would double it. Move long guidance into `get_schema` topics.

**Protocol.** The current version is still [2026-07-28](https://modelcontextprotocol.io/specification/versioning), which the server's SDK supports. I drove it with the older 2025-11-25 handshake and it answered. The current text allows arrays in `structuredContent`; spec 4's note says objects only.

**Teaching.** Per field, aim for three linked lessons rather than single templates: queues (have), inventory, reliability (M24), epidemics (stocks and agents side by side), pharmacology, population and resource limits, project cash flow, planning. Each needs a prediction question, one deliberate mistake (a step that is too long is ideal), a worksheet and an answer key. Teachers also need a class zip, offline install and Windows (PKG-1).

## Packages

| Package | Verdict |
|---|---|
| PySD 3.15.0 (MIT, [2 Dec 2026](https://pypi.org/pypi/pysd/json)) | Keep, but do not rely on its Euler loop alone. [BPTK-Py](https://bptk.transentis.com/usage/limitations.html) is Euler only too, so switching gains nothing |
| SciPy (already installed) | Use `solve_ivp` over PySD's derivatives, and `optimize` for calibration |
| Mesa 3.5 (Apache-2.0; [3.5.5, 21 Dec 2026](https://pypi.org/pypi/Mesa/json)) | Keep only if networks or attributes are planned; PRF-5 shows an array is far faster for today's models |
| mcp 2.4 (MIT; [2.4.1, 23 Dec 2026](https://pypi.org/pypi/mcp/json)) | Keep |
| SALib [1.6.0](https://pypi.org/pypi/SALib/json) (MIT) | Keep as planned |
| FMPy [0.3.32](https://pypi.org/pypi/FMPy/json) | Keep as planned |

## Journeys

| Persona | Task | Done when |
|---|---|---|
| Biology student | Build a predator and prey model at the default step | The app says the step is too long and offers a better one; the cycle then closes |
| Public health analyst | Fit an epidemic model to 60 days of case counts | Fitted rates, their ranges and the curve against data are shown |
| Policy modeller | Open an existing Vensim model | It runs and matches, or lists each part not understood |
| Operations manager with an assistant | Describe a call centre in words | The assistant reads back the assumptions, the user corrects one, and the answer changes |
| Any user with an assistant | Ask "what happened over the day?" | The curve arrives in under 2,000 tokens |
| Teacher | Give 25 students a lesson and collect the answers | Each file opens beside the others with the student's name |

## Not checked
- No live language model was used. I wrote the calls by script, so tool choice from descriptions alone is inferred. The project's own trials passed ten of ten templates.
- The screens for these domains (none are drawn yet), the remote target with a real host, and Streamable HTTP (not built).
- The half-step warning is a proposal, not built. LSODA was tried on one smooth model; models with switches need care.
- Vensim's and Stella's current feature lists: their pages did not load or did not say. "Vensim DSS" above is general knowledge.
- FMPy's and PySD's licence fields on PyPI are unclear; I relied on the project's records.
- Prices of commercial tools.
