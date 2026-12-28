# Phase 2 walkthrough: M18 to M20 in the AppImage (#412)

A hands-on guide for the owner to what M18 (simulation statistics), M19 (process constructs) and M20 (optimization) added, followed in the Linux AppImage, one sitting at a time. Each section says what to do, what you should see, and what your judgement is wanted on. The record sheet at the end is where you note what you saw.

Written on 2026-12-05 for the `ithax-linux-x86_64` artifact of CI run 47547811117 on `main` at 4ec96f7 (the M20 close). Every step was followed in the built interface against a real service, as the end-to-end tests are: once with `ui/dist` and the project's Python, and once with this AppImage's own service. Each label and result quoted is copied from those runs. The pull request that adds this guide says which steps were run that way.

The features come from the "Built" tables of `docs/sessions/2026-12-05-M18.md`, `-M19.md` and `-M20.md`.

## Ground rules

- **Mouse only**, except for typing values, names and folder paths (C5). Note any step where you needed the keyboard for anything else.
- **Where the interface cannot reach a feature yet**, the section says so and opens a model file instead: a project folder from `examples/walkthrough/` (see "The walkthrough folders"), opened from Home. Constraint duals are reached through the MCP server (section 20.1).
- **Known answers.** Where a benchmark or template gives a known answer, the section names it and its file. The "±" Results shows beside an average is the likely range of the average, the 95% half-width, which is about two standard errors. The benchmarks pass a value within three standard errors of its known answer, so a value within **one and a half times the ± shown** of the known answer passes. "Exact" means equal as shown (but see #418). "4 figures" means equal to four significant figures.
- **Runs are random but seeded.** The numbers "seen in the check run" come from the seed in each model, so your run should show the same numbers. If it does not, note it.
- **One sitting** is about an hour: Getting started and M18 (about 20 minutes), M19 (about 30), M20 (about 20).

## Getting started

### Download and check

1. On GitHub, open Actions, run 47547811117 ("checks", on `main` at 4ec96f7), and download the artifact `ithax-linux-x86_64` (kept until 2026-12-19). Unpack the zip. It holds four files:
   - `ithax-0.2.0.dev0-x86_64.AppImage` and `ithax-0.2.0.dev0-x86_64.AppImage.sha256`;
   - `ithax-0.2.0.dev0-linux-x86_64.tar.gz` and its `.sha256` (the archive; not used here).
2. Check the AppImage: in a terminal in that folder, `sha256sum -c ithax-0.2.0.dev0-x86_64.AppImage.sha256` prints `ithax-0.2.0.dev0-x86_64.AppImage: OK`.
3. Make it executable: in the file manager, Properties, Permissions, "Allow executing file as program" (or `chmod +x`).

### The walkthrough folders

4. On GitHub, open the repository on `main` (after the pull request for #412 merges), Code, Download ZIP, and unpack it, for example to `~/ithax-main`. The folders this guide opens are in `~/ithax-main/examples/walkthrough/`, one per section. Each holds a `project.json` and a `model.json`; most models are a benchmark's, byte for byte (`tests/model/test_walkthrough_examples.py` checks them).
   - A run writes its results into the folder (`runs/`), so use a copy you do not mind changing.
   - Open each folder from one place only: the same project in a second folder is refused as a copy.

### A fresh start

5. Close Ithax if it runs. Do not remove `~/.config/ithax` or `~/.local/share/ithax`: the data folder holds `projects/`, every project made with New empty project or from a lesson, and so may the old `~/.config/lcsim` and `~/.local/share/lcsim`. Instead, give this walkthrough folders of its own: in a terminal in the AppImage's folder, `export WT=$(mktemp -d)`. Note the folder `echo $WT` shows; in a later sitting, set it again with `export WT=<that folder>`.
6. Start the AppImage from that terminal with the two variables:

   ```sh
   XDG_CONFIG_HOME="$WT/config" XDG_DATA_HOME="$WT/data" ./ithax-0.2.0.dev0-x86_64.AppImage
   ```

   The desktop shell and the service it starts read these variables, so the settings and the list of projects go to `$WT/config/ithax`, and a project made with New empty project to `$WT/data/ithax/projects/`. Your own folders are not read or changed. A double-click does not set the variables, so it starts your own Ithax, not the walkthrough's.
   - The desktop shell needs WebKitGTK 4.1 (`libwebkit2gtk-4.1-0`); without it, the interface opens in the browser.
   - Without FUSE, put `APPIMAGE_EXTRACT_AND_RUN=1` before `./ithax-…` as well.

**When the walkthrough is done:** close Ithax, wait until no `ithax` process runs (the service stops after the idle time in Settings, 30 minutes by default), and remove `$WT`. That removes only the walkthrough's settings and projects. The runs of the `examples/walkthrough/` folders you opened are inside those folders.

**What the first start shows.** A dialog headed **Welcome**, with three parts: "What it does" ("Build a model of a process, run it many times, and see where the waits and bottlenecks are. No code needed."), "Results are estimates" and "Licence" ("This is free software under the GNU AGPL version 3. Read the licence any time in Settings, About."), and a **Continue** button.

7. Press **Continue**. Home shows "What would you like to do?", the two cards **Learn** ("Start from a worked example") and **Build** ("Answer a question of your own"), **Templates** (ten cards, from "Clinic patient flow" to "Warehouse pick and pack", each with **Start the lesson**), and **Recent projects**: "No projects yet. Create one, or open a project folder.", with **New empty project** and **Open a project folder**.

**What to look at:** whether the first start is clear, and whether anything on Home hints at the Phase 2 features (nothing does yet).

### Opening a walkthrough folder (used by most sections)

8. On Home, under Recent projects, press **Open a project folder**. A dialog of that name asks for **Folder** ("The full path of a folder that holds a project.json."). Type the folder's full path, for example `/home/<you>/ithax-main/examples/walkthrough/kn-tills`, and press **Open**. The **Canvas** opens on the project, named "Walkthrough: kn-tills" in the top bar, with "Saved" beside it.
9. To run, press **Run** in the top bar of the Canvas. The **Run monitor** follows the run to **Done**; then press **See the results**.

To come back to a project later, press **Home** in the left rail and choose it under Recent projects.

## M18 Simulation statistics

### 18.1 Selecting the best with a guarantee (Kim and Nelson)

M18 #108, #344: when a search gives an indifference zone and has no constraint, its best is selected by Kim and Nelson's procedure on common random numbers, with a correct-selection guarantee. The interface has no field for the zone yet (#416), so the folder's model sets it: 30 s.

1. Open the folder `kn-tills`.
2. Press **Experiment** in the left rail. Under "Search (simulation-based optimization)", **Search for the best parameter values** is ticked, the objective is "wait", **Budget** 10, and "Parameters searched" lists "tills from 1 to 5".
3. Press **Canvas**, then **Run**; at **Done**, press **See the results**.

**Expected.** Under "The search", the table "All trials, in the order tried" lists tills 1 to 5, and below it:

> Compared 5 settings. If one of them is truly better than every other by at least 30 s, this method picks it at least 95% of the time. This assumes replication results are roughly normal.

The best is a setting whose wait is within 30 s of the least: any of 2 to 5 tills (Erlang C: 270 s, 14.7 s, 1.76 s, 0.21 s and 0.02 s for 1 to 5 tills; `benchmarks/machine_count/expected.json` and `benchmarks/pareto_tills/expected.json`). Seen in the check run: "Best found: tills = 5. till.wait.mean improved from 4.36 min to 0.0221 s."

**What to look at:** whether the guarantee sentence is plain enough for someone who has not heard of indifference zones, and whether the Experiment screen's note under the search ("The best candidates are run again with the experiment's 30 repeat runs before the result is reported.") misleads you, since KN chose the best here (#417).

### 18.2 The same search with a limit: no guarantee

M18 #367: KN applies only without constraints; otherwise the top-three confirmation runs, and Results says there is no guarantee and why.

1. In the same project, press **Experiment**, then **Add constraint** under "Constraints". A row "constraint_1" appears.
2. In it, choose the metric **till: busy share**, choose **at least (≥)**, and type `0.35` in the value box. Click the heading "Constraints" to leave the box; the top bar shows "Saved".
3. Press **Canvas**, **Run**, and at **Done**, **See the results**.

**Expected.** "Best found: tills = 2." The trials table marks 3, 4 and 5 tills "No" under "Meets every limit?", and the search ends:

> No correct-selection guarantee: this search has constraints. The constraints were checked on the confirmed averages.

The known answer is 2 tills, a wait of 14.7 s at 37.5% busy (`benchmarks/machine_count/expected.json`, Erlang C). Seen in the check run: tills 2, "14.6 s ± 0.47 s".

4. Back on **Experiment**, press **Remove constraint constraint_1**.

**What to look at:** whether the two statements together (18.1 and 18.2) make the difference clear.

### 18.3 A search in each scenario

M18 #254: an experiment that lists scenarios runs its search once per scenario, from that scenario's values, and Results shows each scenario's trials and statement.

1. In the same project, on **Experiment**, under "Scenarios", type `three` in **New scenario id** and press **Add scenario**. A table appears ("One column per parameter; an empty cell uses its value.").
2. Type `3` in the **tills** cell of the row "three", and click the heading "Scenarios".
3. Type `one` in **New scenario id** and press **Add scenario**; leave its tills cell empty (it uses the model's value, 1).
4. **Canvas**, **Run**, **See the results** (about a minute).

**Expected.** Two sections, "The search in option three" and "The search in option one", each with its own trials table and the KN sentence of 18.1. Scenario three starts from 3 tills ("0 (starting values)" is tills 3); scenario one from 1. Each picks a setting within 30 s of the best (2 to 5 tills, as 18.1). Seen in the check run: both picked tills = 5.

**What to look at:** the headline. In the check run it read "Option one and option three cannot be told apart yet on any measure; more repeat runs would tell.", although both chose the same setting, and the findings say "Option" where the searches say "scenario" (#420).

### 18.4 A sketch preview

M18 #253: `sketch` fidelity runs the first five replications of the standard run and labels them a preview. The interface cannot choose a fidelity yet (#416), so the folder's model asks for it.

1. Open the folder `sketch` (the coffee shop, `examples/coffee_shop.json`, at sketch fidelity).
2. **Run**, and at **Done**, **See the results**.

**Expected.** The headline says what the run answers, and "What to watch out for" has "Sketch preview":

> A sketch preview: 5 replications of the 30 asked for, so these numbers are rough. Run at Standard fidelity for the answer.

The footer reads "Fidelity: Sketch (preview): 5 replications of 210 h, 95% confidence" and "Replications: 5 · Confidence: 95%". The known answer is the coffee shop's M/M/1 wait, 270 s, and 75% busy (`templates/coffee_shop/expected.json`); with five replications the range is wide. Seen in the check run: "till: average wait 4.63 min ± 0.356 min", "till: busy share 74.7% ± 1.27%".

**What to look at:** whether "preview" is clear, and whether you would want to switch to Standard from Results.

### M18: nothing new to see

- The warm-up check W210 is unchanged; MSER-5 was compared on the templates and not added (#345).
- The mutation-testing step (#372) is a CI matter.

## M19 Process constructs

Each section opens a benchmark's model, shows where the new setting sits in the side panel, and runs it. Select a block by clicking it on the Canvas; its settings show in the side panel on the right.

### 19.1 Arrivals that vary with the time of day

M19 #352: a source's `arrival_rate`, a rate for each piece of a repeating period (format 0.8).

1. Open the folder `arrival-rate`. Click the block `arrivals`.
2. In the side panel, "Interarrival (optional)" is "Not set", and "Arrival rate (optional)" holds **Pieces 1** (Start 8 h, End 12 h, Rate "75 1/h") and **Pieces 2** (Start 12 h, End 17 h, Rate "48 1/h"), with **Period (optional)** 24 h.
3. **Run** (100 replications of a day), **See the results**.

**Expected.** "arrivals: items created" 540 a day (75 × 4 + 48 × 5; `benchmarks/arrival_rate/expected.json`, JaamSim's NonStatExponentialDist example), within 1.5 × the ± shown. Seen in the check run: 539 ± 4.47.

4. Hands-on: on the Canvas, in **Pieces 1**, replace the Rate with `0 1/h` and click the panel's heading; do the same in **Pieces 2**. The Problems list shows "1 warning":

   > Every rate in the 'arrival_rate' of 'arrivals' is 0, so it creates no items. … Code W500

5. Press **Undo** in the top bar twice. Problems shows "No problems".

**What to look at:** the editor for pieces: the names "Pieces 1" and "Add to pieces", a Rate typed with its unit while Start and End have unit menus, and "Default: 86400 s" under a period in hours (#424).

### 19.2 Reneging: patience in a queue

M19 #353: `patience` on a server or queue; an item that waits longer leaves (format 0.11).

1. Open the folder `reneging`. Click the block `server`.
2. In the side panel, **Patience (optional)** has Distribution "exponential" and Mean 2 min (service is exponential, mean 1 min; arrivals every 1 min on average).
3. **Run** (100 replications of 200 h), **See the results**.

**Expected** (Palm's M/M/1+M, `benchmarks/mm1_reneging/expected.json`), each within 1.5 × the ± shown:

| Key number | Known answer | Seen in the check run |
| --- | --- | --- |
| server: left the queue | 18.78 per hour (0.313 of arrivals) | 18.8 per hour ± 0.0918 |
| server: average queue length | 0.626 | 0.627 ± 0.00335 |
| exit: throughput | 41.2 per hour | 41.2 per hour ± 0.0748 |

**What to look at:** whether "left the queue" is the word you would look for.

### 19.3 Assembly

M19 #354: an `assemble` block makes one item from parts of several inputs (format 0.12).

1. Open the folder `assemble`. Click the block `kit`.
2. In the side panel, **Parts** lists `a` 2 and `b` 1: one kit takes two items from `a` and one from `b`. The block has an input for each part.
3. **Run**, **See the results**.

**Expected** (exact; `benchmarks/assemble_deterministic/expected.json`): "exit: items finished" 3,000 and "b: items created" 4,000, each ± 0. Seen in the check run: exactly those.

**What to look at:** how the parts and their inputs read on the Canvas, and whether "Add to parts" is clear.

### 19.4 A failure per unit

M19 #357: a failure with `per_unit` fails each unit of a server on its own (format 0.13).

1. Open the folder `failure-per-unit`. Click the block `wear`.
2. In the side panel, Target "till", "Time to failure" exponential with mean 100 min, "Time to repair" exponential with mean 25 min, and **Per unit** ticked. The till has two units.
3. **Run**, **See the results**.

**Expected:** "till: availability" 96% (each unit up 0.8 of the time; at least one up 1 − 0.2² = 0.96; `benchmarks/failure_per_unit/expected.json`), within 1.5 × the ± shown. Seen in the check run: 96.1% ± 0.202%.

**What to look at:** whether "Per unit" says enough without help.

### 19.5 Preventive replacement

M19 #239: `preventive` replacement at an age (format 0.13).

1. Open the folder `failure-preventive`. Click the block `wear`.
2. In the side panel, "Time to failure" is uniform from 0 to 10 h, "Time to repair" constant 2 h, and **Preventive (optional)** has Age 6 h and a Duration of constant 1 h.
3. **Run**, **See the results**.

**Expected:** "till: availability" 72.4% (renewal-reward, 4.2/(4.2 + 1.6); `benchmarks/failure_preventive/expected.json`), within 1.5 × the ± shown. Seen in the check run: 72.1% ± 0.493%. A finding "Idle capacity" also shows ("till is idle 98% of the time it was available."); the benchmark has very few arrivals on purpose.

**What to look at:** whether "Age" and "Duration" are clear for a replacement before failure.

### 19.6 Partial availability: a failure that slows

M19 #356: a failure's `speed` slows a unit instead of stopping it (format 0.14).

1. Open the folder `failure-speed`. Click the block `wear`.
2. In the side panel, "Time to failure" is constant 90 min, "Time to repair" constant 30 min, and **Speed (optional)** 0.5: for 30 min of each 2 h the till works at half speed.
3. **Run**, **See the results**.

**Expected** (exact; `benchmarks/failure_speed/expected.json`): 5,249 items finished, and "till: availability" 75% (a slowed unit counts as failed). Seen in the check run: availability 75% ± 0%; items finished shown as "5,250 ± 0", which is 5,249 rounded to three figures (#418). A finding "Bottleneck" shows; the till is saturated on purpose.

**What to look at:** whether "Speed (optional)" and an availability of 75% for a till that never stops read as you would expect.

### 19.7 Store policies

M19 #355: a store's `review_period`, `order_up_to` and `multiples` (format 0.15), for the (s, Q), (s, nQ), (s, S) policies and each under periodic review.

1. Open the folder `store-periodic`. Click the block `store`.
2. In the side panel: Initial 20, Lead time constant 48 h, **Review period (optional)** 24 h, **Order up to (optional)** 20, **Multiples** not ticked. This is (R, S): every day, order up to 20.
3. **Run** (30 replications of 2,000 days, a few seconds), **See the results**.

**Expected** (CWI lecture note, eq. 3.10; `benchmarks/store_periodic/expected.json`), within 1.5 × the ± shown:

| Key number | Known answer | Seen in the check run |
| --- | --- | --- |
| store: average stock | 7.559 | 7.56 ± 0.0377 |
| store: stockouts | 417 | 411 ± 18.3 |
| store: orders placed | 0.0414 per hour (0.993 a day) | 0.0414 per hour ± 0.0000268 |

4. Open the folder `store-multiples`. Click `store`: Initial 30, Reorder point 20, Order quantity 4, Lead time constant 30 min, Review period 1 h, and **Multiples** ticked. **Run**, **See the results**.

**Expected** (exact; `benchmarks/store_multiples/expected.json`): "store: average stock" 13 and "store: orders placed" 1 per hour, each ± 0. Seen in the check run: exactly those.

5. Hands-on: on the Canvas of `store-multiples`, type `30` in **Order up to (optional)** and click the panel's heading. Problems shows "2 errors", each Code E500: "Store 'store' has both 'order_up_to' and 'order_quantity'; …" and "… both 'order_up_to' and 'multiples'; …". Press **Undo**: "No problems".

**What to look at:** whether the store's fields tell you which policy you have, and whether the E500 messages say how to fix it.

### 19.8 A store's queue length

M19 #255: a store reports the items waiting for stock: `queue_length.mean`, `queue_length.max` and a time series.

1. Open the folder `store-backlog`. **Run**, **See the results**.

**Expected** (exact; `benchmarks/store_backlog/expected.json`): "store: average queue length" 1.25 and "store: longest queue" 5, each ± 0. Under "Over time, average of the repeat runs", the chart lists "store: queue length".

**What to look at:** whether "queue length" for a store reads as items waiting for stock.

### 19.9 Item attributes and a priority queue

M19 #358: item attributes, the `priority` discipline and its attribute (format 0.16).

1. Open the folder `priority`. Click the block `high`: under **Attributes (optional)**, the attribute **Class** is constant 1 (`low` gives 2).
2. Click `till`: **Discipline (optional)** is "priority" and **Priority attribute** is "class" (the lower class is served first).
3. **Run**, **See the results**.

**Expected** (Cobham's formula, `benchmarks/priority_mm1/expected.json`), within 1.5 × the ± shown:

| Key number | Known answer | Seen in the check run |
| --- | --- | --- |
| exit_high: average time in the system | 2 min | 1.99 min ± 0.0121 |
| exit_low: average time in the system | 4.33 min | 4.31 min ± 0.0735 |
| till: average wait | 2.33 min | 2.31 min ± 0.0437 |

4. Hands-on: click `till`, replace **Priority attribute** with `urgency`, and click the panel's heading. Problems shows "1 warning": "No source gives the attribute 'urgency' that the 'priority_attribute' of 'till' names, so every item reads it as 0. … Code W501". Press **Undo**.

**What to look at:** whether attributes on a source are easy to find, and whether a free-text "Priority attribute" box is enough.

### 19.10 Routing by an attribute

M19 #358: a branch's `attribute` rule.

1. Open the folder `attribute-routing`. Click `arrivals`: the attribute **Kind** is "empirical" with Values "1, 2, 2, 2".
2. Click `split`: Routes "one, two", Rule "attribute", Attribute "kind", and **Matches** one 1, two 2.
3. **Run**, **See the results**.

**Expected** (thinning a Poisson stream; `benchmarks/attribute_routing/expected.json`): "exit_one: throughput" 15 per hour and "exit_two: throughput" 45 per hour, within 1.5 × the ± shown. Seen in the check run: 14.9 per hour ± 0.0568 and 44.9 per hour ± 0.0898.

**What to look at:** the branch panel still shows "Weights (optional)", which the attribute rule does not use (#427).

### 19.11 Overlapping shifts are an error

M19 #256: two shifts of one schedule that overlap are E198.

1. On Home, press **New empty project**, type the name `Shifts`, choose **Process (flows and queues)**, and press **Create**.
2. From the palette, drag a **Schedule** and a **Server** onto the Canvas.
3. Click `schedule_1`. Choose **Target** "server_1". Press **Add to shifts**. In **Shifts 1**, choose the unit "h" for Start and type `8`, the unit "h" for End and type `16`, and type `1` in Capacity, clicking the panel's heading after each.
4. Press **Add to shifts** again, and in **Shifts 2** set Start 12 h, End 20 h and Capacity 1 the same way.

**Expected.** Problems lists, besides the server's two missing settings (E122):

> In the 'shifts' setting of 'schedule_1', item 2 ('start' 12 h, 'end' 20 h) overlaps item 1 ('start' 8 h, 'end' 16 h); shifts of one schedule must not overlap. Move or shorten one of them; to have more units at once, raise one shift's 'capacity'. Code E198

5. Change Shifts 2's Start to `16` and click the heading: the E198 line goes.

**What to look at:** whether the message tells you what to do.

### 19.12 The pool_use finding

M19 #257: the finding rule `pool_use` judges a resource pool's utilization, at the Bottleneck threshold in Settings (85% by default).

1. Open the folder `resource-pool`. **Run**, **See the results**. The pools are 75% busy, below the threshold: the headline ends with the busiest server or pool, and Findings has no "Pool use".
2. Press **Settings** in the left rail. Wait until "Loading the settings…" has gone (until then the fields take no typing, #422). Under "Findings thresholds (proposals)", type `0.7` in **Bottleneck at** and click the heading "Findings thresholds (proposals)". The hint reads "busy 70% of the time".
3. Press **Results** in the left rail, and wait while it shows "Reading the results…".

**Expected.** The headline now says that server_b is the bottleneck (75%), and Findings has two "Pool use" findings:

> pool_a is busy 75% of the time: server_a waits for its units.

and the same for `pool_b`. The known answer for both pools is 75% busy (`benchmarks/resource_pool/expected.json`); seen in the check run: "pool_a: busy share 75% ± 0.32%", "pool_b: busy share 75% ± 0.198%".

4. In **Settings**, empty **Bottleneck at** and click the heading: it shows 0.85 again.

**What to look at:** whether "Pool use" is a finding you would act on, and its wording (#425).

### M19: nothing new to see

- Exact arithmetic (`model.exact`, `clock.exact`), the checked float conversion E123, the default record interval (#394) and the Settings e2e fix (#384) have no screen.
- E501 and E502 (a store's order-up-to at its reorder point; stock beyond the floats) work as E500 does in 19.7.

## M20 Optimization

### 20.1 Constraint duals (MCP route)

M20 #346: each constraint of an optimization summary carries its `dual`, `null` for an integer program. Results does not show it yet (#415); the MCP server's `get_results` returns it.

1. Connect an MCP-capable assistant to `ithax-mcp` (`README.md`; from the AppImage, `XDG_CONFIG_HOME="$WT/config" XDG_DATA_HOME="$WT/data" ./ithax-0.2.0.dev0-x86_64.AppImage mcp`, so its project goes to the walkthrough's folders).
2. Ask it: "Create a project from the Product mix template, run it, and give me each limit's dual from the results."

**Expected.** It calls `create_model` (template `product_mix`), `run_model`, `get_run_status` and `get_results`. The summary's constraints are `wood` (tight, dual 1.0) and `labour` (tight, dual 4.0), with chairs 24, tables 14 and objective 2,200 (`templates/product_mix/expected.json`, which names the duals 1 and 4). These were checked by a scripted MCP client (the MCP SDK over stdio, as `tests/mcp/test_coffee_shop_scripted.py` does) against this AppImage's `mcp` command.

**What to look at:** whether you want duals on Results, and under what name.

### 20.2 A feasible plan, its gap and the solver's limits

M20 #347: a `feasible` status with its gap, and the `solver` settings `time_limit` and `mip_gap` (format 0.7). The interface has no field for them yet (#416).

1. Open the folder `knapsack-gap` (a forty-item knapsack with `mip_gap` 0.05). **Run**, **See the results**.

**Expected.** "Status: feasible. Goal: 1,547." and the finding ends "The solve stopped at its limit; the best possible goal may be better than this one by up to 0.0646%." 1,547 is the optimum by dynamic programming (`tests/engines/optimize/test_feasible.py`), so this plan is optimal; the gap is the bound HiGHS proved, 1/1,547.

**What to look at:** whether "feasible" and "within 0.0646% of the best possible" are clear.

### 20.3 Sets with an alias, a term's index and bounds from a table

M20 #258: set aliases, a term's `index` and table bounds per member (format 0.4).

1. Open the folder `shortest-path`. The Canvas says: "This plan is indexed: some decisions and limits repeat over sets, with numbers from tables. Change the sets and the tables below the limits; change the terms, which say how a table counts, in the model file or with an assistant. A run solves every repeat, and Results names each one, as in ship[north,city]."
2. Read the Goal ("Minimize Σ over nodes, to length[nodes, to] × flow[nodes, to]") and the limit `balance`.
3. **Run**, **See the results**.

**Expected.** "Status: optimal. Goal: 9.", with flow[s,y], flow[y,t] and flow[t,x] at 1: the path s, y, t, x (Cormen et al., Figure 24.6; `benchmarks/shortest_path/expected.json`, 4 figures).

**What to look at:** the `balance` limit reads "Σ over to flow[nodes, to] + Σ over to -1 × flow[nodes, to]"; its second term is `flow[to, nodes]` in the model (#413).

### 20.4 Nonlinear models on SCIP

M20 #348: nonlinear and mixed-integer nonlinear models (format 0.5), solved by SCIP through its own process.

1. Press **Settings**: under "Engines", "Installed engines" lists highs 1.16.0 (MIT), scip 6.3.0 (Apache-2.0) and simpy 4.1.2 (MIT).
2. Open the folder `hs71`. The Canvas shows four decisions, but the Goal reads "Minimize: no decision has a coefficient yet" and the two limits are blank (#414): the goal and limits are nonlinear expressions in the model file.
3. **Run**, **See the results**.

**Expected.** "Status: optimal. Goal: 17.01.", x1 = 1, x2 = 4.743, x3 = 3.821, x4 = 1.379, and under "Details" in the footer "Engine: scip 6.3.0" (Hock and Schittkowski problem 71, f* = 17.0140173; `benchmarks/hs71/expected.json`, 4 figures). The Limits table shows "product" and "squares" fully used, with "Room left" of -0.000000795 and -0.0000008478 (#423).

**What to look at:** the Canvas for a nonlinear model, and the room left.

### 20.5 Several objectives: a trade-off front

M20 #349, #351: several objectives by weighted sum and ε-constraint on HiGHS (format 0.9), and the trade-off front on Results and in the report.

1. Open the folder `trade-off`. **Run**, **See the results**.

**Expected** (derived by hand; `benchmarks/trade_off/expected.json`, 4 figures). "The trade-off": "5 plans that no other plan beats in every goal, found by the ε-constraint method.", with a chart and the table "The plans of the front, from the worst first goal to the best":

| Plan | objective | y_goal |
| --- | --- | --- |
| 1 | 3 | 0 |
| 2 | 1.5 | 0.5 |
| 3 | 1 | 1 |
| 4 | 0.5 | 1.5 |
| 5 | 0 | 2 |

Seen in the check run: exactly this table.

2. Press **Export PDF**, save the report and open it. Its section "Trade-off" lists "Plan 1: objective 3, y_goal 0" to "Plan 5: objective 0, y_goal 2". (A search's front, 20.6, is listed the same way: "tills 1: till.wait.mean 261.6 ± 10.2, till.utilization 0.7484 ± 0.0046" and so on.)

**What to look at:** whether the front reads as a choice to make, and its column names (#419).

### 20.6 A Pareto search on a simulation

M20 #350, #400, #401: a search with several objectives (format 0.10) keeps the settings no other beats in every objective, confirmed with all repeat runs; NSGA-II from pymoo samples when the budget is smaller than the settings.

1. Open the folder `pareto-tills` (tills 1 to 5; objectives the wait, smaller, and the busy share, larger). **Run**, **See the results** (about 20 s).

**Expected.** "The trade-off": "5 settings that no other setting tried beats in every goal, found by trying every setting.", the sentence on confirmed means, and the table "The settings of the front":

| Setting | Known wait (s) | Known busy share | Seen in the check run |
| --- | --- | --- | --- |
| tills 1 | 270 | 0.75 | 261.6 ± 10.2, 0.7484 ± 0.0046 |
| tills 2 | 14.73 | 0.375 | 14.62 ± 0.47, 0.3742 ± 0.00231 |
| tills 3 | 1.765 | 0.25 | 1.741 ± 0.128, 0.2495 ± 0.00154 |
| tills 4 | 0.2122 | 0.1875 | 0.2082 ± 0.0336, 0.1871 ± 0.00116 |
| tills 5 | 0.02327 | 0.15 | 0.02214 ± 0.00889, 0.1497 ± 0.000927 |

(Erlang C; `benchmarks/pareto_tills/expected.json`, each within 1.5 × the ± shown.) The best shown is the front's best in the first objective, tills = 5.

2. Press **Experiment**, type `3` in **Budget**, click the heading "Search (simulation-based optimization)", then **Canvas**, **Run**, **See the results**.

**Expected.** "3 settings that no other setting tried beats in every goal, found by NSGA-II.", and the headline ends "It is the best of 3 settings tried, not a proven optimum." Seen in the check run: tills 1, 2 and 3 tried, all on the front.

**What to look at:** whether a front of a search reads as well as a plan's front (20.5), and the metric ids and units in its table (#419).

### M20: nothing new to see

- E197 (a whole number a float cannot hold), E520 to E523 and the Phase 2 code blocks are model-file checks; E523 (an engine refusing a feature it does not solve) cannot be reached from the interface, which does not choose an engine.
- The SCIP driver's separate process, pymoo's licences in the package, and the stabilisation fixes (#392, #397, #406) have no screen.

## Record sheet

Copy this table into a comment on #412, or into a new issue titled "Phase 2 walkthrough feedback" that links #412, and fill in the last three columns.

| Step | Expected | Seen | OK? | Notes |
| --- | --- | --- | --- | --- |
| Start 1–3 | `sha256sum -c` prints OK | | | |
| Start 5–7 | Started with `$WT`; Welcome, then Home with ten templates | | | |
| 18.1 | KN sentence; best 2 to 5 tills | | | |
| 18.2 | "No correct-selection guarantee: this search has constraints."; best 2 tills | | | |
| 18.3 | Two searches, "three" from tills 3 | | | |
| 18.4 | Sketch preview, 5 of 30; wait near 270 s | | | |
| 19.1 | Items created 540; W500 when every rate is 0 | | | |
| 19.2 | Left the queue 18.78 per hour; queue length 0.626 | | | |
| 19.3 | 3,000 finished; b created 4,000 | | | |
| 19.4 | Availability 96% | | | |
| 19.5 | Availability 72.4% | | | |
| 19.6 | 5,249 finished (shown 5,250); availability 75% | | | |
| 19.7 | Stock 7.559, stockouts 417; stock 13, 1 order an hour; E500 | | | |
| 19.8 | Queue length 1.25, longest 5 | | | |
| 19.9 | Times in system 2 and 4.33 min; W501 | | | |
| 19.10 | Throughputs 15 and 45 per hour | | | |
| 19.11 | E198, gone when the shifts meet | | | |
| 19.12 | Two "Pool use" findings at 0.7 | | | |
| 20.1 | Duals 1 (wood) and 4 (labour) through MCP | | | |
| 20.2 | Feasible, 1,547, within 0.0646% | | | |
| 20.3 | Goal 9, path s, y, t, x | | | |
| 20.4 | Goal 17.01, engine scip 6.3.0 | | | |
| 20.5 | Five plans, (3, 0) to (0, 2) | | | |
| 20.6 | Five settings by trying every one; three by NSGA-II at budget 3 | | | |
| Keyboard | No key needed but for values, names and paths | | | |
