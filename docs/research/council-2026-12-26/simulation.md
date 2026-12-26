# Simulation (ASIM)

Commit 840411f. Every script below was run twice with identical output. Run each from `/tmp/council/simulation/` with `/home/user/Ithax/.venv/bin/python <ID>.py`.

## Verdict (4 lines)

The process engine's numbers held: an independent simulator agreed on 4,875 of 4,900 random models, and the mismatches I traced are consistent with ties at one instant.
The sentences built on those numbers do not hold: the headline praises changes that gain nothing or lose customers, and "cannot keep up" is wrong in both directions.
System dynamics can lose a short dose with no warning, although a control for wrong steps was added on 2026-12-25.
I rate nothing P0, but ASIM-5 fits the brief's literal P0 wording (a silent wrong answer); it is P1 here because it needs an input shorter than half a step.

## Findings

| id | severity | what a user sees | expected and actual | reproduction | NEW/TRACKED | root cause | fix | size |
|---|---|---|---|---|---|---|---|---|
| ASIM-1 | P1 | The comparison headline recommends a change that gains nothing, or that loses customers, and gives a cause that does not explain it. | (a) A second machine away from the bottleneck. Expected: no gain, since time in the system (480.51 s) and throughput (0.01667/s) are the same in both options. Actual: "Option second_cutter cuts the average wait at cut from 4.05 min to 0.122 min, because weld is the bottleneck". The wait at weld rose from 128 s to 363 s. (b) Waiting places cut from 10 to 1. Expected: the loss is stated. Actual: "Option one_seat cuts the average wait at till from 9.98 min to 0.999 min", while customers served fell from 5,226 to 3,816. | `ASIM-1.py` | NEW (#595 covers headlines that miss the point, not wrong praise) | `ui/src/results/report.ts:58` (wait comes first), `:108-159` (any cause of the earlier option is attached) | Lead with time in the system and throughput. Say "no gain overall" when neither differs. Name lost items when they rise. Attach a cause only when it names the same station. | M |
| ASIM-2 | P1 | After a run in which all work was finished, the headline says "s cannot keep up … the queue will keep growing". | (a) 20 orders, then none. Expected: no such claim, as 20 of 20 were done. Actual: the claim, beside "s is idle 92% of the time". (b) One 10 h job a day on an 8 h shift, finished in overtime. Expected: no such claim, as 60 of 60 were done with a wait of 0. Actual: the claim. | `ASIM-2.py` | NEW | `src/ithax/findings/rules.py:335-349` repeats the check made before a run (W201) and ignores the results. `src/ithax/model/validation/warnings.py:370` ignores `max_items` (documented for W201), and `:760` leaves overtime out. | After a run, require evidence from the run: a queue that grew, or fewer items out than in. Count overtime in the capacity. | M |
| ASIM-3 | P1 | A model that is truly overloaded gets a mean wait and the advice "Lengthen 'warmup' and run again", which makes the number worse each time. | Expected: "cannot keep up", since no mean wait exists. Actual: 30% rework at load 1.14 gives 4.9 h, 18.4 h and 51.8 h with a warm-up of 0, 100 and 400 h. Two machines without a buffer give 8.4 h, 31.9 h and 97.0 h. A pool unit kept while blocked gives 8.7 h, 32.0 h and 96.2 h. None gets the `unstable` finding. | `ASIM-3.py` | NEW. Spec 1 documents that W201 skips loops. #820 covers the blocked station's name, #810 only the full lock. | `src/ithax/model/validation/warnings.py:482` (no rate through a loop, no loss of capacity by blocking), `src/ithax/runs/warmup.py:42` (one hint for every drift) | When the queue still grows through the second half, say so and withdraw the mean. Give the warm-up hint only when the drift settles. Solve the rates through loops. | M |
| ASIM-4 | P1 | More than half the customers are lost and no finding says so. | Expected: a finding that names the loss (at least 50% for 4 erlang on 2 agents; 53.3% for M/M/1/3). Actual: 53.8% and 53.4% lost. The only finding is "agents is the bottleneck: busy 93% of the time, with an average wait of 1.62 min", and the same kind for the till. | `ASIM-4.py` | NEW (#819 covers only items still inside at the end) | `src/ithax/findings/rules.py`: no rule reads `reneged` or `discarded` | Add a finding for the lost share, placed before the bottleneck. Say that the mean wait covers only those who were served. | S |
| ASIM-5 | P1 | A short dose vanishes from a system dynamics model with no warning. | 400 a day from day 1.30 to 1.35, step 0.25 d. Expected: 20 in the body, or W212. Actual: final 0, highest dose rate 0, no warning. The same dose at day 1.00 gives 100 with W212. | `ASIM-5.py` | NEW (#839 is about the words) | `src/ithax/engines/system_dynamics/step_check.py:108`: neither the step nor its half touches the pulse, so both runs agree. Spec 5 line 145 says a run without W212 is close to one with a very short step. | At load, compare the `time` thresholds in expressions with the step, and warn when two lie closer than a step or off the grid. Correct the sentence in spec 5. | M |
| ASIM-6 | P2 | A model of one day that starts and ends empty is told to throw hours away. | Clinic open 8 h to 16 h. Expected: about 80 patients and no such advice. Actual: W210 with "Lengthen 'warmup'" at a warm-up of 0, 8 and 12 h. Following it to 12 h cuts the patients counted from 79 to 42.9. | `ASIM-6.py` | NEW as to the advice; #823 (whole days) is near | `src/ithax/runs/warmup.py:42`, `:124` | Skip the check for a run of one period or one that starts and ends empty. Compare whole periods otherwise. | S |
| ASIM-7 | P2 | The step that Ithax gives a new agent model moves the epidemic's peak by 7%, with no warning. | Rates 1 and 0.6 a day, 4,000 people. Expected: about 443.6 ± 1.4 (step 0.005 d). Actual at Ithax's step of 0.1 d: 474.4 ± 1.3, with 1,162 never infected against 1,244. The script repeats the engine's scheme with 4,000 replications; it is not the engine. The engine itself gave 473.7 ± 22 in one run. | `ASIM-7.py` | NEW | `src/ithax/model/validation/agent_steps.py:35` (limit of 0.1 for rate times step), `src/ithax/model/new_step.py:43` (picks a step at that limit) | Run stepped agents at half the step too, as system dynamics does, or give new models a step ten times shorter. | S |
| ASIM-8 | P3 | A final value in system dynamics is 41% too low with no warning. | 1000·e^−t at day 10, step 0.1 d. Expected: 0.04540, or W212. Actual: 0.02656. | `ASIM-8.py` | NEW as an effect of a documented choice (decision `2026-12-25-a-run-at-half-the-step`) | `src/ithax/engines/system_dynamics/step_check.py:39`, `:131` (1% of the measure's largest value) | Keep the tolerance. Show beside the final value how far it moved. | S |

## Attacks that failed

- **Independent simulator.** I wrote my own event simulator, which shares only the random streams. I compared all metrics at a relative tolerance of 1e-7 on 4,900 random models, two replications each. They combined failures (per unit, crew moves or stays, thresholds, preventive), shifts, pools, patience, three disciplines, blocking, discarding, batches, learning, warm-up and runs that stop in mid-shift. 25 models differed. I traced most of them, 21 in all, to the first event that differs, and each is consistent with a different order among events at one instant, or was an error of mine. I did not prove that Ithax's order at a tie is the one the spec means.
- **Pool order.** Some mismatches looked like a unit given to the wrong customer. The line for a pool is strictly first come, first served in the code, as spec 2 says.
- **Rescaling and reordering.** On 500 random models, changing minutes to hours changed nothing. Shuffling the blocks changed 8 models, consistent with the order of events at time 0.
- **Theory.** The M/M/1 wait was 270.6 ± 9.6 s against 270 s. The M/M/1/3 loss was 53.4% against 53.3%. Slowed units gave the expected throughput, within the interval or close to it, in 6 cases.
- **Read without finding a fault.** Intervals and paired differences, the selection of the best setting, the Pareto front and the chain runner. Feasibility by averages alone is tracked as #836.

## Workflow and design changes

1. Give every comparison one verdict line: time in the system, throughput and lost items together, before any station's wait (ASIM-1, ASIM-4).
2. Judge stability from the run and not from the check made before it, with three outcomes: steady, still settling, overloaded (ASIM-2, ASIM-3).
3. Tie the warm-up advice to that outcome and to the model's period (ASIM-3, ASIM-6).
4. Check every timed input against the step before a stepped run (ASIM-5).
5. Add a test per finding rule with a model where the sentence would be false, not only one where it is true (ASIM-1 to ASIM-4).

## Not checked

- Headlines were produced by the shipped `report.ts`, run outside the browser on real results. I took no screenshot.
- Four mismatches of the independent simulator were not traced.
- `store`, `assemble`, `speed`, `absenteeism`, `arrival_rate` and `shortest_queue` were tested only by rescaling and reordering, apart from `speed`.
- Chains, search and Pareto selection were read, and not tested against known answers.
- Agent networks, more than two compartments and the performance of long runs were not tested.
