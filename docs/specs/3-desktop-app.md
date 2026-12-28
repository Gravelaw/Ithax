# Spec 3: Desktop Application

> Version 1.54 · working copy in the repository (the source of truth) · changes are listed under "Changes in this version".

The app is two programs: an engine service that does all the work, and an interface that talks to it only through an API.
That split is what lets a Windows interface drive Linux engines.

> **Warning: partly tested.** The engine service and its API were built at M6 (AKS-110 to AKS-114): the service rules, every row of "Endpoints", "Model edits", "Status codes and errors", "Progress events" and "Project folder", with the three M6 acceptance rows passing; from M8 the run summary carries the findings of spec 4 at the thresholds of `settings.json` (AKS-135); from M9 the service serves the interface, with the launcher, the settings endpoint, the interface shell, the first-start notice and Home built (AKS-119), the Canvas of a `process` model (AKS-136), and the review of outside changes and the Table and Diagram views of an `optimization` model (AKS-137), and the Data and Experiment screens (AKS-120), and the Run monitor, Results and Settings screens with the project export (AKS-138), so the interface is built and the three M9 acceptance rows pass in Chromium against a real service (AKS-121); at M10, Home's template gallery, Learn mode and the Build form (AKS-124); at M11, the idle timeout setting (AKS-141) and the desktop shell (Tauri 2) on Linux, started and driven to Home through `tauri-driver` (AKS-142); the Linux package, installed from its archive in a clean container and run offline to a first template result (AKS-127); native Windows is a preview before the beta and an installer in M27 (owner decision of 2026-12-25 on #848).
> The interface frameworks were re-checked on 2026-11-06 (`docs/research/spec-3-framework-check.md`) and the service framework on 2026-11-07 (`docs/research/spec-3-service-framework-check.md`).
> The performance targets are proposals; the three service targets were measured at M6 (`docs/research/perf-M6.md`) and the canvas target at M9 (`docs/research/perf-M9.md`), not yet on the low tier.
> This spec defines behaviour; the user flows, wireframes, canvas rules, design system and accessibility check are in `docs/design/` (2026-11-06), and the owner reviewed them on 2026-11-06 (design system version 2; `docs/DECISIONS.md` "Owner design review").
> The walkthrough with outside users has not happened; the owner took the fallback below, so it was a condition of M10, moved to M11 under the owner's decision B6 of 2026-11-09, and is left to the owner at the M11 close (`docs/sessions/2026-11-09-M11.md`, Awaiting owner).
> See "Known gaps" in the Build guide.

## Scope

- **In:** the engine service, its API, the interface, project storage, data import, packaging, hardware tiers.
- **Out:** the model format (spec 1), engines (specs 2, 5, 6), templates and assistant tools (spec 4).

## Architecture

| Part | Role | Proposed technology |
| --- | --- | --- |
| Engine service | Validates models, schedules runs, hosts engine adapters, serves results | Python with FastAPI 0.162.1 or later, served by uvicorn 0.54.0 or later with websockets (never `uvicorn[standard]`, whose uvloop has no Windows build); confirmed 2026-11-07 (`docs/research/spec-3-service-framework-check.md`; licences in `docs/DECISIONS.md`) |
| API | The only way in: HTTP for requests, WebSocket for live progress | Local address only by default |
| Interface | Canvas, forms, charts | React with React Flow (`@xyflow/react`), packaged as a desktop app with Tauri 2, version 2.11.1 or later (confirmed 2026-11-06, re-checked 2026-11-09; the shell in `desktop/` is built on Linux with 2.12.5 since M11, "Service rules", Desktop shell; licences in `docs/DECISIONS.md`) |
| Storage | One folder per project: model file, imported data, runs | Files, plus SQLite as a run index |

On Linux both parts run natively.
Phase 1 is packaged and tested on Linux only (owner decision B4, 2026-11-09).
On Windows both parts run natively: a preview before the beta (#833) and an installer in M27 (owner decision of 2026-12-25 on #848, `docs/decisions/2026-12-25-native-windows.md`); WSL 2, with the Linux package or the AppImage, is the fallback.
Every locked dependency ships Windows wheels or is pure Python (expert council, 2026-12-25), but later engines may not.
Service code stays platform-neutral (no fork-only process code, no Linux-only paths), so neither platform needs a rewrite (B4).

## API

| Endpoint | Purpose |
| --- | --- |
| `/projects` | Create, open, list |
| `/models` | Read and write the model file |
| `/validate` | Run both validation passes |
| `/runs` | Start, cancel, list; `/runs/{id}/events` streams progress |
| `/results` | Summary and tables (fields arrive with spec 6) |
| `/engines` | Installed adapters and their capabilities |
| `/licences` | Every package and engine with its licence and authors, for Help |
| `/system` | Detected hardware and the active tier |
| `/settings` | The user's settings: tier, run settings, idle timeout, finding thresholds, interface preferences |
| `/ui` | The interface's own files, which the service serves |

The interface uses no private channel.
Anything it can do, a script or an assistant can do through the same API.

## Screens

The rail holds places (#845): Home, then the steps of the open project in the order they are worked through, Model (the Canvas), Data, Study (Experiment) and Results, then Calculators and Settings, which need no project.
Those are the words the interface shows; this spec keeps Canvas and Experiment as the names of the screens, and the addresses keep `canvas`, `experiment` and `monitor`, so that a kept address still opens.
A run is a state of the project, not a place: the Run monitor is part of Results, headed "Runs", and the top bar tells of a run that goes on ("Run monitor, Results and Settings").

1. **Home:** recent projects, template gallery, Learn or Build entry (Build mode form as in spec 4).
2. **Canvas:** the model, drawn in the notation of its domain, with a palette of what can be added, and a side panel for the properties of what is selected.
   Validation errors appear on the offending item.
   A `process` model is blocks and connections.
   An `optimization` model, which has no components, is its variables, objective and constraints, in a table view and a diagram view of the same model.
   A `system_dynamics` model is a stock-and-flow diagram (#585), and an `agent` model is populations with their states and transitions (#586).
   A model of a domain the Canvas has no notation for is shown as written, read-only, with a message ("Canvas behaviour", A domain the Canvas cannot draw).
   "Domains the interface opens" says which of these is built.
3. **Data:** import CSV, Excel or Parquet, map columns, fit a distribution to a column.
   A column of dates and times is read as such, and gives the gaps between rows or the count per hour of day (planned, "Data and Experiment screens").
   Parquet and the progress of a file being sent came at M21 (#117); 3D and field formats (STEP, VTK, HDF5) come in Phase 3 (owner decision D6, 2026-11-13).
4. **Experiment:** run length, replications, scenarios, optimization setup.
   Before a run it shows the run count under the experiment's fields (owner decision B6, 2026-11-13; #111; research note `docs/research/m21-run-count.md`): "2 scenarios × 30 repeat runs = 60 runs, up to 8 at a time", scenarios (one when none is listed) × replications (at most 5 in a `sketch`; one in a deterministic domain such as `system_dynamics`, spec 5), at most min(`GET /v1/system`'s `workers`, the runs) at a time, or the `at_most` of the newest finished run when that is fewer (#821); when the model's `run.target` is `remote` the host's cores stand for `workers`, the `at_once` of the newest finished run of the experiment there that has a `replicating`.
   The "up to 8 at a time" is left out when such a run, here or there, has a `null` `at_once` (an engine that runs its replications one after another); and, with no such run, on a remote host, whose cores this machine's workers do not say (#749), and here unless the `parallel_modes` of the model's engine in `GET /v1/engines` hold `replications` (#748); the same count beside the Canvas toolbar's Run is #636.
   With a `search`, the screen shows its plan, not a forecast (`docs/decisions/2026-12-17-the-run-count-is-the-plan.md`): "Planned: 170 runs, up to 4 at a time", the plan of `ithax.runs.search.planned_replications` for each scenario searched (each scenario is searched on its own): every combination of the integer parameters searched when they number at most `budget`, otherwise `budget` candidates, × the search's replications; KN's first stage, every candidate again × the search's replications, when KN applies (an `indifference_zone`, no constraints, 2 to 500 candidates, not a `sketch`); then × the experiment's replications the baseline and the best 3, the baseline and KN's choice, or, with several objectives, the baseline and up to 20 of the front, said "Up to 200 runs" as no run passes it.
   Under it one sentence names each way a search's runs can depart from its plan, as the service decides them (`PlannedRuns.departures`, keys in `ithax.runs.search.DEPARTURES`), each only where it can apply: "KN can run more, up to 1,000 repeat runs a setting" and "KN confirms only the baseline when it chooses it" (KN planned), "KN can run if the search compares 500 settings or fewer" (KN's rule met with more than 500 candidates: an undefined objective or Optuna's stop can leave 500 or fewer), "the confirmation can add groups of 3" (more candidates than the first confirmation), "Optuna can stop sooner when settings repeat" (not every combination run), "settings with no value for the objective are not run again" and "settings that break a constraint are not confirmed" (with constraints), these three only with more than one candidate; none for a front.
   The fixture also records the departures each case took, read from the search's own result, and each stage that differs from the plan must be explained by one of them.
   `tests/fixtures/run_counts.json` holds the service's plan and runs for the reviewers' cases, and the interface's tests hold the screen to them (reviews of PR #635).
   The estimated time is never guessed: it is the last finished run of the same experiment that was not a search (its summary has neither `search` nor `searches`), among its 10 newest finished runs where the next one goes: the runs whose `target` is the one chosen beside Run, else the model's `run.target`, and, for `remote`, whose `host` is `GET /v1/system`'s `remote_host`, the host the service uses now (one stored in Settings since it started is not used until it restarts), since a run on another machine does not say how long one takes on this.
   Its `replicating` splits it into the time of its replications and the rest, its start and end, which do not grow with the runs (#739).
   The time of one run is the replications' time ÷ the rounds they ran in, its runs (from its summary's scenarios and replications) ÷ `at_once`, rounded up; the estimate is the start and end + that time × the rounds the runs asked for take: those runs ÷ how many go at once, rounded up.
   That is `at_once` for a `remote` run, the host's cores; `workers` for a `local` one, as they are now, or `at_most` when that is fewer (#821); and 1 when `at_once` is `null`, an engine that runs its replications one after another.
   `at_most` is of the model that ran, so a population made much larger or smaller since is counted right from its next run.
   So the same count again, where nothing has changed, is estimated at the last run's time.
   A search starts once for each candidate of each planned stage, so its estimate is the sum of these over them.
   A run with no `replicating`, one from before it was recorded, gives the time of one run from its whole duration × min(`workers`, its runs) ÷ its runs, with no start apart.
   It is said "About 4 min, at the pace of the last run" ("About 4 min for the planned runs, at the pace of the last run" for a search, "Up to about" for a front).
   That run must have the experiment's run length and warm-up, as its summary's `length` and `warmup` record them (spec 1); otherwise, or with no such run, it says "Run once to see how long a run takes here."
   (when that run's summary records a length and warm-up that differ, "The run length or warm-up has changed since the last run: run once to see how long a run takes now.").
   Without a `search`, an estimate above the run time limit (`run_time_limit_s`, default 10 minutes) says "That is more than the run time limit of 10 min:", and more than 20 scenarios "That is more than 20 scenarios:", each followed by "a search finds the best setting with fewer runs."; nothing caps the count.
5. **Run monitor** (headed "Runs", part of Results)**:** progress and cancel, with the time a run has taken and the time left (#592); live key numbers from finished replications (owner decision D4, 2026-11-13; #116, decided on #545).
6. **Results:** the answer first, a sentence that states the model's key measure (#595, "The answer first"); then what to watch out for (planned for M21c), plain-language findings, charts and tables; export to CSV and PDF.
   Every results page and exported PDF carries a footer: model name, run id, fidelity label, replications and confidence, engine name and version, and "Simulation results are estimates and carry no warranty."
   ("Results are the solver's answer to the model as written and carry no warranty." for an optimization; #426)
7. **Calculators** (`#/calculators`; #783, M24): the calculators of `GET /v1/calculators`, by domain, without a project (spec 5 "Service and MCP", Calculators).
   Its form is drawn from the JSON Schema of the calculator's inputs, so a new calculator needs no code in the interface, and opens filled in from the published worked example.
   The service checks the inputs: text that is no number is sent as typed, each issue shows at its field, and one about no single field shows by the buttons.
   A line above the fields says whose the inputs are.
   The first change to the example clears its other entries, in a table the rows not touched, and "Put them back" returns them beside what was typed since (#1031).
   A list in one box keeps its other numbers when one is changed; the inputs are then said to be the example's with changes, as they are after "Put them back".
   What was typed, with its answer, is kept while the app is open.
   The answer is its values and tables, then the source of the formula; a change to a field takes the answer away, since it was to other inputs.
   "Copy the answer" copies it as text with its inputs, whose they are, and its source, every figure kept and a tab between cells; where the clipboard is refused, the text is shown to copy by hand.
   Under the answer it says what the answer does not show (`not_shown`; M36, #948).
   "Fill from a file" (M36, #951) reads a CSV, Excel or Parquet file, which is not kept, and fills the form's lists from the columns chosen: one for each list, or one for each group or factor, or one divided by the words of another into groups.
   A list with no column is emptied, and so is every other entry that is still the worked example's; the screen names both, so that no answer mixes them with the user's numbers.
   An empty cell is left out of its list, and the whole row where the lists go row by row; the screen says how many, a row all empty among them, and that what came after moved up, where anything did.
   A number whose row has no word to name its group is in none, and those are counted apart: merged cells give their word to the first row only.
   A name with no number beside it is told, and where nothing at all can be taken the form stays as it was.
   A CSV's encoding and delimiter can always be chosen, since one split at the wrong sign may still give numbers.
   Where each row is a period, a gap is refused with its row's number, since the later periods would come too soon.
   Columns that hold text are named with the first text in them, since no list takes them, and so are those with no value at all; a column with a decimal number in it names no groups (1.10 and 1.1 are one number).
   A control chart is drawn above its table, with its centre line and limits, and a mark of another shape on each point that signals (M36, #951).
   Nothing is stored: what was typed is kept until the screen is left.
8. **Settings:** run targets, hardware tier, engine management, the service's idle timeout.
   Help (`#/help`, the navigation rail showing Settings as current), reached from Settings, About, holds "Open source licences": every package and engine the product uses, with its licence and authors, generated from the package's licence list and the installed packages, so it cannot drift (#89; owner decisions B4, C7 and F4, 2026-11-13).
   Help also holds "Connect an assistant" (planned for M28; spec 4 "Connecting an assistant"), and every sentence of the interface that says "with an assistant" links to it.

How Home leads to the two modes (AKS-124, owner to confirm; the behaviour of each mode is spec 4 "Learn and Build modes" and "Build mode"):

- **Home.** The gallery lists every template of `GET /v1/templates` whose `domain` the Canvas draws: `process`, `optimization`, `system_dynamics`, `agent` and `routing` (#537, #538; a template of a domain shown only read-only is served but not listed), as a card with its title, summary, audience and estimated minutes, and "Start the lesson", which starts Learn mode on that template.
  Learn orders the gallery students first ("Students", "Both", "Business") and moves the focus to it; Build opens the Build form at `#/build`.
  Build is unavailable, with its reason, when the service lists none of the Build form's templates.
  "New empty project" and "Open a project" stay in both modes.
  "Open a project" takes the zip that "Export project" made, or the full path of a project's folder (#825).
  A copy of a project in the list is asked about in the same dialog: "Open it as a separate copy", or "Put it in the place of the one in the list", with what becomes of the other.
  "Export project", from a project's row on Home and from Results, first says what the zip holds, as `GET .../export/contents` finds it: the data files by name and the number of past runs, each with a tick box, both ticked, and by name any other file in the project's folder.
  With the data left out and the runs kept, it says that a past run holds the columns that it used.
  "New empty project" offers each domain the Canvas draws.
  Recent projects lists the newest used first, by the later of `opened` and `edited` (those with neither after, newest registered first), each with when it was last edited and last opened ("Edited 13 Nov 2026, 09:30 · last opened 10 Nov 2026, 10:00"), or, for a project neither edited nor opened since it was made, when it was made, a rename in place and "Remove from the list", which keeps the folder (#97); opening one notes the time.
  Every read and write of project state that Home, its dialogs, the Build form and the open project make (the list, a lesson's template, a new or opened project, a rename, a removal, a lesson's step) runs as one action at a time, each to its end before the next starts; while one is pending, Home makes opening, renaming, removing and starting a lesson unavailable and says "Saving your projects…" (review of PR #201, owner to confirm).
  A write made for the user with no form to show its answer (the place reached in a lesson, the time a project was opened) that is refused is said in the top bar with "Try again", never taken as saved.
- **Your numbers** (#599, M21c; spec 4 "Build mode").
  The Build form's Continue opens the "Your numbers" sheet of the project (`#/numbers/<pid>`, the navigation rail showing Model as current): the template's inputs in plain words, each with its unit, "Use my data" where a file can give it, Run and "Open the model".
  It is reached again from the Model screen's top bar while the model still holds the places its inputs name.
  In a window narrower than 64rem, which large text also makes, Undo, Redo and this button show their pictures alone, so that the bar takes no line more from the drawing.
  Run pressed right after a number is typed waits until the model is saved and checked, and starts nothing when the number was refused.
- **The Build form** is a screen of its own (`#/build`, the navigation rail showing Home as current; the top bar says "Build a model"), so the browser's Back leaves it.
  It sends nothing until Continue.
- **Learn mode** is played on the Canvas screen of the project made from the template, in the notation of its domain (the Canvas of a `process` model, the Table and Diagram views of an `optimization` model, the stock-and-flow diagram of a `system_dynamics` model, and the populations of an `agent` model), with a step card; the exercise's run opens the Run monitor, and Results of that run show the prediction and the explanation first.
  The learner also runs the starting model before the exercise, and Results show before and after side by side (spec 4 "Learn and Build modes", Run it).
  The lesson is held by the interface only while it is open (spec 4); it adds no route and no request beyond the documented ones (`GET /v1/templates/{tid}`, `POST /v1/projects`, and the Canvas's own).

## Hardware tiers

- On first start the service detects cores, memory and graphics, and sets the tier.
- The tier sets defaults: parallel replications now, mesh size limits later.
- Graphics hardware is never required.
  Both Nvidia and Intel graphics are used when present.
- Low and mid tiers are tested on a machine, container or virtual machine capped to the tier (WSL capping on the development machine is one way).
  The tier table is settled after the Phase 3 engine work (owner decision B3, 2026-11-13), and low- and mid-tier optimization is Phase 3a (F6).
- How it is detected (AKS-110, proposed default, owner to confirm): `cores` are the logical processors the service process may use; `memory` is the physical memory in bytes (`null` where it cannot be read); `graphics` lists the vendors found (`nvidia`, `intel`, `amd`, or another PCI vendor id as `0x....`), read from `/sys/class/drm` on Linux, and is `null` where it cannot be read (Windows and macOS until Phase 4, owner decision D7).
  The tier is the highest of `high` (16 cores, 32 GB), `mid` (8 cores, 16 GB) and `low` whose cores and memory the machine both reaches, memory counting as reached at 90% of the nominal size (a 16 GB machine reports less than 16 GiB); below `mid`, or with memory unknown, it is `low`.
  Graphics does not set the tier in Phase 1, since no Phase 1 engine uses it.
  The tier found on the first start is stored as `tier` in `settings.json` in the configuration folder, which the Settings screen changes through `PUT /v1/settings` (M9); later starts keep it.
  `workers` for a run is the lesser of the active tier's cores (4, 8, 16) and the cores the process may use.

## Packaging

- **Linux:** the Phase 1 package (owner decision B4, 2026-11-09).
  One installable package containing the interface, the service, the Phase 1 engines and the templates; it installs and runs offline once downloaded (spec 0 principle 6).
  The format, chosen at M11 (AKS-127, owner to confirm; `docs/research/spec-3-linux-packaging.md`, `docs/DECISIONS.md`): a self-contained archive `ithax-<version>-linux-x86_64.tar.gz`, with `ithax-<version>-linux-x86_64.tar.gz.sha256` beside it, built by `scripts/package_linux.py` into `dist/`.
  It is unsigned; the README and the archive's `INSTALL.txt` say how to check its checksum (spec 0 "Risks").
  - **Contents.** One folder `ithax-<version>-linux-x86_64/` holding its own Python, `python/` (a relocatable CPython 3.13 from python-build-standalone, its SHA-256 pinned), into which the Phase 1 engines and the other run-time dependencies are installed at the versions and hashes of `packaging/linux/requirements.lock`, and the service from the checkout; the built interface in `python/share/ithax/ui` and the template packages in `python/share/ithax/templates`; the desktop shell, `lib/ithax-desktop`; three commands in `bin/`; `install.sh` and `uninstall.sh`; `LICENSE`, `INSTALL.txt`, `THIRD-PARTY-LICENSES.txt` (every bundled component with its version and licence, checked at build time against `packaging/linux/licences.json`) and `BUILD-INFO.json`; and `python/share/ithax/licences.json`, that list with the desktop shell's crates, which `GET /v1/licences` reads (#89).
  - **Install.** Unpack the archive in a folder of the user's choice (the README uses `~/.local/opt`) and run its `install.sh` as the user: no administrator rights, no network.
    It checks that the bundled Python and the engines import, links the three commands into `~/.local/bin`, writes a desktop entry under `$XDG_DATA_HOME/applications` (default `~/.local/share/applications`), and says whether the desktop shell can run on this machine.
    `uninstall.sh` removes the links and the entry and leaves the user's projects and settings.
  - **Commands.** `ithax` starts the app: the desktop shell when a display is set and the shell's system libraries (WebKitGTK 4.1, GTK 3, libsoup 3) are all found, with `ITHAX_PYTHON` naming the bundled Python; otherwise the launcher, which opens the interface in the default browser, saying why on standard error.
    `ithax-launcher` is `python -m ithax.launcher` with its options, for scripts and a machine without a display (`--print-url`); `ithax-mcp` is the MCP server (spec 4).
    Each unsets `PYTHONHOME` and `PYTHONPATH` and sets `PYTHONNOUSERSITE` and `PYTHONSAFEPATH`, which the service and its run workers inherit, so nothing in the user's own Python folders or the current folder shadows the bundled packages.
  - **Supported.** Linux on x86_64: glibc 2.39 or later for the desktop shell, which is built on Ubuntu 24.04 (where the package is tested), and glibc 2.34 or later for the service and the browser path (the newest wheel tag the dependencies need).
  - **AppImage** (#88; owner decision B5, 2026-11-13; `docs/research/m16-appimage.md`).
    `ithax-<version>-x86_64.AppImage`, with `ithax-<version>-x86_64.AppImage.sha256` beside it, built by the same script from the same folder, unsigned like the archive.
    It is that folder with `AppRun`, `ithax.desktop`, `ithax.png` and the runtime's licence at its top.
    The tools are appimagetool 1.9.1 and type2-runtime `20251108`, both MIT, each checked against its pinned SHA-256.
    The AppImage needs no install: made executable, it runs as `ithax` does; `... mcp` and `... launcher` run those commands.
    Where FUSE cannot be used, `APPIMAGE_EXTRACT_AND_RUN=1` runs it from an extracted copy.
    The service a command starts runs from the AppImage's files after that command returns, so `AppRun` stays while any process runs from them: in the background when mounted, holding the mount, and in the foreground when extracted (unless `NO_CLEANUP` is set).
    A TERM, INT or HUP that stops `AppRun` (INT taken as TERM) goes to the command while it runs, and to every process still running from the AppImage once the command has ended, or while `AppRun` stays after it.
    `AppRun` keeps every descriptor it inherits, since the runtime's keepalive pipe among them holds the mount.
    Either way `AppRun` ends only after they have, so the files are never removed or unmounted under a running process.
    The archive stays, for an installed menu entry and commands.
- **Windows:** natively (owner decision of 2026-12-25 on #848, `docs/decisions/2026-12-25-native-windows.md`).
  The preview, before the beta, is the Python wheel with the interface in it, started with one command in the browser (#833).
  - **The wheel.** `scripts/package_wheel.py` builds `ithax-<version>-py3-none-any.whl`, with the built interface, the templates and the licence list in the package itself (`ithax/_share`), where the service looks after the checkout's folders and the Python prefix's `share/ithax`, and beside it `ithax-<version>-pins.txt`, the versions `uv.lock` holds and CI tests, with the extras asked of each.
    A plain build of the wheel carries none of them, so a developer's install needs no Node.
  - **Install.** `uv tool install --python 3.13 --overrides ithax-<version>-pins.txt <the wheel>` puts Ithax in an environment of its own, with uv's own Python, and two commands on the path: `ithax`, the launcher, which opens the interface in the default browser, and `ithax-mcp`, the MCP server.
    It needs no administrator rights; it downloads the dependencies, so unlike the Linux package it needs a network to install, and none to run.
  - **Checked** in CI on Windows: the install, its versions against the pins, its engines, the MCP server's start, a first template result through the command `ithax`, and the removal.
    M27 adds an installer and the desktop window; code signing is decided before it (B5).
    WSL 2, with the Linux package or the AppImage, is the fallback.
- **Engines:** Phase 1 engines are bundled; an environment manager is introduced with the first Phase 3 engine, so later physics engines can be added without reinstalling the app.

## Detailed specification

The sections below are binding.
Where they differ from the summary above, these win.
The service rules, "Endpoints", "Model edits", "Status codes and errors", "Progress events" and "Project folder" were built at M6 (AKS-110 to AKS-113, with the route table, offline and performance checks of AKS-114); the launcher, the interface page, the interface's `Origin`, the settings endpoint and the interface files at M9 (AKS-119); "Canvas behaviour" for `process` models at M9 (AKS-136), with the review of outside changes and the views of `optimization` models (AKS-137), and the Data and Experiment screens with "Try a change" (AKS-120); "Run monitor, Results and Settings" and the project export at M9 (AKS-138); the M9 acceptance rows and the canvas performance target were checked at the M9 close (AKS-121); Home's gallery, Learn mode and the Build form at M10 (AKS-124, the notes under "Screens"); the desktop shell on Linux at M11 (AKS-142, "Service rules", Desktop shell); the Linux package and the service's installed folders at M11 (AKS-127, "Packaging" and the `GET /v1/ui/{path}` and Templates notes).
"Domains the interface opens" gives the state of each domain.

### Service rules

- **Local only.** The service listens on `127.0.0.1` and refuses other addresses unless the user turns on remote access.
- **Token.** `Authorization: Bearer <token>`; the token is 32 random bytes, base64url.
  WebSocket connections authenticate with a first text message `{"token": "..."}` within 5 seconds, else the server closes with code 1008, because webviews cannot set headers.
  The token is drawn from the operating system's generator (Python's `secrets`), base64url without padding (43 characters), anew at every start; it is a secret, not simulation randomness, so the spec 1 stream scheme does not apply.
  Every HTTP request needs it, `GET /v1/system` included; a request without it, or with another, gets 401 with E182 and `WWW-Authenticate: Bearer`.
  The one exception is the interface's own files: a `GET` (or `HEAD`) of a path under `/v1/ui/` needs no token, since a browser loads the page before the page can send one; the files hold no data, and the `Host` check still applies (AKS-119, owner to confirm).
  A first message that is not that JSON object with the right token, or none within 5 seconds, closes the WebSocket with 1008 and the reason `E182` (AKS-110).
- **Discovery.** The service binds 127.0.0.1 on a port chosen by the operating system and writes `service.json` `{port, token, pid, started}` with mode 0600 in its configuration folder; the launcher, the MCP server and scripts read it.
  `port` and `pid` are integers, `token` the token text and `started` ISO 8601 UTC ending in `Z`.
  The file is written before the service answers (through a temporary file and a rename, so a reader never sees half a file) and removed when the service exits, if it still names this service.
  The configuration folder is `%APPDATA%\ithax` on Windows, `~/Library/Application Support/ithax` on macOS and `$XDG_CONFIG_HOME/ithax` (default `~/.config/ithax`) elsewhere; the user data folder is `%LOCALAPPDATA%\ithax`, `~/Library/Application Support/ithax` and `$XDG_DATA_HOME/ithax` (default `~/. For one release after the product was named (#70), a folder named `lcsim` in the same place is used while no `ithax` folder exists there, so projects and settings made before the rename are found; the `ithax` folder wins once it exists.local/share/ithax`); `python -m ithax.service --config-dir ... --data-dir ...` overrides both (AKS-110, proposed default, owner to confirm; `lcsim` is renamed with the package).
- **One service per user.** A second start reads the file, probes `GET /v1/system`, and exits if it answers; otherwise it overwrites the file.
  The probe sends the file's token, goes to `127.0.0.1` without any proxy, and counts as answered only on a 200 within 2 seconds; the second start then exits with status 0 and prints the running service's port (AKS-110).
  So that two starts at the same moment cannot both serve, a service holds an exclusive lock on `service.lock` in its configuration folder from before it reads the file until it exits; a start that cannot take the lock is the second start, and it keeps probing for up to 10 seconds while the first is still starting, then exits with status 1 if nothing answers (review of PR #34, owner to confirm).
  The file is also removed when the service is stopped by a signal (`SIGTERM`, `SIGINT`, `SIGHUP`): the service catches the signals from before it writes the file until its requests, runs and decode workers have ended and the file is removed, so a second signal at any moment leaves no file behind (#703); it then raises the signal again, so its exit status still says how it was stopped (AKS-119; M7 "Left").
  A signal that comes after the file is removed ends the process at once.
  `SIGHUP`, which a closed terminal sends to a service started without the launcher, stops the service the same way (#337): its runs end with E191, the file is removed and the exit status says `SIGHUP`; a service started with `SIGHUP` ignored (under `nohup`) keeps it ignored and goes on serving.
  The launcher and the desktop shell start the service in a session of its own, so they send it no `SIGHUP` and need no change.
  A stop cannot be held up by a client (#158): the service waits at most 5 seconds for open connections and requests, then cancels them and logs how many; a second `SIGINT` cancels them at once.
  Nothing else holds it up without limit either: a stop, or a start that a signal finds unfinished, that takes longer than 45 seconds is given up, and the service ends its decode workers, removes the file and ends (#703).
  A service still running 20 seconds after the signal writes every thread's traceback to its standard error, which the launcher keeps in `service.log`.
- **Launcher** (AKS-119, owner to confirm).
  `python -m ithax.launcher` is how the interface finds and starts the service: the desktop shell runs it (Desktop shell below), which on Linux is the default way in since M11 (AKS-142), and scripts, tests and a user without the shell run it directly.
  It reads `service.json` and probes the service it names, as a second start does; when nothing answers, including when the file is left from a service that has gone, it starts `python -m ithax.service` detached from itself (a new session on Linux and macOS, a new process group without a console on Windows), its output appended to `service.log` in the configuration folder (the log is rotated, #571: when the launcher starts a service and `service.log` is larger than 8 MiB, proposed, the file is renamed `service.log.1`, replacing an earlier one, and a new `service.log` is started, so the two hold little more than twice that after a rotation. The launcher holds `service.lock` while it does this and releases it before it starts the service; when the lock is held, it tries again for 0.5 seconds (proposed), so that it waits for another launcher's rotation and opens the new log; when the lock is still held, by a service that is starting or does not answer, or when the log cannot be renamed, the log is appended to and the start goes on), and waits up to 30 seconds for `service.json` to name a service that answers.
  It then opens `http://127.0.0.1:<port>/v1/ui/#token=<token>` in the default browser, or with `--print-url` prints that address instead, for scripts and tests; it exits with status 0 then, and with status 1, naming the log, when no service answers in time.
  `--config-dir`, `--data-dir`, `--ui-dir` and `--idle-minutes` are passed to a service it starts.
  A browser started with an address holds the token in its command line for a moment, where another user of the same machine could read it; the desktop shell opens its own window instead, and reads the address on a pipe.
- **Desktop shell** (AKS-142, owner to confirm).
  On Linux the interface's window is the desktop shell, a Tauri 2 program in `desktop/`, built and tested on Linux, and its Windows build, with WebView2, comes with M27's installer (#848).
  It opens on its own page ("Starting the engine service…"), then runs the launcher with `--print-url`, with the Python that `ITHAX_PYTHON` names, else `python3` (`python` on Windows) on the search path; the Linux package's `ithax` command sets `ITHAX_PYTHON` to the package's own Python ("Packaging", AKS-127).
  Of its own arguments it passes on `--config-dir`, `--data-dir`, `--ui-dir` and `--idle-minutes` with their values, and nothing else.
  It reads the address from the launcher's output on a pipe, so the token is on no command line, and loads it in its window: the interface comes from the service, so the window's origin is the service's own, as in a browser, and the interface makes the same documented `/v1` calls.
  When the launcher fails, or prints no address of the form `http://127.0.0.1:<port>/v1/ui/#token=<token>`, the shell's page says "The engine service did not start" with the launcher's message, or with the Python that could not be run and `ITHAX_PYTHON`.
  The webview loads nothing else: a navigation to another origin and a request for a new window are refused (so a link that opens a new window, such as the Results screen's feedback link, does nothing in the shell), no Tauri capability is granted (no command, no plugin), the shell's own page has no script and a content security policy, and the web inspector is off in a release build.
  A file dropped on the window is left to the page, as in a browser: Tauri's own drop handler is off (M23i, #715).
  Closing the window ends the shell only; the service keeps its own lifetime (Lifetime below).
- **Interface page** (AKS-119, owner to confirm).
  The page reads the token from the address's fragment, which a browser never sends to the service, removes the fragment from the address bar, and keeps the token in the tab's session storage, so reloading the tab works while the service runs; the next start's token differs, and its address has another port, so another origin, whose storage is empty.
  Every request the page makes carries `Authorization: Bearer <token>` and `X-Client: ui`, and every WebSocket sends the token message first.
  The page's preferences are kept in `settings.json` through `PUT /v1/settings`, not in the browser, whose storage changes with the port.
- **A screen that fails** (#535, M21).
  An error while a screen draws replaces that screen alone with a message naming it and the error, that the project and its saved changes are kept and the other screens still work, and "Reload this screen", which draws it afresh; the navigation rail, the top bar and the project's session stay, and another screen or project starts afresh.
  An error outside a screen shows "The interface failed" with "Reload the interface", which loads the page again.
  Each is logged on the browser's console with React's component stack; no screen is left blank.
- **Hardening.** Requests whose `Host` is not `127.0.0.1:<port>` or `localhost:<port>` are rejected; no CORS headers are sent; WebSocket upgrades carrying an `Origin` other than the interface's own are rejected.
  Rejection is 403 with E183, checked before the token; for a WebSocket the upgrade is refused before it is accepted, which the server answers with 403.
  An upgrade without an `Origin` (scripts and the MCP server send none) passes this check (AKS-110, owner to confirm).
  The interface's own origin is the service's, since the service serves the interface (`GET /v1/ui/{path}`): `http://127.0.0.1:<port>` and `http://localhost:<port>`, the host in any letter case; an upgrade with either passes, and any other `Origin` (another port, `https`, another host, `null`) is refused.
  The desktop shell adds no origin: it loads the interface from the service, so its window's origin is the service's own (AKS-119, AKS-142, owner to confirm).
- **Lifetime** (proposed default, owner to confirm): the service stays up while runs are active or clients are connected and exits after `idle_timeout_minutes` idle minutes, 30 by default; the interface and the MCP server start it on demand.
  On Windows a service that an assistant's MCP server started ends with that server when the assistant runs it in a job object that ends all it holds (#833).
  Idle means no run active, no WebSocket open and no HTTP request in progress; the idle minutes count from the end of the last of these, and at the earliest from when the service starts serving, so the time it takes to start is never idle time (AKS-110, CI on PR #35).
  The idle time is a setting (owner decision B5, 2026-11-09; built at M11, AKS-141; key, bounds and precedence owner to confirm): `idle_timeout_minutes` in `settings.json` is a whole number from 1 to 10,080 (7 days, the upper bound of `run_time_limit_s`), read as `max_concurrent_runs` is (a JSON integer, not a `bool` or a number with a fraction), default 30, or 0, which means "never exit": the service then has no idle limit and stops only when told to or when its machine stops (owner decision D8, #87).
  The service reads it from `settings.json` when it starts (once it holds the service lock, so a second start that finds a running service reads nothing), as it reads the run settings, so a change written with `PUT /v1/settings` (the Settings screen) or in the file takes effect at the next start.
  A key that is absent takes the default.
  A value that cannot be used (`null` in the file included) is refused as a W220 issue (spec 1) at `/idle_timeout_minutes`, the default is used, and the service logs it; `GET /v1/settings` lists the issue, after the thresholds' issues.
  A `settings.json` that exists but cannot be read gives the default too; its W220 issue at `""` is the one "Finding thresholds" gives, so it is listed once.
  `python -m ithax.service --idle-minutes <minutes>`, when given, sets the idle time of that service (0 for never, #87), and the setting is not read for it; the launcher passes the option only when it was given one, and the MCP server never does, so a service they start reads the setting unless the launcher was given the option.
  A run is active from when `POST .../runs` accepts it until it reaches a final state, queued time included (AKS-112).
- **Runs outlive the interface.** Runs are child processes of the service, not of the interface.
  The service drives each run from a thread of its own and starts its worker as a child process (spec 1 "How the `local` target runs a run"), so a run goes on when the client that started it, or one watching its events, disconnects.
  Runs do not outlive the service: when the service stops while runs are unfinished, it stops their workers (the cancel grace of spec 1 applies) and marks each `failed` with E191, so no run is left `queued` or `running`; a service that ends without doing so (killed, or the machine stops) leaves that to the next start, which marks them E191 as spec 1 says.
  The lifetime rule keeps an idle exit from ever stopping a run (AKS-112, owner to confirm).
- **Remote host** (M22, #434; `docs/decisions/2026-12-06-remote-target-readings.md`, a reading): `remote` in `settings.json` is `null` (the default: no remote host) or `{destination, python?, folder?}`: the SSH destination (`user@host`, or an alias of the user's `~/.ssh/config`), the Python command that runs Ithax on the host (default `python3`) and the folder there for runs while they run (default `ithax-runs`, in the remote user's home).
  It names no credential: SSH keys and agents stay in the user's SSH configuration.
  A `destination` is letters, digits and `_.@:[]%/-`, not starting with `-`; a `python` is letters, digits and `_./~+-`; a `folder` is text without a line break, not empty and not starting with `-` (the host's `remote_host` would read it as an option); so neither `ssh` nor the host's shell reads them as anything else.
  The service reads it when it starts, as it reads the run settings; a stored value that cannot be used is logged and read as `null`.
  `GET /v1/settings` gives it with every field (defaults filled in) or `null`; `PUT /v1/settings` stores it as sent, and an object that is not one of these, an unknown field or a field that cannot be used is E184 at `/remote` or `/remote/<field>`.
  `POST /v1/settings/remote/check` takes the same object, refuses what the `PUT` refuses with E184 at `/<field>`, makes spec 1's check of the host once, which a stop of the service ends, and stores nothing (#591): `{problem, cores, lacks}`, where `problem` says why the host can run nothing, `cores` is its processors, `null` with a problem, and `lacks` lists the engines of this computer that are not there or are there in another version.
  A run whose target is `remote` (the file's `run.target`, or `target` of `POST .../runs`) runs on this host (spec 1 "How the `remote` target runs a run"); with no remote host it is refused with E172 "not configured", and a host that fails spec 1's check before the run is E172 too, whose message and hint do not name the destination, since an assistant reads them (spec 4 "MCP tools", Results).
  That check (`ssh`, up to 30 s) is made once per request, after every other check as spec 1 orders it (so a run refused for another reason never reaches the host), and before the request takes the service's run-start lock or the project's hold, so a host that does not answer holds up neither other projects' runs nor this project's model (review of #493).
  The folders that runs have made on a host are written down in `remote-folders/` in the configuration folder, one file each, until the host says that the folder is gone, so that a later run on that host removes what an earlier one left, also after a restart (#666; spec 1 "What a run leaves on the host").
  The Settings screen shows and sets it ("Settings" below).
- **Panes** (M23i, #714): `panes` in `settings.json` is an object of the interface's panes the user has changed, by name, each `{size?, collapsed?}`: `size` is a number of `rem` of the text size, and `collapsed` is `true` or `false`.
  The panes, with their least and greatest size, are `palette` (11 to 20), `side-panel` (17 to 30), `problems` (6 to 100, a height, which the interface draws at no more than half its column), `data-fit` (20 to 36, and no `collapsed`, since it does not collapse) and `experiment-search` (18 to 34).
  A pane or a field left out has the default of the interface (`docs/design/design-system.md` "Panes"), and a stored part that cannot be used is logged and left out.
  The service stores it and does not use it; it is never part of a model.
- **Run queue.** At most `max_concurrent_runs` (default 1, Settings) run at once; others wait in `queued` in arrival order; a run receives `workers` = cores of the active tier.
  The queue is the service's, across all projects; arrival order is the order in which `POST .../runs` requests were accepted, which are taken one at a time, so a run created first starts first.
  A run whose turn has come and for which the service cannot start a thread fails with E190 (spec 1) and takes no place, and the next one is tried; `POST .../runs` still answers with its `run_id` (#729).
  `workers` is the value `GET /v1/system` reports.
  The service reads `max_concurrent_runs` (a whole number from 1 to 64), `run_time_limit_s` (a number above 0 and at most 604,800, 7 days; default 600) and `run_memory_limit_bytes` (a whole number from 1 to 2⁶³ − 1, default half the physical memory; spec 4 "Limits") from `settings.json` in the configuration folder when it starts; a key that is absent or holds another value (another kind, a `bool`, or a number out of its range, checked before any conversion so that reading never fails) takes its default, and that is logged (bounds: review of PR #36, owner to confirm).
  `PUT /v1/settings` writes them (the Settings screen, M9), and they may also be edited in the file; either way a change takes effect at the next start (AKS-112, AKS-119, owner to confirm).
- **Finding thresholds** (AKS-135, owner to confirm).
  The thresholds of spec 4's finding rules are `finding_thresholds` in `settings.json`, an object with up to five keys: `bottleneck_utilization` and `idle_utilization` (numbers from 0 to 1, defaults 0.85 and 0.30), `relative_half_width` (above 0 and at most 1, default 0.10), `min_time_s` and `min_rate_per_s` (from 0, defaults 60 and 1/3600, the time and rate floors of `not_enough_runs` in seconds and per second).
  A key that is absent takes its default.
  The file is read each time `GET .../summary` makes findings, so a change takes effect at the next request without a restart; findings are never stored.
  A value that is not a number in its range (checked before any conversion, a `bool` refused, as for the run settings), a key that is not one of the five, `finding_thresholds` that is not an object, and a `settings.json` that exists but is not a JSON object the strict reader takes are each refused as a W220 issue (spec 1) at its place in the file, and the default is used for what was refused; the summary and `GET /v1/settings` list these issues in `issues`, and the service logs them.
  `PUT /v1/settings` writes them (the Settings screen, M9), and they may also be edited in the file (AKS-119).
- **Revision.** Every model write increments an integer `revision`, returned with the model and stored in `project.json`; `PUT .../model` and `POST .../model/edits` accept optional `base_revision`, and a mismatch returns 409 with `{"error": {"code": "E181", ...}, "issues": [], "model": <current>, "revision": N}` and applies nothing.
  A refused write (400, 409) changes nothing and is not a write.
  The writes to one project are made one at a time, so two writes stating the same `base_revision` cannot both pass the check.
  A write first makes both files' final bytes, writes each to a temporary file in the project folder, then renames `model.json` into place and `project.json`, with the new revision, last: that last rename is the commit, and the `model` event is sent only after it.
  The rename order was chosen so that the revision never names a model that is not on disk (AKS-111, review of PR #35, owner to confirm).
  The save is atomic, also when the service stops part-way (#71, D3).
  Once both temporary files are on disk, the service writes a commit record, `.ithax-commit.json`, beside them; that write is the commit.
  It then renames the two files into place and removes the record.
  From the record on, the save only goes forward, and nothing is ever put back.
  A failure before the record changes nothing (E186, the model was not saved).
  A rename that fails after it leaves the save recorded (E186, the save is recorded).
  Each use of a project folder first finishes a save recorded there (at start, on open, or at any request).
  One that cannot be finished, or whose record cannot even be looked for, refuses the project with E186 until it can, and a listing shows the project as not available.
  A save that such a use finishes sends its `model` event then, with `client` `null`.
  A `model.json` that another program changed (an editor, a `git pull`, a sync folder) is a new revision (#811).
  `project.json` keeps the SHA-256 of the `model.json` that its `model_revision` numbers, `model_sha256`, and each use of the project compares the two; when they differ, the changed file is taken in as the next revision, with a `model` event whose `client` is `null`.
  So a write that states the revision before the change is 409 with E181, an undo's among them, and the interface shows the change as an outside one, to accept or reject ("Canvas behaviour", External edits).
  The same holds when both files were replaced together and the revision is no higher than the last one the service saw; a higher one is kept as it is, with the same event.
  The file is compared again once a save's new bytes are on the disk, just before its commit record, so a change made while the save was worked out is kept and the save is 409.
  A change that cannot be recorded in `project.json` is shown at the revision before it, and no save is made over it (E186) until it can be.
  `GET /v1/projects` reads `project.json` alone, so it shows a change only after another use of the project.
  A changed file that holds no model (it is not JSON, or cannot be stored) is not taken in: every use says what is wrong with it (E186), and a `PUT` that states a `base_revision` is refused with the same E186, while one without replaces the file.
  A `project.json` written before the digest was added has none: its model is taken as it is at the first use and compared from then on while the service runs; its next save adds the digest.
  A use reads the folder while it still holds the project's writes from the settling, so a save that fails meanwhile is never read half done.
  A save stopped at any step therefore reads as the old model and revision or the new ones, never a mix.
  A data import commits its file and `data/index.json` the same way.
- **Client header.** Requests may carry `X-Client: ui|mcp|script`, recorded in the run manifest.
  A request without it counts as `script`; any other value is 400 with E184, checked after the token and before any route runs (AKS-110, owner to confirm).
- **First start.** The interface shows once what the tool does, that results are estimates to support judgement, and where the licence is.
  That it was shown is remembered as `interface.first_start_seen` in `settings.json`, written with `PUT /v1/settings` when the user presses Continue (AKS-119).
- **Versioned paths.** Every path starts with `/v1`.
  Within 0.x the `/v1` API changes only additively: a response keeps its fields (owner decision F7, 2026-11-13; `tests/compat/` checks it).
- **Outside files are decoded outside the service** (a Parquet data file since M21, #539; everything else since M23h, #561 and #565; `docs/decisions/2026-12-17-input-bounds-and-decode-worker.md`).
  A file that did not come from this service is outside input: an uploaded data file, a project folder opened or received from someone else with everything in it (its `model.json`, its `data/`, its `runs/` folders and their tables), and the folder a remote host sends back.
  A third-party decoder never reads outside input in the service process: openpyxl for an `.xlsx` file, pyarrow for a Parquet file (an imported Parquet data file, a run's tables, and what an engine or a remote host wrote), and an engine's own parser (PySD's, for a system dynamics model).
  The service does not load one either, except pyarrow's Parquet module to write a run's data snapshots, which nothing reads back (`docs/decisions/2026-12-24-no-decoder-in-the-service.md`).
  What an engine or a remote host wrote is read in the run's own worker or driver, and PySD's parser runs in its worker, under the run's limits (spec 1 "Division of labour").
  The archive a remote host sends is unpacked in the service by Python's own `tarfile`, within limits (spec 1 "How the `remote` target runs a run").
  Every other read runs in a decode worker, a short-lived child process.
  The worker is not a new helper: it is `ithax.model.bounded_child.run_child` with its `ChildLimits`, which PR #539 (the Parquet import, #117, M21; `docs/decisions/2026-12-15-parquet-in-a-child-process.md`) built and measured for pyarrow.
  So the rule holds in two steps: since M21, #539 has pyarrow in that bounded child for a Parquet data file's import, its fit and a run's read of its column; M23h made the same helper the decode worker for openpyxl (one child module reads both formats) and for a run's tables.
  The worker:
  - limits its own data segment (`RLIMIT_DATA`) to 4 GiB before it reads anything, and runs Arrow on the system allocator (`ARROW_DEFAULT_MEMORY_POOL=system`) with 2 decoder threads.
    It does not limit its address space: #539 measured that `RLIMIT_AS` at 2 GiB refused honest files by the machine's core count, because Arrow's default allocator and each thread reserve address space ahead of use;
  - is ended by the parent after 300 s of wall time, and limits its own processor time to (threads + 1) × the wall limit + 10 s, 910 s with 2 threads, so the wall limit ends it first and the processor limit is reached only when the parent is gone.
    These numbers are #539's, measured for pyarrow (the largest honest file peaks at 2.7 GiB resident and the slowest takes 80 to 106 s).
    An `.xlsx` file has the same limits: the largest honest workbook measured takes 65 s and 1.3 GiB (#561, `docs/decisions/2026-12-23-xlsx-in-the-data-child.md`);
  - is started in a session of its own and stopped whole at the wall limit, as a run's worker is, so nothing is left behind; the service waits for it with a time limit.
    However the service stops, it then starts no more workers, ends the sessions of those that still run and waits at most 5 s for them, on every platform (#638) and before it waits for its runs (#687); a chain whose member's data was being read is interrupted (E191), and its file is not called a bad one.
    On Linux a worker also dies with its parent (`PR_SET_PDEATHSIG`), so a service that is killed outright leaves none; on macOS such a worker runs on until its own processor limit;
  - is one of a bounded number (#655; `docs/decisions/2026-12-23-decode-children-at-once.md`).
    The service runs at most as many workers at once as fit in half of the machine's physical memory at 4 GiB each, at least 1 and at most 4 (a machine counts as its nominal size at 90% of it, as for the tiers: 1 on 8 GB, 2 on 16 GB, 4 on 32 GB, and 1 where the memory is not known), one count for every read: an import, a fit, a run's or a chain member's `data` column and a run's table.
    Further reads wait in line, in the order they came, each for at most 330 s from when it joined, longer than any read may run, so a read that finds nobody waiting always gets its turn, and one behind several slow reads may not; at most 16 wait.
    A CSV file is decoded in the service itself, one at a time for every import, fit and `data` column: its read takes the one turn of a second line, under the same rules, so it does not wait for a worker's turn nor a worker for its; the 16 count both lines.
    A run's start, and the making or reuse check of a chain's member, reads its data files, and waits for their turns, outside the project's hold and the run-start lock, so a slow read of one project holds up neither another project's requests nor its own; then every check is made again in a new hold, and a file that is not the one read (by its SHA-256 and all it is read with) is read again, up to three times in all for one start or chain member, after which the run is refused with E189.
    Each file is read once for all its columns, and the first turn that does not come ends the reading: every column not read by then is refused with that E189.
    A read whose turn does not come, or that finds 16 waiting, is refused by its caller's own code (E189, or 404 with E185 for a run's table) with a message that Ithax is still reading other files; it says nothing of the file.
    A stop of the service ends the waiting reads at once, as it does those that run;
  - hands back plain data in a protocol the parent checks, of a capped size: for a run's table, a JSON line (the length of the text, or a refusal) and the route's own JSON text, at most 256 MiB + 160 bytes a row for 2,000,000 rows, and CSV into a temporary file of the service's, which the worker counts to 4 GiB (#606); for a data file, one JSON line the strict reader takes, of at most 16 MiB (the records, the columns, the preview, or a refusal), followed where the answer holds number columns by their values as little-endian float64, so at most 16 MiB + 8 × `MAX_CELLS` bytes in all (`MAX_CELLS` is the import's cell limit); or a file it wrote inside the project or run folder, whose size the service checks before reading; never a pickle.
    A preview in the answer holds at most 100,000 cells and 8 MiB of text.
    The parent reads no more than the bound, and 64 KiB of standard error; a worker that writes more is ended;
  - a worker that is ended by a signal (a native library's abort among them), that reaches its memory limit or its deadline, or whose answer the strict reader refuses, is one refused request and nothing more: E189 at `/file` for an import or a fit, E189 at `column` when a run reads a `data` column, 404 with E185 for a run table, E190 for a run whose results cannot be read.
    The message says that the worker could not start when it, or a thread that reads it (#725), could not, and nothing of the file, which was not read (#699); it names the wall limit when that ended the worker, and the memory limit when the decoder itself reports running out of memory (a `MemoryError` or Arrow's own); a memory limit reached in native code ends the worker like an abort, which the parent cannot tell apart, so that and every other end, and a decoder's failure of any other kind, is the caller's "cannot be read", which says that the file is damaged or needs more memory than is allowed.
    The service, its other requests and its runs go on.
  - The limits are set on Linux and macOS; the parent-death signal is Linux only.
    On Windows a job object sets both, on the memory the worker commits and on its processor time, and the service's own job for each worker ends it with the service; a run's memory is read from its job, and what its engine left running is ended with it (#833, `docs/decisions/2026-12-25-windows-limits.md`).
    Under WSL 2 the Linux rule holds.
- **What an input may cost** (M23h; `docs/decisions/2026-12-17-input-bounds-and-decode-worker.md`).
  An input is bounded in the time and memory it costs, not only in its shape.
  Besides the limits each route gives:
  - every request body has a size limit, checked from `Content-Length` and while it is read, as the data upload's is: 64 MiB plus 64 KiB for `POST .../data`, 8 MiB for `PUT .../model` and for `POST /v1/projects` with a model, 8 MiB too for `POST .../edits`, whose batch may set as much as a model holds (an indexed plan's tables, or a large `set_path`; MCP's `edit_model` goes through it), 64 MiB plus 64 KiB for `POST /v1/calculators/columns` and 8 MiB for `POST /v1/calculators/{kind}`, whose lists may hold a file's columns (M36, #951), 1 GiB plus 64 KiB for `POST /v1/projects/import` (#825), and 1 MiB for every other body, none of which carries model content (proposed).
    A larger body is 400 with E184, for the upload E189 as now, and for a project's zip E186;
  - every other JSON file of a project's folder that the service reads whole has a limit too, since the folder may come from anyone (#825; proposed): `project.json` 1 MiB, `data/index.json` 32 MiB, a run's `manifest.json` 2 MiB and `summary.json` 64 MiB, each with at most one value for 16 bytes of its limit; one over it is taken as a file that cannot be read;
  - a `model.json` is at most 8 MiB (proposed), whoever wrote it: a larger file in a project folder is E186 and is not read, as a `model.json` that is not JSON is; a write whose file would be larger once written (indented, as the service writes it) is refused before it is saved, E100 for `PUT .../model` and `POST /v1/projects`, E180 for an edit batch.
    A file is judged by its own size: a compact one under the limit loads even when it would be over it written by the service.
    The `model.json` of a run folder has the same limit (404 with E185 for the run's summary).
    A chain's member, whose file the service writes from the chain's, is written without indentation when it is over the limit with it, and refused before it runs (E100 at the member) when it is over even so;
  - loading and validating a model takes time that grows no faster than its size times a small factor: a test reads each kind of document, and applies a list of edits, at a size n, at 2n and at 4n, counts the loop turns and calls, and fails when the part that grows with the square of n is more than 0.1 of them for each pair of items (`tests/test_scaling.py`);
  - the limits of a data import count what is scanned, not only what is kept (`POST .../data`, below), and a run table is read under a row and size limit (`GET .../tables/{name}`, below).
- **Bounded queues and registries** (M23h, #569).
  A listener of a WebSocket stream (the project events and a run's events) has a queue of at most 1,000 events (proposed).
  A listener that falls that far behind is closed with code 1013 and the reason `slow`, also while the service waits to send to it; one that reads nothing for 10 seconds more (proposed) is removed without the close frame, which cannot reach it: the service queues and sends it nothing more, and its socket, with the bytes already handed to it, stays until the client leaves or reads them or the service ends.
  When it connects again it gets the state and the latest progress first, as every connection does, so it misses only events between.
  The service's tables of locks (a project's writes, a folder's commits) hold an entry for a project or a folder only while a request holds or waits for its lock, so removing a project from the list, or a folder that can no longer be used, leaves no lock behind, and a service that opens many projects does not grow without limit.

### Endpoints

| Method and path | Request | Response |
| --- | --- | --- |
| `GET /v1/system` |  | Cores, memory, graphics, active tier |
| `GET /v1/settings` |  | `{settings, issues}`: the settings of `settings.json` as the service takes them |
| `PUT /v1/settings` | Any of `tier`, `max_concurrent_runs`, `run_time_limit_s`, `run_memory_limit_bytes`, `idle_timeout_minutes`, `finding_thresholds`, `interface`, `remote` | `{settings, issues}` after the write |
| `POST /v1/settings/remote/check` | `{destination, python?, folder?}` | `{problem, cores, lacks}`: what the host answers ("Service rules", Remote host); nothing is stored |
| `GET /v1/ui/{path}` |  | A file of the built interface; no token needed |
| `GET /v1/engines` |  | Installed adapters with their capabilities |
| `GET /v1/engines/problems` |  | Array of E103 issues: each engine or domain extension left out, its package and why (#816, #604; not exposed as an MCP tool) |
| `GET /v1/licences` |  | `{product, engines, python, packages, crates}`: every package and engine with its licence and authors (not exposed as an MCP tool) |
| `GET /v1/calculators` |  | Array of `{kind, title, summary, domain, inputs, citation, example, rows}`: the calculators, `inputs` a JSON Schema (#779), `rows` what a file's row is to its lists: `apart`, a row of each by itself, `together`, one row of all, or `periods`, one period of each (M36, #951) |
| `POST /v1/calculators/{kind}` | `{inputs}` | `{kind, answer, citation, issues}`: the answer, or `null` with the issues (#779) |
| `POST /v1/calculators/columns` | A CSV, Excel or Parquet file | `{name, sheet, sheets, records, first, rows, columns}`: the file's columns with their cells; nothing is kept (M36, #951) |
| `GET /v1/schema` |  | The composed JSON Schema (static schema plus installed adapters' component types) |
| `GET /v1/schema/components/{type}` |  | One component type's settings, ports and description |
| `GET /v1/templates` |  | Array of `template.json` |
| `GET /v1/templates/{tid}` |  | `template.json`, `lesson.md` text, `expected.json`, `model.json` |
| `GET /v1/projects` |  | List of projects |
| `POST /v1/projects` | `{name, template?, domain?, path?}` | The new project |
| `POST /v1/projects/open` | `{path, as?}` | Registers an existing project folder (not exposed as an MCP tool) |
| `POST /v1/projects/import` | A project's zip, `as?` | The project, unpacked and registered (#825; not exposed as an MCP tool) |
| `PATCH /v1/projects/{pid}` | Any of `{name, opened, lesson_step}` | The project, as `GET /v1/projects` lists it |
| `POST /v1/projects/{pid}/remove` |  | Takes the project off the list; its folder is kept |
| `GET /v1/projects/{pid}/model` |  | The model file and its `revision` |
| `PUT /v1/projects/{pid}/model` | A whole model file, optional `base_revision` | The model, its `revision` and validation issues |
| `POST /v1/projects/{pid}/model/edits` | `{edits: [...], base_revision?}` | The updated model, its `revision` and validation issues |
| `POST /v1/projects/{pid}/validate` |  | Validation issues: runs the schema pass, the meaning pass, then `validate` of the adapter selected for the model's domain |
| `GET /v1/projects/{pid}/export` | `?data=`, `?runs=` | A zip of the project folder |
| `GET /v1/projects/{pid}/export/contents` |  | `{data, runs, other}`: what that zip would hold besides the model (#825; not exposed as an MCP tool) |
| `GET /v1/projects/{pid}/events` | WebSocket | `{"type": "model", "revision": N, "client": ...}` on every write, `{"type": "run", "run_id", "state"}` on every run state change and `{"type": "data", "file", "change", "client"}` on every data import, removal or unit change |
| `POST /v1/projects/{pid}/data` | An uploaded CSV, Excel or Parquet file | Column names, types and a preview |
| `GET /v1/projects/{pid}/data` |  | Files and columns |
| `PATCH /v1/projects/{pid}/data/{file}` | `{units}` | Changes the declared units of named columns, the file not imported again (#261) |
| `DELETE /v1/projects/{pid}/data/{file}` |  | Removes the file and its column index |
| `POST /v1/projects/{pid}/data/{file}/fit` | `{column}` | Candidate distributions from the spec 1 list with fitted fields and a fit score (`scipy.stats`, chosen at M6 research: `docs/research/spec-3-distribution-fit.md`), and a histogram of the column |
| `POST /v1/projects/{pid}/runs` | `{experiment_id?, target?}` | `202` with `{run_id}` |
| `GET /v1/projects/{pid}/runs` |  | List of runs with state |
| `GET /v1/runs/{rid}` |  | State, progress, timings |
| `POST /v1/runs/{rid}/cancel` |  | New state |
| `GET /v1/runs/{rid}/events` | WebSocket | Stream of progress events |
| `GET /v1/runs/{rid}/model` |  | `{model}`: the model file as the run read it, in any state of the run; 404 with E185 when it cannot be read |
| `GET /v1/runs/{rid}/summary` | Query `values` (`true`, the default, or `false`) | `summary.json`, its findings and the issues of the finding thresholds; with `values=false` without the values of a plan's decisions and limits |
| `GET /v1/runs/{rid}/tables/{name}` | `?format=json` or `csv`; `scenario`, `replication`, `metric`, `points`, `offset`, `limit` | Table rows, all of them or the part asked for; `{name}` is `replications`, `timeseries` or `convergence` (spec 1); unknown names return 404 |

Notes on the rows:

- `GET /v1/system`: `{cores, memory, graphics, tier, workers, remote_host}`, the first five as "Hardware tiers" defines them (`memory` in bytes); `remote_host` is the SSH destination that `remote` runs go to until the service restarts, `null` with none ("Service rules", Remote host), which `GET /v1/settings` does not say once another is stored.
- `GET /v1/settings` (AKS-119, owner to confirm): `settings` is `{tier, max_concurrent_runs, run_time_limit_s, run_memory_limit_bytes, idle_timeout_minutes, finding_thresholds, interface, remote, panes}`, each as the service takes it from `settings.json` now, with its default where the key is absent or holds a value that cannot be used: `tier` the stored tier, or the tier of the detected hardware when none is stored; the three run settings by the rules of "Run queue" (`run_memory_limit_bytes` is `null` when none is stored and physical memory is unknown); `idle_timeout_minutes` by the rules of "Lifetime" (M11, AKS-141); `finding_thresholds` with all five keys, by the rules of "Finding thresholds"; `interface` with all seven preferences; `panes` with what is stored, `{}` when nothing is.
  `issues` are the W220 issues of the thresholds, as the summary lists them, and of the idle timeout.
  These are the values the next start (the tier, the run settings and the idle timeout) and the next summary (the thresholds) use; a service started with `--idle-minutes` uses that option instead of `idle_timeout_minutes`; `GET /v1/system` reports the tier this start uses.
  The interface preferences, which the service stores and does not use: `first_start_seen` (`true` or `false`, default `false`), `ask_before_deleting` (`true` or `false`, default `true`), `undo_steps` (a whole number from 100 to 10,000, or `null`, the default, for the tier's recommendation: 200 on `low`, 500 on `mid`, 1,000 on `high`), `theme` (`system`, the default, `light` or `dark`), `text_size` (100, the default, 125, 150, 175 or 200, in percent), `motion` (`system`, the default, which follows the operating system's reduce-motion preference, `full`, `reduced` or `off`) and `colour_blind_charts` (`true` or `false`, default `false`).
- `PUT /v1/settings` (AKS-119, owner to confirm): the body is a JSON object, read as the strict reader reads a file (text that is not JSON, `NaN`, an infinity or text that is not valid Unicode is 400 with E184 at `""`), holding any of the nine keys of `settings`.
  A key given replaces the stored one whole (`finding_thresholds` and `interface` as whole objects, in which a key left out takes its default); a key not given keeps its stored value; a key given as `null` is removed, so its default applies (for `tier`, the next start detects the tier again).
  `panes` is merged by pane instead: each pane named replaces the stored one of that name, and a pane not named stays.
  The interface sends only the panes changed in its own window, and the service merges them under the lock that writes the file one at a time, so two windows never undo each other's panes, which a read before each write would not rule out.
  Each value is checked by the rules the service reads it with: `tier` is `low`, `mid` or `high`; the run settings have the kinds and ranges of "Run queue"; `idle_timeout_minutes` that of "Lifetime"; each threshold the kind and range of "Finding thresholds"; each preference the values above; `panes` the names and ranges of "Service rules", Panes; a `bool` is never a number.
  A body that is not an object, a key that is not one of the nine keys of `settings`, the five thresholds, the seven preferences or a pane and its fields, and a value that cannot be used are each an E184 issue at its JSON Pointer in the body (such as `/finding_thresholds/relative_half_width`), all of them in one 400, and nothing is written.
  A write keeps any other key `settings.json` holds and replaces the file through a temporary file and a rename, one write at a time; a `settings.json` that cannot be read is replaced, as at first start, and that is logged.
  The response is the body of `GET /v1/settings` after the write.
  A change to the thresholds takes effect at the next summary, to the tier, the run settings and the idle timeout at the next start, and to the preferences when the interface reads them.
- `GET /v1/ui/{path}` (AKS-119, owner to confirm): a file of the built interface from the folder given by `python -m ithax.service --ui-dir`, by default `ui/dist` beside the package's source folder `src/ithax`, which a source checkout has once the interface is built, or, when that folder does not exist, `share/ithax/ui` under the Python installation's prefix (`sys.prefix`), where the Linux package puts it (M11, AKS-127, owner to confirm), or else `ithax/_share/ui` in the package itself, where the wheel carries it ("Packaging", Windows; #833); `/v1/ui/` and a `path` ending in `/` give that folder's `index.html`.
  `path` is taken as `/`-separated names: one that is empty, `.` or `..`, holds a `\`, a `:` or a control character, or a file that resolves outside the folder (through a link), is refused as not found.
  A missing folder or file is 404 with E185.
  The response has the file's media type, `Cache-Control: no-cache`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` and a `Content-Security-Policy` that lets the page load and connect only to the service itself (`default-src 'self'`, `connect-src 'self'` and the service's `ws://` addresses, inline styles allowed, `frame-ancestors 'none'`), so nothing is fetched from the network at run time (spec 0 principle 6).
  `HEAD` is answered as `GET`; another method needs the token and is then 405 with E185.
- `GET /v1/engines`: an array, by adapter name, of `{name, version, domains, component_types, hardware, parallel_modes, licence, invocation}`, the adapter's `Capabilities` (spec 1) with `component_types` as the list of type names.
- `GET /v1/calculators` and `POST /v1/calculators/{kind}` (#430, #779): formulas answered without a project; nothing is stored (spec 5 "Service and MCP", Calculators).
  `citation` is `{formula, example, url}` and `example` the inputs of the published worked example.
  `answer` is `{values, tables, not_shown}`, `not_shown` a list of sentences that say what the answer does not show (M36, #948): a value is `{name, title, value, unit}` and a table `{name, title, columns, rows, chart}`, `chart` `control` where the interface draws it too, a point a row, from its columns `value`, `lower`, `centre`, `upper` and `signal`, else `null` (#951), a column `{name, title, unit}`; `unit` is as in a results table (`s`, `1`) or one the inputs chose (`lb`), and `null` for a word.
  Inputs that cannot be answered are 200 with `answer` `null` and the issues (spec 5 "Issue codes", E410, E412 and E413), whose `path` points into the request's body; a `kind` that does not exist is 404 with E185.
  `POST /v1/calculators/columns` (M36, #951) reads a file as `POST .../data` does, with the same limits and refusals and the same parts but `units`, and keeps nothing; so of the file's name only the ending matters.
  `rows` numbers the records as the file does, and `first` is the number of the row after the header, so that a row whose cells are all empty shows as a number passed over.
  `columns` holds each column as `{name, type, values, cut}`, `values` its cells in the order of the records, `null` for an empty one; a text is cut as a preview's is, and `cut` says that one of the column may be, so that its words name no groups.
  A file of more than 5,000 records, the most a calculator's list holds, or of more than 100,000 cells is 400 with E189 at `/file`.
- `GET /v1/licences` (#89, owner to confirm): `product` is `{name, version, licence, source}` (Ithax, AGPL-3.0-only, its repository).
  `engines` lists the installed adapters by name as `{name, version, licence, distribution, authors}`, `licence` and `distribution` from their `Capabilities` (spec 1).
  `packages` lists, by name, the installed distributions that the package's licence list records and every run-time requirement of the installed `ithax` distribution, followed through theirs with the extras each asks for (mcp's `pyjwt[crypto]` brings cryptography), as `{name, version, licence, authors}`: the installed version, the licence the list records (or else the metadata's `License-Expression`, or "not given"), and the authors the metadata names without e-mail addresses (`Author`, else the names in `Author-email`, else `Maintainer`, else `Maintainer-email`; when none, or only a pointer such as "See AUTHORS.txt", the copyright holder its licence file names).
  `python` is the running interpreter, `{name, version, licence, bundled}`, `bundled` the libraries the list records for the package's Python when this is that Python.
  `crates` are the desktop shell's Rust crates as the package records them, empty in a checkout.
  The licence list is `packaging/linux/licences.json` of the source checkout, or else `share/ithax/licences.json` under the Python prefix, which the package build writes with the crates, or else `ithax/_share/licences.json` in the package itself, where the wheel carries it ("Packaging", Windows; #833); a list that cannot be read leaves each licence to the metadata, with no bundled library and no crate.
  It is not an MCP tool: it reads nothing a model needs.
  The interface's own npm packages are not here: its build writes them, with their licences and authors (the `package.json` author, contributors or maintainers, else the copyright holder of the licence or notice), as `third-party.json` beside `THIRD-PARTY-NOTICES.txt`, which Help reads through `GET /v1/ui/{path}`.
- `GET /v1/schema`: spec 1's static schema (`src/ithax/model/schema.json`), with the words and bounds the meaning pass checks filled in where the static schema leaves `{}` (#98, Reviewer B finding 8).
  Those are a `sense`, an `op`, a variable's and a parameter's `type` as `enum`s, and a search's `budget` (at least 1) and `replications` and an experiment's `replications` (at least 2) as integers.
  The schema pass itself still uses the static schema, so the meaning pass reports its own codes.
  It also adds one top-level annotation, `x-component-types`, mapping each installed adapter's component type to the description that `GET /v1/schema/components/{type}` returns.
  A second annotation, `x-domains`, maps each domain that an installed engine runs to `{name, words, engine, component_types, experiment_kind, keys, model_measures}` (#604): `engine` is the default one, `keys` are the top-level keys that its model file must or may have beside those of every domain, and `experiment_kind` is `{new, stepped, deterministic, search}`, `new` being what a new experiment starts with, or `null` for a domain whose models are solved once.
  The interface reads it for a domain that it has no notation for.
  Results lists the answer of such a domain that is solved once: each key its engine gave, and its value.
  That of `routing` has a plot and tables of its own (`domains/routing.md` "In the app"; #627).
  An annotation does not change what the schema accepts, so the composed schema validates exactly as the static one (AKS-110, owner to confirm).
- `GET /v1/schema/components/{type}`: `{type, domain, engine, description, inputs, outputs, outputs_from, inputs_from, settings, metrics, metrics_from, metrics_if}`, and for a type with an expression setting `expression`, `{grammar, functions, comparisons, example}` (#807).
  `metrics_from` names the setting whose entries give more measures, each with the stepped statistics (a population's `states`; spec 5), or is `null`.
  `metrics_if` maps a setting to the measure that it adds when it is given (a server's `wait_target` to `wait.within_target`; #819).
  `description` is one sentence summarising the type's Behaviour in spec 2's "Block reference"; `outputs_from` names the setting whose entries are the output ports (`routes` for a branch) or is `null`, and `inputs_from` the setting whose keys are the input ports (`parts` for an assemble, #354) or is `null`; each setting is `{name, kind, required, ...}` with the keys of the model layer's catalogue that apply to it (`dimension`, `integer`, `many`, `choices`, `refers_to`, `fields`, `keyed_by`, `values`, `required_when`, `minimum`, `exclusive_minimum`, `maximum`, `exclusive_maximum`, `min_items`, `default`), a time default written as a quantity in seconds (`"86400 s"`).
  A type no installed adapter has is 404 with E185 (AKS-110).
- Templates (AKS-122, owner to confirm; spec 4 "Template package").
  The service serves the template packages of the folder given by `python -m ithax.service --templates-dir`, by default `templates` beside the package's source folder `src/ithax`, which a source checkout has, or, when that folder does not exist, `share/ithax/templates` under `sys.prefix`, where the Linux package puts it (M11, AKS-127, owner to confirm; as for `--ui-dir`), or else `ithax/_share/templates` in the package itself, where the wheel carries it ("Packaging", Windows; #833).
  It reads the folder at each request, so a package added or changed is served without a restart.
  Each subfolder whose name does not start with `.` is a package, loaded by `ithax.templates`; a package with any issue (E195, or its model's own issues) is not served and its issues are logged.
  `GET /v1/templates` is an array of the served packages' `template.json` objects as written, each with one key added, `domain`, its model's domain (#537), in the order of their `id`; `[]` when there are none.
  `GET /v1/templates/{tid}` is `{template, lesson, expected, model}`: the `template.json` object with its `domain`, the text of `lesson.md`, the `expected.json` array and the model a project made from it starts with (#598).
  An id that is not a served package is 404 with E185; for a folder that exists but cannot be served, `issues` lists its issues.
- `GET /v1/projects`: an array of projects in the order they were registered, each `{id, name, created, layout_version, model_revision, path, available, opened, template, lesson_step, edited}`; a registered folder whose `project.json` cannot be read, or holds another `id`, is listed with `available` `false` and the other fields of `project.json` `null` except `id` and `path` (AKS-110, owner to confirm).
  `opened` is when the interface last opened the project (ISO 8601 UTC), `template` the template it was made from, and `lesson_step` the step its lesson reached, each `null` until known; they are kept in `project-notes.json` in the configuration folder, not in the project folder, and a file that cannot be read gives `null` (#97).
  `edited` is when the project's model was last saved, the modification time of its `model.json` in the same form, once the model has been saved since the project was made (`model_revision` above 0); `null` before that, or when the file cannot be read or the project is not available (#265, M21).
  `PATCH /v1/projects/{pid}` takes any of `name` (a new name in `project.json`; the folder and `id` are kept, and the model is not changed), `opened` (`true`: opened now) and `lesson_step` (a whole number from 0, `null` to clear); a body with none of them, or another key, is 400 with E184; an unknown `pid` is 404 with E185.
  `POST /v1/projects/{pid}/remove` takes the project off the list and drops its notes; its folder and files are kept, and `POST /v1/projects/open` registers it again.
  A project with a run that is queued or running is not removed: 409 with E188, naming the runs, since the run's status and cancel need the project registered; the check and the removal are made in the project's write hold, which starting a run takes too (review of PR #200).
  It is a `POST` to its own path, not `DELETE /v1/projects/{pid}`, since a client that folds dot segments turns `DELETE .../data/..` into that (#97).
  Every JSON file the service reads back from disk (`project.json`, `projects.json`, `settings.json`, and the run files of AKS-112) is read by one strict reader, which takes a file only when the service could write it back: one holding `NaN`, an infinity (also a number such as `1e999`, which reads as one) or text that is not valid Unicode cannot be read, as if it were not JSON (review of PR #36, owner to confirm).
- `POST /v1/projects`: without `template` the project holds `{format_version, meta: {name}, domain: "process", parameters: {}, components: [], connections: [], experiments: [{id: "base", length: "24 h", warmup: "0 s", replications: 30}], run: {target: "local", fidelity: "standard"}}`, which validates with no errors and one warning, W204, since it has no blocks yet (#95).
  With `domain` `"optimization"` it holds `{format_version, meta: {name}, domain: "optimization", variables: [], objective: {sense: "maximize", linear: {}}, constraints: [], run: {target: "local", fidelity: "standard"}}`, which also validates with no errors under spec 1 as it stands (it then shows E179, an optimization model with nothing to decide, until a variable is added: #80, spec 1).
  With `system_dynamics` or `agent` it holds no components and one experiment `base`, in days, and loads with no issue; with `chain` it holds no models and no links and loads with one warning, W204 at `/models` (#445; `docs/decisions/2026-12-15-new-domain-projects.md`): `"system_dynamics"` gives `{..., domain: "system_dynamics", time_unit: "d", parameters: {}, components: [], experiments: [{id: "base", length: "100 d", time_step: "0.25 d", record_interval: "1 d"}], run}`, `"agent"` gives `{..., domain: "agent", parameters: {}, components: [], experiments: [{id: "base", length: "100 d", time_step: "1 d", replications: 30}], run}`, and `"chain"` gives `{..., domain: "chain", models: [], links: [], run}`, whose members are then set with `PUT .../model`.
  `domain` is `"process"` (the default), `"optimization"` (AKS-110, owner design review 2026-11-06), `"system_dynamics"`, `"agent"`, `"chain"` (spec 5, #445) or `"routing"` (no components, so E550 until it has some; #627), or a domain that an extension adds, whose project holds what the domain gives for a new model (spec 1 "Domains"; #604).
  Projects live under `<user data folder>/projects/<id>/` unless `path` is given (proposed); the service keeps `projects.json` in its configuration folder mapping id to the folder's canonical path: resolved to its real path, absolute, with symbolic links and Windows junctions followed before a `..` after them is applied (as the file system reads `alias/../project`), so `projects.json` stores the folder itself, not the name a client used; the configuration and data folders are made canonical the same way when the service starts (review of PR #34, owner to confirm).
  `path` must be a full path, on Windows with a drive or a share (`C:\...`, `\\server\share\...`; `\projects` has no drive and names a folder on whichever drive is current), else 400 with E184; it must name a folder that does not exist or is empty, else 400 with E186.
  `name` is non-empty text.
  With `template`, the new project's `model.json` is the template's `model.json` with `meta.name` set to `name` and `meta.template` to the template's id (spec 4 "Template package"), and nothing else of the package is copied; a `template` that is not a served package is 404 with E185 (with the package's issues when its folder exists), and a `domain` that differs from the template model's `domain` is 400 with E184 at `/domain`; `domain` may be left out (AKS-122, owner to confirm).
  The response is the project as `GET /v1/projects` lists it; the new folder holds `project.json`, `model.json`, `data/` and `runs/`, with `model_revision` 0 and `layout_version` 1 (`index.sqlite` is made when the service first uses the project's runs, AKS-112).
  Proposed defaults, owner to confirm.
- `POST /v1/projects/open`: `path` must be a full path, as for `POST /v1/projects` (E184); a folder that does not exist is 404 with E185, and one without a readable `project.json` holding the five fields is 400 with E186.
  Opening a project already registered at the same folder, under any name for it (the same canonical path, or `os.path.samefile` when both exist), returns it unchanged; one whose `id` is registered at another folder that still holds that project is a copy (a copied folder keeps its id), and otherwise the registration moves to the new path (AKS-110, owner to confirm).
  A copy is opened as the request's `as` says (#825): without it the answer is 400 with E186, whose issue is at `/as`.
  `copy` makes it a project of its own: a new `id`, " (copy)" after its name, `created` now, and a new `run_id` for each of its runs, of the same second, in the run's folder and wherever a manifest of the copy names the run, since a run is found by its id in any project.
  `replace` registers it in the place of the other, whose folder is kept; while a run of the other is queued or running it is 409 with E188, as a removal is.
  A run that is being started when its project is replaced is refused with 409 and E188.
  A project folder whose `data` or `runs` leads out of it by a link is refused at every use, 400 with E186, since the service writes there (#825).
- `POST /v1/projects/import` (#825): a form with the zip in the part `file` and, for a copy, `as` as above.
  The zip is what `GET .../export` gives, or a project folder zipped by hand, its files at the top or in one folder.
  It is unpacked into a new folder under the data folder and registered as `POST /v1/projects/open` registers one; the response is the project.
  Its bytes are at most 1 GiB, its files and folders at most 100,000, 16 deep, holding 4 GiB unpacked and no more than the disk has free, and the manifests of its runs with its data index at most 32 MiB, since the service reads those whole (all proposed; "Service rules" has the limits of each such file); it is spooled to a temporary file, never held whole in memory.
  A zip that is damaged, holds no `project.json`, a link, an encrypted file, one packed in another way than stored or deflated, or a file whose name leaves the project's folder or is there twice is 400 with E186 at `/file`, and nothing stays of it.
  The run index, a write in progress and a recorded save are not unpacked.
- `GET .../model`: `{model, revision}`, the model as `model.json` holds it.
  Every model the service takes in passes one admission gate: it must become the exact bytes the service writes (JSON without `NaN` or infinities, in strict UTF-8), so a number JSON cannot hold (`NaN`, `Infinity`, or one such as `1e400` that reads as an infinity) or text that is not valid Unicode (a lone surrogate such as `"\ud800"`) is refused, whatever else loading reports.
  A project whose `project.json` cannot be read, or whose `model.json` is not JSON, writes a key twice in one object or is not admitted, is 400 with E186; for a key written twice `issues` holds the E100 issues of spec 1 "Validation", and for a model not admitted `issues` holds an E100 at the value's place, and edits are refused the same way before anything moves.
  The same values in a request are refused where they arrive: E100 in a `PUT` body, E184 in an edit's field or another request field, and E180 at `/edits` for a batch whose result is not admitted, so no path leads to a 500.
  Every response body is JSON with the characters outside ASCII escaped (AKS-111, review of PR #35, owner to confirm).
- `PUT .../model`: the body is the model file itself, read as spec 1 "Validation" reads a file (so a key written twice, `NaN` or text that is not JSON is E100), whatever its content type; a number JSON cannot hold once read, such as `1e400`, which reads as infinity, is also E100, at its place, since it could not be saved.
  Since the body is the file, `base_revision` is the query parameter `?base_revision=N`, a whole number (otherwise 400 with E184).
  What is saved is the parsed file, written as JSON indented by two spaces.
  A schema failure is 400 with `error.code` the code of its first issue (E100 or E101) and every schema issue in `issues`.
  The response is `{model, revision, issues}`, where `issues` are those of loading the saved file (spec 1: the meaning pass and its warnings), not the adapter's `validate` (AKS-111, owner to confirm).
- `POST .../model/edits`: the body is `{edits, base_revision?}`; the response is `{model, revision, issues}` as for `PUT`.
  When `model.json` on disk does not pass the schema pass (it was changed outside the service), edits are refused with 400 and E186, its schema issues in `issues`, until a whole model is written with `PUT` (AKS-111, owner to confirm).
- `POST .../validate`: takes no body and returns `{revision, issues}` for the saved model: the issues of the schema pass, then of the meaning pass (spec 1 loading), then of the adapter's `validate`, which runs only when the first two find no error, since it needs a model that loads.
  The admission gate runs first: a saved file it refuses gives its E100 issue alone, and the adapter is not called.
  `empirical` `data` references are checked against the project's column index ("Project folder"; AKS-111, AKS-113, owner to confirm).
- `GET .../events`: after the token message, the stream first sends `{"type": "model", "revision": N, "client": null}` with the current revision, so a client knows where it starts, then one `model` event per write in revision order, with `client` the write's `X-Client` (`script` when absent), or `null` for a recorded save that a later use of the folder finished ("Revision").
  A project id the service does not know closes the connection with 1008 and the reason `E185`, after the token.
  `run` events are `{"type": "run", "run_id", "state"}`: one with `queued` when a run is created, then one for every state change, in the order of the changes (AKS-111, AKS-112, owner to confirm).
  `data` events are `{"type": "data", "file", "change", "client"}`: one after an import (`change` `imported`), a removal (`removed`) or a unit change (`units`, `PATCH .../data/{file}`) of a data file has been saved, with the file's name as stored and the request's `X-Client` (`script` when absent); none for a refused request.
  The interface's screens that show the project's data read it again on one, so an import, removal or unit change in another window shows without a reload, and its model session validates again, since `data` references read the column index (#266, M9-65).
- `GET .../export` (AKS-138, owner to confirm): the project folder as a zip file (`application/zip`, `Content-Disposition: attachment; filename="<pid>.zip"`), for "Export project" on Home and Results ("Project folder").
  `?data=false` leaves out `data/`, and `?runs=false` `runs/` (#825): imported data may be about people, and a run folder keeps the columns that its run read.
  `GET .../export/contents` says first what is in it, from the files themselves and not the column index, so that a file put into the folder by hand is named too: `data` and `other`, each `{count, names}` with the first 20 names, and `runs`, the number of runs.
  It holds every regular file of the folder at its path relative to the folder, names joined by `/`, except `index.sqlite` and the files the index keeps beside it (its SQLite journal, a rebuild in progress; names that start with `index.sqlite` or `.index.sqlite`), a cache rebuilt from `runs/` when the project is opened, a temporary file anywhere in the folder that a write in progress or one that stopped left behind (`.<hash>.<pid>.<thread>.tmp`), with the files named after it (`.<hash>.<pid>.<thread>.tmp-` and more, such as SQLite's `-journal`, `-wal` and `-shm` beside a temporary database; review of PR #480), and what lies under `runs/` other than the folders of runs that have ended: a run's folder is included when the project's run index lists it and the run endpoints show it `done`, `failed` or `cancelled`, so no file a run is still writing is read.
  A link (symbolic link, Windows junction) is never followed or included, nor anything whose real path lies outside the folder, nor a name that is not valid Unicode (the zip names are UTF-8).
  The zip is written to a temporary file while the project's write lock is held, so no model write or data import meets half an export, and is then sent from that file in parts, never held whole in memory.
  An unknown project is 404 with E185, one that cannot be read 400 with E186.
- Data (AKS-113, owner to confirm).
  `POST .../data` takes `multipart/form-data` with the part `file`, the file itself, and optionally the part `units`, a JSON object mapping column names to a Phase 1 time unit (`s`, `min`, `h`, `d`) or `null`, and for a CSV the parts `encoding`, one of `utf-8`, `utf-16-le`, `utf-16-be`, `windows-1252`, `iso-8859-1`, `iso-8859-15`, `shift_jis` and `gb18030`, and `delimiter`, one of `,`, `;`, a tab and `|`, and for an Excel file the part `sheet`, a worksheet's name as Excel shows it (#260); another part, a part sent twice, a `sheet` with a CSV or a Parquet file, or one the workbook does not have (E184 at `/sheet`; the refusal's message names at most 20 of the workbook's worksheets, and its body adds `sheets`, all of their names in order, any of which `sheet` takes; review of PR #489), a second file, a `units` that is not such an object, a unit for a column the file does not have or for one whose `type` is not `number`, or an `encoding` or `delimiter` outside its list (exactly as written) is 400 with E184 at `/file`, `/units/<column>`, `/encoding` or `/delimiter`.
  The file's name is the part's file name, never taken as a path (the multipart parser, `python-multipart`, keeps only the last part of a Windows path such as `C:\data\a.csv` or `\\server\a.csv`, which old browsers sent): 1 to 100 characters and at most 200 bytes in UTF-8 (room for what a file system appends; review of PR #480), once composed (Unicode NFC, the form the name is stored and compared in, since macOS hands over `é` as `e` and U+0301; #260, M6-54), of letters, marks and numbers of any script (Unicode categories L*, M*, N*), space, `.`, `_` and `-`, with no control, format or other space character, starting with a letter or a number and ending in `.csv`, `.xlsx` or `.parquet` (any case), whose part before the first `.` is not a Windows device name (`CON`, `PRN`, `AUX`, `NUL`, `COM0` to `COM9`, `LPT0` to `LPT9`, any case); otherwise 400 with E184 at `/file`.
  The file name and every text part are checked first: text that is not valid Unicode (a part sent with a charset such as UTF-7 can decode to a lone surrogate), a control character (`units` may hold a tab or a line break, and `sheet` any control character, as a worksheet's title can; review of PR #489) or a value longer than the part takes is 400 with E184 at `/file` or the part, and the refusal does not repeat the value (#480).
  A name already in the index is imported again, replacing that file and its entry in place; a name that differs from one in the index only in letter case (compared with Unicode case folding) is 400 with E184, since Windows takes them as one file; a model's `data.file` and the `{file}` of the data routes find a file the same way, composed and case-folded, and every read, fit, removal and run snapshot opens it at its stored name.
  The request may be at most 64 MiB plus 64 KiB for the form, checked from `Content-Length` and while it is read; a larger one, or a file of more than 64 MiB, is 400 with E189.
  A CSV file's encoding is its byte order mark's (UTF-8, UTF-16 LE or BE) when it has one, whatever `encoding` says; otherwise the chosen `encoding`, or UTF-8 when none is chosen, read strictly, so a file that is not UTF-8 needs a choice (E189 names it; nothing is guessed, `docs/research/m21-data-import.md`).
  It is split at the chosen `delimiter`, or at the one `csv.Sniffer` finds among the four in its first 65,536 characters, a comma when it finds none, with `"` quotes.
  A decimal comma (`3,5`) is text, as spec 1's number grammar has a point (a known gap); an `.xlsx` file is read from the worksheet `sheet` names, or its first, formulas by their saved values, from at most 512 MiB unpacked.
  The first row names the columns: each name is stripped of surrounding spaces and must be non-empty, not a number, at most 200 characters and unlike the others.
  Every later row is a record; a row whose cells are all empty is skipped, a shorter row has empty cells at its end, and a row with a non-empty cell beyond the header is E189.
  At most 1,048,576 records and 10,000,000 cells.
  Since M23h (#562; "Service rules", What an input may cost) the same two numbers also bound what a workbook's reader hands over: every row and every cell counts, empty or not, the rows above the header and the header itself included (so at most 1,048,577 rows and 10,000,000 cells are handed over), and a row whose cells are all empty is passed over without a cell of it converted, so a workbook whose last cell is far from its data (a cell at column XFD of row 1,048,576 makes the reader yield a full-width empty row for every row before it; a hostile file can name a row past Excel's last) is refused with E189, its message saying empty rows or cells were counted, once a limit is passed, not after the whole sheet is walked.
  What the reader parses and does not hand over is not counted (a row whose number is not above the last one's, a cell given twice in a row): the 512 MiB unpacked and the decode worker's deadline and memory limit bound it (#561).
  A cell holds at most 32,767 characters, Excel's own limit, and the cells' text at most 536,870,912 characters, a shared string counted once for every cell that names it; more is E189.
  A workbook of more than 10,000 sheets, or in which two worksheets are the same part of the file, is E189 before a worksheet is parsed.
  Chart sheets and links to other workbooks are not read.
  Cells beyond the header count toward the scanned cells like any other, and, as now, only a cell beyond the header that holds a value is refused: an empty one, which a styled but empty cell far to the right gives every row, is counted and passed over, so a workbook that imports today still imports.
  From M23h an `.xlsx` file is read in a decode worker too ("Service rules"), as a Parquet file already is.
  A cell is a number when it is a finite number (in a CSV, text that follows spec 1's number grammar once stripped), empty when it is empty or only spaces, and text otherwise (an Excel date or a `TRUE` is text).
  A Parquet file (#117) is read in the decode worker ("Service rules", Outside files are decoded outside the service, which gives its limits and says on which platforms it ends with the service), so a file that would crash or exhaust the reader is E189 and the service goes on (`docs/decisions/2026-12-15-parquet-in-a-child-process.md`); it is read with its column names as the header (its problems name the column, not a first row), its record and cell counts checked from its footer before any data, and what it decodes to counted against the 512 MiB an Excel workbook may unpack to, first from the footer's uncompressed size of every column chunk, then a batch of records at a time as cells before any is made, a text value repeated through a dictionary counted once per record (E189 past it; two reviews of PR #539): integer, float and decimal columns are numbers (a null is empty; NaN or an infinity is E189 naming the column and the record, counted from 1), string columns are cells as in a CSV, booleans, dates, times and timestamps are text as an Excel file's are, a dictionary column is read as its values, a column of any other type (a list, a struct, a map, bytes), or holding a value Python cannot hold (a date or time out of its range), is E189 naming the column; it has no worksheet, encoding or delimiter.
  Its preview, and a workbook's, holds at most 100,000 cells (fewer than the 10 records for a file wider than 10,000 columns), each text cut to 200 characters, or fewer so that the preview's text takes at most 8 MiB and, for a Parquet file, what the reader's 16 MiB answer leaves after the column names, the last character "…"; only column names too many to send in that answer are E189 (fifth to seventh reviews of PR #539).
  An integer beyond 2⁵³ becomes the nearest float with no message, as in an Excel file.
  A column's `type` is `number` (at least one number and no text), `text` (at least one text cell) or `empty`.
  A workbook whose worksheet cannot be read (for example an empty first sheet) is E189 at `/file`, and when it has more than one worksheet the refusal names them as a `sheet` the workbook lacks does, so another can be read with `sheet` (review of PR #489).
  A file that is not text in its encoding or an Excel workbook (a password-protected workbook is not one), that cannot be read, has no header row or breaks these rules is 400 with E189, and nothing is saved.
  The response is the file as `GET .../data` lists it, which for a CSV gives the `encoding` and `delimiter` it was read with (each `null` for an Excel or Parquet file), so the interface can show what was found beside the preview and offer the others, with `sheets`, a workbook's worksheets in order (`null` for a CSV or a Parquet file), and `preview`: its first 10 records as arrays in column order, each cell a number, text or `null`.
  `PATCH .../data/{file}` takes `{"units": {<column>: <unit or null>}}` and changes the declared unit of each named column in the file's index entry; `{file}` finds the file as the other data routes do (composed and case-folded), a column is named exactly as `GET .../data` lists it (letter case and spaces count), a column left out keeps its unit, `{"units": {}}` changes no column, and the file, its hash and every other field are unchanged.
  The same rules as an import's `units` apply (a column the file does not have, one that is not `number`, or a unit not in the list is 400 with E184 at `/units/<column>`; a body of another shape, `{}` or one with another key included, is 400 with E184), a file not imported is 404 with E185, and on any refusal nothing changes; the answer is the file as `GET .../data` lists it (review of PR #490).
  The index is written as an import writes it, under the same one-at-a-time rule, so the next validation and run read the column with the new unit (#261).
  The file and its index entry are saved together (each written to a temporary file in `data/`, the file renamed into place, then the index, which commits; a failure at the commit puts the previous file back) while no write of the project's model is under way; validation, a model write and a run's creation read the index and hash the files the same way, so none of them ever meets half an import.
- `GET .../data`: an array of the imported files in the order first imported, each `{name, format, sheet, size, sha256, imported, rows, columns}`: `format` is `csv`, `xlsx` or `parquet`, `sheet` the worksheet read (`null` for a CSV or a Parquet file), `size` the file's bytes, `sha256` their hash at import, `imported` ISO 8601 UTC ending in `Z`, `rows` the number of records, and `columns` an array of `{name, type, unit, largest, evenly_rising}` in file order, `largest` being a `number` column's largest absolute value as the file holds it (`null` for another type), from which validation tells whether every value is a finite time (spec 1 "Distributions"; review of PR #37).
  `evenly_rising` says whether a `number` column holds three or more whole numbers, each above the one before it by the same step, as a row number or an id does; it is `null` for another type and for a file imported before it was recorded (M23i, #694).
- `DELETE .../data/{file}`: removes the file's index entry (the commit) and then the file, and returns the remaining files as `GET .../data` lists them; a name not in the index is 404 with E185.
  A file the model still names may be removed: validation then reports E162 at each reference, and runs already created keep their snapshots.
- `POST .../data/{file}/fit`: the body is `{column}`, text; a name not in the index is 404 with E185, a column the file does not have is 400 with E184 at `/column`, and a column whose `type` is not `number`, or a file now missing or changed since its import, is 400 with E189.
  The response is `{file, column, unit, values, score, candidates, histogram}`: `values` is the number of values fitted, `score` is `"ks"`, and `candidates` lists, best first (ties in spec 1 order), `{distribution, score}`: `distribution` a spec 1 distribution object, its time fields as quantities in the column's unit (plain numbers when the column has none; a Weibull `shape` is always one), so `set_setting` can take it as it is, and `score` the Kolmogorov–Smirnov statistic of the fit, from 0 (best) to 1.
  A column whose values are all equal gives `constant` alone; otherwise the candidates are `exponential` (values not negative, mean above zero), `uniform`, `triangular`, `normal`, `lognormal` and `weibull` (values above zero) as far as each fits, by maximum likelihood; `empirical` is not a candidate, since the column itself is written as a `data` reference.
  A family whose fit fails is left out, and every candidate, `constant` included, passes one gate: it is loaded as the distribution of a time setting by the model layer, and left out if loading reports an error for it (a time field that is not a finite number of seconds, E141; fields that must agree, E160, among them a `uniform` or `triangular` whose fitted `min` is below zero, #69), so every candidate returned is one the model takes as it is (review of PR #37).
  `histogram` is `{edges, counts}`, the column's values as the file holds them (in the column's unit) counted in bins of equal width, for the Data screen's chart (AKS-120, owner to confirm): with n values, there are k = min(50, ⌈log₂ n⌉ + 1) bins (Sturges' rule) from the smallest value to the largest; `counts` holds k whole numbers that add up to n, a bin holding the values from its lower edge up to but not including its upper edge, the last bin also its upper edge; `edges` holds the k + 1 edges, the first the smallest value and the last the largest; a column whose values are all equal has one bin, both of whose edges are that value.
  The edges are worked out in units of the largest absolute value, as the fit is, so every edge is a finite number.
- `POST .../runs`: a project whose model is a chain (`domain: "chain"`, spec 5 "Combining engines"; #444) starts one chain run: the request names neither `experiment_id` nor `target` (400 with E184 at either), since each member runs its own experiment on its own `run.target`; a chain with errors is 422 like a model.
  The chain run is listed first, and each member run, an ordinary run of the project, is added to the project's runs as it is made, in order; a member's state changes reach the project's `run` events, and the chain run's progress names the member running.
  Each member reads the project's data when it is made, as a run does, and is checked against it in the project's hold; its files are decoded ("Service rules"; #655) and a remote member's host is checked outside it, so a slow read or a host that does not answer holds up none of the project's requests.
  A member is cancelled by cancelling its chain run; a cancel of the member's own id is 409 with E188 naming the chain run.
- `POST .../runs`: `experiment_id` is required for a model of a domain that has experiments and must be absent for a model whose domain has no experiments, as `optimization` (400 otherwise).
  `target` overrides the file's `run.target` for this run and is recorded in the manifest; 422 when the model has errors; E172 with 422 when the target is unavailable.
  How it is checked (AKS-112, owner to confirm): the body is `{experiment_id?, target?}`, both text when present, and a request without a body is `{}`; another shape is 400 with E184.
  The run is made from the bytes of `model.json` as saved when the run is accepted, read while no write of the model is under way; while its data files are being decoded the model can be read and changed (#655).
  In order: loading the file (its errors: 422, `issues` listing every error and warning, `error.code` the first error's code); the target, the request's when given, else the file's (`cluster`, or `remote` with no remote host set, is 422 with E172, at `/target` for the request's; a `remote` host that fails its check is E172 after every other check, "Remote host" above); the experiment (none for a `process` model, one for an `optimization` model, or one the model does not have: 400 with E184 at `/experiment_id`); the adapter's `validate` and the fidelity check (422 as for loading).
  An unknown project is 404 with E185, one that cannot be read 400 with E186.
  Nothing is created when a check fails.
  The response is 202 with `{run_id}`, and the run waits in the run queue.
- A run as the run endpoints show it (AKS-112, owner to confirm): `{run_id, project_id, experiment_id, engine, target, host, state, fraction, message, created, started, ended, replicating, partial, size, error, chain, time_limit_s}`, with `target` and `host` the manifest's (`null` for a record changed outside the product), `replicating` the manifest's `{started, ended, at_once, at_most}` (`at_most` `null` for no limit; spec 1 "Manifest values"; `null` for a run without it, as one from before #739, a search or an optimization, or for a record changed outside the product), `partial` the manifest's `{finished, planned}` of a stopped run that kept its finished replications (spec 1 "What a stopped run keeps"; #813), `null` for any other, `size` `{scenarios, replications, search}`, how many scenarios the run has, the replications each is to have (`null` for a deterministic run) and whether it is a search (#592; `null` for a run with no experiment, one from before it, or a record changed outside the product), `chain` a chain run's `{members}` from its manifest (spec 1), each `{id, experiment_id, run_id, reused}`, and `null` for any other run or a record changed outside the product (#444); `time_limit_s` the time limit in force for a run that has not ended, in seconds, as this start of the service read it, and `null` for an ended run and for a chain run, whose members each have it (#799); the manifest's fields (spec 1) with `engine` the manifest's `{name, version}` (`null` when the manifest does not hold an object whose `name` is text and whose `version` is text or `null`; the Results footer names the engine that ran, which may differ from the one installed now, AKS-138), `error` `null` unless the run failed, and `message` the latest progress message, `""` when none is known (no report yet, or the run belongs to an earlier start of the service).
  A run id is found through `projects.json` and each project's `index.sqlite` (spec 1); an id not of the `run_id` form, not in the index of a registered project, or whose `manifest.json` cannot be read is 404 with E185.
- `GET .../runs`: an array of runs in the order they were accepted.
- `POST .../cancel`: a `queued` run moves to `cancelled` at once; for a `running` run the cancel is accepted and the run stays `running` until its worker stops (spec 1 "Cancel"), a repeat being accepted the same way; the response is the run.
  A run that has ended is 409 with E188 (AKS-112, owner to confirm).
- `GET .../summary`: `{summary, findings, issues, model_changed}`: `summary` as `summary.json` holds it; `findings` the findings of spec 4 "Finding rules" (`ithax.findings.find`), each `{rule, severity, component, scenario, text, evidence}`, in the rules' fixed order, made at the request from the run folder's `summary.json` and `model.json` (the model that ran, never the project's current model, which may have changed since) at the thresholds of "Service rules", Finding thresholds; and `issues` the W220 issues of reading those thresholds, usually empty (AKS-135).
  With `values=false` every field stays, but `variables` and `constraints` of `summary`, those of its `trade_off` and of each plan of its `front`, and `variables` and `tight` of an `optimization_result` finding's `evidence`, are empty: they are megabytes for a large plan, and the Model screen's card shows none of them (#1120).
  The service keeps the findings of the last 4 runs asked for, while their files hold 16 MiB at most together, and makes them again when a file of the run or a threshold has changed (#1107).
  `model_changed` is whether the project's `model.json` now differs from the run's in what the run read (#592): not where a component is drawn, a label or a description, the model's `meta` and `format_version`, `run.target`, or an experiment other than the run's; `null` where it cannot be told, as for a chain's member.
  A data file imported again under the same name is not looked at.
  The run folder's model is loaded as the run loaded it except that its `data` references are not checked against the project's data again (the project's files may have changed or gone since, and the rules read no data); the manifest's `seed` stands in for one the file leaves out.
  A run that is not `done` and has no `partial` is 409 with E188; a `summary.json` the strict reader refuses, or one the finding rules cannot read (JSON of another layout), and a run folder `model.json` that cannot be read or loaded are 404 with E185 (AKS-112, review of PR #36, AKS-135, owner to confirm).
- `GET .../tables/{name}`: `format` is `json` when absent; another value is 400 with E184.
  `json` gives an array with one object per row, keyed by the table's columns, a NaN value as `null`; `csv` gives `text/csv` in UTF-8 with a header row, a NaN value as an empty field and floats written as the shortest text that reads back to the same float.
  A name other than `replications`, `timeseries` and `convergence`, a table the run does not have (an optimization run has none) or one that cannot be read is 404 with E185; a run that is not `done` and has no `partial` is 409 with E188 (AKS-112, owner to confirm).
  Since M23h the table is read under a limit (#563): the Parquet file's footer is read first, and a table of more than 2,000,000 rows, or whose columns hold more than 256 MiB uncompressed by the footer's own count, is a table that cannot be read, 404 with E185, its message giving the row count or size and the limit; nothing of it is decoded.
  A footer that cannot be read, or that names other columns or types than spec 1's layout for that table, is the same.
  A footer can state less than its data decodes to, so while the rows are decoded they are counted against the same two limits, a text once for every row that has it and at its size as written in the answer, and the table is refused the same way once one is passed; so is a table with a text of more than 4,096 bytes in UTF-8 (a run writes scenario ids, metric names and units, all far shorter).
  The file is read in the decode worker ("Service rules"; #561), under 4 GiB and 300 s; a worker that is stopped at a limit, or ends by a signal, is a table that cannot be read, 404 with E185.
  The message says what is known: that the run has no file for the table, that the system would not open the file and why, that no worker could be started, or that its turn to be read did not come (#655), none of which is called damage.
  A read that a stop of the service ends is not one of these answers: it says nothing of the table (#638).
  The run's `summary.json` is not affected and still shows its key numbers.
  A part of a table is read under the same limits, which then count only the rows answered, so it can be of a table of any length (#606, M21a; `docs/decisions/2026-12-26-a-table-by-parts-and-its-csv-from-a-file.md`).
  `scenario`, `replication` and `metric` keep the rows with that value; of these, `points` (1 to 10,000, for `timeseries` and `convergence`) keeps at most that many of each scenario's, replication's and metric's rows, evenly spread by their place with the first and the last (one point is the last); and of what is left, `offset` and `limit` (1 to 2,000,000) give a page, in the table's order.
  A value that is not a whole number in its range, `points` for `replications` or `replication` for `convergence`, is 400 with E184, one issue for each; a page past the last row, or a name no row has, is an empty table.
  CSV has no limit on its rows and one of 4 GiB on what its columns hold: the worker writes it to a temporary file of the service's, a batch of rows at a time, and the service sends that file once it is whole, so a refusal is still 404 with E185, as is a disk without room for it, and neither process holds the text.
  `convergence` is computed from `replications` when asked, in the decode worker, and never stored: the average and half-width of each metric over a scenario's first 2 to N replications (#269; `docs/decisions/2026-12-17-a-convergence-table-from-the-service.md`).
  The limits above count the rows of `replications` it reads, and only the estimates of the page asked for are worked out: the whole table of a metric takes a time that grows with the square of its repeat runs, so the interface asks for 200 `points`; a run without that table, or whose summary has no confidence level, is 404 with E185.

`tests/service/test_routes.py` lists the application's routes and asserts the set equals this table, both ways; each row also has at least one request test.
How it is checked (AKS-114, owner to confirm): the test reads this table from this file when it runs; the application's routes are listed with a WebSocket route as `GET`, as the table writes it.
A request test is a request in `tests/service/` that the service's router matched to the row's route with the row's method, so a request refused by the hardening rules (401, 403, a bad `X-Client`), one to an unknown path and one with another method do not count; every test client in `tests/service/` records the routes its requests reach, and the last test of the session asserts that every row was reached (a session that runs only part of `tests/service/` makes that record in a separate run of all of it).

### Model edits

An edit is rejected only when it cannot be applied: unknown or duplicate component id, unknown type, an unknown parameter or experiment named by `remove_parameter`, `remove_experiment`, `set_scenario` or `remove_scenario`, a new parameter without `value` and `type`, a `path` whose parent does not exist, and for the edits that remove (#262) a `path` or `field` that names nothing the model holds, a `field` of `remove_parameter_field` other than `min`, `max` or `unit` (#530) or of `remove_experiment_field` other than the fields `set_experiment` sets, or a removal that leaves the model failing the schema pass.
Rejections are issue objects with code E180 and `path` `/edits/<n>`; the batch is then not applied and the response is 400.
A batch that applies is saved even if validation then reports errors; the response is 200 with the model, its revision and the issues.
So a `set_parameter` whose `value`, `min` or `max` is not of its parameter's `type` and `unit` (a plain number for a time or a rate, a time for a rate) is saved, and the response carries the meaning error, E123 or E140, at `/parameters/<id>/value` (or `min`, `max`), for the writer to show (#524).
`PUT .../model` follows the same principle: the file is saved when it passes the schema pass, and the response carries the meaning-pass issues; a schema failure (E100, E101) returns 400 with those issues and saves nothing.
422 is returned only by `POST .../runs`.
The interface and the MCP server both use this one mechanism.

How edits are written and applied (AKS-111, owner to confirm):

- **Shape.** Each edit is an object whose key `edit` names its kind, with the fields of the table and no others.
  `id`, `new_id`, `type`, `from`, `to`, `experiment_id` and `field` are text; `params`, `ui` and `set` are objects; `path` is a JSON Pointer (RFC 6901) as text; `label` is text or `null`; `value`, and the fields of `set_parameter` and `set_experiment` other than `id`, take any JSON value.
  No field may hold a number JSON cannot hold once read (such as `1e400`), or text that is not valid Unicode.
  `edits` holds at least one edit.
  An edit of another shape is 400 with E184, one issue per problem at `/edits/<n>` or `/edits/<n>/<field>`, and nothing is applied: these problems do not depend on the model.
- **Order.** The edits are applied in order, each to the model the earlier ones left.
  The first edit that cannot be applied is reported, as one E180 issue.
  An `id` names the first component, experiment or scenario with that id.
  Since a batch may pass through states the schema pass would refuse, an edit meets the model in any shape: a list or object it must change is created when absent and cannot be applied when it is of another kind (E180), what it only reads is skipped where it cannot be read, and an edit is always applied or rejected with E180, never answered with 500 (review of PR #35).
- **Pointers.** In a `path`, an array is addressed by an index without leading zeros; `set_setting` and `set_path` replace the entry at an index, and append at `-` or at the array's length.
  A `path` of `""` names no setting or key and cannot be applied.
  `set_path` and `remove_path` reach `/meta`, `/run`, `/objectives`, `/constraints` and `/experiments/<n>/search`, and in an `optimization` model `/variables`, `/objective`, `/sets`, `/tables` (the last two since AKS-123), `/trade_off` (#118, so that a member renamed or removed is so in its goals too) and `/solver` (#416), and in a `system_dynamics` model `/time_unit` (#538, from M23a), and what lies below them; another `path` cannot be applied.
  A `remove_path` of `/time_unit` fails the schema pass (E180), since the key is required.
  `remove_path` cannot be applied to a `path` that does not exist.
- **Schema.** A batch whose result would not pass the schema pass cannot be applied, so `model.json` always passes it: E180 is reported at the edit after the last one that left the model passing, and its message gives the first schema issue.
  Examples: `set_path` of `/meta/name` to a number, `remove_path` of `/meta`, `connect` or `set_experiment` in an `optimization` model.
- **Names.** `set_scenario` cannot be applied when its `set` names a parameter the model does not have, and `remove_scenario` when the experiment has no scenario of that `id`.
  `connect` and `disconnect` name ports, not component ids: a `connect` to an unknown component or port is applied and the meaning pass reports it (E130), and a `disconnect` of a port with no connection changes nothing.
  A `connect` leaves exactly one connection from its `from`.
  `remove_component` removes every connection whose `from` or `to` names the component; settings and metrics that still name it are reported by the meaning pass (E124, E174).
  `rename_component` rewrites the component part of connection ends, every setting its type declares as naming a component (`pool`, `target`) that names it, and every objective and constraint `metric` that starts with `<id>.`; a `new_id` that another component has cannot be applied.
  `remove_parameter` treats as references a `{"$param": id}` in any component setting, a scenario `set` key and a `search.variables` entry.
  `set_parameter` and `set_experiment` set fields and never remove one.
- **Domain.** No edit changes `domain`.
  A project's domain is chosen when it is created (`domain` on `POST /v1/projects`) and changes only by writing a whole model with `PUT .../model`, which closes the gap the owner design review left for M6.

| Edit | Fields |
| --- | --- |
| `add_component` | `id`, `type`, `params`, optional `ui` |
| `remove_component` | `id`; its connections are removed with it, and the ways to it from other places (`distance_to`, `time_to`; `domains/routing.md`) |
| `rename_component` | `id`, `new_id`; rewrites connections, `schedule`, `opening_hours` and `failure` targets, `pool` references, objectives and constraints |
| `set_setting` | `id`, `path`, `value`; `path` is a JSON Pointer relative to the component's `params`, for example `/service/mean`; the last segment may be new, every earlier one must exist |
| `remove_setting` | `id`, `path`; removes the value at `path`, a JSON Pointer relative to the component's `params` as for `set_setting`, which must exist; an array item closes the gap. A required setting may be removed: validation afterwards reports it, as for any value it refuses (#262) |
| `connect` | `from`, `to`; if `from` is already connected, the old connection is replaced |
| `disconnect` | `from` |
| `set_parameter` | `id` and any of `value`, `type`, `unit`, `min`, `max`; a new `id` creates the parameter and then needs `value` and `type`. `unit` is a `quantity` parameter's unit (spec 5 "Parameters", format 0.17), so a parameter can be a rate (`1/d`) or a physical setting; loading checks it as for a file (E152 where its dimension does not fit the place that uses it), and an edit that brings it into a file of an older minor raises the file to 0.17 (#530) |
| `remove_parameter_field` | `id`, `field`; removes the parameter's `min`, `max` (#262) or `unit` (#530), which it must hold; `value` and `type` are not removed (E180) |
| `remove_parameter` | `id`; E180 if referenced |
| `set_experiment` | `id` and any experiment fields; a new `id` creates the experiment, and fields not given take the values of the `base` experiment of a new project (`length` 24 h, `warmup` 0 s, `replications` 30). The fields include `time_step`, and in a stepped domain (spec 5: `system_dynamics`, `agent`) a new experiment starts instead from the `length` and `time_step` of the model's first experiment, or when it has none from those of a new project (100 d, at 0.25 d in `system_dynamics` and 1 d in `agent`); in `agent` it has `replications` 30, and in neither a `warmup` (#807). In a domain that does not allow `time_step` the edit fails the schema pass (E180) |
| `remove_experiment_field` | `id`, `field`; removes one of the fields `set_experiment` sets (`length`, `warmup`, `replications`, `seed`, `scenarios`, `confidence`, `time_step`, `record_interval`, `search`), which the experiment must hold; removing a required one fails the schema pass (E180) (#262) |
| `remove_experiment` | `id` |
| `set_scenario` | `experiment_id`, `id`, `set` |
| `remove_scenario` | `experiment_id`, `id` |
| `set_path` | `path`, `value`; JSON Pointer on the whole model, for `meta`, `run`, `objectives`, `constraints`, `search`, and in an `optimization` model `variables`, `objective`, `sets`, `tables` and `solver`, and in a `system_dynamics` model `time_unit` (#807) |
| `remove_path` | `path`; JSON Pointer on the whole model, as `set_path` |
| `set_ui` | `id`, `ui` |
| `set_label` | `id`, `label`; a `label` of `null` removes it |

### Status codes and errors

| Code | When |
| --- | --- |
| 200 | Success |
| 202 | Run accepted |
| 400 | Request malformed (E184); an edit that cannot be applied (E180); a model file that fails the schema pass (E100, E101); a project folder that cannot be used (E186); a data file that cannot be imported or a column that cannot be fitted (E189) |
| 401 | Token missing or wrong |
| 404 | Project, run, table, data file or interface file not found |
| 409 | Action not allowed in the run's current state (E188), or the model revision has changed (E181) |
| 422 | `POST .../runs` only: the model has validation errors; the body lists the issues |
| 403 | Refused by the hardening rules: `Host` or WebSocket `Origin` not allowed (E183) |
| 405 | Method not allowed on a documented path (E185) |
| 500 | The service failed; the details are in its log, never in the body (E187) |

Every error body is `{"error": {"code", "message"}, "issues": [...]}`, where issues use the spec 1 issue object.
`error.code` is a spec 1 code (AKS-110, owner to confirm): E182 for 401, E183 for 403, E184 for a malformed request (body not JSON, a field missing, unknown or of the wrong kind, a bad `X-Client`), E185 for an unknown project, template, component type or path (404) or method (405), E186 for a project folder that cannot be used (400), E187 for 500, and the codes the rows above name: E180 at `/edits/<n>` and the E100 or E101 issues of a `PUT` are listed in `issues`, and a 409 with E181 has none (AKS-111, owner to confirm); E188 for a 409 of the run endpoints, and for a 422 the first error's code (E172 for a target), its issues listed (AKS-112, owner to confirm); E189 for a data file or column that cannot be used, its `issues` one issue whose `path` is `/file` or `/column` (AKS-113, owner to confirm).
A refused upload that names a workbook's worksheets, E184 at `/sheet` for a worksheet the workbook lacks or E189 at `/file` for a workbook of more than one whose worksheet cannot be read, adds `sheets` (the data notes); no other refusal has it.
For E184 `issues` holds one issue per problem, its `path` a JSON Pointer into the request body as E180's `/edits/<n>` is; otherwise `issues` is empty unless the row says it lists them.

### Progress events

```json
{"type": "progress", "fraction": 0.4, "message": "Scenario 1 of 2, replication 12 of 30"}
{"type": "metrics", "scenario": "default", "values": {"till.wait.mean": {"mean": 268.1, "half_width": 31.2, "unit": "s", "n": 12}}, "measures": 13, "finished": 12, "planned": 30}
{"type": "candidate", "scenario": null, "candidate": 3, "values": {"tills": {"value": 4, "unit": "1"}}, "objectives": {"till.wait.mean": {"value": 41.5, "unit": "s"}}, "feasible": true}
{"type": "state", "state": "done"}
```

On connection the stream first sends `{"type": "state", ...}` and the latest `progress` event, then live events; after a terminal state the server sends it and closes.
A client may connect at any time, including after `done`.

How the stream is built (AKS-112, owner to confirm): after the token message (as for every WebSocket), a run that cannot be found closes the connection with 1008 and the reason `E185`.
The first two events are the run's state and progress at one instant, so no change is missed or sent twice: an event that changed them before that instant is not sent, and every later one is.
`progress` is `{"type": "progress", "fraction", "message"}`, the first of a run that has not ended also with `age_s`, how long ago in seconds the fraction came (#592), with the manifest's `fraction` and `message` as "A run as the run endpoints show it" defines it; live `progress` events follow every report of the adapter (for a search, the weighted fraction and the "Search, candidate n" or "Confirmation, candidate n" message of spec 2).
After the final state the server closes with 1000; a run already final sends its state and progress and closes.
A final state is made visible (the run endpoints, this stream, the project's `run` events) only once the run has finished on disk and freed its queue place (spec 1 "Finishing order"); until then the run endpoints show the run as last published, so a stream opened while the manifest is already final starts from `running` and then sends the final state, once (CI on PR #36, owner to confirm).
`metrics` events give a scenario's key numbers from its finished replications (#116; `docs/decisions/2026-12-17-live-numbers-from-finished-replications.md`): `{"type": "metrics", "scenario", "values", "measures", "finished", "planned"}`, where `values` holds each metric as `summary.json` does (`{mean, half_width, unit, n}`), worked out by the summary's code, so that the last ones equal the summary's; `finished` of `planned` replications have finished; and `measures` is how many metrics the scenario has, of which `values` holds the first 300, both without the shares of a station's time (`state.*` and `utilization.working`, #820), the percentiles of waits and times and `model.wip.start` (#819).
One is sent for each scenario at most every 2 s, less often where the sums take long, and one after its last replication, unless the run ends before its sums are made; a run that is being stopped sends no more.
An average or a half-width that no float holds is `null`.
The process adapter gives them, on this machine or a remote host; an `optimization` run has no replications, and the other adapters send none yet.
`candidate` events give a search's candidates as their search stage ends, each once and in order: `{"type": "candidate", "scenario", "candidate", "values", "objectives", "feasible"}`, with `candidate` from 0 (the baseline), `values` and `objectives` by name as `{value, unit}` in SI units, `feasible` whether every limit is met, and `scenario` `null` unless the search is made in each scenario; `values` has the first 300 variables, one that no float holds with the value `null`; a search sends no `metrics` events.
A stream opened during a run gets, after the state and the progress, the latest `metrics` event of each scenario (of the last 100 to begin) and the last 1,000 `candidate` events.
What the client sends after the token is ignored.

### Project folder

```text
<project>/
  project.json    id, name, created, layout_version, model_revision, model_sha256
  model.json      the current model
  data/           imported files, unchanged, plus a column index
  runs/           one folder per run, as in spec 1
  index.sqlite    run index, rebuilt from runs/ if missing
```

`index.sqlite` is a cache: the run ids of `runs/` in the order the runs were accepted, with `created` and `experiment_id`.
The manifests are the source of truth, so a run's state is always read from its `manifest.json`.
When the service first uses a project's runs (on start for every registered project), it rebuilds the index if it is missing or cannot be read (in the order of `created`, then `run_id`), adds the run folders it lacks and drops those that are gone (AKS-112, owner to confirm).

`project.json` holds `{id, name, created, layout_version, model_revision, model_sha256}`; `id` is a UUID4 string and is `pid`; `model_sha256` is 64 lower-case hexadecimal digits, read as absent when it is anything else, and no route returns it ("Revision").
The model's own `format_version` is inside `model.json`.
`created` is ISO 8601 UTC ending in `Z`; `layout_version` is 1 for the layout above; `model_revision` is 0 for a new project (AKS-110).
Every number the service reads from disk and then uses has a declared kind and range (review of PR #36, owner to confirm): `layout_version` is a whole number from 1 and `model_revision` one from 0, each at most 2⁶³ − 1; a `bool`, a float, text or a value out of range makes `project.json` unreadable (E186).
A write that would take the revision past 2⁶³ − 1 is 400 with E186 and saves nothing.

`data/` holds each imported file under its name, unchanged, and the column index `data/index.json`: `{"index_version": 1, "files": [...]}`, each file as `GET .../data` lists it.
The index is read by the strict reader, with every number of a declared kind and range (`size` and `rows` whole numbers from 0 to 2⁶³ − 1, `sha256` 64 lower-case hexadecimal digits, `type` one of the three words, `unit` a Phase 1 time unit or `null`, `largest` a finite number from 0 for a `number` column and `null` otherwise, `encoding` and `delimiter` text or `null` for a CSV and `null` for an Excel or Parquet file, each absent from an entry written before #260, which is read as UTF-8 and a comma; an `encoding` or `delimiter` outside the lists keeps the entry, and a fit or a run that reads the file is E189 at the column, never reading it with another; a column the index lists that the file, read with the recorded values, does not have or that does not hold numbers is E189 at `/column` for a fit and E162 at the reference's `column` for a run, review of PR #484; `sheet` is the worksheet an Excel file was imported from, and a fit and a run read that worksheet, not the first; a worksheet the workbook no longer has, which only an edited index can name since the bytes' SHA-256 is the one imported, is E189 at `/file` for a fit and E162 at the reference's `column` for a run, review of PR #489); an index that cannot be read, or holds a name the naming rule refuses, is taken as empty, so every `data` reference is E162 until the files are imported again, which writes a new index (AKS-113, owner to confirm).

The folder is plain files so it can be copied, zipped or put under version control.
The project folder, not the model file alone, is the unit to share when a model uses imported data; "Export project" produces a zip of the project folder through `GET /v1/projects/{pid}/export` (AKS-138), which leaves out `index.sqlite` and the runs that have not ended, and `POST /v1/projects/import` opens it again (#825).

### Domains the interface opens

One row per `domain` the service takes (`POST /v1/projects`), with how the Canvas screen shows it, or will, and whether that is built.
"Canvas behaviour" holds the rules; a domain is added here when its adapter lands.

| Domain | Shown as | Changed in the interface | State |
| --- | --- | --- | --- |
| `process` | Blocks and connections | On the canvas and in the side panel | Built (M9) |
| `optimization` | A Table view and a Diagram view | In the Table view | Built (M9) |
| `system_dynamics` | A stock-and-flow diagram | On the canvas and in the side panel | Built (#585) |
| `agent` | Populations with their states and transitions | On the canvas and in the side panel | Built (#586) |
| `routing` | Its own rows and forms: stops, vehicles, depots (`domains/routing.md` "In the app") | On the Model screen; a table of distances in the model file or by an assistant | Built (#627) |
| `chain` | The read-only outline | Not in the interface: by an assistant or in the model file | Built (#581); a read-only drawing of a chain's members and links is planned in M23b (#588) |
| `physical` (M25), `multibody` (M25a) | The read-only outline, until each has a notation | Not in the interface until then | Not built, and the service does not take them yet; each notation is written with its domain's milestone (spec 5 "New engine adapters") |
| Any other domain (an extension's) | The read-only outline | Not on the Canvas; its experiments under Study (#604) | Built (#581; "Canvas behaviour", A domain the Canvas cannot draw) |

"New empty project" offers `process`, `optimization`, `system_dynamics`, `agent` and `routing`, and after them each domain that an extension adds, by its words (`x-domains` of `GET /v1/schema`; #604), whose model opens as the outline.
Home's gallery leaves out the templates of the other domains (#537), so such a model reaches the interface from Recent projects or "Open a project".

### Canvas behaviour

These are functional rules.
Visual design is covered by the checklist below.
The rules from Single source to External edits hold for every domain.
What differs between domains is its notation: what is drawn, what the palette offers and which edits an action sends.
Each notation has its own rule below.

- **Single source.** The canvas shows the model file and nothing else.
  Every canvas action is one or more model edits.
  Everything drawn stands for a place in the model file, or is read from one: a line that is read from a value (a link read from an expression, a line read from a coefficient) is never stored, cannot be changed on the canvas, and changes only when that value does.
- **Notations** (#538; the list of notations is built, `ui/src/canvas/notations/registry.ts`, #580; built with the domains' drawings, #581 to #586).
  The model's `domain` chooses the notation.
  A notation says what is drawn as a node and what as a line, what the palette offers, which items a line may join, which edits each action sends, what the side panel shows for a selection, where a node without a stored place is put, and how each node and line is named in words.
  A notation holds no state and sends nothing itself: every action is a batch of the edits of "Model edits", one undo step, under the Save rule, and no notation writes a whole model.
  The palette lists the component types of `GET /v1/schema` whose `domain` is the model's, so it never offers a type of another domain.
  A domain is named in one place in the interface, the list of notations; the screens ask it, and none compares a domain's name itself.
- **Views.** A notation has one view or more of the same model, with a switch when there are several: the graph of a `process`, `system_dynamics` or `agent` model; the Table and the Diagram of an `optimization` model; the rows of a `routing` model; the outline of a domain without a notation.
  The top bar (the save state, Undo and Redo, the changes to review, Run and its "Run options"), the side panel, the problems list and the notices are the same in every view of every domain.
  The drawing takes the whole Model screen, at least 85% of the window at 1,280 × 800 and 1,920 × 1,080 while nothing is selected (#1064; `docs/decisions/2026-12-26-panes-over-the-drawing-and-a-readable-opening.md`).
  What else the screen shows with a model drawn as a graph lies over the drawing and never beside it, so that nothing that opens or closes changes the drawing's size: the block types, as a strip of icons 52 px wide that opens to their names; the side panel, while something is selected, a lesson or a review is open, or the project's name in the top bar is chosen, which shows the model; the problems list, while there are problems; the answer card, after a run; and the minimap, while part of the drawing is outside the view.
  The experiment, the fidelity and "Run on" are chosen under "Run options" beside Run, each only where the model's domain has it: a plan has "Run on" alone, and is told that it runs on this computer while there is no remote host.
  What the next run has that is not as usual (an experiment other than the default, a sketch, a remote host) is said in the bar, before Undo, so that no button moves while the bar fits on one line: "Next run: rush, Sketch".
  An item that is selected or takes the keyboard focus is moved clear of what lies over the drawing.
  "Open the model" on "Your numbers" (spec 4 "Build mode") opens it with the model shown in the side panel.
  A plan and the outline are rows, which nothing should cover: the problems list and, after a run, the answer card stand under them and take their own room, and a lesson beside them; the rows keep at least 14 rem of the height, and where that leaves too little the screen scrolls.
  The outline has no strip, and its details panel stands beside the rows only while a row is selected; Close or Escape lets the row go, and the keyboard stays on its name, or on the rows where that is not shown.
  With the model shown the side panel begins with the model itself (#845): its name, its question (the first sentence of `meta.description`, the rest under "More about this model"), the run length of the experiment chosen, the key measure and the answer of the project's newest `done` run, with a way to its results.
  The key measure is the one that the run's `answer` states (spec 4 "What a run answers"; #595), else the first of average wait, average time in the system, throughput and average queue length that the run's first option has, else its first metric; the answer is the headline of Results, after the messages of the run's warnings (#1017).
  Under it stands the "Runs" section of the Experiment screen for the same experiment: how many runs Run starts, and how long they take; Run names the number when the pointer is on it (#636).
  In a window under 768 px wide, whatever the text size, the screens that change the model say that editing needs a wide window and that Results reads well in this one; it can be dismissed, and nothing is taken away.
- **After a run** (#269; `docs/decisions/2026-12-26-the-last-run-on-the-canvas.md`).
  The Canvas of a `process` model shows the project's newest `done` run in its blocks, from the summary the side panel already reads: a ring with the busy share, the average wait, the mean number of items that arrived at a source and went out at a sink (those inside a batch or an assembly counted each), and "Bottleneck" with an icon on the block that finding names.
  The same is said in words after the block's name, for a screen reader.
  Over the bottom of every model drawn as a graph, and under a plan and the outline, one answer card (#1064) gives the headline of Results, after the messages of the run's warnings; the run by when it was asked for (`created`); and the option, picked there where the run has several and the choice changes what is shown.
  "Hide the run" takes the card and the marks away until "Show the last run" or until the Canvas is opened again, and "See all results" opens Results.
  A chain has the answer of its last model, by that model's name; a run of another of its models is never given as the answer.
  The card says only what a finding or a warning says; it offers a next step only where a finding names the setting to change, which none does yet.
  A plan, a fleet and the outline ask for it once the model has been checked, so that a large plan opens without waiting for its last run (#1107); where the check took long, once the model has then rested for a while, so that the first edit does not wait either (#1120).
  When the model has changed since (`model_changed`, asked again after each change), the marks are muted, the "Bottleneck" chip is dashed, and the card and each block say so.
  Nothing of it is in the model file.
- **Add.** Dragging an item from the palette adds it with a generated id, such as `server_2`, and default settings.
  An item is added as its notation says: for most, one `add_component`.
  How (AKS-136, owner to confirm): the id is `<type>_<n>`, `n` one more than the highest number any component id of that form holds (so a deleted block's id is not given to the next, and a renamed block's is not taken); the edit is `add_component` with `params` `{}` and `ui` `{"x", "y"}` at the drop point.
  A setting the type gives a default is left out, since an absent setting takes its default (spec 1), and a required setting with no default is left out too, so validation reports it (E122) until the user fills it in; a block therefore writes only what the model needs.
  One exception: a new branch starts with `rule` `least_busy`, which counts the items in service too (#827; spec 2 "Branch rules").
  The side panel says beside `least_busy` and `shortest_queue` which items each counts.
  While it is dragged the canvas shows where it will land.
  A `process` block with one input and one output that is let go on a connection joins it: the same batch adds the block and sends `connect` from the connection's `from` to the block's input and from the block's output to the connection's `to`, one undo step (M23i, #715; `docs/decisions/2026-12-24-a-block-joins-the-line-it-lands-on.md`).
  Where the gap is too short for it, the same batch moves the blocks after it with `set_ui`, each no further than it must (`docs/decisions/2026-12-25-a-joining-block-makes-room.md`).
- **To fill in** (owner decision #600, option A, judge decision of 2026-12-17; `docs/decisions/2026-12-27-to-fill-in.md`).
  Interface only: Add, `add_component`, the validation codes and messages of `/v1` and MCP, and the model file are unchanged, and nothing about the state is saved.
  It is derived from the last validation by one helper with one list of codes: an issue is "to fill in" when it is E122 and its path names a setting, or a required key of an object setting, that the file does not hold.
  So is E160 for a key of a distribution that the file does not hold, as the mean of one just chosen, and in a plan E179 for a limit that counts no decision.
  In a routing model E550, for the depot, the stop or the vehicle that it has none of, is to fill in too, and Run says which to add (#627).
  E122 for an entry missing from a table that is there (a branch route with no weight or match, a place with a distance and no time) is not: that, and every other code, is an error.
  So it holds for any model that validates so, a reloaded project or an outside edit among them, not only for a block just added.
  Such an issue is shown with no error styling and no error text: the field and the block each carry a text label "To fill in" and an icon, not colour alone, and a screen reader hears the field as required and not yet set; Problems lists these items in a group of their own below the errors, each once.
  A value the user typed that is wrong is an error at once.
  Run stays unavailable while anything is to fill in, with a reason that counts what is left ("3 settings to fill in before you can run") and leads to the first one; `POST .../runs` would answer 422 as before.
  Pressing Run in that state is the first Run attempt: from then, until the fields are filled or the screen is reloaded, the same fields are shown with error emphasis.
  That latch is view state and is not saved.
  Starting values on add (option B) were not taken; the verdict on #600 says what would reopen it.
- **Positions.** A node's place is its component's `ui` `{"x", "y"}`, in canvas pixels at 100% zoom and 100% text, written with `set_ui`.
  The whole drawing grows with the text size: places and sizes alike, so no two items come to overlap (`docs/decisions/2026-12-25-the-drawing-grows-with-the-text.md`).
  That edit replaces the component's `ui` whole, so the interface sends the whole object: the keys the component holds, copied, with the one place changed.
  A client that sends only `{"x", "y"}` drops every other key, a population's `states` among them.
  A node that is not a component (an agent state, the cloud at a flow's open end) has its place under the `ui` of the component it belongs to (spec 1 "Components and ports"; owner decision, `docs/decisions/2026-12-17-canvas-notations.md`).
  A model whose components hold no place is laid out by its notation: the same model always gives the same picture, no two nodes share a place, and nothing is written until the user moves a node, which then writes that node's place only.
  The layout is a layered placement the interface holds itself (ranks from the flows or transitions, order from the model); no layout library is added.
  In a `process` model a pool, schedule, opening-hours block or failure stands under or over the block it serves (the first of several), and a line of more than five blocks goes on in the next row.
  "Tidy", beside "Fit", moves every item to its place in that layout, in one undo step (#817; `docs/decisions/2026-12-25-places-and-tidy.md`).
  A `process` line that a block stands in the way of turns beside that block, and one that leads back runs under or over the blocks it passes (#817).
- **View.** The "Fit" button and Ctrl+0 are one fit: the whole model, no larger than 100%, with no block under what lies over the drawing, as far as the canvas has the room (M23i, #753; `docs/decisions/2026-12-25-one-fit-for-the-canvas.md`).
  The opening view is the same fit, but does not go below the zoom at which the drawing's smallest text is 11 px (#1030): a model that needs less opens at that zoom on the start of its flow, and a button beside the zoom controls, "N outside the view", shows the whole model as "Fit" and Ctrl+0 do.
  While the user has not moved the view, a change of the canvas's size fits the drawing again by the same rule, and so does a notice, the answer card, the problems list or the names of the block types when it comes over a block; the side panel never does, nor does what comes while a side panel that opened later is open, and a view the user moved stays.
  While a side panel that opened later is open what comes over the drawing does not fit it again: the selected item is moved clear.
  A fit the canvas makes by itself is clear of the panel where that takes no smaller zoom, or where the panel has been open from the start, as in a lesson, and else leaves the panel out of account; a line counts as clear when its middle is.
  Once it has opened, the view never moves by itself while a button of the pointer is down, so that what is dragged stays under it.
- **Connect.** A line is made by dragging from one end to the other, or by choosing one end and then the other; only ends the notation allows are offered.
  What is sent depends on where the model keeps the link: `connect` for an entry of `connections`; `set_setting` for a setting that names another item (a server's `pool`, a flow's `from`, a transition's `to`); `add_component` where the line is itself a component (a flow, a transition).
  In a `process` model, dragging from an output port to an input port sends `connect`, and dragging from an output port that is already connected replaces its connection.
  Every link that is a setting can also be set from that setting's field in the side panel.
- **Delete.** Removes the selection and what cannot stand without it, after a confirmation the user can turn off in Settings (on by default): a block's connections; an agent state's transitions.
  The confirmation lists what goes.
  What is only named by something that stays is left, and validation reports it (E124, E402).
- **A file that breaks the schema** (#751).
  A `model.json` edited by hand can hold an E100 anywhere; the Canvas still opens and lists the problems.
  It draws the parts it can read: a block or experiment with no text for its `id`, a connection without both ends, and a parameter that is not an object are left out, and a block's field of another kind reads as absent (a `type` as "unknown").
  It changes nothing in the file.
- **Undo and redo.** At least 100 steps, covering every model edit.
  Each step stores the model as it was; undo and redo write the stored model with `PUT .../model` and `base_revision`, because some edits (such as `set_setting` creating a new key) have no inverse edit.
  The number of steps is Settings' `undo_steps`, or the tier's recommendation when it is `null` (AKS-136).
  Undo and Redo name their step in words: a setting's change as "set capacity of till", "clear discipline of server_1", "add to shifts of rota", "try a change to mean of service of till" or, on the Data screen, "use minutes for service of till" (its notice "Set service of till to use the data of minutes as it is.", led by a verb so a key a user named keeps its form), from the innermost part out, a list entry by its place ("capacity of shift 1 of rota", also where the block is no longer there to read) and a key a user named as written ("2 of parts of assemble_1"), never as a JSON pointer; the review's changed fields are named the same way ("mean of service: 1 min → 2 min"), with the field's path as its tooltip (#264).
- **A parameter's unit** (#584).
  The Parameters panel gains a unit field for a parameter of type `quantity`: it writes `unit` with `set_parameter` and clears it with `remove_parameter_field` (#530), one undo step each, and shows the service's issue for it (E123 at `/parameters/<id>/unit`: a word that is not a unit, or a unit on another type; E152, a unit of the wrong dimension, shows on the settings that use the parameter).
  Without it the interface cannot make a rate such as `1/d`, which the spec 5 templates hold.
- **Clearing.** Clearing an optional component setting removes it with `remove_setting`, and clearing a parameter's `min` or `max` with `remove_parameter_field`, each one undo step like any edit (#262).
  No screen writes a whole model: only undo, redo, Reject (but a rename's, which is `rename_component`) and Reject all do ("External edits"), with `PUT .../model` and `base_revision` (AKS-136, owner to confirm).
- **Save.** Automatic after every edit.
  There is no save button.
  One write at a time: while a write (or a reload of the model) awaits its answer, the canvas takes no other change, so every action is computed from the model shown, which holds every accepted write; its model-changing controls are unavailable but keep the focus, a text field's commit is refused, the field shows the saved value again and a notice says the change was not saved because the canvas was saving and to make it again (nothing is kept or sent later), and the save state shows "Saving…" (AKS-136, review of PR #45, owner to confirm).
  A text or a choice given in a plan's Table view or in the Parameters panel is the exception: it waits its turn and is saved after that write, in the order given, each one undo step built from the model as it then is, in the row it was given for even when that write renames the row or removes another (M23i, #795).
  A row is known by what each write did to it, so two rows of one name are told apart; a write of the whole model (Reject, Reject all, another client's) is followed by the names that one row has, and a value whose row cannot be told from another is not saved but told.
  Such a value that cannot be saved (the service refuses it, its row was removed, even while it is still being typed, or another client changed the model first) is told with its field, what was typed and why, "Not saved: Gap limit, "0.01"." and the reason, until it is dismissed or that field is saved.
  While a write gets no answer from the service, the canvas is read-only and the same write is retried every 2 seconds (owner design review, choice 8; AKS-136).
  A wait of more than one second, to save, to check, to load the model or to read the results, shows the seconds it has taken beside what is awaited (M23i, #696).
- **Validate.** Runs half a second after the last edit.
  Issues appear as a marker on the block and in a list; selecting a list entry selects the block.
  The list holds 25 issues at a time, and so does the Parameters panel its parameters, which with more than 25 has a filter by id; an entry about a parameter turns to it and focuses the field it names, and a parameter just added is turned to (M23i, #752).
- **Run.** Disabled while errors exist, or while a write or validation is pending, with the reason shown (owner design review, choice 9; AKS-136); and while the last validation gives W204, a `process` model with no blocks, with the reason "Add a block to run the model."
  Validation gives W204 only for a `process` model, and an empty `system_dynamics` or `agent` model loads with no issue ("Endpoints"), so for those the interface holds Run back itself while the model has no components, whatever validation says, with the reason in its notation's words ("Add a stock to run the model.", "Add a population to run the model.").
  Run sends the experiment chosen under "Run options" for every domain that has experiments, and none for a domain without them (`optimization`) or a chain.
  The blank canvas shows a short guide to the first block (#95; owner decision #188, option A).
  W204 is not in the run response; carrying warnings there is deferred to #191 (Phase 3).
- **Rename.** Changing a component's id updates its connections and any references to it or to its metrics, in every domain: the side panel's Id field sends `rename_component`, and the service rewrites each connection end, each setting that names the component and each expression that names it.
  A label is set with `set_label` (AKS-136).
- **External edits.** The canvas sends `base_revision` on every write and, on a `model` event whose revision it did not produce, reloads the model and shows a one-line notice naming the client.
  The reload clears the undo and redo history, so an undo cannot silently revert another client's change.
  The canvas marks what the other client added, changed or removed, and the user can accept or reject each change; a rejection is an ordinary write with `base_revision`: the model with that item restored, sent with `PUT .../model`, or for a block's rename the service's `rename_component` back (below).
  How (AKS-137, review of PR #46, owner to confirm): a 409 with E181 is an outside change too, and its notice says the canvas's last change was not saved.
  The notice names each client whose `model` event lies between the revision shown and the one read ("by an assistant (mcp)", "by a script (script)", "in another window (ui)", "by another program" when none is known), and stays until dismissed or replaced.
  The canvas keeps one baseline: the model shown before the first outside change not yet reviewed, with the user's own writes since taken into it, so they are never marked.
  The marks are always the comparison of the baseline with the model shown, item by item by stable id: components by `id`, connections by `from`, parameters by name, experiments, `objectives`, variables, constraints and a chain's `models` by `id`, an `optimization` model's `objective` as one item, and every other top-level key (`meta`, `run`, ...) as one item; a list that is not a list of objects with distinct ids is one item; key order and list order are not changes.
  A block's rename is one change (#263, M9-44): a removed block that, renamed as the service's `rename_component` renames it, is exactly one added block (and no other removed block is), together with every other change the rename alone explains, is listed, accepted and rejected as one item, "Renamed: block till → counter (N references)", marked on the renamed block.
  What a rename explains is read from the component types `GET /v1/schema` describes, as the service's reference walker reads them: a setting whose type marks it `refers_to`, as text or as a list item; an expression setting, by whole names (`$name` is a parameter, `name2` another name); a connection's end and an objective's or constraint's metric, by `<name>.`; a change joins the rename only when the rename explains all of it, and a label, a model's name or any other text equal to the id stays its own change.
  Accept takes the rename into the baseline and writes nothing: the items of its group as shown, and the rename, only the rename, applied to every other item of the baseline that names the old block, as the service's `rename_component` renamed them in the model; what else an outside write changed in such an item stays marked and comes in only by its own Accept (judge's decision (owner-delegated), 2026-12-20).
  Reject sends the service's own `rename_component` back, from the new id to the old, with `base_revision`, one write and one undo step, so the service renames every reference it finds and the interface never writes one it found itself (a refusal, E180, is shown and nothing is written); after any write the baseline takes in each item the write changed that was not marked (the user's own, or accepted), so it is never marked.
  A marked item comes into the baseline only by Accept, with one exception (judge's decision (owner-delegated), 2026-12-14: B, limited to the rename): when the user's own write changes the renamed block of a marked rename, or an item that names that block, the rename is taken into the baseline before the write, the rename applied to every other item of the baseline that names the old block, as the service's rename leaves it (an expression is read by the service's own parse, so one that does not parse stays as written; #642, `tests/fixtures/sd_rename_cases.json`) (only the rename: what else an outside write changed in that item stays marked; #515, `docs/decisions/2026-12-17-b-renames-the-baseline.md`), and a notice says so, "Your change builds on the renamed block, so the rename till → counter was accepted. To take it back, rename the block."
  (each rename taken in is named: "… so the renames arrivals → r2 and till → r1 were accepted. To take them back, rename the blocks."), which stays until dismissed.
  Likewise a marked addition of a block that the user's own write connects to, names in a setting or changes (as the write leaves it, so a disconnect takes nothing in) is taken in before the write, with, in turn, the marked addition or rename that supplies a block an item taken in names (a server's pool, a failure's server, a rename's new name), so a take-in never leaves the baseline naming a block it did not already lack; an added block the write removes is not taken in, and no notice speaks of it, with "Your change builds on the added block n2, so its addition was accepted. To take it back, remove the block."
  (#512, `docs/decisions/2026-12-17-own-write-takes-in-an-added-block.md`).
  Every other marked item still comes in only by Accept.
  The Accept of an item that is not a rename and the Reject of one item never rewrite a name themselves (#498); instead, from the model shown and the baseline, the names of missing blocks are listed with the items holding them (a connection's end, a metric, a setting its type marks `refers_to`), and a Reject of one item is refused when the model it would write names a missing block, and any Accept, a rename's too, when the baseline it would write does, unless the model shown (or, for Accept, the baseline) already names it (judge's decisions (owner-delegated), 2026-12-14, second to fourth).
  A refusal writes nothing, adds no undo step and leaves the marks as they were, and says what to do first: "This change names till, which is now r1. Reject the rename of till → r1 first, or reject all." when a marked rename of that block explains it, "This change names r1, the new name of till. Accept the rename of till → r1 first, or accept all." when the name is a marked rename's new id, else, for a Reject, "This change names till, which is not in the model. Reject all to restore it." and, for an Accept, "This change names exit, which is not in the model. Accept all, or reject all."; a refusal's notice goes with the next write, Accept or Accept all that succeeds, or when the marks change, and dismissing a review notice dismisses it on every screen.
  A metric `model.<measure>` of a process model is the whole model's and names no block.
  A rename's own Reject and Reject all are never refused.
  Reject all writes exactly the baseline; when the baseline names a missing block (an accepted outside change can name one the model never had, and a model opened already naming one does too), a notice names each such item and its block, "Reject all restored the model as it was, and it names blocks it does not have: connection arrivals.out names arrivals.", with no repair.
  A Reject takes in no marked item: another outside change the rename back rewrites, such as a new connection into the renamed block, stays marked until it is accepted or rejected; where the rename back moves an item's key (a connection out of the block, keyed by its `from` end), the item is judged by the one it came from (review of PR #505); the row counts each reference once (a connection keyed by the renamed end is one reference, not its removal and addition); Reject all writes the baseline as before.
  An expression setting is explained when it is exactly what the service's rename writes, read by the service's own parse, so one that does not parse is explained left as written and one the rename would rewrite but the model shows unrenamed is the outside write's own change (#642, review r643a).
  It is read from the same comparison each time, never composed across writes, so renames `till` to `b` to `c` show as one rename of `till` to `c`, and a file edited on disk takes the same path.
  A block is read through the other renames found, so a chain of renames (a server renamed, then the pool it names) is found as renames (review r641b).
  A block renamed and changed in other ways, one of two blocks alike, or a type the schema does not describe stays a removal and an addition (owner-delegated decision on #498; the cases both sides must agree on are `tests/fixtures/rename_cases.json`).
  A later outside change is compared with the same baseline, so changes compose without being tracked one by one, and an item the other client puts back is no longer marked.
  Accept takes that item as shown into the baseline and writes nothing; Accept all makes the model shown the baseline.
  Reject of any other item writes the model shown with that item as in the baseline (a removed one put back at its place in its list), one undo step; Reject all writes the baseline, one undo step.
  Undo and redo restore the review marks rather than infer them: each undo step records the baseline before and after it, and undo or redo puts back, item by item, what the baseline held at the end it returns to, when the baseline still holds what it held at the end the undo or redo leaves; for an item the user decided again since (an Accept), the undo or redo is the user's own write of that item, taken in where it lands, so it is not marked.
  So an undo never moves an outside change into the baseline: undo of a Reject or of Reject all marks the outside change again, as before the Reject, undo of the user's own edit of a marked item leaves it marked, and undo then redo of any step gives back the same marks (#511); an Accept of a rename renames, in the baselines each undo and redo step recorded, every item that names the old block, since no undo takes the Accept back; and when the baseline an undo or redo restores names a block it no longer has, the marked addition or rename that supplies it is taken in, as for the user's own write (review r641b).
  An undo or redo restores each item's value in the baseline, not the list's order, so a later Reject all may write the connections in another order (`docs/decisions/2026-12-20-undo-restores-items-not-list-order.md`).
  Accept and Reject follow the Save rule: while a write awaits its answer they are unavailable.
  Names a model holds (parameter, decision and coefficient names, types, ports) are looked up as own properties only, so `constructor` or `__proto__` is an ordinary name.
- **Optimization models.** The `optimization` notation has two views and no graph that is edited by dragging.
  The Canvas screen of an `optimization` model has a Table view and a Diagram view of the same model, with a switch; the Table view is shown first.
  In the Table view the variables are "Decisions" (name, kind, lower and upper bound), the objective is the "Goal" (maximize or minimize, and one coefficient per decision) and the constraints are "Limits" (name, one coefficient per decision, at most, at least or exactly, and the limit).
  Every change is one batch of `set_path` and `remove_path` edits on `/variables`, `/objective` and `/constraints`, one undo step, under the Save rule.
  "Solver limits" sets the `solver`'s `time_limit` (a time) and `mip_gap` (a share), each optional, with `set_path` on `/solver`, written whole when the model has none (#416).
  Emptying an optional field (a bound, a coefficient) removes it with `remove_path`; a number is sent as a number when it follows spec 1's number grammar and as typed otherwise.
  Renaming a decision also renames its coefficients in the goal and the limits, in the same batch, unless another decision has the new name (the service then reports the duplicate); removing one removes its coefficients with it.
  A new decision is `{"id": "decision_<n>", "type": "continuous"}` and a new limit `{"id": "limit_<n>", "linear": {}, "op": "<=", "rhs": 0}` (the schema needs `op` and `rhs`), `n` as in Add.
  A field shows the issues whose `path` names it.
  The Diagram view draws each decision as a card on the left and the goal and each limit as a card on the right, with a line from a decision to each card whose coefficients name it, labelled with the coefficient; the layout is computed and nothing about it is stored, and choosing a card opens its row in the Table view.
  No coefficient lies over another: one with no room on its line is not written there, and is read in the card's words or the Table view; what a card cuts is shown whole beside it on hover and on focus, and words longer than the room there scroll, by the wheel or, while the card has the focus, by the arrow keys, Page Up, Page Down, Home and End (M23i, #796).
  The tables of the Table view scroll in their own boxes, with the header and the Name column in view and a field that takes the focus from the keyboard clear of both, and the page does not scroll sideways (M23i, #796).
  The screen has no experiment picker.
  A plan with no decisions (spec 1 E179) shows the guide of "An empty plan"; a limit that counts no decision (E179) says "To fill in" under its row and on its card of the Diagram view, with what is needed as the card's tooltip (#80, D2; #600).
  Spec 1's variables hold no unit or icon, so a decision's name is its id (AKS-137, owner to confirm).
  A plan with a nonlinear `expression` (spec 1 "Nonlinear expressions", format 0.5) has a notice that its goal or some limits are expressions, changed in the model file or by an assistant; the goal and each limit read the expression out after their coefficients and terms ("Minimize x1 × x4 × (x1 + x2 + x3) + x3"), the limits in the "Reads as" column, and a node of no known form reads "?"
  (#414).
  An indexed model (spec 1 "Indexed optimization", format 0.2) opens in both views as written, not expanded (AKS-123, owner to confirm): a notice says the plan is indexed, that its sets and tables are changed in the Table view and that its terms are changed in the model file or by an assistant (#118 at option A of #546; the terms and the Diagram are #618); a decision with `over` says what it repeats over ("one for each depots × customers") and has no coefficient field, since its coefficients are its terms; the goal and each limit are read in words with their terms ("For each depots: Σ over customers ship[depots, customers] ≤ supply[depots]"), the limits in a "Reads as" column; a `{"$table": ...}` limit is shown as text, not as a field; and the Diagram view draws one line from a decision to each card it adds to, labelled with every part it adds there, joined with "+": a coefficient, a coefficient keyed by an expanded name with its members (`1 [north,park]`) and each term's table id or number (`150 + 50`, `cost + 2`; review of PR #53).
  **The sets and the tables of an indexed plan are edited in the Table view**, below the limits (#118 at option A of #546; `docs/decisions/2026-12-28-editing-an-indexed-plan.md`).
  Each set lists its members as name fields, with Add and Remove; an alias says whose members it has.
  A name is made an identifier as it is saved ("New York" is `new_york`), and one that another member has is refused with a notice.
  Renaming a member renames it everywhere the plan names it: in each table over the set or an alias of it, in the coefficients (`ship[north,city]`) and in the expressions.
  Removing one takes its numbers and coefficients out, and leaves an expression that names it, which is then reported.
  Each table is a grid: the members of its last set across, a row for each combination of the others; a table over one set is read down, and one over no set is one number.
  25 rows and 10 columns are drawn at a time, with a box to find rows, and one to find columns, where there are more; the first tables open with the screen, up to 400 cells, so that a table of 100,000 numbers keeps to the screen's limit of page elements.
  A new member's numbers are left empty, "to fill in" (E177 for a member that a table lacks, and for a set with no members); no number is put there that nobody chose.
  A bound of a decision over sets is one number, or one of the tables over those sets, by a choice under its field.
  A block of spreadsheet cells pasted into a table fills it from that cell on, past the page drawn, and one pasted into a set names its members and adds those past the last; a block with a member's name in another place is refused, since the numbers of the two would change hands.
  Each change is one batch of `set_path` and `remove_path` edits and one undo step; a name or number typed while a write awaits its answer follows its members through a rename.
  A set or a table changed by another client is one change to review each.
  Renaming, removing and the Diagram read one resolver (`references` in `ui/src/canvas/notations/plan/plan.ts`) that maps each coefficient key (an id or `id[...]`) and each term to its declared decision.
  Renaming a decision also renames the terms that name it and the coefficients keyed by its expanded names (`ship[north,park]` in a `linear`), and removing one removes them, in the same batch (review of PR #53).
  The Run monitor and Results show the expanded names the service reports (`ship[north,city]`).
  A block of cells copied in a spreadsheet and pasted into a field of the decisions, the goal or the limits fills that field and those to the right and below, in one batch and one undo step (#822).
  Rows past the last are added; the goal takes a row or a column.
  An empty cell takes a coefficient or a bound out, and leaves a name, a kind, a "Must be" or a limit as it is.
  A name carries its uses, "Must be" and the kind are read by the view's own words or the file's, and `1,234.50` or `1,234,567` is read without its commas; `1,234` alone stays as typed, since it may be a decimal comma, and validation says that it is no number.
  A block wider than the table from that field on, one of more than 1,000 rows or 50,000 cells, one of names that would give two decisions one name or part a decision from its coefficients, or one that would replace a limit's table changes nothing, and a notice says why.
  What was typed in the field and not yet committed is forgotten once a block is taken.
  One cell is the field's own paste.
- **Try a change.** Beside a number or time field of the side panel (also one inside a distribution, not a whole distribution) "Try a change" asks the value to try and a name for the option, and sends one batch of edits, one undo step, under the Save rule, built from the model shown (`docs/design/canvas-interactions.md` "Trying a change"): `set_parameter` creating a parameter named `<block>_<field path joined by _>` (with `_2`, `_3` when taken; every id it makes is cut to spec 1's 64 characters with room for the suffix, so it is always a valid identifier) holding the field's value, of type `quantity` for a time, `integer` for a whole-number setting and `number` otherwise; `set_setting` linking the field to it at the field itself; `set_scenario` adding `baseline` (or `baseline_2`, ...) with an empty `set` when the experiment chosen under "Run options" has no scenarios of its own; and `set_scenario` adding the option, its id the name typed made an identifier (lower case, other characters as `_`, `option_` before one that does not start with a letter, at most 64 characters), never one already taken or `default`, its `set` giving the parameter the value tried (as typed for a `quantity`, a number by spec 1's number grammar otherwise).
  A block's `capacity` and that of each shift of its schedule hold each other back, since the units at work are the smaller of the two (spec 2 "Schedule"), so an option that raises one raises the other in the same batch, each with its own parameter, and both the form and the notice after it name what else is raised (#1035).
  From a block these are the fullest shifts, while those with fewer units stay as they are; from a shift it is the block, where it has fewer units than are tried.
  Nothing else is raised for fewer units, where both use one parameter, or from a block that has spare units now, off every shift for a failure's crew to move to (#809).
  Where what is raised uses a parameter that other blocks use too, the form names those settings, since the option changes them as well.
  Where the experiment's search varies the parameter that the field uses, the batch also removes that `search`, which the form says before the option is added (#824).
  A field already linked to a parameter adds only the scenarios.
  The form closes whenever the model shown changes; with no experiment it says so and sends nothing (AKS-120, owner to confirm).
- **Data and Experiment screens.** These screens change the model through the same session as the canvas: the open project has one session, which the Canvas, Data and Experiment screens share while the project is open (one load of the model, one events socket and one undo history, so Undo on one screen takes back a change made on another; #266, M9-66), so the Save and External edits rules hold on them too: one write at a time, every control that changes the model unavailable while a write or reload awaits its answer, a draft (a typed id, a "Use for" choice, the waiting question's answer) never outliving a change to the model shown, an outside change reloading the model with its notice and the list of changes to review, and Undo and Redo in the top bar.
  The Experiment screen sets an experiment's fields with `set_experiment`, clearing an optional one with `remove_experiment_field` (#262); its scenarios with `set_scenario` (one column per parameter, an empty cell leaving the parameter out of `set`) and `remove_scenario`; a scenario is renamed in its row, in one batch that removes it and those below it and sets them again, so its place and its `set` stay (#798); `objectives` and `constraints` with `set_path` and `remove_path`, renaming an objective also renaming the `search.objective` that names it in the same batch unless another objective has the new name; and an experiment's `search` with `set_path` and `remove_path` on `/experiments/<n>/search` (turning it on writes `{"objective": <the first objective's id, or "">}`).
  A change that sends other scenarios' values back (a rename, a move, the model as written, one value of a `set`) is not sent when one of them is a whole number beyond 2⁵³ − 1, which a browser may have rounded: a notice names the parameter, whose own box still takes a new value (M23i, #798).
  A name typed on it for an experiment, a scenario, an objective or a constraint that the model would refuse (E110, E111, E112) is not sent: the box says why and offers the nearest name the model takes; and where the model has no parameters the scenarios say where one is added (M23i, #798).
  A scenario is moved up or down by one batch, one undo step, that removes the scenarios from the first place that changes and sets them again in their new order, since `set_scenario` puts a new one last; the order sets the sign of a difference (spec 2 "Between scenarios") (M23i, #715).
  A scenario whose `set` changes no value is marked "as written"; when an experiment lists scenarios and none is, the screen says that the model as written is not among them and offers to add it, one batch that puts an ordinary scenario `baseline` (or `baseline_2`, ...) with an empty `set` first, so that each difference is a change from today (M23i, #695).
  Run is in the top bar there too and starts the experiment shown, under the Canvas's Run rule ("Run monitor, Results and Settings", Starting a run) (M23i, #695).
  An `optimization` model has no experiments, which the screen says.
  For a stepped domain (spec 5: `system_dynamics`, `agent`; #584) the Experiment screen also sets `time_step` and `record_interval` with `set_experiment` ("Model edits"), clearing `record_interval` with `remove_experiment_field`; `time_step` is required there, so the screen offers no way to clear it.
  A new experiment is made by one `set_experiment` that gives its `length` and `time_step`, both copied from the experiment shown (a new project's `base` holds them, in days), so `length` is a whole number of steps from the start; it holds no `warmup` it was not given, and the service gives an `agent` one `replications` 30 ("Model edits").
  For a deterministic one (`system_dynamics`) it has no fields for `replications` or `warmup`, and says the model gives the same answer each time.
  A stepped domain's experiment, which cannot search (spec 5), has no search to turn on.
  A key that a file holds and its domain does not allow is named by the service's issue (E100) and has no field, since no edit is taken until the file is repaired (E186).
  Each field shows the service's issues for it (E170, E401, E407).
  A `system_dynamics` model's `time_unit` is shown on the screen and changed there, with `set_path` at `/time_unit`.
  A chain has no experiments of its own, which the screen says.
  Planned (Medium findings of the product review, closed or moved by M29; `docs/decisions/2026-12-17-ux-redesigns.md`): the import reads a column whose every value is a date and time as the type `datetime` (additive to the column index), and for such a column the screen offers "gaps between rows", the times between one row and the next in the file's order, as a number column in seconds that fits and is used as any other, and "count per hour of day", which fills a source's `arrival_rate` (spec 2); a column that reads as text says why ("3 of 200 rows are not numbers; the first is row 2, 'abc'") and offers a decimal comma and leaving those rows out; the formats read, the limits and the route's fields are set by that work's research note, and the model format does not change.
  The Data screen uses the four data routes, and writes a block's distribution setting with `set_setting`: the candidate chosen as the fit returned it, or `{"dist": "empirical", "data": {"file", "column"}}`; before a server's `service` or a delay's `time` it asks "Does this column include time spent waiting?", setting it on No and, after a warning, on "Use it anyway" for Yes or Not sure.
  In an `optimization` project it has no fit, since a plan holds no distribution, and says first that a plan's numbers are pasted into its tables (#822).
  What was set is said beside the button, its numbers rounded, until the model no longer holds it (M23i, #797).
  The column to fit is chosen by its radio button or by a press anywhere in its row of the columns table; until one is chosen it is the first `number` column that is not `evenly_rising`, and with none the screen asks for a choice; an `evenly_rising` column that is chosen is said to look like an id (M23i, #694).
  A request about a file that the service refuses is shown under the file's name, since the file shown below it can be another; a file the service no longer finds (E185) is said to be no longer imported (M23i, #754).
  A column without a unit fits no setting that takes a time: "Use for" says so and offers the unit there, which changes the unit and fits the column again in one step (M23i, #694).
  A file dropped anywhere on the Data screen is imported by the same route as the button's (M23i, #715): one file at a time; several files, or one that is not CSV, Excel or Parquet by its name, are refused in words and nothing is sent, as is a folder where the engine tells the page of one (WebKitGTK does not); while a data request is waited for no drop is taken.
  A number column's unit is chosen in the columns table and changed with `PATCH .../data/{file}`, the file not imported again, so a file imported elsewhere takes one too; the screen says what changed and offers Undo, which sends the previous unit back, until the file is listed otherwise: imported again, removed, or changed by another window, which a `data` event shows (#261, #266); a CSV's encoding and delimiter, as the service read them, are shown beside the preview under "Read as", and choosing another imports the file again with it, which needs the file picked in that window, without its units since the columns may change, then with the units again when the columns that had them come back as numbers and the file is the one the listed entry was imported from in that window (a byte order mark decides the encoding over the choice, which the screen then says); a CSV whose content was refused (E189 at `/file`, not a refused name, project or request, nor a file larger than 64 MiB, which no encoding changes) offers the same choice to read it again, with the choice that was sent, and the offer goes when the file is listed anew by another action, and a read taken from it moves the focus to the listed file's encoding, or to the import control when the read is refused or fails; a refused unit change offers no re-read (#260); while a file's bytes are sent (an import or a re-read), the screen shows a progress bar of the bytes sent with the share as a percentage, and once all are sent, that the service is reading the file, until it answers (#117); a workbook's worksheet is shown under "Read from": for a workbook imported in that window, a choice of the worksheets its answer named (`sheets`), and choosing another imports the file again from it under the same rules as "Read as"; for one imported elsewhere, the worksheet read and that importing it again in that window lets another be chosen; a workbook whose refusal names its worksheets (E189 at `/file`, E184 at `/sheet`) offers them the same way, with no worksheet chosen when the one sent is not among them (#260); what an import in that window gave (the file picked, its preview, its worksheets) lasts while the listing shows that import, so another window's import of the file or its removal ends it and the screen then treats the file as imported elsewhere (review of PR #534); the listing a `data` event asks for is read once the screen's pending request is answered, and one that answers after an import, a re-read, a removal or a unit change started is set aside and read again, so no listing puts back what a newer action changed (review of PR #496); a fit belongs to the listing of files it was computed from, so any import, removal or unit change (which keeps the bytes and their hash) drops it until the column is fitted again; the preview of 10 records is the import's answer, so it is shown for files imported in that window.
  After an import, a removal or a unit change, in this window or another (a `data` event), the model is validated again, since `data` references read the column index (AKS-120, owner to confirm; #266).
- **References.** A setting that names another component, which `GET /v1/schema` marks with `refers_to`, is drawn as a line between the two when both exist.
  It is not a connection: it is set in the side panel, or by dragging where the notation says so, with `set_setting`, and cleared with `remove_setting`, or with `set_setting` to `null` where the schema marks the setting `nullable`.
  In a `process` model, blocks without ports (`resource_pool`, `schedule`, `opening_hours`, `failure`) are placed like any block, and their `pool`, `target` and `targets` settings are drawn as reference lines that differ by kind in pattern, icon and word.
  A screen reader hears each as its two blocks and that word, such as "nurses staffs exam_rooms".
  A setting that names a component the model does not have draws no line; the block shows the service's issue (E124).
- **System dynamics models** (#538; built, #585; spec 5 "System dynamics").
  The canvas is a stock-and-flow diagram.
  - *Drawn.*
    A `stock` is a rectangle with its id and `initial`.
    A `flow` is a pipe with a valve at the flow's place and an arrowhead at its `to` end, from the stock its `from` names to the stock its `to` names, with its id and `rate`; an end that is `null` is drawn as a cloud.
    An `auxiliary` is a circle with its id and `equation`.
    Each stock, flow or auxiliary that an expression names is joined to the item holding the expression by a thin arrow, an information link; one that only a stock's `initial` uses is dotted and says "starts from".
    A parameter an expression names (`$id`) is a chip on the item, not a node.
    The kinds differ by shape and line pattern, so they read without colour.
    A component of a type the domain has not is a dashed rectangle with its id and type, so that it can be read, changed and deleted.
  - *Palette.*
    Stock, Flow, Auxiliary.
  - *Adding.*
    A stock or an auxiliary is `add_component` with `params` `{}` at the drop point.
    A flow is made from one end to the other, each a stock or empty canvas: `add_component` with `params` `{"from": <stock id or null>, "to": <stock id or null>}` and its place halfway; the side panel opens on `rate`, which validation reports (E122) until it is filled.
    The place of a cloud is kept as `from_at` or `to_at` in the flow's `ui`.
  - *Changing a flow's ends.*
    Dragging a pipe's end onto a stock, or choosing the stock in the side panel's From or To, sends `set_setting` at `/from` or `/to`; dragging it to empty canvas, or choosing "Outside the model", sends `null`.
    "Reverse" sends both in one batch, with `set_ui` exchanging `from_at` and `to_at` where the flow holds either; an end that is not set stays unset at the other side (`remove_setting`).
    The drawing makes no flow from a stock to itself and says why; one a file holds is drawn.
  - *Information links* are read from the expressions each time the model changes, by whole names, and never stored (owner decision, `docs/decisions/2026-12-17-canvas-notations.md`).
    The interface does not judge an expression (it parses one only to rename inside it, as the review below does, #642): an unknown name, a syntax error and a loop are the service's issues (E403, E404, E405), shown on the field and the item.
    A link cannot be drawn first, selected, moved or deleted; choosing one opens the expression that holds it.
    Choosing an item while an expression field has the focus, with the caret where a name can stand (in an empty field, or after an operator, a bracket or a comma, and before another or the end), puts the item's id into that field at the caret as a draft; elsewhere, as after a finished number, it selects the item (#1025); nothing is sent until the field is committed, which sends `set_setting`, and the draft does not outlive a change to the model shown.
    Dragging from an item to another for the same is not built.
  - *Deleting a stock* sends `remove_component`.
    The confirmation lists the flows that name it and offers "Detach these flows", ticked at first, which adds `set_setting` to `null` for each end, in the same batch; left attached, each such flow shows E124 and its pipe ends broken.
  - *Side panel.*
    The item's Id and label, and its settings: an expression as a text field with its issues beneath it and a list of the model's stocks, flows, auxiliaries and parameters to insert; a flow's `from` and `to` as choices of the model's stocks and "Outside the model".
    The model's `time_unit` is shown beside every rate ("per h").
  - Not drawn in this version: lookup tables and delays (spec 5, Open), a second picture of one item (a ghost), loop marks, groups.
- **Agent models** (#538; built, #586; spec 5 "Agent-based models").
  The canvas shows each population with its states and the transitions between them.
  - *Drawn.*
    A `population` is a container with its id and `count` ("1,000 agents").
    Each entry of its `states` is a box inside it, with the state's name and its `initial` count (0 when `initial` leaves it out).
    A `transition` is an arrow inside its `population`'s container, from its `from` state to its `to` state, labelled with its id and `rate`: a component drawn as a line, which selecting opens in the side panel.
    A transition's `contact` is a dashed line from that state to the transition's label, with the words "by contact with" where they have room near the line.
    A component of a type the domain has not is a dashed card with its id and type.
    The drawing makes no transition from a state to itself and says why.
  - *Palette.*
    Population, and the tools State and Transition.
  - *Adding.*
    A population is `add_component` with `params` `{}`; validation reports its required settings until they are filled.
    A state is named `state_<n>`, `n` as in Add among that population's states.
    A path's parent must exist, and a population added with `{}` holds no `states`, so the first state is `set_setting` at `/states` with the whole list, `["state_1"]`, and a later one is `set_setting` at `/states/-`; each comes with `set_ui` holding its place.
    The same holds for a starting count: `set_setting` at `/initial` with an object when the population holds none, and at `/initial/<state>` after.
    A transition is made from one state to another of the same population: `add_component` with `params` `{"population", "from", "to"}`; the side panel opens on `rate`.
    No transition is offered between states of two populations.
  - *Changing.*
    A transition's end moved to another state is `set_setting` at `/from` or `/to`; its contact state `set_setting` at `/contact`, cleared with `remove_setting`.
    A state's starting count is `set_setting` at `/initial/<state>`.
    The interface does not check that the counts sum to `count`; the service's issue (E402) is shown on the population.
  - *Renaming a state* is one batch, one undo step: `set_setting` at its place in `/states`; its key of `/initial` moved (`remove_setting`, `set_setting`) when `initial` holds it, and left alone when it does not, since `remove_setting` needs its path to exist and a state `initial` leaves out is legal (the template's `recovered`); `set_setting` on every transition of that population whose `from`, `to` or `contact` is the old name; and `set_ui`.
    One reader in the interface gives both the transitions drawn at a state and the settings a rename writes, so the two cannot differ; a name that another state of the population has is refused, and nothing is sent.
    The interface sends this batch because no edit renames a state; a service edit that does, so that an assistant and the interface share one renamer, is planned for M28 (parity, C6; `docs/decisions/2026-12-17-canvas-notations.md`), and the interface then sends that edit.
  - *Removing a state* is one batch: `remove_setting` at its place in `/states` and at `/initial/<state>` when it is there, `remove_component` for each transition whose `from` or `to` is the state, and `set_ui`.
    A `contact` that names it is left, and validation reports it (E402).
  - *Removing a population* also sends `remove_component` for each of its transitions, which the confirmation lists.
  - *Places.*
    The population's `ui` holds `x`, `y`, `width`, `height` and `states`, an object from state name to `{"x", "y"}` inside the container.
    The container is drawn no smaller than what it holds, and a transition's label has no place of its own: it stands beside the middle of its arrow.
  - Not drawn in this version: spaces and movement (spec 5, Phase 3).
- **A domain the Canvas cannot draw** (#538; built, #581).
  A model whose `domain` has no notation (a `chain`, and any domain an adapter brings before its notation) is shown as an outline, read-only, never in another domain's notation.
  - A notice that stays says: "Ithax cannot draw <domain> models yet. This is the model as it is written. To change it, ask an assistant or edit the model file. You can still run it and see its results."
  - The outline lists, in the file's order: the model's name and description; its parameters; its components by type, each with its id, label and every setting in the words the side panel uses; its connections where it has them; and each other top-level list (`models`, `links`) as rows.
    A name is a link that selects the row it names: a component a setting refers to, a component or parameter in an expression, a parameter a value uses (`$name`), the component of an objective's or constraint's metric, a parameter a scenario sets or a search varies, and a link's name of a model of the chain.
    A model inside another, as each model of a chain is, is listed the same way inside its row, once that is opened.
    A single value, such as the time unit, stands under the description; a value of over 100 entries is written up to there and the rest counted; and a list of over 25 rows is read a page at a time.
  - The side panel repeats the row selected, each setting on its own line, with the rows that name it in one of these ways.
    The selection stays on its entry, by id, when an outside change moves it in the file.
  - It has no palette and no field that changes the model.
    Validation, the problems list (an entry selects its row, or the part of the model it is about), the review of outside changes with Accept and Reject and a mark on each row or value changed, Undo and Redo, the choice of the experiment and Run work as in any view; the Data and Experiment screens are as for any model.
  - A component of a type its domain has not is no reason for this view: each canvas draws it with its id and type, so that it can be chosen, changed and deleted (`docs/decisions/2026-12-25-a-component-of-an-unknown-type.md`).
  - Home's gallery does not list a template whose domain is shown only this way: a lesson needs the picture (`docs/decisions/2026-12-17-canvas-notations.md`, as #537 decided).

### Words, starting state and layout

Rules for every screen, from the product review of 2026-12-17 (`docs/decisions/2026-12-17-ux-redesigns.md`).
Each says its milestone where it is not built yet, and until then the screens do as the sections around this one say.

- **Plain words** (#596; spec 0, principle 7).
  A message the interface shows as its main text is in the words of the screen it is on, and names a field by its label: "Say how often items arrive: choose a distribution for Interarrival", not "Component 'source_1' is missing the required setting 'interarrival'".
  It holds no JSON pointer, no key of the model file (`params`, `variables`, `objectives`), no issue code and no reference to a spec.
  The interface writes that sentence for every issue code its own actions can cause, from the code, its `path` and the field's label; the code, the path and the service's own `message` are under "Details" on the message.
  An issue with no sentence of the interface's shows the service's message, with its code and path under "Details" too.
  The service's messages do not change: `/v1` and MCP give them as before.
  A screen uses one vocabulary, in its errors too: the Table view says Decisions, Goal and Limits; Results say options and repeat runs.
  Models broken in one place each, with the issues that the service finds in them, are a fixture that a test of the service holds to what the service says; tests of the interface fail on an issue of it that has no sentence, and on a main text that holds a pointer, a code or "spec".
- **Shown once** (#596).
  An issue is shown once beside its field and once in the problems list; the side panel lists at its top only the issues that none of its fields shows.
  A block's panel has its settings first, then its connections, then its id, label and place, so that an error stands at the field that a user came for (AUX-5 of the council of 2026-12-26).
- **Optional means optional** (#596; #600).
  A field is labelled "optional" only when the item is valid without it.
  Where one of two settings is needed (a source's `interarrival` or `arrival_rate`), both fields say so: "Interarrival (or Arrival rate: one is needed)".
- **To fill in**: "Canvas behaviour" holds the rule (owner decision #600).
  A required setting that is absent is shown as "To fill in", not as an error, until the first Run attempt.
- **An empty plan** (#597) shows a short guide to the first decision, as the blank process canvas does to the first block, and no error; its issues are listed only once the first decision exists or Run is tried.
- **Starting values** (the first built in M23f, #1020; the rest in M21c, #597).
  A new decision of a plan is added with a lower bound of 0.
  An empty bound reads "no limit".
  A time field with no value yet offers the unit of the last time in the list of the model's blocks, or minutes; on Study, that of the experiment's run length.
  A unit typed with the number is read and the menu follows it: "3 min", "3min" and "3 minutes" are 3 min, and "30 per hour" and "30/h" are 30 per hour.
  A unit that the field does not offer is sent as it was typed, and the service says what is wrong.
  When a plan's result is that the goal can be improved without limit, Results name each decision that has no lower or no upper bound, read from the model.
  They also name the decisions that a plan puts below 0 and that have no lower bound (spec 4 "Finding rules").
- **Times of day** (#823, M21c).
  A run starts at midnight, so the `start` and the `end` of a shift, of opening hours and of a piece of an `arrival_rate`, are shown and typed as times of day on the Model screen: "8 h" is 8:00, and 8, 8:00 and 8:30 may be typed.
  Where the list repeats after several days they say the day too, as "day 2, 8:00"; where it repeats after no whole number of days, or after a parameter, they stay a number with a unit.
  What cannot be read as a time of day is sent as it was typed, and a time that is no whole number of minutes is shown as the file has it.
  Study says under the run length what the results cover on the clock, as "results from day 1, 6:00 to day 2, 6:00", for a model with a schedule, opening hours or an `arrival_rate`.
  A new project runs for a whole day, 24 h, so that a shift added to it counts whole; spec 1's W214 says so when a run does not.
- **Opening hours** (#823, M21c).
  The `targets` of an `opening_hours` block are ticked, not typed: a tick box for each block of the model that may be named, and for each name in the file that is no such block, so that it can be taken out.
  The block's card says how many blocks it opens, and a "sets hours" line leads to each.
- **A form saves only when it is complete** (#597, M21c; the product review's "nothing invalid is saved by a single click (Search, Add objective)").
  The rule is for the two forms that set up a search or an objective.
  It is not for Add: a dropped block saves `params` `{}` and the model then holds E122, which #600 keeps and "To fill in" presents.
  "Search for the best parameter values" opens a form and writes nothing until it is complete: what should be best (a metric, and smaller or larger), which makes the objective if the model has none; what may change (parameters ticked, each with its Min and Max in the same form); and any limit.
  A model that has objectives offers those, the first one chosen, and a parameter that has a Min and a Max comes ticked.
  "Save" says the first thing that is missing and puts the focus on it; a Min that is not below its Max, and a range that leaves out the parameter's own value or a scenario's, are missing things too, and so is a value of another kind, such as a time for a whole number.
  What the rule of the setting that uses the parameter says of its Min and Max (a capacity of 0) is the service's to say, after the save, as for a Min typed on the Model screen.
  What the form does not change stays the model's, also where another client changes it while the form is open.
  Its Save sends one batch (`set_path` for the objective and the `search`, `set_parameter` for each Min and Max), one undo step.
  Cancel leaves the model as it was.
  "Add objective" opens the same kind of form and saves nothing by default.
  The form warns when a scenario of the experiment sets a parameter the search varies.
  Where a scenario sets a parameter that the experiment's search varies, the Study screen asks, under the scenarios, whether to compare the options or to search (#824): "Compare my options" removes the `search`; "Search" takes the searched parameters out of the scenarios, and removes a scenario that is then the same as one above it, or the only one left when it sets nothing.
  Each answer is one batch, one undo step, and the goal and the limits stay in the model; a run without an answer is not stopped.
- **Names and ids** (planned; a Medium finding, closed or moved by M29).
  Where the model holds a name for a thing, every screen, finding, chart and export shows the name, and the id only under "Details": a component's `label`, and the name typed for an option, an experiment, a parameter, a decision or a limit.
  The user types a name; the interface makes the id from it as "Try a change" does for an option (lower case, other characters as `_`, a prefix before one that does not start with a letter, at most 64 characters, never one already taken), so a name such as "oven hours" is accepted.
  A component keeps its name in `label`.
  Where the other kinds keep theirs is a model format question, filed as an owner decision before this is built; until then they show their ids.
- **A reason for every unavailable control.** A control that is unavailable looks unavailable and shows its reason where a pointer user sees it, on hover and focus, not only to a screen reader: the rail's project screens before a project is open say "Open a project first."
- **Layout** (planned; Medium findings, closed or moved by M29).
  At 1,280 × 800 and wider, and at every text size Settings offers:
  - one scroll region moves a screen's content: the document itself does not scroll under it, so no screen shows two vertical scrollbars or scrolls into blank space;
  - no control or label is cut off, overlaps another or needs a sideways scroll to be read; a table that is wider than its place scrolls sideways inside its own frame with its first column kept in view;
  - no word is broken inside a table cell or a label; a rail label stays on one line whether or not it is the current screen;
  - an empty problems list takes no room (#1064), so the canvas has it;
  - a list of more than 20 rows that is not the screen's subject (the repeat runs on Results) starts folded;
  - every button is styled by the design system, the review's Accept and Reject among them;
  - a quantity is shown in the largest unit that shows it in at most four significant figures ("8.43 GB", not "8.434253824 GB"), and one quantity keeps one unit on a page: the headline and the table below it agree.
- **Accessibility** (with the Layout rule).
  Each screen sets the page title ("Results · <project> · Ithax") and a screen change is announced by it.
  At 200% text the canvas keeps at least half the window's height, and its zoom controls and minimap do not cover blocks at the default zoom.
  `docs/design/accessibility.md` holds the checks; an end-to-end test measures the rules above at 1,280 × 800 in both themes and at 200% text.

### Run monitor, Results and Settings

How the last three screens work (AKS-138, owner to confirm).
The rules of "Canvas behaviour", Save, hold for every request that changes something: one at a time per screen, the controls that would send another inert while it awaits its answer, a refused one shown as the service's issue objects; every action is computed from what is shown; an answer to a read that an action or a newer read overtook is set aside and asked for again; nothing is queued, kept for later or held only in the interface.

- **Starting a run.** The Canvas's Run sends `POST .../runs` with the experiment chosen under "Run options" for a `process` model and no `experiment_id` for an `optimization` model, under the Canvas's Run rule.
  The Experiment screen's Run sends the experiment shown; pressed while the model is saved or checked it starts nothing and says so, together with a notice still shown that a typed value was not saved, and its count of errors goes to the Canvas, which lists them (M23i, #695).
  While the request awaits its answer, Run is unavailable.
  A `202` opens the Run monitor at the new run (`#/monitor/<pid>/<run id>`); a refusal (the 422 of a model with errors, E172, a 400) shows the service's issues on the Canvas and starts nothing.
- **Run monitor.** It shows the run its address names, or else the project's most recently accepted run that is `queued` or `running`, or else its most recent run, so a page opened or reloaded while a run goes on finds that run.
  It shows the run's state, progress fraction and the service's message from `GET /v1/runs/{rid}/events`, which starts with the state and the latest progress ("Progress events"); a stream that closes before a final state says contact was lost and offers to connect again.
  While the run goes on it shows the key numbers so far, one table with a row for each measure and a column for each option, each average with its likely range once two repeat runs have finished, and "from n of N repeat runs"; or, for a search, its trials as they finish, numbered as on Results (#116).
  Twelve rows are listed until "Show all" is pressed, and "Pause updates" holds what is shown still until it is pressed again.
  A run that has none says why: its first repeat run has not finished, it is a plan, it is a chain, or its engine gives numbers only at the end.
  That the key numbers come to Results is said only of a run that can still end `done`, in words that hold for a plan and a deterministic run too, which have no averages or likely ranges; a run that was cancelled or failed is said to have none (M23i, #754), unless it kept its finished repeat runs, when their number is told and Results is offered (#813).
  While the run is `running` it tells the time since `started`, and the run's `time_limit_s`, after which it is stopped; where that is `null` or absent, as for a chain, it names no limit (M23i, #799; `docs/decisions/2026-12-25-which-limit-the-run-monitor-names.md`).
  It shows the time a run has taken in every state, and the time left: the time taken when the progress fraction last came, divided by it, less the time taken now, so that it counts down between two reports; where repeat runs go on at once, by the pace of those that had finished then: they go in rounds of `replicating.at_once`, so what one takes is that time divided by the rounds begun, and the end is that many times all the rounds, or later while the last of them drift apart, and with several options, which may differ in length, no less than by the fraction; shown once the fraction is at least 0.05 and 5 s have passed, rounded to 5 s below a minute and to the minute above, with "about"; a search, a chain or a plan, whose fraction does not move evenly, shows the time taken only, and so does a run of which nothing is known but that its end is near (#592).
  While a run of the open project is `queued` or `running`, a chip in the top bar says so on every other screen ("Run waiting to start", "Running", "2 runs going on") and opens the newest of them (#845).
  One that ends while it is told is told on ("Run done", which opens its results, or "Run failed", which opens the run) until it was opened or another starts; one cancelled is not.
  A chain is one run there, whatever its members, and the chip goes when the project's events are lost, since nothing tells of the end then.
  When the run shown ends `done` while the screen is open, "See the results" takes the focus; nothing opens by itself.
  Cancel sends `POST /v1/runs/{rid}/cancel` for the run shown (a 409 with E188 is shown as the service's issue); what the run does next is read from its events.
  The project's runs are listed newest first from `GET .../runs`, each by when it was accepted (with the seconds where two share a minute, and a number where two share a second), its state, experiment, size (options and repeat runs, or that it is a search or a plan) and time taken, its id being the row's tooltip (#592); they are read when the screen opens and again at each `run` event of `GET /v1/projects/{pid}/events`, and each has Watch, Cancel while it is `queued` or `running`, and Results once it is `done` or, stopped, has `partial`.
  A search run shows the service's "Search, candidate n" and "Confirmation, candidate n" messages; its best-so-far chart is on Results.
- **Results.** It shows the run its address names, or else the project's most recent `done` run, from `GET /v1/runs/{rid}`, `GET .../summary` and, for a `process` run, `GET .../tables/replications` and parts of `GET .../tables/timeseries` (JSON); everything shown is derived from these answers for that run id, and nothing is kept when the run shown changes.
  The headline, findings, charts of the key numbers and key numbers come from the summary and are shown as soon as it is read; the tables are read after it, each part that needs one saying that it is being read (#679).
  A stopped run with `partial` is shown when its address names it, first saying how many of its repeat runs the results are from, for each option, and that quick repeat runs finish first, so the averages can lean towards them; the report says the same (#813).
  Results says when the project's model has changed since the run shown (`model_changed`), with a way to the model, and when a newer run is in progress or done, with a way to it, as it happens (#592).
  "Compare with another run" sets a finished run of the same kind, of this project or another, beside the one shown (#800, `docs/decisions/2026-12-26-two-runs-beside-each-other.md`): two plans by their goal and the decisions that differ, two simulations on chosen measures, in the units of the run shown, and two answers of models solved once that are no plans, as an extension's domain can give, key by key, each said to be the same or to differ (#604).
  It says when the other run was stopped early, was warned of something or has a queue that grows, when other plans reach the same goal, found no plan, or was set up unlike, and judges no difference when either run has W212.
  A finished chain is shown by the results of its last model, saying which model of which chain it is (#1027), but not whether the chain has changed since; a page for the whole chain waits for #588.
  Any other run that is not `done` is said to be so, and "See the runs" goes to the Run monitor from there and from a run's results.
  First of all it shows the run's `warnings` from `summary.json`, each in the words of "Plain words" with its code, path and message under "Details", and the text and PDF report give them, with the code, before the headline (#1017); W211 is left to the plan's finding, which says it, and W201 to the finding `unstable`: W201 is about the file as written, the finding about what the run showed.
  With W212 the headline is that the numbers depend on the length of the step, so the run gives no answer yet, no other verdict, finding or key measure is given, and the numbers stay in the tables.
  The order is then: a headline card: for a run of two options or more, the change between the first pair the summary compares, on the first of these it tells apart (#1023): fewer items finished, or more lost, over all exits and all places of loss together, by at least 1% of what the earlier option finishes; the time in the system, with more items finished (by at least 1%) after it; the items finished, by at least 1%, or that as many are finished at other exits; a wait or a queue length, after a sentence that nothing is gained overall when the model has a sink; any other measure, but never a share of time alone or a difference that the numbers shown do not have; it goes from the earlier option's average to the later one's, each read from its own key numbers (the paired difference says only whether they are told apart and which way; review of PR #199), with the cause a bottleneck, idle-capacity or pool finding of the earlier option gives for the same station ("Option faster cuts the average wait at weld from 15.7 min to 10.7 min, because weld is the bottleneck: …"), the change only with no such finding, or that the options cannot be told apart yet, or that they gave the same numbers in every repeat run, when each difference is 0 with a range of 0, so that what was changed made no difference in these runs (#887), or that they cannot be compared, when no measure has a value in the same repeat run of both, or, when both options' searches picked the same setting and the two scenarios set every other parameter alike (their whole `set` is equal), that they did and so cannot be told apart (#420) (`docs/design/canvas-interactions.md` "Results say why"; #94); otherwise what the run answers ("The answer first" below).
  With two options or more, each finding names its option; then what to watch out for, with the `issues` (W220) as the service wrote them, and the other findings, each with its rule in plain words ("The answer first" below); then the charts of the run's kind, each with a data table ("Show as table") and, for the pointer, a tooltip that repeats a row of it, the chart's mark and the table's row lighting up together; then the key numbers; then the repeat runs, below.
  The key numbers are one table (#593): a row for each metric of `summary.json` in its order, a column for each option with its average, its likely range (± the half-width) and, in the heading, its repeat runs (`n`; in the cell where a metric has fewer), and a column for the difference of each other option from the first, or with more than two options from the one picked in "Compare with".
  A difference says "told apart", "not told apart yet" or, where it is exactly 0 in every repeat run, "the same"; a difference of shares is in points ("+5 points" from 50% to 55%).
  A metric with one repeat run has no likely range, and none is shown.
  An average wait, a queue length, `reneged` or `discarded` that is exactly 0 in every repeat run of every option, or an availability or scheduled share that is exactly 100%, is behind "Show all n measures"; any other 0 is an answer and stays.
  Display units are chosen by the interface by the display rules of spec 4 "Finding rules" (fractions as percentages, three significant figures, an undefined value as "not defined"), a whole count whose likely range is ± 0, such as a deterministic model's, in full (#418), while `summary.json`, the tables and their CSV stay in SI units.
  A metric keeps one unit on the page and in the report: a time the largest Phase 1 unit that any option's average, or that of any setting a search tried for it, reaches and in which none of them is below 0.01 (a wait's or a time's percentiles and longest in the unit of its average, which is then one in which they too can be read), a rate per hour in a run of up to a day and per day in a longer one.
  The repeat runs (#269) are shown for one measure at a time, picked under "Measure" from the key numbers; the headline's comes first.
  "Each repeat run" is a strip with a dot for each repeat run of each option, at most 500 of them evenly spread, the average with its likely range in a row under them, and in the tooltip the least and the most of all of them.
  "How the likely range narrows" is a line for each option of the half-width after its first 2 to n repeat runs, from `convergence` with at most 200 points, the last being the key number's; with more than ten repeat runs the axis ends at the widest range from the fifth on, and the caption says so when an earlier one is wider.
  The caption adds how many repeat runs the finding `not_enough_runs` asks for, where it names this measure, and says when that number is for other measures too; with W212 it adds nothing.
  It is left out where no option has more than two repeat runs, or no range is above 0.
  Both have "Show as table", and "Show all n values" under them lists every value.
  "Waits and times in the system" follows the key numbers of a `process` run (#819): a row for each wait and time in the system, and each option, with its average, what half, 90% and 95% of the items are within, the longest and, where one has a target, the share within it (spec 2 "Percentiles"), each with its likely range; the report lists them too, and the percentiles are left out of the key numbers and the differences.
  "How stations spend their time" comes next (#820): a row for each server and pool, and each option, with a bar that its states share and each share in figures, for the states that any of them is in (spec 2 "How a station spends its time"); these shares are left out of the key numbers and the differences, and the report lists them for each station.
  `<server>.utilization.working` is not shown: the finding of a bottleneck, which is judged by it, says it, and it differs from the busy share only where a station was blocked.
  Where a sink's `items` differ from its `count`, its count and throughput say "a batch or assembly as one" and `items` has a row; elsewhere that row is left out (#820).
  For a `process` run the charts are every server's (and pool's) utilization and every wait, unless there is one alone to draw, one row per component and scenario, each a dot at the average on a rounded bar of its likely range with the average written at the row's end in the metric's own unit, both bounds within the axis, and the average of the repeat runs over time of one `timeseries` metric at a time, one line per scenario.
  That metric's rows alone are read, when it is chosen, at most 401 of each repeat run (fewer above 2,500 runs), and the caption says when not every recorded time is shown; a refusal, such as while other files are read, has "Read the values again" (#606).
  A model that runs in steps opens with one chart of all it is about, before any other (#595): its stocks, or how many are in each state of its populations, each a line over time named at its end, averaged over the repeat runs, for one option at a time, picked beside it, and with its numbers as a table.
  The model that ran says which these are, by its notation, since the results do not tell a stock from a value worked out beside it.
  There must be two or more; past four the caption says that "Over time" has the others, and it says so of a line that looks flat beside the rest, and when not every recorded time is shown.
  The rows are read one value after another, about 1,000,000 at most for the chart.
  With W212 there is no such chart.
  Where the model that ran, or a value, cannot be read, the page says why and has "Read the values again".
  The PDF report has the same chart on its first page, and one for each other option up to eight, with the same captions, which name "Over time" on the Results page, and says so where the values, or the model, cannot be read.
  For a search run (`summary.json` holds `search`) they are the trials in the order evaluated, each the objective metric's average, filled when it meets every limit and hollow when it does not, with a line at the best found (`search.objective.after`), and the table of all trials (the values set, the objective metric's average and likely range, whether it meets every limit, whether it was checked with the full repeat runs, the best marked); a best-so-far step line needs the objective's sense, which `summary.json` does not hold, so it is not drawn.
  For an `optimization` run the headline card is its `answer` where it has one (#595), and Findings lists its `optimization_result` whole; else it is the first sentence of that finding, the goal's value and status, and Findings lists the sentences after it (#693).
  The plan says what its goal is, from the finding's `goal` ("The goal is the most 45 chairs + 80 tables. This plan reaches 2,200."), or its main goal where it has several; a run with no plan, infeasible or unbounded, is headed "There is no plan", says what to change and has "Go to the model" (#593).
  Under it stand, each in a table, the limits and bounds that rule each other out, the change that allows a plan with each limit's number now and then, or the decisions with which the goal gets better without end (#826; spec 2 "No plan").
  A chart shows the decisions not at 0, when there are two or more, only the largest by size when more would not fit in 32 rem, in the model's order, and says how many it left out, whether they are smaller than those drawn or some are as large, and how many of them are at 0.
  The decisions' table keeps those at 0 behind "Show all"; it and the limits' table hold 25 rows at a time, sort by any column, give names in full, and with more than ten rows filter by name, and a filter that only finds decisions at 0 says so.
  A plan's numbers are shown, and a decision, a dual or the goal reads as 0, by spec 4 "Display units".
  The page and the text and PDF report also give the goal's value and status, and the report lists the decisions not at 0 and counts the others.
  Both show the limits with those that are fully used (`tight`) named, each with its room left (`slack`) and its "Goal change per unit more, at best" (`dual`, a bound: spec 2 "Duals"; "not given" where it is `null`), and a sentence under the table says that one more unit can bring less, or nothing (#415, #1018).
  With a `trade_off` (spec 2 "Several objectives"; #351, M20), "The trade-off" comes before the plan: how many plans the front holds and by which method, a chart of the front over its first two objectives with the points joined in the front's order, and a table of every plan with each objective's value (spec 4 "Display units"), the objective named "main goal" and each goal by its id (#419); the text and PDF report list the same plans.
  A plan of it is chosen by its row or by its point in the chart, and the plan view below then shows that plan: what it reaches in every goal, its decisions and its limits; until one is chosen, and by "Show the best plan for the main goal", it shows the best plan for the main goal, whose heading, in the report too, says so (#1026).
  A trade-off without a plan says so on the page and in the report, and, when no solve ended early, that a goal without a limit can be why; it is left out only where the model has no plan at all.
  A chosen plan's limits have no "Goal change per unit more" column, since the solves of a trade-off give no duals.
  When a solve stopped at a limit, a sentence says how many of the plans are not proven and how many solves ended early, for which it may miss plans, and a column says of each plan whether it is proven the best (#814).
  An option whose search ended at other values than it started from is named "<id> (best found)" in every table, chart, finding and report of the run, since its numbers are not those of the option as it was written, and a sentence before Key numbers names each parameter changed (#824); the exported CSV files keep the id, and "The search in option <id>" is where that search started.
  A search with several objectives (spec 2 "Several objectives: a Pareto search"; #400, M20) shows its front in the same view, before its trials, one per scenario with listed scenarios ("The trade-off in option <id>"; Results calls a scenario an option throughout, #420): how many settings the front holds and how they were found (trying every setting, or NSGA-II), `front_basis` beside it, a sentence when `front_truncated` is true, the chart over its first two objectives by metric, and a table of every setting with each objective's confirmed mean and half-width (`mean ± half-width`), each objective named and shown as Key numbers show its metric, one display unit per column, the largest its values reach, and the chart's axes in those units (#419); the text and PDF report list the same settings with `front_basis`.
  The footer, on the page (the run id and the engine folded under "Details") and on every page of the PDF, names the model (`summary.json`'s `model`), the run id, `fidelity_label`, the replications and confidence (`replications` and `confidence`; "not replicated" for an `optimization` run, which has neither), the engine's name and version (the run's `engine`) and "Simulation results are estimates and carry no warranty.", or for an `optimization` run "Results are the solver's answer to the model as written and carry no warranty."
  (#426) Exports: each table as CSV from `?format=csv`; a PDF made in the page, below; and the project zip from `GET .../export`, once "Export project" has said what it holds (#825).
  The PDF (#270; `docs/decisions/2026-12-26-a-report-that-stands-alone.md`, a reading) has the interface's body font and its charts in the file, drawn in the light theme, the footer on every page, and is named after the project and the run.
  Its first page has the headline, the findings, a table of the options by up to three measures (the longest wait of any option, the longest time in the system, the largest throughput; for a plan its goal, what it reaches and its status), a box "What was modelled" (run length, settling-in time, repeat runs, how many blocks, and what each option changes) and one chart; findings too many for a page push the rest on to the next.
  With W212 the first page has neither numbers nor a chart; they come after it.
  Then come the other charts, the key numbers and the run kind's tables, and the inputs as the run read them (`GET /v1/runs/{rid}/model`): the model's description, each named input with its value, bounds and `description`, or "not given", each block's settings, how the blocks are joined, what the experiment asked, and the rest of the model by part (but not `run` and `ui`), 300 rows of each at the most.
  The report waits until the repeat runs are read, and says so where they cannot be; a table's row that is taller than a page goes on over the next, and an item of the footer has two lines at the most.
  A chart that would be taller than a page draws its largest components and says how many it leaves out; a run with no chart of its own has its first value over time.
  A character that the font lacks is written with plain ones (`->`), else as "?".
  "Tell us what you built" is a link to the project's issue page that opens the browser and fetches nothing (spec 0 "Success measures").
  A search's table of trials sorts by any column (its heading is a button; `aria-sort` says which and how; ties keep the order tried), keeps the rows whose shown text holds what is typed in "Filter trials", and offers "Use trial N": that trial's settings go into the model as one batch of `set_parameter` edits, each in its parameter's own form (a `quantity` in seconds, or in `1/s` for a rate), under the Canvas's Save rule, one undo step, and the notice it leaves ("Trial 3's settings are in the model: tills 3.") has Undo while that step is the last one (#268, M21).
  The table's cells, the filter and the notice show each value in display units chosen from the parameter's `type` and `unit`, as Key numbers show them: a `quantity` time in the largest unit it reaches, a rate per hour, a whole number in full, as the edit writes it, and any other number to four significant figures (review of PR #523).
- **The answer first** (#595; `docs/decisions/2026-12-17-ux-redesigns.md`).
  The Results page has a fixed order: the answer; what to watch out for; the other findings; the charts; the key numbers with the comparison of the options, the spread and the stations' time; the values over time; the repeat runs; then the footer, with the details of the run folded.
  "Results" above has the charts, the comparison, the key numbers and the units as they are built (#593).
  - *The answer.*
    The headline card always states an answer, never that no finding rule fired.
    For a run of two options or more it is the change between options, as "Results" above says.
    Otherwise it is the run's first finding that is no caveat: its `answer` (spec 4 "What a run answers"), or a search's or a plan's `optimization_result`.
    After an `answer` follows the first `unstable`, `lost_items`, `below_zero`, `unfinished` (a warning), `bottleneck`, busy `pool_use` or `busiest` finding of that scenario, as the reason for the number or for doubting it ("Customers wait 4.46 min on average. till is busy 75% of the time.").
    The answer card and the side panel say before it that a run is a sketch preview.
    A run in which nothing has a value says that it measured nothing, and a model that is solved once that its results hold the answer.
    What the headline says in full is not listed again under Findings, which then says "None besides the answer above." where it has nothing more; the text and PDF report do the same.
  - *What to watch out for.*
    `sketch_preview`, `not_enough_runs` and the `issues` of the results are caveats: they are listed under this heading, before Findings, and are never the headline.
    A run without any has no such heading.
    The warnings of the run itself stay above the answer (#1017).
    "Not enough runs" names the measure by its name, says "repeat runs", and has the button "Run again with n repeat runs", n the finding's `n_required`, the largest where several options need more, and never fewer than the model asks for, which sends `set_experiment` with `replications` (nothing when the model asks for n already) and then starts the run, under the Canvas's Save and Run rules, and opens the Run monitor at it.
    It runs the model as it is now, at the model's own target, one undo step after the edit; a line beside it says how many runs that is and how long they take, as the Experiment screen does.
    When the edit is in the model and the run is not started, it says both.
    Where the experiment is no longer in the model a line says so instead.
    It is not offered, as the run was or as the model now is, for a sketch, whose finding asks for Standard fidelity, for a search, which spends its repeat runs on every trial, nor for a chain.
  - *The run shown.*
    The run id and the engine are under "Details" in the footer, folded; a PDF's footer gives them outright (#592 built the rest: "Results" and "Run monitor" above).
    Every export's file name starts with the project's name.
- **Settings.** It reads `GET /v1/settings`, `GET /v1/system` and `GET /v1/engines` when it opens, and writes every change with one `PUT /v1/settings`: a typed value is sent as a number when it follows spec 1's number grammar and as typed otherwise, so the service checks it, an emptied field sends `null` (its default), and `finding_thresholds` and `interface` are sent whole, the shown values with the one change; an emptied threshold is left out of the object, which restores its default, since `null` is not a threshold value (review of PR #48).
  A refused write shows the service's E184 issues and every field shows the saved value again, except the remote host's, which keep what was typed.
  Run targets lists `local` as available, `remote` with its stored host or "No host set", and `cluster` as "Not available in this version".
  Under it are the remote host's three fields (#591; `docs/decisions/2026-12-26-the-remote-host-in-the-interface.md`, a reading): "Save the host" writes them with the same `PUT /v1/settings`, an empty field left out so that it takes its default, and "Remove the host" writes `null`.
  "Check the host" asks the host as typed, saved or not (`POST /v1/settings/remote/check`), and says why it can run nothing, or its processors and which of this computer's engines it lacks, but not whether the folder can be made there, which the first run finds; the answer goes when a field changes.
  A line says which host runs go to now, and that what is stored is used from the next start of the service.
  With a host in use (`GET /v1/system`'s `remote_host`), "Run on" is beside Run on the Canvas, the plan's screen, the Experiment screen and the outline of a model with experiments, and holds for a lesson's run too: this computer, or the host by its name.
  It starts at the model's `run.target` and sends `target` only when the user chooses another, so it never overrides a file's `remote` silently; what is chosen is not stored, and the estimate of the run's time beside it is for the target chosen.
  A chain takes no target, so its screen has none.
  Hardware shows what `GET /v1/system` detected and the tier this start uses, with the stored `tier` or "detect again at the next start" (`null`).
  Engines lists `GET /v1/engines`, and below it, when an engine or domain extension is left out, each issue of `GET /v1/engines/problems` (#816).
  About links to Help, "Open source licences" (#89), which reads `GET /v1/licences` and the interface's `third-party.json` when it opens and shows tables of the engines, the Python, the libraries built into it, the Python packages, the desktop shell's crates (or where they are listed, when the service has none) and the interface packages, each with its version, licence and, where known, authors; a refused or failed read shows its problem and the other table still shows.
  The idle timeout is a field under Service, "Stop when idle for", entered in minutes, hours or days with a "Never" box that writes 0, and its range in words, "From 1 minute to 7 days, or never" (M11, AKS-141; #87, owner decision D8; `docs/design/wireframes/07-settings.svg`).
  The time limit is entered in seconds, minutes or hours and the memory limit in MB or GB, each shown in the largest unit that shows it whole; the service keeps seconds and bytes (#96).
  The tier, the three run settings and the idle timeout say they take effect at the next start of the service, the thresholds at the next results opened (with the service's W220 issues shown), the preferences at once.
  "Restore all defaults" restores the interface preferences only, `first_start_seen` kept, after a question whose focus starts on Cancel.

### Performance targets

All proposed, to be measured on the low tier (proposed; measured per the Build guide protocol, confirmed by the owner).
Every phase keeps cheap performance budgets and regression checks (C4); the dedicated performance work, low- and mid-tier optimization among it, is Phase 3a (C4, F6).
The values measured are baselines, not gates, until targets are set after Phase 3 (#206), but for those of large models:

- Service ready within 5 seconds of start.
- Canvas stays responsive with 200 components: an end-to-end test adds 200 components by API and selecting a block paints within 100 ms (proposed).
  The same holds in every notation that draws a graph, each measured on a 200-component model of its own domain.
- Validation of a 200-component model within 200 milliseconds.
- Service uses under 300 MB of memory when idle.
- Large models (M23i, #696, #752), each a gate, the largest of three from the press to the frame painted with everything drawn:

| Step | Budget |
| --- | --- |
| Open a plan of 100,100 decisions from Home, until it is checked | 3 s |
| Save one changed field of it, until "Saved" | 3 s |
| Open its Results from Home | 5 s |
| Open a model of 9,001 parameters, until its 5,873 problems are listed | 2 s |

- A large process run (M21a, #813), a gate: 1,000 servers, 30 replications of 24 h, from its creation to its results, within 60 seconds and 1,500 MiB for all its processes together (`tests/perf/test_large_runs.py`; measured on 4 cores: 20 seconds and 860 MiB).
- A search (M21a, #821), a gate: 20 settings of 10 replications each, from its creation to its results, within 30 seconds (`tests/perf/test_search.py`; measured on 4 cores: about 5 seconds).

How the three service targets are measured (AKS-114, owner to confirm; `tests/perf/test_service.py`): "ready" is the first 200 from `GET /v1/system`, timed from just before `python -m ithax.service` is started; validation is `POST .../validate` of a model of 200 components (a source, 198 servers in a line and a sink) timed from request to response over loopback HTTP, the largest of 20 calls; idle memory is the resident memory of the service and every process it started, after 5 seconds with no request, both just after the start and after a run has ended, with 300 MB read as 300,000,000 bytes.
Measured at M6 on 4 cores (`docs/research/perf-M6.md`; not the low tier, owner to confirm): on Python 3.13, ready in at most 1.4 seconds, validation in at most 0.16 seconds (median 0.08), idle at 178 MiB after the start and 249 MiB (261 MB) after a run; on Python 3.11 within 5% of these, idle at 257 MiB (269 MB) after a run.

How the canvas target is measured (AKS-121, owner to confirm; `tests/perf/test_interface.py`, which starts the service with the built interface and runs `ui/perf/canvas.perf.ts` in Chromium): a model of 200 components (a source, 198 servers in a line and a sink, placed in a grid of 20 columns) is written with `PUT .../model`, the Canvas opens on it at 1,280 × 800, fitted to the view, and 12 drawn blocks are clicked in turn; one selection is timed from the click's `pointerdown` to the first frame painted after the block is drawn selected and the side panel names it, and the largest of the 12 is the measurement.
Measured at M9 on 4 cores, Python 3.13 and Chromium 153 (`docs/research/perf-M9.md`; not the low tier, owner to confirm): at most 30 to 36 ms in four runs, median 20 to 22 ms, against 100 ms; the Canvas opened in about 2 s; with the interface served the service was ready in at most 1.4 s and idled at 183 MiB (192 MB) after the page had loaded the canvas; the interface's JavaScript is 1,283 kB (396 kB gzipped) and its CSS 54 kB.
The same check runs on a model of 200 components in each drawing that is a graph (#587, `docs/research/perf-canvas-notations.md`; not the low tier, owner to confirm): at most 75 ms for processes, 31 ms for stocks and flows and 54 ms for agents, in three runs.

How the budgets of large models are measured (M23i; `tests/perf/test_large_models.py`, which runs `ui/perf/large.perf.ts` as above): the plan ships from 100 sites to 1,000 customers as an indexed model, each step is done three times with each opening in a page of its own, and a screen holds at most 3,000 page elements.
Measured on 4 cores (`docs/research/perf-large-models.md`; not the low tier, owner to confirm): at most 1.3 s, 1.1 s, 2.5 s and 0.9 s in two runs.
The budgets are about twice that or more, for the slower cores of a low-tier laptop.

For a notation added after M9 (#538, M23a) the same script runs on that domain's model: for `system_dynamics`, 67 stocks in a line joined by 67 flows, with 66 auxiliaries that each name two stocks; for `agent`, 10 populations of 6 states with 190 transitions among them (a state is an entry of `states`, not a component, so that is 200 components).
The measure is the same: 12 nodes chosen in turn, the largest time from `pointerdown` to the first frame with the node drawn selected and the side panel naming it.
The figures are recorded in `docs/research/perf-canvas-notations.md` and are baselines, as M9's is (#206).

## Design before building

This spec lists the screens and what each must do.
It does not contain their visual or interaction design.
These are needed before interface code is written.

Produced by a session:

- [x] User flows for Learn mode and Build mode, from first launch to first result: `docs/design/flows.md`.
- [x] Wireframes for the seven screens, the canvas first: `docs/design/wireframes/`.
- [x] Interaction rules for the canvas: adding, connecting, selecting, undo, zoom, error display: `docs/design/canvas-interactions.md`.
- [x] A small design system: colours, type, spacing, block and port styles, light and dark themes: `docs/design/design-system.md`.
- [x] A check against accessibility guidelines: keyboard use, contrast, text size: `docs/design/accessibility.md`.
  The interface is mouse-first for now: the keyboard support built is kept, and new keyboard work is deferred (owner decision C5, 2026-11-13).
- [x] Wireframes for the stock-and-flow canvas, the agents canvas and the outline of a domain the Canvas cannot draw: `docs/design/wireframes/` (#538).
- [x] Node and line styles for both notations, each kind told apart by shape or pattern and a word: `docs/design/design-system.md`.
- [x] The action tables of both notations (pointer, keyboard, edit sent): `docs/design/canvas-interactions.md`; their rows in the keyboard map and the pointer alternatives: `docs/design/accessibility.md`.

The design the three items draw from is `docs/design/canvas-redesign.md` (#538).

Done by the owner:

- [ ] A walkthrough of the wireframes with at least one student and one business user, both outside the project.
  If nobody is available within two weeks of the wireframes being ready, the owner does a scripted think-aloud walkthrough, logs the gap in `docs/DECISIONS.md`, and the outside walkthrough becomes a condition of M10 instead of M9 (the owner took this fallback on 2026-11-06, below).

M9 may start when the five files exist and the owner has recorded the walkthrough or its fallback.
A notation's code may start when its three items above exist.

Owner decision, 2026-11-06: the fallback is taken.
Nobody outside the project has walked through the wireframes.
The owner's own step-by-step review of the design, with two AI persona walkthroughs (`docs/research/spec-3-persona-walkthrough-student.md` and `-business.md`), counts as the owner walkthrough; the gap is logged in `docs/DECISIONS.md`; the walkthrough with at least one student and one business user outside the project is a condition of M10 instead of M9.
The box above stays unticked until that outside walkthrough happens.
From the Phase 1 review, walkthroughs are done by agents in assigned roles, such as a student and a business analyst, as a gate in every phase, plus one or two people at v0.1.0 (owner decisions C1 and C2, 2026-11-13; check 2 of `docs/release/v0.1.0-owner-checks.md`).

## Research before building

Complete these and record the findings, with sources, in a short note in the repository before writing code.
If a finding contradicts this spec, update the spec first.

- **M9 · Interface study.** How JaamSim, PrePoMax, AnyLogic and FlexSim lay out canvas, palette, properties and results.
  What do users praise and complain about?
- **M9 · Node-editor patterns.** How general workflow tools handle large graphs, grouping and errors.
- **M6 (service) and M9 (interface) · Framework check.** Current state, licences and Linux support of Tauri, Electron, Qt and React Flow.
- **M27 · Windows installer** (F5, #848).
  How Ithax is packaged, signed, installed and updated on Windows, and its memory cost on a low-tier machine.
- **M23a · Notations.** How stock-and-flow editors (Vensim, Stella, Insight Maker, NetLogo's modeller, XMILE's views), statechart and agent tools (AnyLogic, Mesa), Modelica editors (OMEdit) and reliability tools draw and edit their models, and what React Flow gives for nested nodes, custom lines and layout: `docs/research/spec-3-canvas-notations.md`.
- **Phase 3 · Engine packaging.** Environment managers that can install compiled solvers reproducibly.

## Acceptance tests

| Test | Milestone | Checked by | Evidence |
| --- | --- | --- | --- |
| A pointer-only end-to-end test (Playwright or tauri-driver; Tauri's documentation lists `tauri-driver` for Linux and Windows, read 2026-11-06, 2026-11-08 and 2026-11-09; since M11 `tauri-driver` with `WebKitWebDriver` drives the desktop shell on Linux to Home, `tests/desktop/test_shell.py`, AKS-142, and this test stays in Playwright, since the shell shows the same page from the same service) builds, runs and views the coffee shop; the saved model equals `examples/coffee_shop.json` except `ui` and `format_version` (a new project is written at the reader's version, 0.3 since #77, and the example is 0.1); `till.wait.mean` is within 3 standard errors of 270 s at the seed fixed in the test (the spec 2 pass rule) | M9 | agent; the owner repeats it by hand once before release | `ui/e2e/pointer-only.spec.ts`, "the coffee shop is built, run and viewed by pointer, through documented routes only" (Playwright 1.63.0 with Chromium, in the CI job `interface`): from the first start to Results by mouse, typing only values into fields, any other key press failing the test; at seed 12345, 30 × 210 h (200 h measured after the 10 h warm-up, #86), `till.wait.mean` 267.74 s, half-width 9.05 s, 0.51 standard errors below 270 s; Results shows no finding and the footer (AKS-121) |
| Every interface action is reproducible by API: the end-to-end request log contains only documented `/v1` routes | M9 | agent | The same test: the service is started as `tests/service/logged_service.py`, which logs every call that reaches it, outside the hardening rules, and `tests/service/request_log.py` fails on any call the router did not match to a row of the endpoint table (read from this file as `tests/service/test_routes.py` reads it) or answered with 400 or above; the page's own requests are all under `/v1`, those outside `/v1/ui/` all API requests. The log is the test's; the product has no request log (`tests/service/test_request_log.py`; AKS-121) |
| Route table test | M6 | agent | `tests/service/test_routes.py` |
| A run survives a client disconnect | M6 | agent | `tests/service/test_run_disconnect.py` |
| Reopening the interface mid-run shows its progress | M9 | agent | `ui/e2e/results.spec.ts`, "a fresh load mid-run finds the run and shows its progress until it is done" (AKS-138): the page is reloaded on the project's Run monitor while a 1,500 h coffee-shop run goes on, finds the running run, shows its progress and follows it to done |
| The app works with outbound network blocked | M6 | agent | `tests/service/test_offline.py`: create, edit, validate, run and results against a service process whose processes, run workers included, refuse every network operation that is not loopback (AKS-114, owner to confirm) |
| Fresh install to first result under ten minutes on Linux in a clean container | M11 | agent | `tests/linux_package/test_linux_package.py` (marker `package`, CI job `package`; AKS-127): the archive built by `scripts/package_linux.py`, in a plain `ubuntu:24.04` Docker container as its user `ubuntu`: checksum, unpack, `install.sh`, `ithax-launcher --print-url`, then the coffee shop template through the documented `/v1` routes to its summary, about 12 s inside the container and under 30 s with its start, against 600 s; `till.wait.mean` 267.7 s, 0.5 standard errors from 270 s, no finding. The same with `--network none` (an outbound lookup and connection fail inside), and the installed `ithax` runs the installed shell to Home under Xvfb |
| The AppImage reaches a first result offline in a clean container, and mounted with FUSE | M16 | agent | `tests/linux_package/test_linux_package.py` (marker `package`, CI job `package`; #88): checksum, then the coffee shop template through `... launcher --print-url` in `ubuntu:24.04` with `--network none` and `APPIMAGE_EXTRACT_AND_RUN=1`, and on the runner mounted with FUSE; the extracted tree is the archive's plus its top files; a second build gives the same bytes |
| The remote host is set on the Settings screen, and a run started from the interface with the target `remote` runs on it and shows its results; the chooser beside Run starts at the model's `run.target`, and a run started without touching it sends no `target` | M21a | agent; `ui/e2e/remote.spec.ts` with a stand-in `ssh` that runs each command on this machine, and the target itself against a local sshd | `the remote host is checked and saved in Settings` and `a run goes to the host that is chosen beside Run, and shows its results`; `tests/service/test_remote_check.py`, `tests/runs/test_remote_sshd.py` |
| A corpus of hostile files (a workbook with one far cell, a Parquet file of one repeated row that decodes to gigabytes, a Parquet file whose footer makes pyarrow abort, byte-flipped copies of valid `.xlsx` and Parquet files) is sent to the import, the fit and the run table routes: each request is refused with its code within its deadline, the service's peak memory stays under its measured bound, and the service answers the next request | M23h | agent | `tests/service/test_hostile_files.py`; the whole corpus through the decode worker, without the routes: `tests/properties/test_hostile_files.py` |
| A body over its route's limit is 400 with E184 before it is parsed, an edit batch as large as the model limit is taken, and a project folder whose `model.json` is over the limit is refused with E186 | M23h | agent | `tests/service/test_body_limit.py::test_a_put_over_the_model_limit_is_400_with_e184_before_it_is_parsed`, `::test_another_body_over_one_mib_is_400_with_e184`, `::test_an_edit_batch_as_large_as_the_model_limit_is_taken`, `::test_a_model_json_over_the_limit_is_e186_and_not_read` |
| A stream listener that stops reading is closed with 1013 once 1,000 events wait, and the service's memory does not grow with the events sent after; removing a project drops its locks | M23h | agent | `tests/service/test_events.py::test_a_listener_that_stops_reading_is_closed_with_1013_once_1000_events_wait`, `::test_a_real_client_that_stops_reading_gets_1013_when_it_reads_again`; `tests/service/test_lock_table.py::test_a_service_that_opens_and_removes_many_projects_keeps_no_locks` |
| `SIGHUP` stops the service as `SIGTERM` does: its run ends with E191, `service.json` is removed and the exit status says `SIGHUP` | M23h | agent | `tests/service/test_faults.py::test_a_service_stopped_by_a_signal_interrupts_its_run` |
| A second stop signal at any point of the stop, or a first one as soon as `service.json` is written, leaves no `service.json`, no worker and no held `service.lock`, one sent to a stop that hangs ends it, a second `SIGINT` ends a service whose request threads are all blocked and does not skip the end of its runs, and a start or stop that waits without limit is given up at the limit (#703) | M23h | agent | `tests/service/test_faults.py::test_a_second_signal_at_any_point_of_the_stop_leaves_nothing_behind`, `::test_a_signal_while_the_service_starts_leaves_nothing_behind`, `::test_a_second_signal_ends_a_stop_that_hangs`, `::test_a_second_sigint_ends_a_service_whose_threads_are_all_blocked`, `::test_a_second_sigint_does_not_skip_the_application_s_own_stop`, `::test_a_stop_that_waits_without_limit_ends_at_its_own`, `::test_a_signal_ends_a_service_whose_main_thread_hangs` |
| Stopping the service while a decode worker runs leaves no worker process, by the service's own stop and not only by the parent-death signal (#638) | M23h | agent, on Linux with the parent-death signal turned off for the test, so the stop path every platform shares is what ends the worker; on macOS itself: owner (the repository has no macOS CI job) | `tests/service/test_main.py::test_a_stopped_service_leaves_no_decode_child` |
| No more decode workers run at once than the machine's memory allows, and no more than one CSV file is decoded at once; the next reads wait their turn in order, are refused with their caller's code when it does not come, and are let go at once by a stop (#655) | M23h | agent | `tests/model/test_bounded_child.py::test_no_more_children_run_at_once_than_are_allowed_and_the_rest_take_turns`, `::test_a_stop_lets_go_of_the_reads_that_wait`, `::test_the_reads_this_process_makes_itself_go_one_at_a_time_in_order`; `tests/service/test_run_data_reads.py::test_csv_files_are_decoded_one_at_a_time_whoever_asks`; `tests/service/test_data.py::test_a_file_whose_turn_to_be_read_does_not_come_is_e189`; `tests/service/test_runs.py::test_a_table_whose_turn_to_be_read_does_not_come_is_404` |
| While a run's start waits for another project's slow read, its own project's `GET .../model` answers and another run starts; a start whose files get no turn waits once, however many it names; a file imported again meanwhile is the one the run uses (#655) | M23h | agent | `tests/service/test_run_data_reads.py` |
| A `service.log` over the limit is rotated at the next start by the launcher, and the earlier `service.log.1` is replaced | M23h | agent | `tests/launcher/test_launch.py::test_a_log_over_the_limit_is_rotated_and_the_earlier_one_replaced`, `::test_the_launcher_rotates_the_log_before_it_starts_a_service` |
| A model of a domain without a notation (`chain`) opens as the read-only outline with its notice, offers no control that changes the model, and runs | M23a, built first (steps 1 and 2 of `docs/design/canvas-redesign.md`) | agent; `ui/e2e/outline.spec.ts` | `a chain opens as an outline, read-only, and runs` |
| No model is drawn in another domain's notation: for every domain `POST /v1/projects` takes, the Canvas shows that domain's notation or the outline, and the palette offers only that domain's types | M23a, built first (steps 1 and 2 of `docs/design/canvas-redesign.md`) | agent; `ui/e2e/outline.spec.ts`, and the conventions check that no domain is named outside `ui/src/canvas/notations/registry.ts` | `ui/src/canvas/notations/contract.test.ts` (each domain has one notation, an unknown one the outline, and the palette lists the types of its own domain alone); `ui/src/canvas/notations/domainNames.test.ts::is written only in the registry`; `ui/e2e/outline.spec.ts::a chain opens as an outline, read-only, and runs` |
| The Drug infusion model is built from an empty `system_dynamics` project by pointer, runs and is viewed; the saved model equals `templates/drug_infusion/model.json` except `ui`, `format_version` and `meta.description` (no control writes a description; M9's coffee shop row leaves out the first two the same way); the request log holds only documented routes | M23a | agent; `ui/e2e/stockflow.spec.ts` | `the template is built by pointer, and runs`, with `ui/e2e/from-empty.ts` |
| The Epidemic among people model is built from an empty `agent` project by pointer, runs and is viewed; the saved model equals `templates/epidemic_agents/model.json` except `ui`, `format_version` and `meta.description`, its parameters' unit `1/d` set in the Parameters panel's unit field; the request log holds only documented routes | M23a | agent; `ui/e2e/agents.spec.ts` | `the template is built by pointer, and runs`, with `ui/e2e/from-empty.ts` |
| A spec 5 model with no `ui` (`benchmarks/spec_5/sir_system_dynamics/model.json`) opens with every component drawn once, no two nodes on one place, and the same picture on a second opening; nothing is written by opening it | M23a | agent; `ui/e2e/stockflow.spec.ts` | `a model without places is drawn once, the same each time, and opening writes nothing`; `ui/src/canvas/notations/stockflow/stocks.test.ts` lays every such model of the repository out with no two items overlapping |
| Every notation passes the contract test over every model of its domain in `templates/`, `benchmarks/` and `tests/compat/models/`: each component drawn once, each `refers_to` setting a line or a marked broken reference, each node and line named in words | M23a | agent; `ui/src/canvas/notations/contract.test.ts`, run over every entry of `ui/src/canvas/notations/registry.ts` | `ui/src/canvas/notations/drawing.test.ts` for the three notations that draw a graph, 87 models, none of which has a broken reference (`ui/src/canvas/notations/stockflow/graph.test.ts` draws one), and for the Diagram of every plan, whose lines carry their numbers and are read in its Table; `contract.test.ts` for the list of notations |
| The canvas tests of M9 (`canvas.spec.ts`, `pointer-only.spec.ts`, `plan.spec.ts`, `learn.spec.ts`) pass with what they assert unchanged after the `process` and `optimization` canvases become notations | M23a | agent; the four files named | The four files pass at M23a's close. The move itself (#582, #583) changed nothing in them; later steps changed names and words they read and the routes listed (#581, #585, #845, #636) and added cases |
| Selecting a node on a 200-component canvas paints within 100 ms in each notation that draws a graph | M23a | agent; `ui/perf/canvas.perf.ts` with each domain's model, under `taskset -c 0-3 pytest -m perf`; baseline, not a gate, until targets are set (#206) | `tests/perf/test_interface.py` runs it; medians in "Performance targets" |
| Each notation's canvas meets WCAG 2.2 AA in the light and dark themes, and each of its actions has a keyboard path and a single-pointer path | M23a | agent; the axe checks and the pointer-only and keyboard cases of `ui/e2e/stockflow.spec.ts` and `ui/e2e/agents.spec.ts` | `the diagram meets WCAG 2.2 AA in the … theme`, `a flow is added from the keyboard`, `the drawing meets WCAG 2.2 AA in the … theme`, `states and a transition are added from the keyboard`, `arrow keys move a population and its selected state once`; the process canvas in `ui/e2e/canvas.spec.ts`, the plan in `ui/e2e/plan.spec.ts` |
| Home's gallery lists the two spec 5 templates, and each lesson runs from "Start the lesson" to its result | M23a | agent; `ui/e2e/home.spec.ts` with `ui/e2e/gallery.ts`, and `ui/e2e/learn.spec.ts` | `Home creates Process and Plan projects and lists them` (every template the interface draws, `ui/e2e/gallery.ts`); `the … lesson runs to its result by pointer alone`, one for each of the two |
| The time unit of a `system_dynamics` model is changed on the Experiment screen by `set_path` at `/time_unit`, and a `remove_path` there is refused (E180) | M23a | agent; a request test under `tests/service/` and `ui/e2e/experiment.spec.ts` | `tests/service/test_models.py::test_the_edit_tools_set_the_step_and_the_time_unit`; `tests/model/test_edits.py::test_set_path_changes_the_time_unit_of_a_system_dynamics_model`; `a new experiment that runs by steps has no problem, and shows its results (system_dynamics)` |
| `set_experiment` sets `time_step`; a new experiment in a `system_dynamics` model made by one `set_experiment` with a `length` and a `time_step` holds no `warmup` and no `replications` and validates with no issue, and one made without them takes those of the first experiment (#807); the Experiment screen's "New experiment" in a new `agent` project gives one with no E407; a `process` model's new experiment is unchanged | M23a | agent; a request test under `tests/service/`, a compat test under `tests/compat/`, and `ui/e2e/experiment.spec.ts` | `tests/model/test_edits.py::test_a_new_stepped_experiment_takes_the_length_and_step_of_the_first`, `::test_a_new_stepped_experiment_holds_the_length_and_step_it_is_given`, `::test_set_experiment_changes_the_step_and_the_record_interval`, and `::test_set_experiment_with_a_new_id_starts_from_the_base_defaults` for a `process` model; `tests/service/test_models.py::test_the_edit_tools_set_the_step_and_the_time_unit`; `a new experiment that runs by steps has no problem, and shows its results` and `a new experiment in a new project has no error`, for both domains; `tests/compat/models/` holds the new projects of earlier versions |
| The Parameters panel's unit field writes a `quantity` parameter's `unit` with `set_parameter` and clears it with `remove_parameter_field` | M23a | agent; `ui/e2e/agents.spec.ts` | `the template is built by pointer, and runs`; `ui/src/canvas/CanvasScreen.test.tsx` |
| With nothing selected the drawing is at least 85% of the window at 1,280 × 800 and at 1,920 × 1,080, for a process model, stocks and flows and agents, and for a plan and the outline until a run is done; every action of the panes that went is reached by pointer and by keyboard, an item that takes the focus lies under no pane, and at 200% text nothing of the screen is cut off (#1064) | M21c | agent; `ui/e2e/model-screen.spec.ts` | the whole of `model-screen.spec.ts`; for a plan and the outline also `answer-card.spec.ts` and `outline.spec.ts` |
| Every template opens with no text of its drawing under 11 px at 1,280 × 800 and 1,920 × 1,080, and says how many items lie outside the view when any do; at 200% text the text of the drawing is not under 11 px either; a view the user has not moved is fitted again when the window changes size or the problems list comes over a block, and neither a view the user moved nor the opening of the side panel is a reason to zoom (#1030) | M21c | agent; `ui/e2e/canvas-fit.spec.ts` | `every drawn template opens readable`; `the view follows the window until the user moves it, and never the side panel`; `blocks keep clear of a notice that comes` |
| After a run each block holds its own result, and one card over the drawing gives the headline of Results, with a way to all results; it offers a next step only from a finding (#1064) | M21c | agent; `ui/e2e/answer-card.spec.ts`, `ui/e2e/results.spec.ts`, `ui/src/canvas/AnswerCard.test.tsx` | `the canvas shows the last run on its blocks, and says when the model has changed`; the whole of `answer-card.spec.ts` |
| The headline of every template's run, and of its exercise's, names the template's key measure with its value, and no Results page says that no finding rule fired (#595) | M21c | agent; `ui/e2e/results.spec.ts`, `ui/src/results/report.test.ts`, and `tests/templates/test_templates.py` for the headline of each template's and exercise's run | `test_the_template_reproduces_its_expected_values`, whose `HEADLINES` hold how each run and exercise begins; `test_every_run_says_what_it_answers_first`; `report.test.ts`, "leads with what the run answers and why, and never with a caveat (issue 595)" |
| A source, a server and a sink dropped on a blank canvas show no error styling and no error text: each block with an unset required setting says "To fill in", and the sink shows nothing; the saved components hold `params` `{}` and the validation response still carries E122 for the source and the server (#600, checks 1 and 2) | M21c | agent; `ui/e2e/canvas.spec.ts`, and a unit test of the to-fill-in helper, `ui/src/canvas/toFillIn.test.ts` | `new blocks ask calmly for what they need, and Run leads to it (#600)`; the whole of `toFillIn.test.ts` |
| A wrong typed value (a capacity of `0` or `abc`) is an error at once; with something to fill in, Run is unavailable with its counted reason and `POST .../runs` answers 422; after Run is pressed the unset fields show error emphasis until they are filled or the screen is reloaded; a branch whose `weights` lack a route's weight is an error, not "To fill in" (#600, checks 3 to 5) | M21c | agent; `ui/e2e/canvas.spec.ts`, `ui/src/canvas/toFillIn.test.ts`, and `tests/service/test_runs.py` for the 422, on errors in general | `new blocks ask calmly for what they need, and Run leads to it (#600)`; `toFillIn.test.ts`, "is not a route with no weight" and "after a press of Run"; `test_a_model_with_errors_is_422_listing_the_issues_and_creates_nothing` |
| No field whose absence gives an error is labelled "optional": a test walks the type catalogue and checks every setting's label against its `required` flag and the one-of-two pairs; `tests/compat/` passes unchanged, and the change touches no file under `src/ithax/model/` or `src/ithax/service/` (#600, checks 6 and 8) | M21c | agent; `ui/src/canvas/optionalLabels.test.ts` over the type catalogue, and `tests/compat/` | the whole of `optionalLabels.test.ts` and of `tests/compat/` |
| No main text of the interface holds a JSON pointer, an issue code, a model-file key or the word "spec": a test over the interface's strings, and an end-to-end pass over each issue code the interface's actions can cause, which finds the code and path under "Details" | M21c | agent; `ui/src/app/words.test.ts` over the strings, for codes and numbers of issues and specs, and `ui/src/issues/issueWords.test.ts`, `ui/e2e/details.spec.ts` and `tests/test_ui_fixtures.py` over the issue codes, where paths and keys are looked for too | `words.test.ts`, "holds no code of the project's own"; `issueWords.test.ts`, "holds no path, code, quoted key or empty name, without its model either"; the whole of `details.spec.ts`; `test_the_interface_words_the_issues_the_service_finds` |
| Ticking "Search for the best parameter values" and leaving the form writes nothing; completing it writes one batch, and the model validates with no error | M21c | agent; `ui/e2e/experiment.spec.ts` | `the search is a form that saves nothing until it is complete (#597)` |
| A new plan with two decisions, a goal to maximize and one limit runs to a finite answer with no bound typed: each decision's lower bound is 0 | M23f | agent; `ui/e2e/plan.spec.ts` | `ui/e2e/plan.spec.ts`, "the product mix entered by pointer validates with no issues and equals the benchmark" |
| The Build form ends on "Your numbers": every input of the template is changed there, Run starts a run, and the saved model differs from the template's only at the places the inputs name | M21c | agent; `ui/e2e/build.spec.ts` | "a Build-mode user without data reaches a completed run changing only the numbers asked for" |
| With a shift in the model a new project's run is whole days, one that is not is flagged with the length that would be, and the shift's times are shown and typed as times of day | M21c | agent; `tests/model/test_run_length.py`, `ui/src/canvas/clock.test.ts` | `test_a_new_project_runs_for_a_whole_day`; `ui/src/canvas/CanvasScreen.test.tsx`, "edits a branch's routes and weights, a pool reference and a schedule's shifts" |
| One opening-hours block closes a source and several servers and pools at the same hours, and the blocks it opens are ticked on the Model screen | M21c | agent; `tests/engines/process/test_opening_hours.py`, `tests/model/test_hours.py`, `benchmarks/opening_hours` | `test_one_block_opens_the_source_the_server_and_the_pool`; `ui/src/canvas/CanvasScreen.test.tsx`, "ticks the blocks that open at the same hours" |
| An option that sets a parameter the search varies is asked about on the Study screen, compare or search, and no table of a run heads a column with an option whose value the search replaced | M21c | agent; `ui/e2e/compare-or-search.spec.ts`, `ui/src/api/optionNames.test.ts`, `ui/src/experiment/experiment.test.ts` | the whole of `compare-or-search.spec.ts` and of `optionNames.test.ts`; `experiment.test.ts`, "leaves to the search what it changes, out of the options (issue 824)" |
| An exported project opens again from its zip, as a separate copy or in the place of the first, and can leave out its imported data and its past runs; a zip that is not safe to unpack, and a folder whose `runs` or `data` leads out of it, are refused | M21c | agent; `tests/service/test_project_import.py`, `ui/e2e/share.spec.ts` | `a project is exported without its data, and its zip opens as a copy or in its place` |
| A new branch sends an item to a free server and never behind one that is busy, and a saved model keeps its rule and its numbers | M21c | agent; `tests/engines/process/test_branch.py`, `ui/src/canvas/notations/process/edits.test.ts` | `test_least_busy_counts_the_item_in_service`, `test_the_wait_at_two_tills_is_the_exact_one`; `gives a new branch the rule that counts items in service, and other blocks nothing` |
| "Try a change" on the capacity of a block under a shift raises both and says so: two ovens bake 200 loads against 100 | M21c | agent; `ui/e2e/second-oven.spec.ts`, `ui/src/canvas/tryChange.test.ts` | `a second oven under a shift is one step, and bakes twice as much` |
| Changing an input of a calculator's worked example clears its others, typed numbers outlast a look at another screen, and an answer copies with its inputs and source | M21c | agent; `ui/e2e/calculators.spec.ts`, `ui/src/calculators/CalculatorsScreen.test.tsx` | `typed numbers stay apart from the example, outlast a look at Home, and copy with the answer (issue 1031)` |
| A block of spreadsheet cells pasted into a plan's table fills it and adds the rows it needs, in one undo step, and a plan's Data screen says so and offers no fit | M21c | agent; `ui/e2e/plan.spec.ts`, `ui/src/canvas/notations/plan/paste.test.ts`, `ui/src/data/DataScreen.test.tsx` | `a plan's numbers pasted from a spreadsheet fill its tables, one undo step each (issue 822)` |
| The Run monitor shows the time taken and, for a run of replications, the time left, which is within a factor of two of the truth at half way on a 60 s run | M21a | agent; `ui/e2e/run-monitor.spec.ts`, and a unit test of the estimate, `ui/src/monitor/timeLeft.test.ts` | `a run tells the time taken and left, and the list is newest first`; `ui/src/monitor/timeLeft.test.ts` |
| While a process run goes on, the Run monitor shows each scenario's key numbers from its finished repeat runs with "from n of N"; the last ones equal the summary's averages and ranges, none of one scenario comes within 2 s of the one before but the last, a reload shows them again, a cancelled run stops sending them and a remote run sends them too; a search lists each candidate once, in order (#116) | M21a | agent; `ui/e2e/run-monitor.spec.ts` and tests under `tests/runs/` and `tests/service/` | `tests/runs/test_live_numbers.py`, `tests/service/test_run_feed.py`, `ui/src/monitor/LiveNumbers.test.tsx`; `a run shows each option's numbers so far, and a reload shows them again` and `a search lists its trials as they finish` |
| Results says when the model has changed since the run shown and when a newer run goes on, with a way to it; runs are listed newest first by time, experiment and repeat runs (#592) | M21a | agent; `ui/e2e/run-monitor.spec.ts` | `Results says when the model has changed and when a newer run goes on`; `tests/service/test_model_changed.py`, `ui/src/results/RunNews.test.tsx` |
| `GET /v1/runs/{rid}/tables/{name}` takes `offset` and `limit` and a thinned `timeseries`; a run whose table is past the limit of a whole read shows its chart over time, and its CSV is streamed in bounded memory (#606) | M21a | agent; tests under `tests/service/`, `ui/e2e/results.spec.ts` | `tests/service/test_run_table_part.py`, `test_run_table_child.py`, `test_run_table.py`, `test_runs.py`, `ui/src/results/ResultsScreen.test.tsx`, `ui/e2e/results.spec.ts` |
| A model of 1,000 blocks run 30 times over 24 h finishes within the budget that "Performance targets" gives it; a process run stopped by a limit or a cancel offers its finished repeat runs, marked as partial (#813) | M21a | agent; the nightly performance run, tests under `tests/runs/`, `ui/e2e/results.spec.ts` | `tests/perf/test_large_runs.py`, `tests/runs/test_partial_results.py`; `a run cancelled part way offers the results of its finished repeat runs` |
| A search over 20 settings starts its worker processes once, and its results equal those of one worker; a cancel or a limit still ends every process of it, and an agent run's repeat runs use the same workers (#821) | M21a | agent; tests under `tests/runs/`, and the nightly performance run | `tests/engines/test_pool.py`, `tests/runs/test_local_search.py`, `tests/engines/agent/test_mesa_adapter.py`, `tests/perf/test_search.py` |
| A plan stopped by its time limit shows the best plan found with its gap, and a trade-off's points that stopped at a limit are kept and marked (#814) | M21a | agent; tests under `tests/engines/` and `tests/runs/`, `ui/e2e/plan.spec.ts` | `tests/engines/optimize/test_time_limit.py`; `a plan and a trade-off stopped at a limit show what was found, not proven` |
| Waits and times in the system have a share within a target, the 50th, 90th and 95th percentiles and the maximum, each with its likely range, and a large number still inside at the end is said (#819) | M21a | agent; a spec 2 benchmark, `ui/e2e/results.spec.ts` | `benchmarks/overloaded_day`; `an overloaded day tells who is still inside, and how long most waited` |
| Results shows how each server and pool spends its time, blocked apart from working, and the bottleneck finding names the station that works most (#820) | M21a | agent; `benchmarks/blocked_line` (spec 2), `tests/engines/process/test_station_time.py`, `ui/e2e/results.spec.ts` | `benchmarks/blocked_line`, `tests/engines/process/test_station_time.py`; `a blocked station is told from a working one, and a batch from its items` |
| The headline and the key numbers show while the tables are still awaited, and nothing above moves when they come (#679) | M21a | agent; `ui/e2e/results.spec.ts` | `the headline is there while the tables are still read` |
| One table compares the options, a column each and one for the difference; a metric at its trivial value in every option is behind "Show all"; a zero difference reads "the same"; an infeasible plan has a heading of its own (#593) | M21a | agent; `ui/e2e/results.spec.ts`, `ui/src/results/ResultsScreen.test.tsx` | `two options share one table, below the chart, and the document stays put` and `the arrow keys scroll a table of many options, its measures staying in sight`; `shows an empty plan and a table that cannot be read` in `ui/src/results/ResultsScreen.test.tsx` |
| Two runs are shown side by side: two plans with the goal and the decisions that differ, two simulations on chosen measures (#800); a finished chain opens its last model's results, named with the chain (#1027) | M21a | agent; `ui/e2e/compare.spec.ts`, `ui/e2e/outline.spec.ts` | `ui/e2e/compare.spec.ts`, `ui/src/results/runPair.test.ts`, `a chain opens as an outline, read-only, and runs` |
| The dot strip and the interval-shrinkage chart show each repeat run and how the likely range narrows, the last point equal to the key number, and the Canvas marks busy shares, waits and the bottleneck of the latest run, naming its scenario and saying when it is old; each has a text alternative (#269) | M21a | agent; `ui/e2e/results.spec.ts` | `ui/e2e/results.spec.ts` (issue 269), `ui/src/results/runCharts.test.ts`, `ui/src/canvas/AfterRun.test.tsx`, `tests/service/test_run_table_convergence.py` |
| The PDF report embeds its fonts and charts, and gives on its first page the answer, what each option changes and what was modelled; the file is named after the project (#270) | M21a | agent; `ui/e2e/results.spec.ts`, which reads the fonts and images of the file | `the coffee shop runs from the Canvas; its results have no finding, the footer and the exports` and `the report of a model over time has its chart over time`; `ui/src/results/pdf.test.ts`, `reportInputs.test.ts`, `reportCharts.test.ts` |
| At 1,280 × 800, in both themes and at 200% text, no screen has two vertical scrollbars, a cut-off or overlapping control, or a word broken in a table cell | M29 (a Medium finding; if the finding is moved, this row's tag moves with it and the reason is recorded) | agent; `ui/e2e/layout.spec.ts` (new) | |
| A CSV with a column of timestamps gives the gaps between rows as a column that is fitted and used for a source's `interarrival` | M29 (a Medium finding; if the finding is moved, this row's tag moves with it and the reason is recorded) | agent; `ui/e2e/data.spec.ts`, and `tests/service/test_data.py` for the gaps | |
| A calculator's lists are filled from the columns of a CSV, an Excel and a Parquet file, by pointer and by keyboard; rows with an empty cell are left out of every list that goes row by row, and their number is said | M36 | agent; `ui/e2e/calculators.spec.ts` | `groups come from a file, divided by a column, and the answer names them` (CSV), `a workbook fills a regression by the keyboard, and a row with a gap leaves every list` and `a Parquet file fills a control chart's lists by the pointer`; the counts in `ui/src/calculators/fill.test.ts` |
| A control chart shows its limits and marks each point outside them by more than colour, and its table says the same; it meets WCAG 2.2 AA in both themes | M36 | agent; `ui/e2e/calculators.spec.ts` | `a control chart is drawn from a file, with a mark on the point that signals`, and `the forms and an answer meet WCAG 2.2 AA` in the light and in the dark theme; `ui/src/calculators/controlChart.test.ts` |
| Help's "Connect an assistant" gives the command and the configuration to copy, and shows when a client last connected to the open project | M28 | agent; `ui/e2e/help.spec.ts` | |
| Fresh install to first result under ten minutes on Windows (F5, #848) | M27 | agent, in CI on a Windows runner | |
| All Phase 1 templates run on a machine or virtual machine capped to the low tier | M10 | agent on a capped container; the owner's low-tier measurement is listed, not gated (#102) | `tests/perf/test_templates.py` under `taskset -c 0-3` in a memory control group capped at 8 GiB: the ten templates and their exercises, 20 runs, every one done, 37.2 s in all, the slowest (the "How many machines?" exercise's search) 8.1 s; `docs/research/performance.md` (AKS-125). Not yet measured on the low tier |

## Changes in this version

2026-12-28, version 1.54, M21c closed (#1107):

- 2026-12-27, a calculator's inputs (#1031, M21c; a reading): "Screens" item 7 says that the first change to the worked example clears its other entries, which can be put back, that typed numbers are kept while the app is open, and that an answer copies with its inputs and source; "Acceptance tests" has a row.
- 2026-12-27, a capacity under a shift (#1035, M21c; a reading): "Canvas behaviour", Try a change, says that an option raises a block's capacity and its fullest shifts together, and when it does not; "Acceptance tests" has a row.
- 2026-12-27, starting values and forms (#597, M21c): a time with no value offers the unit in use in the model, or minutes, and a unit typed with a number is read; "Search for the best parameter values" and "Add objective" are forms that save only when complete.
- 2026-12-27, a lesson is run, not only read (#598, M21c): the learner runs the starting model before the exercise, and Results show before and after (spec 4 "Learn and Build modes").
  `GET /v1/templates/{tid}` adds the template's `model`, by which the lesson tells the learner's own version from its own.
- 2026-12-27, "Your numbers" (#599, M21c; `docs/decisions/2026-12-27-the-numbers-a-template-asks-for.md`): "Screens": the sheet is built, with when its Run starts; "Canvas behaviour", Views: "Open the model" on it shows the model in the side panel.
- 2026-12-27, cells pasted into a plan (#822, M21c; a reading): "Canvas behaviour", Optimization models, says what a block of spreadsheet cells does, "Data and Experiment screens" that a plan has no fit, and "Acceptance tests" has a row.
- 2026-12-27, whole days and times of day (#823, M21c; `docs/decisions/2026-12-27-runs-of-whole-days.md`): "Words, starting state and layout" says how the times of shifts and arrivals are shown and typed; a new project's experiment has a `length` of 24 h, not 8 h ("Endpoints", "Model edits").
- 2026-12-27, opening hours (#823, M21c): "Words, starting state and layout" says how the blocks that open together are chosen and drawn, and the acceptance table has a row for it.
- 2026-12-27, compare or search (#824, M21c; amendment of `docs/decisions/2026-12-04-search-within-each-scenario.md`): "Words, starting state and layout" says what the Study screen asks where an option sets a parameter the search varies, "Canvas behaviour" what "Try a change" does to such a search, "Screens" 6 (Results) how an option whose values were replaced is named, and the acceptance table has a row for it.
- 2026-12-27, open and export a project's zip, the interface (#825, M21c): Home ("How Home leads to the two modes") says what "Open a project" takes and asks and what "Export project" says first; the acceptance table has a row for the whole.
- 2026-12-27, open and export a project's zip, the service (#825, M21c; `docs/decisions/2026-12-27-opening-a-copy-of-a-project.md`, a reading): "Endpoints" adds `POST /v1/projects/import`, `as` for `POST /v1/projects/open`, `data` and `runs` for `GET .../export`, and `GET .../export/contents`; a folder whose `data` or `runs` leads out of it is refused.
- 2026-12-27, why there is no plan (#826, M21c; `docs/decisions/2026-12-27-why-there-is-no-plan.md`, a reading): "Run monitor, Results and Settings" shows why there is no plan in tables.
- 2026-12-27, a new branch's rule (#827, M21c; `docs/decisions/2026-12-27-a-rule-that-counts-items-in-service.md`, a reading): "Canvas behaviour" gives a new branch `least_busy`, and "Acceptance tests" has a row for it.
- 2026-12-28, a large plan opens as before (#1107, M21c): "Endpoints", `GET .../summary`, keeps the findings of the last runs asked for; "Canvas behaviour", After a run, asks for a plan's last answer once the model is checked.

2026-12-27, version 1.53, M33 closed (#627):

- 2026-12-27, the states on one chart (#595, M21c; DSN-7 of the council of 2026-12-25): the results of a model that runs in steps open with its stocks, or its population's states, on one chart over time, on the page and in the report; the other charts are as they were.
- 2026-12-27, what to watch out for (#595, M21c): Results lists a run's caveats under a heading of their own, with "Run again with n repeat runs" for a run that had too few; the headline is not said again under Findings; the run id and the engine are under "Details"; every export's name starts with the project's.
- 2026-12-27, what a run answers (#595, M21c; `docs/decisions/2026-12-27-every-run-says-what-it-answers.md`): the headline of "Results" is the run's answer with its reason, and never that no finding rule fired; the answer card and the side panel take the same, so "Nothing stands out." and the card's key measure go.
- 2026-12-27, shown once (#596, M21c): the side panel lists only the issues that no field shows, and has a block's settings before its id, label and place; the two settings of which one is needed say so in their labels.
- 2026-12-27, plain words (#596, M21c; `docs/decisions/2026-12-27-an-issue-in-the-screens-words.md`): the interface writes its own sentence for each issue code that its actions can cause, with the field's label; the code, the path and the service's message are under "Details"; the acceptance row names the tests that hold it.
- 2026-12-27, "To fill in" (#600, #597, M21c; `docs/decisions/2026-12-27-to-fill-in.md`): the rule is built, and holds for a distribution's missing key (E160) and a limit that counts no decision (E179) too; an empty plan has a guide in place of its warning mark.
- 2026-12-27 (#627): Results shows the plan of a `routing` model with a plot and tables of its own (`domains/routing.md` "In the app").
- 2026-12-27, a routing model has a screen of its own (#627, M33): "Domains the interface opens" and "Canvas behaviour" (Views) say so, and "New empty project" and Home offer it.
  The issues of a routing model are worded by the titles of its fields ("Plain words").
  "To fill in" counts the parts that a routing model lacks (E550).
- 2026-12-27 (#627): `POST /v1/projects` takes `routing`; `remove_component` takes the ways to a place out of the other places' tables; the notations' table gains `routing`.

2026-12-27, version 1.52, M35 closed (#901):

- 2026-12-27, the plan and the outline (#1064, M21c): "Canvas behaviour" (Views, After a run) says that both have the whole Model screen and the answer card, and that the outline's details show only while a row is selected; an outline in a narrow window scrolls again.
  The 85% of the window holds for the two until a run is done, their rows keep 14 rem, and a chain's answer is its last model's, by name.
  The panel of a block goes at once with its choice; it no longer shows the model for a moment first.
- 2026-12-27, one `Domain` object for each domain (#604, M35): "Compare with another run" also sets two answers of models solved once that are no plans side by side.
- 2026-12-26, the answer card (#1064, M21c): "Canvas behaviour" (After a run) says what the card over the drawing holds, for every model drawn as a graph; it replaces the bar that named the run; and "View" says that what comes over a block fits the drawing again beside a side panel that was open from the start.
- 2026-12-26, blocks with their own results (#1064, M21c): "Canvas behaviour" (After a run, View) say what a block shows of the last run, a source's and a sink's items with it, and that a fit stays beside a side panel that was open from the start.
- 2026-12-26, "Run options" (#1064, M21c): "Canvas behaviour" (Views, Run) and "Run monitor, Results and Settings" say that the experiment, the fidelity and "Run on" are chosen beside Run, and that the bar says what is not as usual.
- 2026-12-26, the larger drawing is built for a drawn model (#1064, #1030, M21c): "Canvas behaviour" (Views, View) say what is built, and that what comes over the drawing while the side panel is open does not fit it again; "Acceptance tests" names the tests.
- 2026-12-26, how the drawing takes the window (#1064, #1030, M21c; `docs/decisions/2026-12-26-panes-over-the-drawing-and-a-readable-opening.md`, a reading; built by the pull requests after it): "Canvas behaviour" says what lies over the drawing and when (Views), what the answer card holds (After a run) and how small the opening view's text may be (View); "Acceptance tests" adds three rows.
- 2026-12-26, one `Domain` object for each domain (#604, M35): `GET /v1/schema` adds `x-domains`; `POST /v1/projects` takes a domain that an extension adds, and "New empty project" offers it; `GET /v1/engines/problems` and Settings > Engines list domains that are left out too.
- 2026-12-26, a broken engine extension (#816, M35): "Endpoints" adds `GET /v1/engines/problems`, which Settings > Engines shows.
- 2026-12-25, the Windows preview's wheel (#833; `docs/decisions/2026-12-25-windows-preview-wheel.md`): "Packaging" says what the wheel carries, how it is installed and what CI checks; "Endpoints" where the service finds its parts.
- 2026-12-25, limits on native Windows (#833; `docs/decisions/2026-12-25-windows-limits.md`): "Service rules" says how a decode worker and a run are bounded and ended there, and "Lifetime" when an assistant ends the service it started.
- 2026-12-25, owner decision (#848; `docs/decisions/2026-12-25-native-windows.md`): "Architecture", "Packaging", the desktop shell, the M27 research item and the Windows acceptance row say that Windows runs natively, with WSL 2 as the fallback.

2026-11-05, version 0.3, spec review council:

- C18 (PRD-2, ARCH-9, ARCH-19, TEST-8): Phase 1 native on Windows as proposed default; packaging; tier testing; performance targets measured per protocol.
- C19 (ARCH-9, ARCH-18, ARCH-8, PRD-11, PRD-13): service rules rewritten: token over WebSocket, discovery file, hardening, lifetime, run queue, revisions, client header, first start.
- C20 (ARCH-6, ARCH-7, ARCH-14, ARCH-10, TEST-17, ARCH-8, ARCH-5): endpoints for templates, schema, project events, data, open; run request by domain; table names; route table test.
- C21 (ARCH-13, ARCH-8): edit semantics, `PUT .../model` saving rule, new edit kinds, status codes.
- C22 (ARCH-5, ARCH-12, ARCH-6, ARCH-17, PRD-12, PRD-11, PRD-13, PRD-7): scenario in events, reconnect semantics, `project.json` fields, external edits, results footer.
- C23 (TEST-9, PRD-10, TEST-1, TEST-8, TEST-12, PRD-2): version line, design checklist split with owner fallback, research items tagged, acceptance table.
- Verifier follow-up: the M9 end-to-end test uses the spec 2 pass rule (3 × standard error at a fixed seed).

2026-11-07, version 0.4, M6 closed (AKS-114); the lines below were added after version 0.3, during the review of PR #1, the M9 design, the owner design review and the M6 build:

- 2026-11-06, review of PR #1: `set_parameter` and `set_experiment` create the parameter or experiment when `id` is new, so a project started without a template can gain parameters and experiments through edits (and so through the MCP `edit_model` tool).
- 2026-11-06, M9 design (AKS-118, ahead of the milestone order at the owner's request): the five session items of "Design before building" are done in `docs/design/`; the owner walkthrough stays open.
  Framework check: React, React Flow and Tauri 2 confirmed, Tauri at 2.11.1 or later for advisory GHSA-7gmj-67g7-phm9; warning line updated.
  Gaps the design found, each closed by the simplest reading: the Canvas screen of an `optimization` model is a form; `set_path` and `remove_path` reach `variables` and `objective`, which no edit could change before; new `set_label` edit, since no edit could set a component's `label`; undo and redo write stored models with `PUT .../model`; an external reload clears the undo history; new "References" rule for blocks without ports.
  The end-to-end test row notes that `tauri-driver` is documented for Linux.
- 2026-11-06, owner design review (AKS-118): design system version 2 in `docs/design/` (Sanzo Wada palette, bundled fonts, Phosphor icons, block shapes, charts).
  Spec text aligned with the owner's choices: the optimization Canvas screen has a table view and a diagram view; Delete asks for confirmation unless turned off; external edits are marked for the user to accept or reject; reference lines differ by kind.
  Walkthrough fallback taken by the owner: the outside walkthrough is a condition of M10; warning line updated.
  Logged for a later spec change, not made here: results costs, a "Compare options" Build answer (spec 4), a never-reused id counter, `domain` on project creation (M6), and the chart data additions of `docs/research/spec-3-results-visualization.md`.
- 2026-11-07, service skeleton (AKS-110), found while building `src/lcsim/service/` and its research note `docs/research/spec-3-service-framework-check.md`: the warning line says the service skeleton is built and the service framework re-checked; "Architecture" confirms FastAPI and names uvicorn with websockets, not `uvicorn[standard]`; "Hardware tiers" says how cores, memory and graphics are detected, the tier thresholds (90% of nominal memory; `low` when memory is unknown), where the first tier is stored and how `workers` follows it; "Service rules" says how the token is drawn and checked (401 with E182 on every HTTP route, the WebSocket close reason), the fields, configuration folder and removal of `service.json`, how a second start probes (and, after the review of PR #34, the `service.lock` that makes two simultaneous starts give one service), that Host and Origin rejection is 403 with E183 and an upgrade without `Origin` passes, that no `Origin` is allowed until M9, what idle means for the lifetime, and that a request without `X-Client` counts as `script` and another value is refused before any route runs (review of PR #34); "Endpoints" adds `domain` to `POST /v1/projects` with the default `optimization` model (the owner design review's "`domain` on project creation (M6)"), and notes on the layouts of `system`, `engines`, the composed schema (`x-component-types`), a component type, `templates` before M10, the projects list, creation (absolute empty `path`, revision 0, layout 1; after the review of PR #34, `projects.json` holds absolute paths) and open; "Status codes and errors" adds 403, 405 and 500 and names the `error.code` of each status (new service codes E182 to E187 in spec 1); "Project folder" fixes `created`, `layout_version` and the first `model_revision`.
  All owner to confirm.
- 2026-11-07, model endpoints (AKS-111), found while building `src/lcsim/model/edits.py`, `src/lcsim/service/models.py`, `model_store.py` and `events.py`: the warning line and the "Detailed specification" opening line name what AKS-111 built; "Revision" says the 409 body's `issues` is empty, that a refused write is not a write, that writes to one project are serialized, and that `project.json` is saved before `model.json`, each atomically; "Endpoints" adds notes on reading the model (E186 for a project or `model.json` that cannot be read), on `PUT` (the body is the file, read as spec 1 reads one, and a number too large for a float is E100; `base_revision` is a query parameter; the parsed file is saved; the schema failure's `error.code`; the response's issues are loading's), on edits refused while `model.json` fails the schema pass (E186), on `validate` (`{revision, issues}`, the adapter's `validate` only after the first two passes find no error) and on the project events (a first `model` event with the current revision and `client` `null`; an unknown project closes with 1008 and `E185`); "Model edits" says how an edit is written (`edit` names the kind; field kinds; no number too large for a float; shape problems are E184), that edits apply in order and the first rejection is reported, how pointers address arrays, which keys `set_path` and `remove_path` reach, that a batch whose result fails the schema pass is E180, what `set_scenario`, `remove_scenario`, `connect`, `disconnect`, `remove_component`, `rename_component` and `remove_parameter` do in the cases the table left open, and that no edit changes `domain`, which `POST /v1/projects` (AKS-110) and `PUT` cover, closing the owner design review's M6 gap; "Status codes and errors" names E180, E100, E101 and E186 for 400 and which bodies list issues.
  All owner to confirm.
- 2026-11-07, review of PR #35 (AKS-111): "Model edits", Order, says that an edit meets the model in any shape: a collection it must change is created when absent and E180 when of another kind, what it only reads is skipped, and an edit is never answered with 500 (`remove_experiment` in a model without experiments, and `remove_parameter` after a scenario `set` of `null`, raised and gave 500).
  Owner to confirm.
- 2026-11-07, review of PR #35 (AKS-111): "Endpoints" notes say that a `model.json` holding a number JSON cannot hold (`NaN`, `Infinity`, `1e400`) is E186 with an E100 at its place when read or edited (it gave 500 on an edit, after the revision had moved), that `validate` reports it as that E100, and that such a number in a request body is E100 in a `PUT` and E184 elsewhere.
  Owner to confirm.
- 2026-11-07, review of PR #35 (AKS-111), third round, redesigned: "Revision" says a write makes both files' bytes first and commits with the rename of `project.json` last, after `model.json`, putting the previous model back when the commit fails, and sends its event after the commit (this reverses the order of the first AKS-111 line); "Endpoints" notes describe the one admission gate on every path (also text that is not valid Unicode, and whatever loading reports), E180 at `/edits` for a batch result it refuses, `validate` reporting its issue alone, and ASCII-escaped response bodies.
  Owner to confirm.
- 2026-11-07, CI on PR #35 (AKS-110): "Lifetime" says the idle time counts at the earliest from when the service starts serving.
  It counted from when the application was built, so a slow start could use up a short limit and the service exited at its first check, just after publishing `service.json` (`test_python_dash_m_lcsim_service_runs_as_a_process`, 1.2 s limit, connection refused on a slow runner).
  Owner to confirm.
- 2026-11-07, review of PR #34 (AKS-110), fourth round: the `POST /v1/projects` and `POST /v1/projects/open` notes say `path` is a full path, on Windows with a drive or a share, since `os.path.isabs` takes `\projects` (no drive) as absolute there, and a stored drive-relative path would name a folder on whichever drive is current.
  Owner to confirm.
- 2026-11-07, review of PR #34 (AKS-110), fifth round, the third path finding, so path handling was redesigned: every project, configuration and data path is made canonical (absolute, normalised, resolved) where it is admitted or stored, and `projects.json` stores canonical paths; "the same folder" is one test (equal canonical paths, or `os.path.samefile`), so opening a registered project through a symbolic link or junction returns it instead of refusing it as a copy (E186), while a real copy is still E186.
  Owner to confirm.
- 2026-11-07, review of PR #34 (AKS-110), sixth round: the canonical path follows a link before applying a `..` after it; normalising `..` first made `alias/../project` name the wrong folder.
  Owner to confirm.
- 2026-11-07, run endpoints (AKS-112), found while building `src/lcsim/service/runs.py`, `src/lcsim/runs/queue.py` and `src/lcsim/runs/index.py`: the warning line and the "Detailed specification" opening line name what AKS-112 built; "Lifetime" says a run is active from its acceptance to its final state; "Runs outlive the interface" says the service drives each run from its own thread with a child worker, and that a service that stops with unfinished runs stops them and marks them E191 (spec 1 says only what the next start does); "Run queue" says the queue is the service's across projects, what arrival order is, and that `max_concurrent_runs` and the run limits are read from `settings.json` at start; "Endpoints" notes say how `POST .../runs` is checked and in which order, what a run looks like in the run endpoints, the list order, what cancel returns and when it is 409 (new spec 1 code E188), the summary's layout, the tables' formats, and that the project events add `run` events; "Status codes and errors" names E188 and the 422 code; "Progress events" says how the stream starts, closes and orders its events, and that no `metrics` events are sent until an adapter reports them; "Project folder" says what `index.sqlite` holds and when it is rebuilt.
  All owner to confirm.
- 2026-11-07, review of PR #36 (AKS-112; fixed where the readers live, on AKS-111's branch): the `GET /v1/projects` note says every JSON file the service reads back is read by one strict reader that refuses `NaN`, infinities (`1e999`) and text that is not valid Unicode.
  A `settings.json` holding such a value made the first start raise while storing the tier, and a `project.json` or `projects.json` holding a lone surrogate was taken as readable.
  Owner to confirm.
- 2026-11-07, review of PR #36 (AKS-112), third finding on numbers read from disk, so redesigned: "Project folder" says every number the service reads from disk has a declared kind and range, gives those of `layout_version` and `model_revision`, and says a write past the largest revision is E186.
  Owner to confirm.
- 2026-11-07, review of PR #36 (AKS-112), the same redesign for the run files: "Run queue" gives the bounds of the three run settings (`max_concurrent_runs` 1 to 64, `run_time_limit_s` at most 7 days, `run_memory_limit_bytes` at most 2⁶³ − 1) and says a value out of range takes its default (`10**400` written out stopped the service from starting).
  Owner to confirm.
- 2026-11-07, CI on PR #36 (AKS-112): "Progress events" says a stream opened as a run ends may start from `running` and then send the final state once, since the manifest is final a moment before the run leaves the live stream (a test assumed otherwise and failed on a slower runner).
  Owner to confirm.
- 2026-11-07, CI on PR #36 (AKS-112), second timing failure in "when is a run finished", so redesigned: "Progress events" says a final state becomes visible only once the run has finished on disk (spec 1 "Finishing order") and freed its queue place, and that the run endpoints show the run as last published until then.
  Owner to confirm.
- 2026-11-07, data endpoints (AKS-113), found while building `src/lcsim/service/data.py`, `data_store.py`, `src/lcsim/model/data.py`, `data_files.py` and `fit.py`, and the research note `docs/research/spec-3-distribution-fit.md`: the warning line and the "Detailed specification" opening line name what AKS-113 built; the fit row names `scipy.stats`; "Endpoints" adds notes on the upload (the form's parts, the file-naming rule, importing again, the size limits, the CSV and Excel rules, cell and column types, `preview`, the save together with the index under the project's write lock), the list, removal (allowed for a file the model names, which validation then reports as E162) and the fit (request, response, the Kolmogorov–Smirnov score, which families are tried, `constant` alone for a constant column, no `empirical` candidate), and the `validate` note no longer says the index is empty; "Status codes and errors" adds E189 for 400 (new spec 1 code) and data files for 404; "Project folder" says where the column index is, what it holds and that one that cannot be read is taken as empty.
  All owner to confirm.
- 2026-11-07, review of PR #37 (AKS-113): "Endpoints" says each listed column carries `largest`, its largest absolute value, and that the fit leaves out a candidate whose time field would not be a finite number of seconds; "Project folder" gives the kind and range of `largest` (a column of `1e308` minutes was accepted and failed only once its run had started).
  Owner to confirm.
- 2026-11-07, review of PR #37 (AKS-113), second round: the fit note says every candidate, `constant` included, passes one gate, loading it as the distribution of a time setting, so no path returns a candidate the model would refuse (a constant column of `1e308` minutes gave `"1e+308 min"`).
  Owner to confirm.
- 2026-11-07, route table, offline and performance checks (AKS-114), found while writing `tests/service/test_routes.py`, `tests/service/test_offline.py` and `tests/perf/test_service.py`: "Endpoints" says how the route table test reads this table and what counts as a request test (a request the router matched to the row's route and method); "Performance targets" says how the three service targets are measured (ready at the first 200 from `GET /v1/system`; validation as the request's round trip; idle memory of the service with the processes it started, after the start and after a run; 300 MB as 300,000,000 bytes) and gives the M6 measurements; the acceptance table names the evidence of the three M6 rows, and what "outbound network blocked" covers (every connection, datagram and name lookup that is not loopback, in the service and its run processes).
  The warning line and the "Detailed specification" opening line say the service and API are built.
  All owner to confirm.

2026-11-08, version 0.5, M8 closed (AKS-135); the lines below were added after version 0.4, during the M8 build:

- 2026-11-08, findings in the run summary (AKS-135), found while wiring `lcsim.findings` into `src/lcsim/service/run_service.py` and building `src/lcsim/service/finding_settings.py`: the warning line says the run summary carries findings from M8; "Service rules" adds Finding thresholds (`finding_thresholds` in `settings.json`, its five keys, ranges and defaults, read at each summary, W220 for what cannot be used, a new spec 1 code); the endpoint table's summary row and the `GET .../summary` note replace "`findings` empty until M8" with `{summary, findings, issues}`, say the rules read the run folder's model, loaded without checking its `data` references against the project's data again, and that a `summary.json` the rules cannot read or a run `model.json` that cannot be loaded is 404 with E185.
  All owner to confirm.

2026-11-08, version 0.6, M9 closed (AKS-121); the lines below were added after version 0.5, during the M9 build:

- 2026-11-08, stale `service.json` after a signal (AKS-119; M7 "Left"), found while reproducing it for the launcher: "One service per user" says the file is also removed when the service is stopped by `SIGTERM` or `SIGINT` (uvicorn raised the signal again before `lcsim.service.main` removed it), and that the service then raises the signal again, so its exit status still says how it was stopped.
  Owner to confirm.
- 2026-11-08, interface files, `Origin` and settings (AKS-119), found while building `src/lcsim/service/interface_files.py`, `settings.py`, `settings_store.py` and `ui/`: the warning line and the "Detailed specification" opening line name what AKS-119 built; "API" lists `/settings` and `/ui`; "Hardware tiers" says the Settings screen changes the tier through `PUT /v1/settings`; "Service rules": Token names the one exception, the interface's files under `/v1/ui/`; Discovery names the launcher as a reader; new rule Interface page (the token in the fragment and in session storage, the headers the page sends, preferences kept in `settings.json`); Hardening fixes the interface's `Origin` as the service's own, `http://127.0.0.1:<port>` and `http://localhost:<port>`; Run queue, Finding thresholds and First start say what `PUT /v1/settings` writes.
  "Endpoints" adds `GET /v1/settings`, `PUT /v1/settings` and `GET /v1/ui/{path}` with notes (the settings' layout and defaults, the seven interface preferences, the write's checks as E184 at JSON Pointers and when each key takes effect; the interface folder, path refusal and response headers); "Status codes and errors" adds interface files to 404.
  All owner to confirm.
- 2026-11-08, launcher (AKS-119), found while building `src/lcsim/launcher/`: new rule Launcher in "Service rules": how the interface finds and starts the service until the desktop shell exists (M11), what it passes on, when it exits, and that a browser started with the address holds the token in its command line for a moment.
  Owner to confirm.
- 2026-11-08, Canvas for process models (AKS-136), found while building `ui/src/canvas/`: the warning line and the "Detailed specification" opening line name what AKS-136 built; "Canvas behaviour": Add says how the id is generated (the highest number of any id of that form, plus one) and that a new block's `params` is `{}`, so optional settings at their defaults and required ones are left out (E122 until filled in); Undo and redo take their number of steps from Settings; new rule Clearing (no edit removes a setting or a parameter's `min` or `max`, so clearing one writes the whole model with `PUT`); Save says writes go one at a time and that a write with no answer makes the canvas read-only and is retried every 2 seconds (owner design review choice 8); Run is also disabled while a write or validation is pending (choice 9); Rename names the Id field and `set_label`.
  All owner to confirm.
- 2026-11-08, one write at a time (AKS-136, review of PR #45): "Canvas behaviour", Save, says the canvas takes no other change while a write or a reload awaits its answer, so every action is computed from the model shown (queued actions computed against a model still to change gave seven review findings); a draft never outlives a change to the model shown: every field shows the saved value whenever the model changes, and a text field's commit refused while busy is not kept, the field shows the saved value and a notice asks the user to make the change again.
  Owner to confirm.
- 2026-11-08, review of outside changes and the optimization views (AKS-137), found while building `ui/src/canvas/review.ts` and `ui/src/canvas/PlanScreen.tsx`: the warning line and the "Detailed specification" opening line name what AKS-137 built; "Canvas behaviour", External edits, says how the review works (a 409 with E181 is an outside change, the notice's words per client, items compared one by one with a rename as one change, a mark shown while the item is as the other client left it, Accept writes nothing, Reject and Reject all as whole-model writes and undo steps under the Save rule, later outside changes adding to the marks with the first "before" kept); new rule Optimization models (the Table view's Decisions, Goal and Limits, the edits each change sends, renaming and removing a decision with its coefficients, what a new decision and limit hold, the Diagram view's layout, no experiment picker, and that spec 1's variables hold no unit or icon).
  All owner to confirm.
- 2026-11-08, review of PR #46 (AKS-137): "Canvas behaviour", External edits, replaces the review's per-change records with one baseline model: the marks are always the baseline compared with the model shown, a rename is a removal and an addition, later outside changes compose by being compared again (two renames of one block in a row lost the first one's baseline), Accept puts the item into the baseline, Accept all makes the model shown the baseline, Reject all writes the baseline; and names a model holds are looked up as own properties only (a parameter named `constructor` read `Object`'s constructor as its earlier value).
  Owner to confirm.
- 2026-11-08, Data screen (AKS-120), found while building `ui/src/data/`: the Data screen draws a histogram of the column with the chosen candidate's curve (`docs/design/design-system.md` "Charts"), and no documented route gave a column's values (the upload's `preview` holds 10 records); the fit row and the fit note add `histogram` to the response (`{edges, counts}`, Sturges' rule capped at 50 bins, edges in the column's unit and worked out in units of the largest absolute value, one bin for a constant column), rather than a new route that would send every value.
  Owner to confirm.
- 2026-11-08, Data and Experiment screens and "Try a change" (AKS-120), found while building `ui/src/data/`, `ui/src/experiment/`, `ui/src/canvas/ModelFrame.tsx` and `ui/src/canvas/tryChange.ts`: the warning line and the "Detailed specification" opening line name what AKS-120 built; "Canvas behaviour" gains the rules Try a change (the one batch it sends, how the parameter and the option are named, the `baseline` scenario, the type of the parameter, what happens without an experiment) and Data and Experiment screens (the Save and External edits rules hold on them; the edits each control sends; clearing an experiment field by a whole-model write; an objective's rename carrying its searches; what turning the search on writes; the waiting question and which settings it is asked for; units chosen by importing again; the preview shown for files imported in that window; validation after an import or a removal).
  All owner to confirm.
- 2026-11-08, review of PR #47 (AKS-120): "Canvas behaviour", Try a change, says every id it generates is cut to 64 characters with room for its `_2` suffix (a 60-character block id gave a 73-character parameter, E111); Data and Experiment screens says a fit belongs to the listing it was computed from and is dropped by any import or removal (a unit change keeps the hash, so a fit in minutes stayed usable after the column became seconds).
  Owner to confirm.
- 2026-11-08, Run monitor, Results and Settings, and the project export (AKS-138), found while building `ui/src/monitor/`, `ui/src/results/`, `ui/src/settings/SettingsScreen.tsx` and `src/lcsim/service/export.py`: the warning line and the "Detailed specification" opening line name what AKS-138 built; "Endpoints" adds `GET /v1/projects/{pid}/export` with a note (what the zip holds and leaves out, links and paths outside the folder, the write lock, a temporary file sent in parts), since spec 3 named a zip export and no route made one; a run as the run endpoints show it carries `engine`, the manifest's `{name, version}`, since the Results footer names the engine and version that ran and no documented route gave them; "Project folder" names the route; new section "Run monitor, Results and Settings" (starting a run from the Canvas, which run the monitor shows and how a reload finds it, live key numbers not available, cancel, the runs list; the Results order with the headline card, display units, the charts of each run kind with their data tables and the best-so-far step line left out, the footer, the exports and the feedback link; how Settings writes and when each setting takes effect).
  All owner to confirm.
- 2026-11-08, review of PR #48 (AKS-138): "Run monitor, Results and Settings", Settings, says an emptied threshold is left out of the `finding_thresholds` sent, restoring its default, since the service refuses `null` inside the object (E184) and the field went back to its old value.
  Owner to confirm.
- 2026-11-08, review of PR #48 (AKS-138), second round: "Run monitor, Results and Settings", Results, says each component and scenario is its own bar on one category axis, with its likely range at that bar and both bounds within the axis (grouped bars placed the ranges by computed offsets, which went wrong when a scenario was hidden through the legend, and the upper bound did not count in the axis).
  Owner to confirm.
- 2026-11-08, M9 closed (AKS-121), from `ui/e2e/pointer-only.spec.ts`, `tests/service/request_log.py` and `tests/perf/test_interface.py`: the acceptance table's three M9 rows name their evidence (the pointer-only test with its measured `till.wait.mean`, the request log taken at the service by the test, AKS-138's mid-run reopen test), and the end-to-end row notes that `tauri-driver`, documented for Linux and Windows, was not run because the desktop shell is not built until M11; "Performance targets" says how the canvas target is measured and gives the M9 measurements; the warning line says the interface is built and the canvas target measured, and the "Detailed specification" opening line names the close.
  The product has no request log and gains no option.
  All owner to confirm.
  Version 0.6.

2026-11-09, version 0.7, M10 closed (AKS-125); the lines below were added after version 0.6, during the M10 build:

- 2026-11-09, template endpoints (AKS-122): the notes on the rows say where the service finds the templates (`--templates-dir`, by default `templates` beside `src/lcsim`, read at each request), that a package with issues is not served and its issues are logged, the layout of `GET /v1/templates` (the `template.json` objects in `id` order) and `GET /v1/templates/{tid}` (`{template, lesson, expected}`, 404 with E185 and the package's issues for one that cannot be served), and what `POST /v1/projects` with `template` copies (the template's model, named after the project, `meta.template` its id; a `domain` that differs is E184).
  Owner to confirm.
- 2026-11-09, indexed optimization models (AKS-123): "Canvas behaviour", Optimization models, says how the Table and Diagram views open an indexed model (spec 1 format 0.2): as written, with a notice, the sets a decision repeats over, the goal and limits read in words with their terms, no coefficient field for an indexed decision, a table `rhs` as text, a Diagram line per term, and renaming or removing a decision carrying its terms; "Model edits" lets `set_path` and `remove_path` reach `/sets` and `/tables` of an `optimization` model, so an assistant can build an indexed model and the transport template's exercise can change a table value; the acceptance row of the pointer-only test compares the saved model with the example except `format_version` too, since a new project is now written at 0.2.
  Owner to confirm.
- 2026-11-09, review of PR #53 (AKS-123): "Optimization models" says renaming and removing a decision carry its coefficients keyed by expanded names, and the Diagram labels a line with every part a decision adds to a card, expanded names included; the three read one resolver.
  Owner to confirm.
- 2026-11-09, Home's gallery, Learn mode and the Build form (AKS-124), while building `ui/src/screens/Home.tsx`, `ui/src/screens/BuildForm.tsx` and `ui/src/learn/`: "Screens" adds how Home leads to the two modes (each gallery card starts a lesson, Learn orders and focuses the gallery, Build opens the form at `#/build` and is unavailable when none of its templates is served), that the form is a screen of its own that sends nothing until Continue, and where Learn mode is played and what it requests; the warning line and the "Detailed specification" opening line say so.
  Owner to confirm.
- 2026-11-09, M10 closed (AKS-125), from `tests/perf/test_templates.py` and `docs/research/performance.md`: the acceptance table's M10 row names its evidence, the ten templates and their exercises run to completion on 4 cores within an 8 GiB memory control group (the owner confirms on the low tier).
  Version 0.7.

2026-11-09, version 0.8, M11 closed (AKS-127); the lines below were added after version 0.7, during the M11 build:

- 2026-11-09, owner decisions B4 and B5 (AKS-77, AKS-78; part of AKS-127): "Packaging" makes Linux the Phase 1 package, holding the interface, the service, the Phase 1 engines and the templates, installed and run offline, its format chosen at M11 (AKS-127); the Windows installer and its WSL alternative are deferred, the Phase 1 review sets their phase, and "Architecture" says the code stays platform-neutral meanwhile; the acceptance row "Fresh install to first result under ten minutes on Windows" and the research item "WSL distribution" are deferred with Windows and are no longer M11's.
  "Lifetime" makes the idle time the setting `idle_timeout_minutes` in `settings.json` (a whole number from 1 to 10,080, default 30, no "never"), read at start, so a change takes effect at the next start; a value that cannot be used is W220 with the default; `--idle-minutes`, when given, wins for that service.
  "API", "Screens", the `PUT /v1/settings` row and the `GET` and `PUT /v1/settings` notes add the key, and "Run monitor, Results and Settings" shows it on the Settings screen.
  The warning line names what M11 builds and what is deferred.
  Owner to confirm.
- 2026-11-09, idle timeout built (AKS-141), found while building `src/lcsim/service/idle_settings.py`, `settings_store.py`, `main.py` and the Settings screen: "Lifetime" replaces the ambiguous 'no value means "never exit"' with 'there is no value for "never exit"' (as DECISIONS M11 reading 3 says), and says the setting is read once the service lock is taken, that `null` stored in the file is a value that cannot be used (W220; `PUT` with `null` removes the key instead), that `GET /v1/settings` lists the idle timeout's W220 after the thresholds' issues, and that an unreadable `settings.json` gives the idle timeout's default without a second W220 (the thresholds' issue at `""` covers the file); "Run monitor, Results and Settings" names the field, "Stop when idle for, in minutes", under Service.
  Owner to confirm.
- 2026-11-09, desktop shell (AKS-142), found while building `desktop/` and `tests/desktop/test_shell.py`: "Architecture" says the shell is built on Linux with Tauri 2.12.5 (re-checked 2026-11-09, `docs/research/spec-3-framework-check.md`); "Service rules" gains the Desktop shell rule (it runs the launcher with `--print-url` and the Python of `LCSIM_PYTHON`, passes on four options, reads the address on a pipe, loads the interface from the service, refuses other origins and new windows, grants no capability, keeps the inspector off in a release build, and leaves the service's lifetime alone); Launcher says the shell runs it and is the default way in on Linux; Hardening says the shell adds no origin, since its window's origin is the service's own; the acceptance table's end-to-end row notes that `tauri-driver` now drives the shell, the test itself staying in Playwright; the warning line and the opening of "Detailed specification" name the shell as built.
  Owner to confirm.
- 2026-11-09, the Linux package (AKS-127), from `docs/research/spec-3-linux-packaging.md`, before building `scripts/package_linux.py` and `packaging/linux/`: "Packaging" names the format (a self-contained archive with its own Python and a checksum file beside it, unsigned), its contents, how it is installed and removed, the three commands and their environment, and the supported systems; the `GET /v1/ui/{path}` and Templates notes say the service's default folders fall back to `share/lcsim/ui` and `share/lcsim/templates` under `sys.prefix` when the source checkout's do not exist; Desktop shell says the package's `lcsim` sets `LCSIM_PYTHON`; the warning line names the package as built.
  Owner to confirm.
- 2026-11-09, M11 closed (AKS-127), from `tests/linux_package/test_linux_package.py`: the acceptance table's Linux row names its evidence (the clean container, online and offline); the opening of "Detailed specification" names the package; the warning line says where the outside walkthrough stands.
  Version 0.8.
- 2026-11-14, the package renamed (#70, owner decision C8): module paths in this spec now read `ithax` (`src/ithax/`, `python -m ithax.<module>`); nothing else changed.
  The distribution, command and folder names follow in the next change.
- 2026-11-14, the names renamed (#70, owner decision C8): the distribution, the commands `ithax`, `ithax-launcher` and `ithax-mcp`, the configuration and data folders ("Discovery", which adds that a folder named `lcsim` is used while no `ithax` folder exists, for one release), `share/ithax` in the package, the archive `ithax-<version>-linux-x86_64.tar.gz`, the desktop shell `ithax-desktop` (identifier `org.ithax.desktop`) and `ITHAX_PYTHON` (`LCSIM_PYTHON` is read for one release when it is unset) are named Ithax; titles and messages say Ithax.
- 2026-11-14, M12 closed (#100, #99, #135, #70, #78): no further change to this spec at the close.
  Version 0.9.
- 2026-11-14, negative samples (#69): the fit note says a fitted `uniform` or `triangular` whose `min` is below zero is left out by the gate, since spec 1 refuses it (E160).
- 2026-11-14, a plan with nothing to decide (#80, D2): "Canvas behaviour", Optimization models, says a plan with spec 1 E179 shows a warning mark beside its heading and on the Diagram view's goal and limit cards, the message as the tooltip, and that a new plan starts empty.
- 2026-11-14, the coffee shop measures 200 h (#86, D9): the pointer-only row enters a run length of 210 h and gives the measured `till.wait.mean` 267.74 s, half-width 9.05 s, 0.51 standard errors below 270 s; the package row's wait reads 267.7 s.
- 2026-11-14, M13 closed (#69, #72, #73, #74, #75, #76, #77, #79, #80, #81, #84, #85, #86, #132, #176 and the two hints of #83): no further change to this spec at the close.
  Version 1.0.
- 2026-11-15, a bounded stop (#158): "One service per user" says a stopped service waits at most 5 s for open connections and requests before cancelling them, and writes every thread's traceback 20 s after the signal if it is still running.
- 2026-11-15, the schema's allowed words (#98, Reviewer B finding 8): `GET /v1/schema` names the words and bounds the meaning pass checks; the schema pass is unchanged.
- 2026-11-15, an atomic save (#71, D3, M6-34): "Revision" replaces "a service that stops between the two renames leaves the new model under the old revision".
  The service now writes the commit record `.ithax-commit.json` and finishes its renames on its first use of the folder; a data import commits the same way.
- 2026-11-15, review of PR #182 (#71): "Revision" says the save is redo only.
  Nothing is put back after the commit record: a rename that fails leaves the save recorded, each use of the folder finishes it, and a folder whose recorded save cannot be finished is refused with E186.
- 2026-11-15, third review of PR #182 (#71): "Revision" says a folder whose commit record cannot be looked for is refused with E186 as well, and a save finished by a later use sends its `model` event then, with `client` `null`; the events note says the same.
- 2026-11-15, fifth review of PR #182 (#71): "Revision" says a use reads the folder in the same hold of the project's writes that settled it.
- 2026-11-15, readable numbers (#96, Reviewer B finding 9): "Run monitor, Results and Settings" says the replications table on the screen shows each value in the key numbers' display units, without the `unit` column, while the tables and their CSV stay in SI units.
  The run's acceptance time and a project's creation date are shown as a date and a local time ("8 Nov 2026, 10:15"), and unit symbols as words ("minutes", "per hour").
- 2026-11-15, a process model with no blocks (#95; owner decision #188, option A): "Canvas behaviour" (Run) holds Run back while the last validation gives W204, with the reason "Add a block to run the model.", and the blank canvas shows a guide to the first block; "Endpoints" says a new process project validates with the one warning W204.
  A run of such a model through `/v1` is not refused.
  W204 is not in the run response; carrying warnings there is deferred to #191 (Phase 3).
- 2026-11-15, the idle timeout in minutes, hours or days, or never (#87, owner decision D8; #96): "Lifetime" makes `idle_timeout_minutes` 0 mean "never exit" (it was refused), in the file, in `PUT /v1/settings` and as `--idle-minutes 0`; a `PUT` that worked still works, and the field stays a JSON integer.
  "Run monitor, Results and Settings" says the idle timeout, the time limit and the memory limit are entered in a unit the user picks, never in bytes.
- 2026-11-15, the comparison headline and named findings (#94, Reviewer B finding 5): "Run monitor, Results and Settings" (Results) gives a run of two options or more the designed headline (the change and its cause) and names each finding's option, from the finding's `scenario`; the finding text served by `/v1` and MCP is unchanged.
- 2026-11-15, recent projects (#97, Reviewer B finding 10): "Endpoints" adds `PATCH /v1/projects/{pid}` (rename, opened, lesson step) and `POST /v1/projects/{pid}/remove`, and `GET /v1/projects` lists `opened`, `template` and `lesson_step`, kept in `project-notes.json` in the configuration folder.
  All additive (F7).
- 2026-11-15, review of PR #200 (#97): "Endpoints" says a project with a queued or running run is not removed (409 with E188).
- 2026-11-15, the open source licences page (#89; owner decisions B4, C7 and F4): "API" and "Endpoints" add `GET /v1/licences` (not an MCP tool) with its note, the list the Help screen shows (its own change); "Packaging" adds `python/share/ithax/licences.json`.
  Owner to confirm.
- 2026-11-15, the Help screen (#89, part 2): "Screens" 7 and "Run monitor, Results and Settings" (Settings) add Help at `#/help`, reached from About, with "Open source licences"; the `GET /v1/licences` note says the interface's build writes its npm packages to `third-party.json`.
  Owner to confirm.
- 2026-11-15, Home's recent projects (#97): "Screens" (Home) orders Recent projects by last opened and gives each a rename and "Remove from the list"; spec 4 keeps a lesson's step with its project.
- 2026-11-15, review of PR #201 (#97): "Screens" (Home) runs every project read and write one action at a time, and holds the actions that conflict while one is pending.
- 2026-11-15, review of PR #201 (#97): "Screens" (Home) says a refused lesson-step or opened-time write in the top bar with "Try again".
- 2026-11-15, the AppImage (#88; owner decision B5): "Packaging" (Linux) adds the AppImage beside the archive: its name, its top files, its pinned tools, how it runs with and without FUSE, and why `AppRun` stays while the service runs.
- 2026-11-15, review of PR #211 (#88): "Packaging" (Linux, AppImage) says a signal that stops `AppRun` is passed on to its command.
- 2026-11-15, review of PR #211 (#88), second finding: "Packaging" (Linux, AppImage) says a signal while `AppRun` stays stops what runs from the AppImage before `AppRun` ends.
- 2026-11-15, review of PR #211 (#88), third finding and CI run 43761150645: "Packaging" (Linux, AppImage) says a stop while the command runs also stops what it started, and that `AppRun` keeps the descriptors it inherits.
- 2026-11-16, M14 closed (#71, #82, #83, #98 and #158): no further change to this spec at the close.
  Version 1.1.
- 2026-11-16, the Phase 1 review (#101; the owner approved the checklist `docs/research/phase-1-review.md` on 2026-11-16): the version line drops "owner to confirm" (2026-11-09 B2).
  Windows runs through WSL 2, from the Linux package or the AppImage, until after Phase 3, and a native version, its installer, its code signing and the shell's WebView2 build come after Phase 3 (owner decision of 2026-11-16 on #207, replacing the native installer of 2026-11-15 item 3): the warning, "Architecture", "Packaging", the desktop shell, the research item and the Windows acceptance row say so.
  The Data, Experiment and Run monitor screens name D6, B6 (with the proposed search threshold, the checklist's reading 1) and D4; the hardware tiers B3 and F6, graphics detection D7, indexed editing D14; the API states F7's additive rule; the performance targets C4, F6 and #206; accessibility C5; walkthroughs C1 and C2, and the walkthrough box no longer calls its fallback a proposed default, since the owner took it on 2026-11-06.
  Two stale facts are fixed: a new optimization project shows E179 (#80), and a new project is written at format 0.3 (#77).
  Version 1.2.
- 2026-12-04, the trade-off view (#351, B1; M20): "Screens" 6 (Results) adds "The trade-off" for an optimization with a `trade_off`: the front's chart and table.
  Version 1.3.
- 2026-12-04, assembly (#354, M19): `GET /v1/schema/components/{type}` adds `inputs_from`, the setting whose keys are the input ports.
  Version 1.4.
- 2026-12-04, partial availability (#356, M19): a setting's description may carry `maximum` and `exclusive_maximum` (a failure's `speed`, below 1).
  Version 1.5.
- 2026-12-05, a search's front (#400, B1; M20): "Screens" 6 (Results) shows a Pareto search's front in "The trade-off", per scenario, with its settings, confirmed means and half-widths, `front_basis` and a note when the front was cut; the reports list it.
  Version 1.6.
- 2026-12-06, whole counts (#418, M21): "Screens" 6 (Results) shows a whole count whose likely range is ± 0 in full in the key numbers, the differences, the headline, the trials, the repeat runs and the reports, so a deterministic model's exact 5,249 is not 5,250.
  Version 1.7.
- 2026-12-06, duals on Results (#415, M21): "Screens" 6 (Results) shows each limit's `dual` as "Goal change per unit more", "not given" where it is `null`, in the Limits table and the reports.
  Version 1.8.
- 2026-12-06, nonlinear plans (#414, M21): "Canvas behaviour" (Optimization models) reads a goal's or a limit's `expression` out, in the "Reads as" column for limits, with a notice that the plan is nonlinear, where the goal read "no decision has a coefficient yet".
  Version 1.9.
- 2026-12-06, the front's names and units (#419, M21): "Screens" 6 (Results) names a search's objectives and shows their values as Key numbers do, one display unit per column and on the chart's axes, and a plan's objective "main goal", in "The trade-off" and the reports.
  Version 1.10.
- 2026-12-06, the footer of a plan (#426, M21): "Screens" 6 (Results) and "Screens" item 6 end an optimization run's footer with "Results are the solver's answer to the model as written and carry no warranty." instead of the simulation sentence.
  Version 1.11.
- 2026-12-06, scenario searches with one best (#420, M21): "Screens" 6 (Results) says when both options' searches picked the same setting, in scenarios whose whole `set` is equal, instead of "more repeat runs would tell", and heads each scenario's search and trade-off "in option <id>", the word Results uses for a scenario.
  Version 1.12.
- 2026-12-06, the solver's limits (#416, M21): "Model edits" lets `set_path` and `remove_path` reach `/solver` of an `optimization` model, and "Canvas behaviour" (Optimization models) adds "Solver limits", a time limit and a gap limit, written there.
  Version 1.13.
- 2026-12-06, non-ASCII file names (#260, M21; M6-54): "Endpoints" (the data notes) takes letters, marks and numbers of any script in an imported file's name, at most 200 UTF-8 bytes, composed (NFC) and compared composed and case-folded wherever a name is looked up.
  The file name and the text parts are checked for valid Unicode, control characters and length before anything else (Codex on PR 480: a UTF-7 part decoded to a lone surrogate).
  Temporary files are named by a hash of the target's name, and the export leaves out such a file, and the files named after it, anywhere in the folder.
  Version 1.14.
- 2026-12-06, a CSV's encoding and delimiter (#260, M21): "Endpoints" (the data notes) adds the upload's parts `encoding` and `delimiter`, says how a CSV's encoding and delimiter are found when not chosen, and that the response and `GET .../data` give both; "Project folder" says the index records them, an older entry reads as UTF-8 and a comma, and one outside the lists is E189 when read.
  The interface's choice of them follows in its own pull request.
  Version 1.15.
- 2026-12-06, a unit changed without importing again (#261, M21): "Endpoints" adds `PATCH .../data/{file}`, which changes the declared units of named columns in the column index under an import's rules, the file and its hash unchanged (the data notes give its body, refusals, name matching and answer; review of PR #490); "Screens" (Data and Experiment screens) changes a unit with it, for a file imported elsewhere too, and offers Undo.
  Version 1.16.
- 2026-12-06, a workbook's worksheet (#260, M21): "Endpoints" (the data notes) adds the upload's part `sheet`, read instead of the first worksheet, E184 at `/sheet` for a worksheet the workbook lacks or a `sheet` with a CSV, and the response's `sheets`, a workbook's worksheets in order (`null` for a CSV); a fit and a run read the worksheet the index records ("Project folder"), and the refusal of a worksheet that cannot be read names the workbook's worksheets, at most 20 in its message and all of them in the error body's `sheets`; `sheet` may hold a tab or a line break, as a title can (review of PR #489).
  Version 1.17.
- 2026-12-14, the worksheets a refusal names (#260, M21; review of PR #489): "Status codes and errors" says which refusals add `sheets` (E184 at `/sheet`, and E189 at `/file` for a workbook of more than one worksheet, also one whose worksheet cannot be parsed); `sheet` takes any control character a title can hold.
  Version 1.17.
- 2026-12-06, the Data screen's "Read as" (#260, M21): "Screens" (Data and Experiment screens) shows a CSV's encoding and delimiter beside the preview and reads the file again with another chosen, offers the choice after a CSV's content is refused (E189 at `/file`, a file of at most 64 MiB), moves the focus from the offer to the listed file's encoding once a read from it is taken, or to the import control when that read is refused or fails, drops the offer on a unit change of the file, sends the units again only with the file they were imported with (review of PR #488).
  Version 1.18.
- 2026-12-06, a data event (#266, M21): "Endpoints" adds `{"type": "data", "file", "change", "client"}` to `GET .../events`, sent after a data import, removal or unit change is saved; the Data screen reads the listing again on one, and the model is validated again.
  "Screens" (Data and Experiment screens) says the open project's screens share one session, that a unit's Undo goes once another window lists the file otherwise, and that the listing a data event asks for never puts back what a newer action of the screen changed (review of PR #496).
  Version 1.19.
- 2026-12-14, the remote host setting (#434; M22): "Service rules" adds "Remote host", the `remote` key of `settings.json`; `GET /v1/settings` and `PUT /v1/settings` carry it, and the `PUT` note counts eight keys; a folder may not start with `-`, and the host is checked outside the service's holds (review of #493).
  Version 1.20.
- 2026-12-06, edits that remove (#262, M21): "Model edits" adds `remove_setting` (a component setting or a value inside one), `remove_parameter_field` (a parameter's `min` or `max`) and `remove_experiment_field` (one of the fields `set_experiment` sets); "Canvas behaviour" (Clearing) and "Screens" (Data and Experiment screens) clear with them instead of writing the whole model, and only undo, redo, Reject and Reject all write a whole model; "Model edits" (Shape) counts `field` among the text fields, and the rejections name the removing edits' E180 cases (review of PR #499).
  Version 1.21.
- 2026-12-14, a rename as one change (#263, M21; owner-delegated decision on #498): "Canvas behaviour" (External edits) lists, accepts and rejects a block's rename with the references it changed as one change, read from the baseline comparison, not composed, and what a rename explains from the schema's component types as the service's walker reads them; a Reject of a rename is the service's `rename_component` back, not a whole-model write; it was a removal and an addition.
  Judge's decision (owner-delegated), 2026-12-14, B limited to the rename (fifth review of PR #505): the user's own write that builds on a marked rename takes the rename in, with a notice; it was the one exception to "only Accept takes a marked item in".
  Judge's decisions (owner-delegated), 2026-12-14, second to fourth: a Reject of one item is refused, writing nothing, when the model it would write names a missing block, and any Accept when the baseline it would write does, unless the model shown (or the baseline) already names it, each with a message saying what to do first; a rename's own Reject and Reject all are never refused, and Reject all says when the baseline it writes names a missing block; before, such a Reject or Accept wrote a connection naming a block that was gone.
  Sixth review of PR #505: a refusal's notice goes with the next success or when the marks change, a dismissed notice is dismissed on every screen, a refused Accept no rename explains says "Accept all, or reject all.", the notice names every rename taken in, and a process model's metric `model.<measure>` names no block.
  Version 1.22.
- 2026-12-14, a population's measures (#503, with #441; M23): `GET /v1/schema/components/{type}` adds `metrics_from`, the setting whose entries name more measures (`states` for a population, else `null`).
  Version 1.23.
- 2026-12-15, a last-edited time on Home (#265, M21): `GET /v1/projects` adds `edited`, when the model was last saved (`model.json`'s modification time), `null` while `model_revision` is 0 so a project just made is not edited (review of PR #520); Home's recent projects say it and order by the later of last opened and last edited, which was last opened only.
  Additive (F7).
  Version 1.24.
- 2026-12-15, plain words for an edit's paths (#264, M21): "Canvas behaviour" (Undo and redo) names a setting's step in words, "set capacity of till", not `set till/capacity`, the review's changed fields and the Data screen's "use minutes for service of till" and its notice the same way.
  Version 1.25.
- 2026-12-15, the trials table (#268, M21): "Run monitor, Results and Settings" (Results) sorts and filters a search's trials and puts a trial's settings into the model with "Use trial N", one undo step with Undo in its notice; it was a table in the order tried with no action.
  Version 1.26.
- 2026-12-15, chain runs (#444; M23): `POST .../runs` starts a chain run for a chain file, with neither `experiment_id` nor `target`; its members are listed as the project's runs; a run as the run endpoints show it adds `chain`.
  On review of PR #525: the chain run's progress gives the share of members done and names the member running; each member reads the project's data when it is made, in the project's hold, with its host checked outside it; cancelling a member's own id is 409 with E188 naming its chain run.
  Version 1.27.
- 2026-12-15, projects in spec 5's domains (#445; M23): `POST /v1/projects` takes `system_dynamics`, `agent` and `chain`, each with an empty model: a system dynamics or agent model with one experiment `base` in days, which loads with no issue, or a chain with no models and no links, which loads with W204 at `/models`.
  Version 1.28.
- 2026-12-15, a workbook's worksheet on the Data screen (#260, M21): "Screens" (Data and Experiment screens) shows a workbook's worksheet under "Read from", a choice of the worksheets its import or its refusal named, and reads the file again from the one chosen; it was read from the first worksheet only, or from one a script sent.
  Version 1.29.
- 2026-12-15, a screen that fails (#535, M21): "Service rules" adds "A screen that fails": an error while a screen draws shows that screen's message with "Reload this screen", the rest of the interface working, and one outside a screen "The interface failed" with "Reload the interface"; such an error blanked the whole page.
  Version 1.30.
- 2026-12-15, a gallery of the templates the interface can open (#442, review of PR #537; M23): `GET /v1/templates` and `GET /v1/templates/{tid}` add each template's model `domain`; Home's gallery lists only the `process` and `optimization` templates, since the Canvas cannot yet draw a system dynamics or agent model (#538; `docs/decisions/2026-12-15-gallery-shows-openable-domains.md`).
  Version 1.31.
- 2026-12-15, a parameter's unit by edits (#530; M23, review of PR #529): "Model edits" gives `set_parameter` an optional `unit`, a `quantity` parameter's unit (spec 5 "Parameters"), and lets `remove_parameter_field` remove it, so edits, `edit_model` and the interface can make a rate parameter; an edit that brings a `unit` into an older file raises it to format 0.17.
  Version 1.32.
- 2026-12-17, a parameter value of the wrong kind (#524; M23 stabilisation #544): "Model edits" says a `set_parameter` whose value is not of its parameter's kind is saved, with its E123 or E140 in the response, as every batch that applies is; and that `remove_parameter_field` also takes `unit` (#530).
  Version 1.33.
- 2026-12-17, Parquet data files (#117, M21; D6): "Endpoints" (the data notes) takes a `.parquet` file, `format` `parquet`, read as the notes say, and the Data screen imports one; the import took CSV and Excel files only.
  Version 1.34.
- 2026-12-17, the import's progress (#117, M21): "Screens" (Data and Experiment screens) shows a progress bar of the bytes of a file being sent, then that the service is reading it; it said only that it was waiting for the service.
  Version 1.35.
- 2026-12-17, two lines that contradicted each other (replan, spec drift): "Settings" says what the screen shows today (`remote` and `cluster` "Not available in this version"), that the interface sends no `target` so a model whose `run.target` is `remote` already runs on a set host, and what M21a builds: `remote` listed with its host, the host's fields, and a chooser beside Run that starts at the model's `run.target` (review of PR #632), with its acceptance row; `POST .../runs`, "How it is checked", says which targets are E172 (`cluster`, or `remote` with no host set) where it said anything but `local`, as spec 1 now does (second review of PR #632); "Screens" item 5 names the live numbers decided on #545.
  Version 1.36.
- 2026-12-17, bounds on what an input costs (the code review of 2026-12-17; `docs/decisions/2026-12-17-input-bounds-and-decode-worker.md`; planned for M23h; in place for a Parquet data file since M21, #539, and nothing else built yet): "Service rules" adds "Outside files are decoded outside the service" (a decode worker for openpyxl, pyarrow and an engine's parser: #539's `ithax.model.bounded_child.run_child`, generalised at M23h, with #539's measured limits, 4 GiB of data segment and 300 s; its death is one refused request, whose message names the wall limit, and the memory limit only when the decoder reports it in Python; from M23h the service ends its workers when it stops, on every platform, #638; reviews of PR #622), "What an input may cost" (a size limit for every request body and for `model.json`, a scaling check for loading) and "Bounded queues and registries" (a listener's queue, the lock tables); One service per user says `SIGHUP` stops the service as `SIGTERM` does (#337); Launcher rotates `service.log`; `POST .../data` counts scanned rows and cells, and its Parquet sentence points to the service rule for the worker's limits in place of repeating them; `GET .../tables/{name}` reads the footer first and refuses a table over its limits; "Acceptance tests" gains six rows.
  Version 1.37.
- 2026-12-17, the Canvas for every domain (#538, M23a; `docs/decisions/2026-12-17-canvas-notations.md`; design note `docs/design/canvas-redesign.md`): "Screens" item 2 and the notes on Home and Learn mode name the four drawn domains; the new "Domains the interface opens" gives each domain's state; "Canvas behaviour" says its rules hold for every domain, adds Notations, Views and Positions, makes Add, Connect, Delete, Rename and References general, and adds "System dynamics models", "Agent models" and "A domain the Canvas cannot draw"; the Experiment screen sets a stepped domain's `time_step` and `record_interval`, and a system dynamics model's `time_unit` through `set_path`, which "Model edits" lets reach `/time_unit`; "Model edits" also gives `set_experiment` and `remove_experiment_field` the field `time_step` and says how a new experiment of a stepped domain starts (with the `length` and `time_step` its edit gives, and no default), both additive and from M23a (reviews of PR #620); a state's rename moves its `initial` key only when there is one; the unit field's issue is E123; the Parameters panel gains a unit field; Positions says `set_ui` replaces `ui` whole; the first state of a population writes `/states` whole; Run on an empty stepped model is held back by the interface, not by W204; "Performance targets" measures each notation; "Design before building", "Research before building" and "Acceptance tests" gain their items and rows.
  The read-only view is built now, as the first step of M23a; the rest is planned for M23a and marked so.
  Nothing changes for a `process` or `optimization` model.
  Version 1.38.
- 2026-12-17, the run count (#111, M21): "Screens" 4 (Experiment) says how the run count, the workers, a search's runs (by the rules of `ithax.runs.search`: the top three, KN or a front, each scenario searched on its own; review of PR #635) and the estimated time are worked out, the estimate only from a run of the same length and warm-up, and sets owner decision B6's threshold for suggesting a search at the proposed one: an estimate above the run time limit or more than 20 scenarios; the count beside the Canvas toolbar's Run is #636.
  Version 1.39.
- 2026-12-17, the product review's redesigns (`docs/decisions/2026-12-17-ux-redesigns.md`; none built yet, each marked with its milestone): the new "Words, starting state and layout" holds the rules Plain words, Shown once, Optional means optional, To fill in (a pointer: the rule is in "Canvas behaviour", as owner decision #600 sets it, with its limits and its acceptance checks; review of PR #623), An empty plan, Starting values, A form saves only when it is complete (Search and Add objective, not Add), Names and ids, A reason for every unavailable control, Layout and Accessibility (Shown once and Optional means optional marked for M21c, and the two Medium-finding rows tagged M29: second review of PR #623); "Run monitor, Results and Settings" adds "The answer first" (a headline that always states the key measure, caveats apart, one comparison table) and the Run monitor's time taken and time left; "Screens" names these, the "Your numbers" sheet, date and time columns on the Data screen and Help's "Connect an assistant"; "Acceptance tests" gains their rows, each naming its planned test file, with "(new)" on a file that does not exist yet (third review of PR #623).
  Version 1.40.
- 2026-12-17, undo and redo restore the review marks (#511, M21; reviews of PR #639): "Canvas behaviour", External edits, says each undo step records the baseline before and after it, and undo and redo restore it item by item, an item accepted since taken in as the user's own write, so an undo never moves an outside change into the baseline and a redo never marks the user's own value.
  Version 1.41.
- 2026-12-17, an added block the user's own write builds on (#512, M21): "Canvas behaviour", External edits, takes a marked addition of a block into the baseline before the user's own write that connects to it, names it or changes it, with the added blocks and renames those name in turn, none the write removes and none it only disconnects from (reviews r640a to r640c), with a notice, as decision B does for a rename; it was left marked while the write's connection to it went into the baseline, which then named a block it lacked.
  Version 1.42.
- 2026-12-17, B renames the baseline's other items (#515, M21): "Canvas behaviour", External edits: when the user's own write takes a rename in (judge's decision B), the rename is applied to every other item of the baseline naming the old block, so the baseline no longer names a block it lost; Reject all's notice of a baseline naming a missing block is no longer reached through B, only through a baseline that names one otherwise (an accepted outside change, or a model opened naming one); a rename the take-in reveals only once another mark is taken in is taken in too, and an expression the service's rename leaves as written is kept as written (review r641a).
  Version 1.43.
- 2026-12-20, Accept of a rename brings its references along (#515, M21; judge's decision (owner-delegated) on review r641a's finding 5): "Canvas behaviour", External edits, says Accept of a rename takes in its group and applies only that rename to every other baseline item naming the old block, as the user's own write's take-in does (`adoptRename`), so accepting one of two renames that name each other's block is no longer refused; the Accept of any other item still never rewrites a name.
  Version 1.43.
- 2026-12-20, review r641b (#515, M21): "Canvas behaviour", External edits, states the limit of keeping an expression as the model shown keeps it (applied by text where the model shown has no counterpart or changed it), a block is read through the other renames found so a chain of renames is found as renames, an Accept of a rename renames the baselines the undo and redo steps recorded, and an undo or redo that leaves the baseline naming a block it lacks takes in the marked addition or rename that supplies it.
  Version 1.43.
- 2026-12-20, the review renames inside an expression as the service does (#642, M21; review r641b): "Canvas behaviour", External edits, says an expression is read by the service's own parse, both where a rename explains a change and where the rename is applied to the baseline's other items, so one that does not parse stays as written and one the outside write left unrenamed is its own change (review r643a); the limit stated for keeping an expression as the model shown keeps it, and the reading that an expression left as written is always explained, are deleted; "Canvas behaviour" says the interface parses an expression only to rename inside it.
  Version 1.44.
- 2026-12-21, an undo restores items, not list order (#644, M21 stabilisation; review r640a): "Canvas behaviour", External edits, says an undo or redo restores each item's value in the baseline, not the list's order, so a later Reject all may write the connections in another order; a clarification, with no change of behaviour.
  Version 1.44.
- 2026-12-24, a model file that breaks the schema (#751, M23h): "Canvas behaviour" says what the Canvas draws of it; the screen failed on some.
  Version 1.45.
- 2026-12-24, the runs at a time of an engine that runs them one after another (#748, M23h; `docs/decisions/2026-12-24-a-run-s-start-is-timed-apart.md`): "Screens" 4 (Experiment) leaves the number out for a run here too, from the last run or, with none, the engine's `parallel_modes`; it gave the workers.
  Version 1.45.
- 2026-12-24, the estimated time does not scale a run's start (#739, M23h; `docs/decisions/2026-12-24-a-run-s-start-is-timed-apart.md`): "Screens" 4 (Experiment) adds the last run's start and end to the time of one replication × the rounds the runs asked for take where the last run went, reads only a run made where the next one goes, and counts a start for each candidate of a search; "Endpoints" adds `target`, `host` and `replicating` to a run.
  A run made before keeps the earlier estimate.
  Version 1.45.
- 2026-12-24, the runs at a time on a remote host (#749, M23h; `docs/decisions/2026-12-24-a-run-s-start-is-timed-apart.md`): "Screens" 4 (Experiment) gives the host's cores, as the last run there recorded them, or leaves the number out; it gave this machine's workers.
  "Endpoints" (`GET /v1/system`) adds `remote_host`, the host in use, which the estimate compares with; "Service rules" (Remote host) says that E172 does not name the destination (review of PR #746).
  Version 1.45.
- 2026-12-24, stale sentences (#577, M23h; the plan review of 2026-12-17, "Spec fixes"; no behaviour changes): "Domains the interface opens" says that the read-only outline is not built, what the interface does with each domain until then, that a drawing of a chain is planned (#588), and that multibody is M25a; "Detailed specification" and "Canvas behaviour" no longer say "built now".
  "Screens" says Parquet is built (M21) and live key numbers are planned for M21a; editing an indexed plan is M21b's.
  The WSL 2 row is tagged M27, whose research note says who checks it, and the low-tier templates row lists the owner's measurement without gating on it (plan review, F12).
  Version 1.45.
- 2026-12-24, a second stop signal (#703, M23h; `docs/decisions/2026-12-24-a-second-stop-signal.md`): "One service per user" says from when to when the service catches the stop signals, that a second one leaves no `service.json`, that one after the file is removed ends the process at once, that a second `SIGINT` cancels the open requests, and that a start or stop is given up after 45 seconds; the sentence on uvicorn raising the signal first is deleted.
  One acceptance row is new.
  Version 1.45.
- 2026-12-24, the records of the folders on a remote host (#666, M23h; `docs/decisions/2026-12-24-a-remote-run-s-folder-is-written-down.md`): "Service rules" (Remote host) says where they are and why.
  A worker that a thread for its pipes could not be started for is refused as one that could not start (#725).
  Version 1.45.
- 2026-12-24, a decode worker that could not start (#699, M23h): "Service rules" (Outside files are decoded outside the service) says that the refusal names that cause, for an imported file as for a run's table (#678); an imported file was called damaged.
  Version 1.45.
- 2026-12-24, a run that the service cannot start a thread for (#729, M23h; `docs/decisions/2026-12-24-a-run-without-a-thread-fails.md`): "Service rules" (Run queue) says that it fails with E190, takes no place, and that its request is still answered with its `run_id`.
  Version 1.45.
- 2026-12-23, the service bounds how many decode workers run at once (#655, M23h; `docs/decisions/2026-12-23-decode-children-at-once.md`): "Service rules" (Outside files are decoded outside the service) gives the count (half of the machine's memory at 4 GiB each, 1 to 4), the line of at most 16 reads, each waiting at most 330 s, and the refusal by the caller's code, that CSV files are decoded one at a time in a line of their own, and that a run's start reads its data files outside the project's hold and the run-start lock; "Endpoints" (`GET .../tables/{name}`) names that refusal, and (`POST .../runs`) says what a run is made from and that a slow read holds up no request; "Acceptance tests" gains two rows.
  Version 1.45.
- 2026-12-23, a key written twice in a stored `model.json` (#570, M23h; `docs/decisions/2026-12-23-repeated-json-keys.md`): "Endpoints" (`GET .../model`) says it is E186 with the E100 issues that loading the file gives; the service kept the last value, and an edit saved the model without the others.
  Version 1.45.
- 2026-12-23, a run's table is read in the decode worker (#561, M23h; `docs/decisions/2026-12-23-run-tables-in-a-child.md`): "Service rules" (Outside files are decoded outside the service) gives the worker's answer for a table, and "Endpoints" (`GET .../tables/{name}`) its limits, 4 GiB and 300 s, that a stopped worker is 404 with E185, and that a table the run does not have, a file the system will not open and a worker that cannot start are each said as such (review of PR #678).
  Version 1.45.
- 2026-12-23, the service ends its decode workers when it stops (#638, M23h): "Service rules" (Outside files are decoded outside the service) says so for every platform, with the 5 s wait, that a chain whose read it ends is E191 (#687), and what is left when the service is killed outright; the acceptance row has its evidence.
  Version 1.45.
- 2026-12-23, an `.xlsx` file is read in the decode worker (#561, M23h; `docs/decisions/2026-12-23-xlsx-in-the-data-child.md`): "Service rules" (Outside files are decoded outside the service) says its import, its fit and a run's read of its column run in the Parquet file's child, under the same 4 GiB and 300 s; "Endpoints" (the data notes) says that worker now bounds what the scan does not count.
  Version 1.45.
- 2026-12-22, M23h (#564, #569): "What an input may cost": the body limits are checked by one middleware after the token rules, and a model write whose `model.json` would be over 8 MiB once written is E100 (`PUT`, creation) or E180 (edits); "Bounded queues and registries" names the run event stream beside the project events, and a lock table keeps an entry only while a request holds or waits for its lock.
  Version 1.45.
- 2026-12-22, M23h (#337, #571): "One service per user": `SIGHUP` stops the service as `SIGTERM` does, and one ignored at the start (`nohup`) stays ignored; the sentence on what `SIGHUP` did until M23h is deleted.
  Launcher: `service.log` is rotated at a start over 8 MiB, only while the launcher holds `service.lock`, which it waits 0.5 seconds for (reviews of PR #663), and a log that cannot be renamed is appended to.
  Version 1.45.
- 2026-12-22, an `.xlsx` scan counts what it is handed (#562, M23h): "Endpoints" (the data notes) says the rows and cells a workbook's reader hands over are counted, empty ones, those above the header and the header included, against the import's 1,048,576 records (plus the header row) and 10,000,000 cells, and that an all-empty row is passed over unconverted; the review's 4.9 KB far-cell workbook is refused in well under a second.
  It says what is not counted until #561, and adds four limits: 32,767 characters a cell, 536,870,912 characters of cell text, 10,000 sheets, and one worksheet a part; a workbook's preview is cut as a Parquet file's is.
  Version 1.45.
- 2026-12-22, a run's table is read under a limit (#563, M23h; `docs/decisions/2026-12-22-run-table-decoded-size.md`): "Endpoints" (`GET .../tables/{name}`) keeps the two proposed limits, 2,000,000 rows and 256 MiB, checked from the footer, counts the rows against them again as they are decoded, and refuses a text of more than 4,096 bytes; a table of another layout than spec 1's is 404 with E185.
  Version 1.45.
- 2026-12-24, the service loads no decoder (#561, M23h; `docs/decisions/2026-12-24-no-decoder-in-the-service.md`): "Service rules" (Outside files are decoded outside the service) says the rule holds for every decoder, which process reads what, that PySD's parser has the run's limits, and that the service loads pyarrow's Parquet module only to write a run's data snapshots.
  Version 1.45.
- 2026-12-24, M23h closed (#748): "Service rules" (What an input may cost) is no longer planned, and says how the scaling test measures, by counted work at n, 2n and 4n in place of a time ratio at n and 4n; four acceptance rows name their tests.
  Version 1.45.
- 2026-12-25, calculators (#430, #779, M24): "Endpoints" adds `GET /v1/calculators` and `POST /v1/calculators/{kind}` with their note.
  Version 1.46.
- 2026-12-25, the time a run has run (#799, M23i; `docs/decisions/2026-12-25-which-limit-the-run-monitor-names.md`): "Run monitor, Results and Settings", Run monitor, tells the time since the run started and the limit that stops it, and names none for a chain; "Endpoints" adds `time_limit_s` to a run, an additive `/v1` change.
  Version 1.46.
- 2026-12-25, names refused where they are typed (#798, M23i): "Canvas behaviour", Data and Experiment screens, says that the Experiment screen sends no name the model would refuse, and renames a scenario; and that no change of the scenarios sends back a number the browser may have rounded.
  Version 1.46.
- 2026-12-25, what "Use it" set is said where it was pressed (#797, M23i): "Canvas behaviour", Data and Experiment screens.
  Version 1.46.
- 2026-12-25, plans with many decisions (#796, M23i; `docs/decisions/2026-12-25-a-plan-with-many-decisions.md`): "Canvas behaviour", Optimization models, says that the tables scroll in their own boxes under their header and beside their names, that no coefficient of the Diagram view lies over another, and that what a card cuts is shown on hover and on focus.
  Version 1.46.
- 2026-12-25, a typed value waits (#795, M23i; `docs/decisions/2026-12-25-a-typed-value-waits.md`): "Canvas behaviour", Save, says that a value given in a plan's Table view or in the Parameters panel while a write awaits its answer is saved after it, and that one that is not saved is told with its field and value.
  Version 1.46.
- 2026-12-25, one fit and room on a line (#753, M23i; `docs/decisions/2026-12-25-one-fit-for-the-canvas.md`, `docs/decisions/2026-12-25-a-joining-block-makes-room.md`): "Canvas behaviour" adds View, and Add says that a block let go on a short connection moves the blocks after it in the same batch.
  Version 1.46.
- 2026-12-25, large models (#696, #752, M23i; `docs/decisions/2026-12-25-large-models.md`): "Performance targets" gives a plan of 100,100 decisions and a model of 9,001 parameters time budgets, each a gate; "Canvas behaviour", Save, shows the seconds of a wait over one second, and Validate says that the problems list and the Parameters panel hold 25 rows at a time.
  Version 1.46.
- 2026-12-25, wording (#754, M23i): "Canvas behaviour", Data and Experiment screens, names the file a refusal is about; "Run monitor, Results and Settings", Run monitor, promises no key numbers of a run that was cancelled or failed, and no averages of any run.
  Version 1.46.
- 2026-12-25, an experiment run where it is set up (#695, M23i; `docs/decisions/2026-12-25-the-model-as-written-is-a-scenario.md`): "Canvas behaviour", Data and Experiment screens, and "Run monitor, Results and Settings", Starting a run, give the Experiment screen a Run and say how it shows whether the model as written is one of the scenarios, and adds it.
  Version 1.46.
- 2026-12-25, which column to fit (#694, M23i; `docs/decisions/2026-12-25-a-column-that-looks-like-an-id.md`): "Endpoints" (the data notes) adds `evenly_rising` to a column of `GET .../data`, an additive `/v1` change; "Canvas behaviour", Data and Experiment screens, says which column is fitted by default, how one is chosen, and that a missing unit is offered where it is missed.
  Version 1.46.
- 2026-12-25, a plan with many decisions (#693, M23i; `docs/decisions/2026-12-25-a-plans-headline-and-numbers.md`): "Run monitor, Results and Settings" (Results) says that an optimization's headline is one sentence, that its chart draws the largest decisions that fit, and that its tables hold a page of rows with decisions at 0 behind "Show all".
  Version 1.46.
- 2026-12-25, the order of release 1.0 (#849; `docs/decisions/2026-12-25-what-release-1-0-holds.md`; no behaviour changes): paged run tables come with M21a, since M25a now follows 1.0.
  Version 1.46.
- 2026-12-24, one chart theme (#713, M23i; `docs/decisions/2026-12-23-interface-feel.md`, `docs/decisions/2026-12-24-one-chart-theme.md`): "Run monitor, Results and Settings" (Results) says that an average and its likely range are a dot on a bar, one row per component and scenario, in place of a bar with an error mark, and that every chart has a tooltip that repeats its table and lights the table's row.
  Version 1.46.
- 2026-12-24, resizable panes (#714, M23i; `docs/decisions/2026-12-23-interface-feel.md`, `docs/decisions/2026-12-24-panes-as-built.md`): "Service rules" adds Panes, the optional `panes` key of `settings.json`; `GET /v1/settings` and `PUT /v1/settings` carry it, and the `PUT` note counts nine keys and says that `panes` is merged by pane.
  Version 1.46.
- 2026-12-24, a block lands where it is shown (#715, M23i; `docs/decisions/2026-12-23-interface-feel.md`, `docs/decisions/2026-12-24-a-block-joins-the-line-it-lands-on.md`): "Canvas behaviour", Add, says that a block dragged from the palette shows where it will land, and that one with one input and one output joins the connection it is let go on, in one undo step.
  Version 1.46.
- 2026-12-24, a dropped data file (#715, M23i; `docs/decisions/2026-12-24-a-file-input-takes-the-drop.md`): "Canvas behaviour", Data and Experiment screens, says that a file dropped on the Data screen is imported as by the button, and a folder refused; "Service rules", Desktop shell, says that the shell leaves a dropped file to the page.
  Version 1.46.
- 2026-12-24, rows whose order matters (#715, M23i; `docs/decisions/2026-12-24-rows-whose-order-matters.md`): "Canvas behaviour", Data and Experiment screens, says how the order of the scenarios is changed.
  Version 1.46.
- 2026-12-25, the Calculators screen (#783, M24; `docs/decisions/2026-12-25-calculators-have-a-screen.md`): "Screens" adds it as item 7, and Settings becomes item 8.
  Version 1.47.
- 2026-12-25, M36's calculators on their screen (#947, #951; `docs/decisions/2026-12-25-m36-calculators.md`): "Screens", item 7, adds what an answer does not show, the lists filled from a file and the drawn control chart, with two acceptance rows.
  Version 1.48.
- 2026-12-25, a file's columns for a calculator (#951): "Endpoints" adds `POST /v1/calculators/columns`, and "Service rules" lets it take a file as large as an import's and `POST /v1/calculators/{kind}` 8 MiB.
  Version 1.48.
- 2026-12-25, a calculator's form is filled from a file (#951): "Screens", item 7, says how its lists take the columns and what is left out; "Endpoints" adds `rows` to a listed calculator.
  Version 1.48.
- 2026-12-25, control charts are drawn (#951): "Screens", item 7, says what the chart shows, and "Endpoints" adds `chart` to a table of an answer.
  Version 1.48.
- 2026-12-25, M23a's design is complete (#579): the notations research note is written ("Research before building"), and `docs/design/` has the wireframes, styles, action tables and accessibility rows of the stock-and-flow canvas, the agents canvas and the outline; the three items of "Design before building" are ticked.
  "Reverse" also exchanges the clouds' places.
  Nothing built changes.
  Version 1.49.
- 2026-12-25, the list of notations (#580, M23a): "Notations" says it is built.
  Version 1.49.
- 2026-12-25, the read-only outline (#581, M23a): "Domains the interface opens" and "Canvas behaviour", A domain the Canvas cannot draw, say that it is built, and how it lists a model inside another, a single value, a long value and a long list; which names are links, and that an outside change is marked and leaves the selection on its entry; the review lists a change of one model of a chain by its id.
  Version 1.49.
- 2026-12-25, the frame that every model screen shares (#583, M23a): "Canvas behaviour" names the new place of the plan's resolver; nothing built changes what it does.
  Version 1.49.
- 2026-12-25, a quantity's unit and the time step on the screens (#584, M23a): "Canvas behaviour" (A parameter's unit) and the Experiment screen's stepped fields are built; the Experiment screen offers only what the domain allows, so no search in a stepped one.
  Version 1.49.
- 2026-12-25, the stock-and-flow diagram (#585, M23a): "Canvas behaviour", System dynamics models, is built; Home lists the drug infusion template, and "New empty project" offers the domain.
  "Detach these flows" is ticked at first, and an item's name is put in an expression by choosing the item, not by a drag.
  Version 1.49.
- 2026-12-25, the drawing of agent models (#586, M23a; `docs/decisions/2026-12-25-the-agents-drawing.md`): "Canvas behaviour", Agent models, is built; Home lists the epidemic template, and "New empty project" offers the domain.
  Deleting a population takes its transitions with it, a transition's card stands beside its arrow and moves with it, and a population is drawn no smaller than what it holds.
  Version 1.49.
- 2026-12-25, a component of an unknown type (#582, M23a; `docs/decisions/2026-12-25-a-component-of-an-unknown-type.md`): "Canvas behaviour", A domain the Canvas cannot draw, no longer plans a list beside the canvas; every canvas draws it.
  Version 1.49.
- 2026-12-25, the drawing at larger text (#586, M23a; `docs/decisions/2026-12-25-the-drawing-grows-with-the-text.md`): "Canvas behaviour", Positions, says that places are for 100% text and grow with it.
  Version 1.49.
- 2026-12-25, the lessons and the speed of the new drawings (#587, M23a): "Performance targets" records the selection on 200 components in each drawing.
  Version 1.49.
- 2026-12-25, the words of a contact (#587, M23a): "Canvas behaviour", Agent models, says they are written where they have room near the line.
  Version 1.49.
- 2026-12-25, blocks without places and Tidy (#817, M23a; `docs/decisions/2026-12-25-places-and-tidy.md`): "Canvas behaviour", Positions, says how a `process` model is laid out, how its lines go round its blocks and what "Tidy" does.
  Version 1.49.
- 2026-12-25, the rail and the side panel (#845, M23a; `docs/decisions/2026-12-25-the-rail-holds-places.md`): "Screens" says what the rail holds and what its words are; "Run monitor, Results and Settings" replaces the mark on the rail (planned) with the run chip, and gives Results a way to the runs; "Canvas behaviour" says what the side panel tells of the model with nothing selected, and that a narrow window is told of.
  Version 1.49.
- 2026-12-25, one order for a screen's requests (#589, M23a; `docs/decisions/2026-12-25-one-order-for-a-screens-requests.md`): "Run monitor, Results and Settings" says that a read an action or a newer read overtook is set aside and asked for again.
  Version 1.49.
- 2026-12-26, the run count on the Canvas (#636, M23a): "Canvas behaviour", the side panel with nothing selected, has the "Runs" section of the Experiment screen.
  The top bar has no room for its text beside Run at 1,280 px, so Run names the number when the pointer is on it (reading).
  Version 1.49.
- 2026-12-26, M23a's stabilisation (#1004): the M23a rows of "Acceptance tests" name their tests; "Canvas behaviour", Positions, says what a screen reader hears of a reference line.
  Version 1.49.
- 2026-12-26, M23a's close (#538): "Domains the interface opens" says that the drawing of a chain (#588) is planned in M23b.
  Version 1.49.
- 2026-12-25, the step and the time unit by an edit (#807, M23f; `docs/decisions/2026-12-25-a-new-stepped-experiment.md`): "Model edits" gives `set_experiment` and `remove_experiment_field` the field `time_step`, starts a new experiment of a stepped domain from the model's first one, where it was refused without a `length` and a `time_step`, and lets `set_path` reach `/time_unit` in `system_dynamics` now, not from M23a; "Endpoints" gives a type with an expression setting `expression`, how one is written.
  Version 1.50.
- 2026-12-25, an outside change of the model file (#811, M23f; `docs/decisions/2026-12-25-an-outside-edit-is-a-revision.md`): "Revision" takes in a `model.json` that another program changed as a new revision, by the digest that "Project folder" adds to `project.json`.
  Version 1.50.
- 2026-12-26, what one more unit of a limit is worth (#1018, M23f; `docs/decisions/2026-12-26-a-bound-and-a-second-solve.md`): "Screens" 6 (Results) words `dual` as a bound.
  Version 1.50.
- 2026-12-26, a new decision's lower bound (#1020, M23f): "Starting values", 0 is built and an empty bound reads "no limit".
  Version 1.50.
- 2026-12-26, the adversarial council (`docs/decisions/2026-12-26-adversarial-council.md`): "Acceptance tests": a new decision's lower bound of 0 is gated by M23f (#1020), not M21c.
  Version 1.50.
- 2026-12-26, a click after a finished value (#1025, M23f): "Information links", an item's id goes into an expression only where a name can stand.
  Version 1.50.
- 2026-12-26, a run's warnings (#1017, M23f): "Run monitor, Results and Settings" (Results) and the side panel show the warnings of `summary.json` before the answer, and a step that is too long takes the headline's place.
  Version 1.50.
- 2026-12-26, the headline of a comparison (#1023, #887, M23f; `docs/decisions/2026-12-26-what-a-comparison-leads-with.md`): "Run monitor, Results and Settings" (Results) puts what the change does to the whole before a station's wait.
  Version 1.50.
- 2026-12-26, M23f's close (#1047): the acceptance row of M23f names its test.
  Version 1.50.
- 2026-12-26, M21a's acceptance rows (#553; `docs/decisions/2026-12-17-live-numbers-from-finished-replications.md`, `docs/decisions/2026-12-17-a-convergence-table-from-the-service.md`; no behaviour changes): "Acceptance tests" gains a row for each feature of M21a, and "Endpoints" and "Progress events" say what M21a adds.
  Version 1.51.
- 2026-12-26, a trade-off that ran out of time (#814, M21a; `docs/decisions/2026-12-26-a-plan-ends-inside-the-runs-time.md`): "Results" says which of its plans are not proven.
  Version 1.51.
- 2026-12-26, a large process run (#813, M21a): "Performance targets" gives 1,000 blocks run 30 times a time and a memory budget.
  Version 1.51.
- 2026-12-26, a stopped run's results (#813, M21a; `docs/decisions/2026-12-26-a-stopped-run-keeps-what-had-finished.md`, a reading): "Endpoints" adds `partial` to a run and gives such a run's summary and tables; "Run monitor" and "Results" say how they are shown.
  Version 1.51.
- 2026-12-26, a search of 20 settings (#821, M21a): "Performance targets" gives it a time.
  "Screens" 4 (Experiment) and "Endpoints" add `at_most`.
  Version 1.51.
- 2026-12-26, a table by parts (#606, M21a; `docs/decisions/2026-12-26-a-table-by-parts-and-its-csv-from-a-file.md`): "Endpoints" (`GET .../tables/{name}`) adds `scenario`, `replication`, `metric`, `points`, `offset` and `limit`, and CSV without a limit on its rows, "Service rules" how that CSV is handed over; Results reads its chart over time one value at a time.
  Version 1.51.
- 2026-12-26, live numbers (#116, M21a; `docs/decisions/2026-12-26-what-a-live-numbers-event-holds.md`): "Progress events" gives the `metrics` event's fields, which had not been sent before, and the new `candidate` event; "Run monitor" shows them, with "Pause updates".
  Version 1.51.
- 2026-12-26, which run is shown (#592, M21a; `docs/decisions/2026-12-26-when-a-model-has-changed-since-a-run.md`, a reading): "Endpoints" adds `size` to a run and `model_changed` to a summary; "Run monitor" tells the time taken and left and lists runs newest first; "Results" says when the model changed and when there is a newer run; "Progress events": a stream opened during a run gets the numbers of at most 100 scenarios (review of PR #1045).
  Version 1.51.
- 2026-12-26, how stations spend their time (#820, M21a; `docs/decisions/2026-12-26-how-a-station-spends-its-time.md`, a reading): "Results" adds their table and says when a count is of batches; "Progress events" leaves their shares out of the numbers so far.
  Version 1.51.
- 2026-12-26, how waits and times spread (#819, M21a; `docs/decisions/2026-12-26-percentiles-and-unfinished-items.md`, a reading): "Results" adds their table; "Endpoints" adds `metrics_if` to a component type; "Progress events" leaves the percentiles out of the numbers so far.
  Version 1.51.
- 2026-12-26, the options in one table (#593, M21a; `docs/decisions/2026-12-26-one-table-for-the-options.md`): "Results" puts the charts before the numbers, has one table of the options and their differences, one unit for each metric, and the goal of a plan; "The answer first" loses what is now built.
  Version 1.51.
- 2026-12-26, a plan of the trade-off in full, and the headline first (#1026, #679, M21a; `docs/decisions/2026-12-26-a-plan-of-the-trade-off.md`): "Results" shows the plan chosen from the trade-off, and does not wait for the tables.
  Version 1.51.
- 2026-12-26, the repeat runs and the last run on the Canvas (#269, M21a; `docs/decisions/2026-12-17-a-convergence-table-from-the-service.md`, `docs/decisions/2026-12-26-the-last-run-on-the-canvas.md`, a reading): "Endpoints" (`GET .../tables/{name}`) says what is asked of `convergence`; "Results" adds the dots of the repeat runs and how the likely range narrows; "Canvas behaviour" adds "After a run".
  Version 1.51.
- 2026-12-26, two runs beside each other, and a chain's results (#800, #1027, M21a; `docs/decisions/2026-12-26-two-runs-beside-each-other.md`, a reading): "Results" adds "Compare with another run" and shows a finished chain by its last model.
  Version 1.51.
- 2026-12-26, the remote host in the interface (#591, M21a; `docs/decisions/2026-12-26-the-remote-host-in-the-interface.md`, a reading): "Settings" has the host's fields and its check, and "Run on" beside Run; "Service rules" (Remote host) and "Endpoints" add `POST /v1/settings/remote/check`; the estimate is for the target chosen.
  Version 1.51.
- 2026-12-26, a report that stands alone (#270, M21a; `docs/decisions/2026-12-26-a-report-that-stands-alone.md`, a reading): "Results" says what the PDF holds, page by page; "Endpoints" adds `GET /v1/runs/{rid}/model`.
  Version 1.51.
- 2026-12-26, M21a's close (#1056): the acceptance rows of M21a name their tests.
  Version 1.51.
