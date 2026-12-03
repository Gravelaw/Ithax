# Spec 2 research: a transparent rule for choosing a ranking-and-selection method (D1)

## Question

Issue #295, owner decision D1 (`docs/DECISIONS.md`: "Phase 2, early, with fresh-random-number confirmation (AKS-133); the method is chosen by a transparent rule from the problem's features"; settling of 2026-11-07, item 7). Which ranking-and-selection (R&S) procedures should M18 consider, what does each guarantee and assume, and which rule, using only facts the product already knows, picks one? Each procedure needs a source and a published worked example a benchmark can reproduce.

Already found: `spec-2-simulation-based-optimization.md` (procedure table, Boesel–Nelson–Kim clean-up, KN with CRN plus Batur–Kim recorded as the Phase 2 candidate) and `spec-2-simulation-optimization-literature.md` (Amaran et al. choose by problem features: PCS procedure with δ, OCBA with a budget only, top-three otherwise). M13 built fresh streams: confirmation replications are numbered from `search.replications`, with common random numbers (CRN) across confirmed candidates (`m13-confirmation-streams.md`).

## Finding

Read on 2026-12-03. "PCS" is the probability of correct selection; the indifference-zone (IZ) guarantee is P{select best} ≥ 1 − α whenever the best mean beats the second by at least δ (Kim and Nelson 2006, section 2.2). Unless stated, the data are i.i.d. normal within a system; replication averages make this close (Kim and Nelson 2006, 3.3; Goldsman, Kim and Nelson 2005, 5.3).

| Procedure | Guarantee | Variances | CRN | Sampling | User gives |
|---|---|---|---|---|---|
| Bechhofer (1954), single stage | IZ PCS | known, equal | no | one stage, n = ⌈2h²σ²/δ²⌉ | δ, 1 − α, σ |
| Gupta (1956, 1965) subset selection | P{best ∈ subset} ≥ 1 − α; subset size random | common (Gupta); unequal in Nelson et al. 2001 | no | one stage, uses data in hand | 1 − α |
| Rinott (1978) | IZ PCS | unknown, unequal | no (systems independent) | two stage: n₀, then Nᵢ = max{n₀, ⌈(hSᵢ/δ)²⌉} | n₀, δ, 1 − α |
| Nelson and Matejcik (1995), "NM" | IZ PCS | unknown; assumes sphericity of the covariance | yes, required | two stage, pooled variance S² | n₀, δ, 1 − α |
| NSGS, Nelson, Swann, Goldsman, Song (2001) | IZ PCS overall, α split between screen and Rinott stage | unknown, unequal | no | subset screen after stage 1, then Rinott with h(n₀, k, 1 − α/2) on survivors | n₀, δ, 1 − α |
| KN, Kim and Nelson (2001) | IZ PCS | unknown, unequal | yes (uses paired differences S²ᵢₗ) | fully sequential, one replication per survivor per step, elimination at any step | n₀, δ, 1 − α |
| Batur and Kim (2005; 2010), feasibility | P{correct feasibility decision} ≥ 1 − α within tolerances εℓ; not a best-system selection | unknown; multivariate normal per system | no ("Yᵢⱼ and Yᵥⱼ are independent … no common random numbers", 2005, section 2) | sequential, Bonferroni over constraints, aggregated-observation screening | q, ε per constraint, 1 − α |
| OCBA, Chen, Lin, Yücesan, Chick (2000) | none: maximizes an approximate posterior PCS for a fixed budget T | estimated by sample variances | assumed independent | sequential allocation, Nᵢ/Nⱼ = (σᵢ/δ_b,ᵢ)²/(σⱼ/δ_b,ⱼ)², N_b = σ_b √(Σ Nᵢ²/σᵢ²) | T, n₀, increment Δ |
| Bechhofer, Kiefer, Sobel (1968), BKS | IZ PCS on the odds ratio θ* for Bernoulli (or multinomial) success | not a means problem | vector observations | sequential, stop when Σ(1/θ*)^(Y[t]−Y[i]) ≤ (1 − P*)/P* | θ*, P* |

Notes on fit:

- **Size of k.** Kim and Nelson (2003, 3.5): Bechhofer-like IZ procedures "were developed for relatively small numbers of alternatives, say no more than 20" and are inefficient beyond, because they protect against the slippage configuration; KN "has been shown to work well for up to k = 500 systems"; NSGS "can handle a relatively large number of systems because the first-stage screening is pretty tight".
- **CRN.** Only NM and KN use CRN with a guarantee. Ithax's confirmation draws CRN across candidates (M13), so Rinott, NSGS, OCBA and Batur–Kim would either need independent streams per candidate (a change to spec 1 stream keys for the confirmation stage) or run without their stated assumption.
- **Sequential versus two stage.** KN needs "simulation of all systems simultaneously and a lot of switching among them" (Kim and Nelson 2006, section 4); Rinott's Nᵢ depends only on system i, so it "is easy to parallelize" (Nelson 2022). The process runner already runs replications in batches across workers; KN would run in rounds.
- **No guarantee without δ.** Branke, Chick and Schmidt (2007), via Hong and Nelson (2009): no procedure dominates; Bayesian allocations often need fewer samples but give no PCS guarantee. Chen, He and Yücesan (2003) found OCBA's empirical PCS (99.2% in their experiment 2) above the static optimum computed with known parameters (97.2%), so an empirical PCS, not a guarantee, is what a budget mode can report.
- **Selection bias.** Boesel, Nelson and Kim (2003) clean-up after a search keeps the guarantee for "the best system encountered"; the M13 fresh streams give the independent second sample their procedure needs.

