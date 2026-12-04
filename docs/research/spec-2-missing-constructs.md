# Spec 2 research: leaving the queue, assembly, periodic stock policies and partial availability (D11)

## Question

Owner decision D11 (#293) puts four process constructs in Phase 2, each after research: leaving the queue (reneging and balking), assembly, periodic stock policies, and partial availability. For each: what is it, with a source? Which closed-form or published result can a benchmark check it against? Which block or setting would add it to spec 2's blocks (version 1.2, "Block reference")?

## Finding

Read on 2026-12-03.

**1. Leaving the queue.**

- **Definitions.** Reneging (abandonment): an item that has waited for its patience time leaves before service. Balking: an arriving item refuses to join. In Palm's model, M/M/n+M ("Erlang-A"), each arrival has an exponential patience time with mean 1/θ; its wait is W = min{V, τ}, where V is the offered wait and τ the patience (Mandelbaum and Zeltyn, section 3).
- **Check, reneging.** L(t), the number in system, is a birth-death process. The death rate is jμ for j ≤ n and nμ + (j − n)θ above n (their Figure 4). In steady state θ·E[Q] = λ·P{Ab}, and with Little's law, P{Ab} = θ·E[W] (their 4.4 to 4.6). With n = 1, P{Ab} also equals 1 − μ(1 − π0)/λ by flow conservation (derived here).
- **Check, balking.** M/M/1/K, K places in the system: p_k = ρ^k(1 − ρ)/(1 − ρ^(K+1)), and an arrival is refused with probability p_K (KTH EP2200 slides). With state-dependent joining probability b_n, the arrival rate in state n is λb_n, again a birth-death chain. For b_n = 1/(n + 1), n being the number in the system, the balance equations give a Poisson(λ/μ) distribution and P(balk) = e^−1 at λ = μ = 1; indexed by the number waiting instead, the same b gives 1/(1 + e) ≈ 0.268941 (both computed in the trial). This is derived here and not checked against a textbook page: the index of Gross, Shortle, Thompson and Harris lists balking, but the pages were not read.
- **Ithax today.** A threshold balk exists already: a server with `capacity` 1 and `queue_capacity` K − 1, fed by a source, is M/M/1/K (K counts the item in service; `queue_capacity` counts only the waiting places). Ithax has no patience and no probabilistic balk.

**2. Assembly.**

- **Definition.** An assembly (match, kitting) station takes a fixed number of parts from each of several input streams and makes one item. Harrison's "assembly-like queue" has K ≥ 2 renewal inputs and one server that needs one item from each stream per service (Harrison 1973).
- **Published result.** That queue is unstable: its waiting-time vector has no non-defective limit, "regardless of how well balanced the input and service processes may be" (Harrison 1973, abstract). So a benchmark cannot ask for a steady-state wait with independent random inputs. Real lines bound the buffers (kanban) or pace the inputs.
- **Check (conservation identity, derived here).** Assembly is instant and the parts buffers are unlimited. Input i delivers parts at rate λ_i, and q_i of them go into one item. Then the long-run output rate is min_i λ_i/q_i, and the parts of every other input pile up at rate λ_i − q_i·min_j(λ_j/q_j). With deterministic inputs this gives an exact count. With balanced Poisson inputs (q = 1, λ_A = λ_B), the parts left waiting equal |N_A(T) − N_B(T)|, whose mean grows like √(4λT/π) (normal approximation, derived here).
- **Ithax today.** `batch` groups items from one input only. No block has several input ports.

**3. Periodic stock policies.**

- **Definitions.** In an (R, S) policy, the stock is reviewed every R. Each review orders enough to bring the inventory position (on hand plus on order minus backorders) up to S. In an (R, s, S) policy, a review orders up to S only if the position is at or below s. The textbook reference for both is Silver, Pyke and Peterson (1998), ch. 7 (that book was not read).
- **Check.** The (R, S) note from CWI was read. Its net stock just before an order arrives is X(iR + L) = S − D[iR, iR + L] (3.1). Its fill rate is P2 = 1 − (E[(D(0, R+L] − S)+] − E[(D[0, L] − S)+]) / E[D(L0, R+L1)] (3.10), for constant or random lead times that do not cross. The note says Silver and Peterson's (1985) eq. 7.32 leaves out the second term. That error "considerably impacts the value of S", so a benchmark should use (3.10). With Poisson demand and a constant L, these terms are exact Poisson sums. Mean on-hand stock is E[(S − D(L + U))+], with U uniform on [0, R): this follows from (3.1) and is derived here, not quoted.
- **(R, s, S).** No closed form was found or checked. Exact values need a Markov chain over the position at reviews; Axsäter's *Inventory Control* covers periodic policies but was not read.
- **Ithax today.** `store` is a continuous-review (R, Q) policy with backorders: it reviews at every demand (D12), and its R is the reorder point, not a period.

**4. Partial availability.**

- **Definition.** A resource that is not just up or down: in some states it works at a fraction f of its speed, or with fewer units. Reliability calls these multi-state systems (Lisnianski and Levitin 2003; the book was not read). Factory Physics folds outages into an "effective process time" (Etman et al. 2011, section 2, citing Hopp and Spearman 2008, Table 8.2). The textbook form A = m_f/(m_f + m_r) and t_e = t_0/A was not read in the book; it is cited here only as commonly stated.
- **Check (renewal-reward, derived here).** A server always has work and resumes preempted work. It cycles through states with mean durations m_i and speed factors f_i. Its long-run throughput is μ·Σ m_i f_i / Σ m_i. With f in {0, 1} this is μ·A, the up/down case that the `failure` benchmark already checks. A non-saturated queue with a changing speed has no simple closed form; this was not checked.
- **Ithax today.** `failure` takes one whole unit out of service (one process per target; per-unit failures are D13, in M19). `schedule` already changes capacity over time. A slower speed does not exist.

## Sources

- Mandelbaum, A. and Zeltyn, S. (2005), "The Palm/Erlang-A Queue, with Applications to Call Centers", Technion, <https://aviman.technion.ac.il/files/References/Erlang_A.pdf>, sections 3 and 4.5–4.6, read 2026-12-03.
- Garnett, O., Mandelbaum, A. and Reiman, M. (2002), "Designing a Call Center with Impatient Customers", *M&SOM* 4(3), 208–227, <https://doi.org/10.1287/msom.4.3.208.7753> (search record only, not read), 2026-12-03.
- KTH EP2200 Queueing theory, lecture slides, M/M/1/K, <https://kth.se/social/files/56b61e80f276540578cb91b3/lmm-16.pdf> (formula as quoted by search; slides not opened), 2026-12-03.
- Gross, D., Shortle, J., Thompson, J. and Harris, C. (2008), *Fundamentals of Queueing Theory*, 4th ed., Wiley; index, <https://mason.gmu.edu/~jshortle/FQT4th_Index.pdf> (index only), 2026-12-03.
- Ancker, C. J. and Gafarian, A. V. (1963), "Some Queuing Problems with Balking and Reneging. I", *Operations Research* 11(1), 88–100, <https://pubsonline.informs.org/doi/10.1287/opre.11.1.88> (record only, not read), 2026-12-03.
- Harrison, J. M. (1973), "Assembly-like queues", *J. Appl. Prob.* 10(2), 354–367, <https://www.cambridge.org/core/journals/journal-of-applied-probability/article/assemblylike-queues/F8B1B2365D222B6A8DB8EE95D54F8D5E> (abstract), 2026-12-03.
- "Basics of Inventory Management: Part II, the (R,S)-model", CWI lecture note (no author on the pages read), <https://www.cwi.nl/documents/199631/BIM_RS-model.pdf>, pp. 1–10, eqs. 3.1–3.10, read 2026-12-03. Its companion (R, s, S) note, <https://www.cwi.nl/documents/199621/BIM_RsS-model.pdf>, was not read.
- Silver, E. A., Pyke, D. F. and Peterson, R. (1998), *Inventory Management and Production Planning and Scheduling*, 3rd ed., Wiley (not read; cited for definitions via the CWI note).
- Etman, L. F. P., Veeger, C. P. L., Lefeber, E., Adan, I. J. B. F. and Rooda, J. E. (2011), "Aggregate modeling of semiconductor equipment using effective process times", *Proc. 2011 Winter Simulation Conference*, from p. 1795, <https://iadan.win.tue.nl/1ck110/EPT-wintersim-2011.pdf>, sections 1–2, read 2026-12-03.
- Hopp, W. J. and Spearman, M. L. (2008), *Factory Physics*, 3rd ed., McGraw-Hill, ch. 8 (not read).
- Lisnianski, A. and Levitin, G. (2003), *Multi-state System Reliability*, World Scientific (not read).

## Decision

Proposed for milestone M19, for the owner to confirm. This does not change spec 2 now. Each item changes spec 2 and spec 1 only when it is built, in its own PR with a dated line.

- **Reneging.** Add an optional `patience` setting (a distribution) to `server` and `queue`. Each item draws its patience from the block's stream when it starts to wait. If it is still waiting when the patience runs out, it leaves. It is counted in `<block>.reneged`, and it goes to an optional `reneged` output port, or out of the model if that port is not connected. This is new; nothing like it exists. Benchmark: M/M/1+M with λ = 1, μ = 1, θ = 0.5, P{Ab} = 0.313035.
- **Balking.** Add an optional `join_probability` setting to `server` and `queue`: an array whose entry n is the probability that an arrival joins when n items are already at the block, in service and waiting (the system occupancy, as in the birth-death check above), with the last entry used for more. The index is the occupancy, not the number waiting: with the waiting count, the b_n = 1/(n + 1) benchmark below would give 1/(1 + e) ≈ 0.268941, not e^−1 (review of PR #305). The draw is one uniform number per arrival, as `branch` does it. A balked item goes to `<block>.balked`, with the same port rule as `reneged`. Threshold balking stays `queue_capacity`/`capacity`. Benchmarks: M/M/1/K with λ = 1, μ = 1.25, K = 5 places in the system, which is a server with `capacity` 1 and `queue_capacity` 4 (`queue_capacity` counts waiting places only), P_K = 0.088819; b_n = 1/(n + 1) with λ = μ = 1, P(balk) = e^−1.
- **Assembly.** Add a new block, `assemble`, with one input port per entry of `parts` (an object from port to quantity, each at least 1), one `out` port, and an optional per-input `capacity` that blocks upstream as `queue` does. When every input holds its quantity, one assembled item leaves; it is a batch holding the parts, so `unbatch` can split it. Its creation time is the earliest part's, as for `batch`. The block is new. Benchmark: deterministic inputs, A every 1 min (2 per item), B every 1.5 min (1 per item), 3,000 items in 6,000 min. Random inputs are only checked as "grows without bound" (Harrison).
- **Periodic stock.** Add an optional `policy` setting to `store`: `continuous` (the default, today's (R, Q) policy) or `periodic`. `periodic` takes `review_period` (a time quantity), `order_up_to` (S) and an optional `reorder_point` (s; without it the policy is (R, S)). Reviews happen at 0, R, 2R, …, using D12's position. Benchmark: Poisson demand 5 per day, R = 1 day, L = 2 days, S = 20, fill rate 0.958096 and mean on-hand stock 7.5594.
- **Partial availability.** Extend `failure` with an optional `speed` setting (a fraction in [0, 1), default 0, which is today's behaviour). During the "repair" time the unit then works at that speed instead of stopping, and the item in service keeps its remaining work at the new rate. Several states would need several `failure` blocks per target, which E125 forbids today, so build it together with D13's per-unit failures in M19. Benchmark: a saturated server, up 90 min at speed 1, degraded 20 min at 0.5, down 10 min, throughput 0.833333 per min of nominal rate.

Open questions:

- **Reversible:** whether balked and reneged items get ports or only counts; the setting names; whether an assembled item is a batch or a new item.
- **Blocking (spec):** whether `failure` may slow a unit, or whether a separate `degradation` block is wanted. This is filed only if the owner rejects the proposal above.

## Tested

Script: `docs/research/spec-2-trials/constructs/checks.py`; output in `output.txt` beside it. Python 3.13.18, standard library only. Each closed form is compared with a small independent simulation written in the script. Ithax was not run.

```
1a. M/M/1+M: P0=0.313035 E[Q]=0.626071 P(Ab)=theta*E[Q]/lam=0.313035 1-mu(1-P0)/lam=0.313035
    simulated P(Ab), 5 reps of 200000: mean 0.3139
1b. M/M/1/K: P_K=0.088819; simulated time fraction at K: 0.0871 (one replication)
1c. balking b_n=1/(n+1): p0..p3 equal Poisson(1) to 6 places; P(balk)=0.367879
1c. indexed by the number waiting instead: P(balk)=0.268941 (1/(1+e))
2a. assembly, deterministic: 3000 kits in 6000 min; run: 3000 kits, left {'A': 0, 'B': 1000}
2b. Poisson A, B rate 1: mean |NA-NB| 36.6 (T=1000, sqrt(4T/pi)=35.7); 110.5 (T=10000, 112.8)
3.  (R,S): P2 (3.10) = 0.958096; E[on hand] = 7.5594
    simulated 3 x 200000 days: fill 0.958, 0.958, 0.9584; on hand 7.545, 7.567, 7.555
4.  partial availability: rate 0.833333; simulated 3 x 1e6 min: 0.8345, 0.8322, 0.8334
```

Not tested:

- The Erlang-A A(x, y) formula (their 4.3) and n > 1.
- Any textbook balking model beyond the b_n case derived here.
- (R, s, S).
- Gamma-fitted (R, S) with random lead times.
- A non-saturated server with partial speed.
- Any of the proposed blocks in Ithax; they do not exist yet.

The simulations are single runs or a few replications without confidence intervals, so they show agreement, not a benchmark tolerance.
