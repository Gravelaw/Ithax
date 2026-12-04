# Spec 2 research: time-varying arrivals (D10)

## Question

Owner decision D10 puts time-varying arrivals in Phase 2, "after research into how other tools and open datasets (Kaggle) model them" (issue #292). Spec 2's block reference gives a `source` only `interarrival` (a distribution), `first_arrival` and `max_items`; its summary row says "time-varying arrivals, a source schedule, in Phase 2 (D10)" (E1 M4-1). How do other tools write an arrival rate that changes over time, what does an open dataset's pattern look like, how is such a process sampled correctly, and what known answer can a benchmark check? The build guide puts the work in M19 with a benchmark and an additive format change (#112).

## Finding

Read on 2026-12-03.

**Tools.** Every tool read offers a piecewise-constant rate over time, separate from its interarrival-time option, and the ones that say how they sample warn against simply switching the interarrival distribution.

- **Arena** (Rockwell), as described in Rossetti's Arena textbook, section 6.1. A SCHEDULE data module of type Arrival holds (duration, value) pairs; the value is "the arrival rate (in entities per hour)", the time units apply "only to the durations, not the arrival rates", there is a Scale Factor, and "once all the durations have been executed, the schedule will repeat unless the last duration is left infinite". A CREATE module uses it. The book says this generates the process by rate inversion. The same module type, Capacity, drives resource shifts. I did not read Rockwell's own help.
- **AnyLogic**, `Source` block. "Arrivals defined by" has six modes: Rate, Interarrival time, Arrival table in Database, Rate schedule, Arrival schedule, Calls of inject(). Rate schedule: "a schedule that defines how the arrival rate changes over time" (`rateSchedule`), with an optional `Rate expression` that modifies `baseRate`. Arrival schedule is a different thing: how many agents arrive at given times (`Schedule<Integer>`). For a plain rate, "if ... its value becomes negative or zero, no next arrival will be scheduled until the rate changes to a positive value". The page does not say which sampling algorithm the rate schedule uses.
- **Simio**, Source with Arrival Mode "Time Varying Arrival Rate" and a Rate Table: equal-length intervals, a rate constant within each, in "Arrivals per Hour, regardless of the time units specified for the intervals"; a Rate Scale Factor multiplies every value; the table "will automatically repeat"; the textbook calls it a nonstationary Poisson process. Read in the Simio textbook (7th edition, chapter 7), not Simio's help.
- **JaamSim** (manual 2021-04). `NonStatExponentialDist` with `ExpectedArrivals`, a TimeSeries of "the expected cumulative number of arrivals as a function of time", and a `ScaleFactor`, used as an EntityGenerator's interarrival time. The manual says using "the usual ExponentialDistribution object with a variable input to the Mean keyword ... is incorrect and often results in dramatically wrong results", and that scaling the returned interarrival times is also incorrect. Its worked example: arrivals only 8 h to 17 h, every 0.8 min to noon and every 1.25 min after, so on average 300 + 240 = 540 a day, written `{0 h 0} {8 h 0} {12 h 300} {17 h 540} {24 h 540}`. A 2026-05 release exists; I read only the 2021-04 manual.
- **Ciw** 3.2.7 (Python). `ciw.dists.PoissonIntervals(rates=[1, 8], endpoints=[3, 4], max_sample_date=10)`: rates per interval, repeating; it draws a Poisson count for each interval, then uniform times within it, and fixes "the whole schedule of arrivals ... before the simulation has began". The docs add it "to overcome the problem of skipping arrivals accross interval thresholds" of plain time-dependent distributions.
- **SimPy** has no source block or arrival distribution; the adapter writes the source process itself (as it does for `schedule`), so a rate schedule is adapter code, sampled from the source's stream.

Three written forms appear: a rate per piece (Arena, AnyLogic, Simio, Ciw), the cumulative expected count at breakpoints (JaamSim), and a count at given instants (AnyLogic's Arrival schedule, a different, deterministic thing). The first two carry the same information for a piecewise-constant rate.

**Open dataset.** UCI "Bike Sharing Dataset" (Fanaee-T and Gama; Capital Bikeshare, Washington D.C., 2011 and 2012; CC BY 4.0, DOI 10.24432/C5W894), `hour.csv`, 17,379 hourly records (README; the UCI page says 17,389 instances). Kaggle's "Bike Sharing Demand" competition is built on this data, but its page did not render for me, so I cite UCI. Mean rentals per clock hour (`cnt`, computed by `hourly.py` in "Tested"):

- working days: 5 at 3-4 h, 102 at 6 h, 477 at 8 h, 135 at 10 h, about 200 from 12 h to 15 h, 525 at 17 h, 89 at 23 h. Two peaks, morning and evening.
- other days: 8 at 4 h, one broad peak of about 370 from 12 h to 13 h.

So a real rate varies by a factor of about 100 within a day and has two day types. A day-long period of hourly pieces covers one day type; a week-long period of 168 pieces covers both. Rentals are counts per hour, so they give a rate per piece directly; whether they are Poisson within an hour is not checked here.

**Sampling.** For a nonhomogeneous Poisson process with rate λ(t), the expected count in [a, b) is Λ(b) − Λ(a), Λ the integral of λ, and the count is Poisson with that mean.

- *Thinning* (Lewis and Shedler 1979): generate a homogeneous process at λ* ≥ max λ(t) and keep a point at t with probability λ(t)/λ*. Exact for any bounded rate; the number of draws per arrival varies.
- *Inversion* (Leemis and Park, as cited by Rossetti): generate a rate-1 process y₁ < y₂ < … (exponential(1) gaps) and return tᵢ = Λ⁻¹(yᵢ). For a piecewise-constant rate Λ is piecewise linear, so Λ⁻¹ is exact and cheap: one exponential draw per arrival. Arena uses it for an Arrival schedule. A zero-rate piece is simply skipped by Λ⁻¹.
- *Switching* the exponential mean to the rate at the draw time (what reusing `interarrival` with a changing mean would do) is wrong: an interarrival drawn at a low rate jumps over a high-rate piece. Arena's book, JaamSim's manual and Ciw's docs all warn of it, and "Tested" shows the size of the error.

**Known answers a benchmark can use.** (1) Mean count per period = Λ(period), and per piece = rate × length (JaamSim's example: 540 a day, 300 before noon). (2) The count is Poisson, so its variance equals its mean. (3) No arrival falls in a zero-rate piece. (4) Rossetti's pharmacy table gives a second published case: 95.15 expected arrivals a day (2.14 + 6.0 + 7.43 + 23.29 + 14.29 + 30.0 + 12.0 over seven pieces, from 0.36/h at night to 11.645/h at 12-14 h).

## Sources

- Rossetti, M. D., *Simulation Modeling and Arena*, chapter 6, sections 6.1, 6.1.1, 6.1.2, <https://rossetti.github.io/RossettiArenaBook/06-Chapter6.html>, read 2026-12-03 (the older URL `ch6-sec-NSPP.html` now returns 404).
- AnyLogic Help, Process Modeling Library, Source, <https://anylogic.help/library-reference-guides/process-modeling-library/source.html>, read 2026-12-03 with curl (WebFetch got 403). The schedule page <https://anylogic.help/anylogic/data/schedule.html> was not read.
- Simio, *Simio and Simulation: Modeling, Analysis, Applications*, 7th edition, chapter 7 "Rate Tables", <https://textbook.simio.com/SASMAA/ch-data.html>, read 2026-12-03 (first 100,000 characters).
- JaamSim User Manual, version 2021-04, sections 3.3.1 and 13.6, <https://jaamsim.com/docs/JaamSim%20User%20Manual%202021-04.pdf>, read 2026-12-03.
- Ciw 3.2.7 documentation, "How to Define Time and State Dependent Distributions", <https://ciw.readthedocs.io/en/stable/Guides/Distributions/time_dependent.html>, and "List of Supported Distributions", <https://ciw.readthedocs.io/en/stable/Reference/distributions.html>, read 2026-12-03.
- UCI Machine Learning Repository, Bike Sharing Dataset, <https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset>, read 2026-12-03; `hour.csv` from the zip, SHA-256 `e03de4ee4ef4dc376ac6e04bf829673c6269e8eba5c60fa121640fa2f829504f`. Kaggle, Bike Sharing Demand, <https://www.kaggle.com/c/bike-sharing-demand/data>: the page did not render, not read.
- Lewis, P. A. W. and Shedler, G. S. (1979), "Simulation of nonhomogeneous Poisson processes by thinning", *Naval Research Logistics Quarterly* 26(3), 403-413, doi:10.1002/nav.3800260304. Bibliographic record read at <https://ideas.repec.org/a/wly/navlog/v26y1979i3p403-413.html>, 2026-12-03; the paper itself not read.
- Leemis, L. M. and Park, S. K. (2006), *Discrete-Event Simulation: A First Course*, cited by Rossetti for inversion; not read.

## Decision

Proposal for M19 (#112), owner to confirm. It does not change spec 1 or spec 2 now.

- **A setting of `source`, not a block.** A source takes exactly one of `interarrival` and a new `arrival_rate`. The rate changes how the source samples, from its own stream, so it belongs to the source; a `schedule` block changes another block's capacity and draws nothing.
- **Shape, reusing `schedule`'s grammar.** `arrival_rate` is `{"period": "24 h", "pieces": [{"start": "8 h", "end": "12 h", "rate": "75 1/h"}, {"start": "12 h", "end": "17 h", "rate": "48 1/h"}]}`: `start` and `end` are time quantities within `period` (default 24 h, as `schedule`), the list repeats every `period`, and the rate is 0 where no piece is listed, as a shift's capacity is. Unlike shifts, overlapping pieces are an error, in line with M19's "overlapping shifts as an error" (M4-29). `rate` uses format 0.3's rate units `1/s`, `1/min`, `1/h`, `1/d`, which today are allowed only in a constraint, so this widens them to a setting: a minor, additive format change.
- **Sampling.** Inversion of the piecewise-linear Λ, one exponential(1) draw per arrival from the source's stream, drawn after each item is created as now. `max_items` keeps its meaning; `first_arrival` is not allowed with `arrival_rate` (a zero-rate piece does its job).
- **Checks.** `rate` not below zero, `start` < `end`, both within `period` (E160 or a new code); a warning when every rate is zero.
- **Benchmark.** Source to sink with JaamSim's example (0.8 min, then 1.25 min, from 8 h to 17 h): a sink count of 540 a day and 300 before noon, `three_se`, plus a check that no item is created before 8 h.

Open questions:

- **Reversible:** pieces with `start` and `end` (like shifts) or Arena-style durations; a week-long period for day types; whether a rate may be a `$param` (parameters have no rate type yet) or a `data` column of counts, as the bike data would need.
- **Reversible:** a JaamSim-style cumulative form is not proposed; it is equivalent and harder to read in a table.

## Tested

Scripts in `docs/research/spec-2-trials/arrivals/`, Python 3.13.18 standard library (`random`, not numpy and not Ithax's stream scheme), seed 20261203.

`nspp.py`, JaamSim's example, 10,000 days by each method:

```
expected count, integral of rate: 540.0  in [8,12): 300.0  in [12,17): 240.0
inversion: 10000 days, mean count 540.24 +/- 0.45 (95%), variance 529.5, mean in [8,12) 299.96, any before 8 h: False
thinning: 10000 days, mean count 539.73 +/- 0.45 (95%), variance 528.9, mean in [8,12) 300.09, any before 8 h: False
```

Both intervals hold 540; the variances are within about 1.5 standard errors of the Poisson value 540 (standard error about 7.6).

`naive.py`, the same day with 0.5/h outside 8 h to 17 h, sampled by switching the exponential mean at each draw:

```
expected 547.5; naive switching mean 408.12 +/- 2.48 (95%)
```

The switching method loses about a quarter of the arrivals: the last gap drawn at 0.5/h before 8 h runs on, by about 2 h on average since the exponential has no memory, into the busy hours.

`hourly.py` computed the bike-share hourly means quoted above from `hour.csv`. Not tested: the proposal in Ithax's SimPy adapter or loader, numpy's generator, and Rossetti's 95.15 case.