Published worked examples a benchmark can reproduce:

1. **Rinott constant.** Goldsman's slides (airline reservation example): "Rinott table with t = 4 and P* = 0.90 gives h = 2.720", n₀ = 20, δ* = 3000; sᵢ = 29157.3, 24289.9, 25319.5, 20810.8 and Nᵢ = 699, 485, 527, 356.
2. **Bechhofer n.** Same slides: t = 4, δ/σ = 0.2, P* = 0.99 gives n = 361; δ/σ = 0.6, P* = 0.95 gives n = 24.
3. **KN and NSGS on a model with known means.** Kim and Nelson (2003; 2006, "Application"): Koenig and Law's (1985) five (s, S) policies, (s, S) = (20, 40), (20, 80), (40, 60), (40, 100), (60, 100), analytic expected monthly cost over 30 months 114.176, 112.742, 130.550, 130.699, 147.382; δ = 1, n₀ = 10, 1 − α = 0.95. Both chose policy 2. NSGS took 588 outputs, KN 232 (KN eliminated policies 4 and 5 at stage 1, 3 at 16 and 1 at 98 observations). Run counts are random, so a benchmark checks the choice and the known means, not the counts.
4. **OCBA.** Chen, He and Yücesan (2003): experiment 1 (N(0, 0²), N(0.4, 1.5²), N(0.4, 3²), T = 100): optimal N₂ = 38, N₃ = 62, PCS 81.1%; experiment 2 (N(0, 0²), N(i − 1, 9²) for i = 2..5, T = 600): optimal 348, 134, 72, 46, PCS 97.2%. Empirical PCS of OCBA: 88.6% and 99.2% (10⁶ macroreplications, n₀ = 10, Δ = 20).
5. **BKS.** Goldsman's slides give a worked t = 3, (θ*, P*) = (2, 0.75) sequence. Not read in full here.

## Sources

All read 2026-12-03.

- S.-H. Kim and B. L. Nelson, "Selecting the best system", ch. 17 in *Handbooks in OR & MS* vol. 13, *Simulation*, Elsevier, 2006, pp. 501–534, DOI 10.1016/S0927-0507(06)13017-0; preprint https://users.iems.northwestern.edu/~nelsonb/Publications/17KimNelson.pdf (sections 2.2, 3.2, 3.3, 3.5, 4, "Application", Tables 1–2).
- S.-H. Kim and B. L. Nelson, "Selecting the best system: theory and methods", Proc. 2003 WSC, pp. 101–112, https://www.informs-sim.org/wsc03papers/013.pdf (3.5, 4.1 NSGS, 4.2 KN, 5).
- D. Goldsman, S.-H. Kim and B. L. Nelson, "Statistical selection of the best system", Proc. 2005 WSC, https://www.informs-sim.org/wsc05papers/018.pdf (4.1 Gupta, 4.2 Bechhofer, 5.1–5.3 Rinott, KN, NM).
- D. Goldsman (with B. L. Nelson), "Selecting the best simulated system", slides, 2003, https://www2.isye.gatech.edu/~sman/courses/Mexico2010/Module11-RS_NormBernMulti_slides.pdf (Bechhofer, Rinott and BKS examples).
- B. L. Nelson, "Let's do ranking & selection", Proc. 2022 WSC, https://informs-sim.org/wsc22papers/016.pdf (Rinott parallel; h estimated by simulation with a 99% upper bound; KN with CRN in `Procedures.R`).
- C.-H. Chen, D. He and E. Yücesan, "Better-than-optimal simulation run allocation?", Proc. 2003 WSC, https://informs-sim.org/wsc03papers/060.pdf (OCBA equations (2)–(3), experiments 1–3).
- D. Batur and S.-H. Kim, "Procedures for feasibility detection in the presence of multiple constraints", Proc. 2005 WSC, pp. 692–698, https://informs-sim.org/wsc05papers/078.pdf (section 2 assumptions); journal version ACM TOMACS 20(3), 2010, DOI 10.1145/1842713.1842716 (abstract via Crossref).
- R. R. Wilcox, "A table for Rinott's selection procedure", *J. Quality Technology* 16(2), 1984, pp. 97–100, DOI 10.1080/00224065.1984.11978896 (Crossref record only; the table itself was not read).
- Cited through the sources above, not read: Rinott (1978); Bechhofer (1954); Gupta (1956, 1965); Bechhofer, Kiefer and Sobel, *Sequential Identification and Ranking Procedures* (1968); Nelson and Matejcik (1995); Nelson, Swann, Goldsman and Song (2001); Kim and Nelson (2001); Chen, Lin, Yücesan and Chick (2000); Koenig and Law (1985); Boesel, Nelson and Kim (2003); Branke, Chick and Schmidt (2007). Full citations are in `spec-2-simulation-based-optimization.md`.

