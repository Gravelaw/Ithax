# The council's second round: how Ithax covers every domain, 2026-12-25

The owner asked the council to look again: "We are here to build a full fledge product for all domains. As
such we need to work on the same." Then: "look at how anylogic, flexsim, simul8 and modelica do the
simulation and optimsation pieces", so that the council sees what Ithax has to build. Three seats, a critic
and two tool seats worked at `main` 520dd67. This page is the outcome; the reports are beside it. The seats
were AI agents, and `/tmp` paths in the reports no longer exist.

**Where this page and a report differ, this page holds.**

## Answer

- **Every domain now has a place.** Eighteen milestones were added to the plan. Domains that no milestone held
  were statistics and money, prediction and choice, pipe networks, control, energy and staff rosters.
- **The size is about 47 milestones like M23:** about 14 for release 1.0, 24 for what follows and 9 that wait
  for something named. That is some 600 to 1,000 pull requests; 413 have merged so far. These are judgements.
- **What limits it is not engines.** It is checked answers, review, the checks' queue and outside people. A
  fifth milestone at once would gain nothing in the seats' schedule.
- **"Better than existing products" can be true in every domain on four things:** free with no size cap,
  private and offline, one readable file across domains, and a result that says how far to trust it. It will
  not be true on the largest optimisation models, 3D scale, certified use or proprietary property data.

## What changed from the first round

| First round | Now |
|---|---|
| "Can it exceed existing products in every domain? No, and the plan should not depend on that." | Every domain is planned. What cannot be matched is named for each in [coverage](coverage.md), section 3 |
| Packages "add when needed" | scikit-learn, pyDOE, SALib, OR-Tools, PyVRP, FMPy, MuJoCo and statsmodels go in the base, each with its milestone. The first seven add 196 MB once trimmed, and statsmodels 44 MB; the sizes are in [addons](addons.md) |
| "Do not bundle" PyTorch tools | An add-on later: BoTorch on PyTorch's CPU build, 843 MB unpacked. Not Ax, not BoFire for now |
| FMPy's licence "still to be read" | It is BSD-2-Clause, and `spec-5-fmpy.md` already said so |
| statsforecast "cannot install beside today's pandas" | Version 2.0.1 can and 2.1.1 cannot, which makes it a dead end. Forecasting uses statsmodels |
| OR-Tools inside Ithax's process | Its own process: its wheel also loads CBC, which is EPL-2.0 (read from another build's package) |

## The order

The build guide's "Milestones" holds the rows and lanes. The reasons:

1. **Calculators first.** Since M24's registry, a new calculator changed no shared code. So statistics (M36),
   machine parts and rolling (M37), and alloys and gases (M38) can come soonest.
2. **Then a new domain becomes a folder (M35).** M23's two domains changed 26 shared source files.
3. **Then domains on ordinary packages:** routing, forecasting, pipes, projects and rosters, energy.
4. **Then engines that must be installed (M51):** physical models, and physics from "Will this part hold?" on.

Half of the merges since 4 December conflicted, and 105 of those 215 only in change lists and version lines.
#902 and #903 fix that at once.

## What the other tools do that Ithax must build

[tools-process](tools-process.md) and [tools-modelica](tools-modelica.md) hold the full lists. Most of it was
already in Ithax or had an issue. What had none:

| Where | To build |
|---|---|
| M24a | Costs and profit (#921), a repair that needs a person (#922), stopping a whole line (#923, the owner's idea), a resource kept through several steps (#924), arrivals in groups or from a list (#925) |
| M24b | Travel, conveyors, tanks, and routes from a table (#904) |
| M26, M26a | Adding runs to a finished run (#926), search steps and time limits (#927), units in a plan (#939) |
| M25, M42 | Inputs that change with time (#932), why a model cannot start (#934), an accuracy check (#935), saving an FMU (#937), controllers and events (#933) |
| M44, later | A curve passed along a chain (#938), agents that stay a set time (#931), holidays (#928), results by hour (#929), items already waiting (#930), the best schedule over time (#936) |

**Skipped, with reasons in the reports:** 3D layout and vehicles that avoid each other, script inside blocks,
model text written by users, live plant control, and OptQuest, which is proprietary.

## Not settled

- **The plan itself and when the new domains start** are the owner's choice (#942). Until then the lanes, the replaced
  placeholders of #315 and the exception to #308 are proposals.
- **Release 1.0 keeps its four subjects and grows by up to one milestone** through #921 to #927 and #939. Moving
  conveyors after 1.0 is the first cut if that is too much.
- Building energy, cutting and packing, product footprint and road traffic need a research note each (#940).
- Several milestones name a known answer that must first be read at its source. None starts without it.
- Nothing was run on Windows. None of the other products was run; their public pages were read.