## Decision

Proposed for M18 (owner to confirm). This note does not change spec 2 now; M18 changes it in its own PR with a dated line.

The rule reads four facts the experiment already has or would gain: whether the user gave δ (a new `search` setting) and a confidence 1 − α (the experiment's `confidence`), whether the confirmation uses CRN (yes since M13), the number of confirmed candidates k, and whether the search has constraints. It is evaluated top to bottom; the first matching row wins, and the result names the row.

| # | δ given | CRN | k | Constraints | Method | Result states |
|---|---|---|---|---|---|---|
| 1 | no | any | any | any | top-three confirmation (today's), plus OCBA allocation of the confirmation budget | "no correct-selection guarantee" |
| 2 | yes | yes | 2 to 500 | no | KN with CRN | PCS ≥ 1 − α within δ |
| 3 | yes | no | 2 to 20 | no | Rinott | PCS ≥ 1 − α within δ |
| 4 | yes | no | over 20 | no | NSGS | PCS ≥ 1 − α within δ |
| 5 | yes | any | over 500 | any | row 1 | outside the tested range of KN |
| 6 | yes | any | any | yes | Batur–Kim feasibility on independent streams, then rows 2 to 4 on the feasible set | feasibility and PCS, each at 1 − α/2 (Bonferroni; a reading to confirm) |

- Subset selection (Gupta, NSGS screen) is used inside NSGS and the Boesel–Nelson–Kim clean-up, not as a user choice. BKS is not used: Ithax objectives are means; it returns if an objective is a probability of success.
- The rule is a table in the spec and code, not a learned "vote"; item 7's vote is not needed (as the literature note argued).
- Open, blocking for row 6: Batur and Kim assume no CRN. Options: (a) feasibility runs on independent streams keyed per candidate; (b) skip the guarantee for constrained searches (row 1). Recommended: (a), to be filed with `owner-question` before M18.

## Tested

Script `docs/research/spec-2-trials/ranking/rs_constants.py` (scipy 1.18.1, numpy 2.5.4, from the repository's `.venv`; 115 s), output beside it. Rinott's h solves ∫ [∫ Φ(h / √(ν(1/x + 1/y))) f_ν(x) dx]^(k−1) f_ν(y) dy = P*, f_ν the χ² density, ν = n₀ − 1; Bechhofer's h is the equicoordinate quantile with correlation 1/2. Output:

```
Rinott h(k=4, n0=20, P*=0.90) = 2.7201 (published 2.720)
Rinott h(k=10, n0=20, P*=0.95) = 3.8753 (no published value read)
Rinott airline N_i = [699, 486, 527, 357] (published 699 485 527 356)
Bechhofer k=4 P*=0.99 delta/sigma=0.2: h=2.6849 n=361 (published 361)
Bechhofer k=4 P*=0.95 delta/sigma=0.6: h=2.0621 n=24 (published 24)
KN k=5 n0=10 1-alpha=0.95: eta=0.6350 h^2=11.4294
OCBA paper exp. 1 TOA: [38, 62] P(CS)=0.8104 (published N2=38 N3=62, 81.1%)
OCBA paper exp. 2 TOA: [348, 134, 72, 46] P(CS)=0.9724 (published 348 134 72 46, 97.2%)
OCBA rule (2) exp. 2 with true means/variances, N1=0: [421.5 105.4  46.8  26.3]
```

- Rinott h, both Bechhofer sample sizes and both optimal OCBA-paper allocations match the published values.
- Two airline Nᵢ differ by one: (2.720 · 24289.9 / 3000)² = 485.006 and 356.019, so the ceiling gives 486 and 357. The slides print sᵢ to 0.1 and h to three places; a benchmark should take the formula with a tolerance of one replication.
- Rinott h for k = 10, n₀ = 20, P* = 0.95 is computed (3.8753) but not compared: Wilcox's table was not read. M18 should check it against Wilcox (1984) or Bechhofer, Santner and Goldsman (1995) before using it.
- Not tested: KN, NSGS and Batur–Kim as procedures (no implementation; the Koenig–Law (s, S) model was not built), OCBA's sequential allocation or its empirical PCS, BKS, and any run of the Ithax engine.
