# M36 research: a published formula and worked example for each calculator of statistics, quality and money

## Question

Guide rule 7 lets Ithax hold a calculator only when it cites its formula and reproduces a published
worked example, and the M36 row asks for each example to be named before its calculator is built
(#905, #947). Which calculators answer the row's questions, what does each cite, and what does each
answer have to say that it does not show?

## Finding

### The examples

Every source below was read on 2026-12-25, at the address under "Sources".

| Calculator | Formula | Worked example | Known answer |
| --- | --- | --- | --- |
| `compare_groups`, each group its own spread | Welch's test, NIST/SEMATECH e-Handbook 7.3.1 | 7.3.1, minutes to assemble a device by an old and a new procedure, 11 and 9 times | means 36.0909 and 32.2222, t 2.2694, 15.5 degrees of freedom |
| `compare_groups`, one spread for all | one-way analysis of variance, 7.4.3.3 | 7.4.3.3, three temperatures, five resistors each | F 9.59, p 0.00325 |
| the same | the same | StRD analysis of variance, SiRstv | F 1.18046237440255 |
| its intervals, one spread | Tukey's method, 7.4.7.1 | 7.4.7.1, four groups of five (data in 7.4.3.6) | 0.29 to 4.47 for groups 2 and 1, and five more |
| its intervals, own spreads | Games–Howell | Newsom (2026), three groups of five | −0.0861 to 6.0861 (p .056), ±3.0903 (p 1.000), 1.3978 to 4.6022 (p .002) |
| `linear_regression` | least squares | StRD linear regression, Longley | B0 −3482258.63459582, its standard deviation 890420.383607373, R² 0.995479004577296, F 330.285339234588 |
| `individuals_chart` | mean ± 3 · mean moving range / 1.128, 6.3.2.2 | 6.3.2.2, the flow rate of ten batches | limits 45.8159 and 55.8041, in control |
| `defects_chart` (c chart) | mean ± 3 √mean, 6.3.3.1 | 6.3.3.1, defects on 25 wafers | mean 16, limits 4 and 28 |
| `defectives_chart` (p chart) | share ± 3 √(p(1 − p)/n), 6.3.3.2 | 6.3.3.2, 30 wafers of 50 chips | centre .2313, limits .0524 and .4102 (printed on the chart) |
| `decision_tree` | folding back: the expected value at a chance, the best branch at a decision | Trick (1998), sections 1.2.1 and 1.2.2, the ABC company | 12.85 without a market study, 12.96 with it |
| `loan` | the level payment, P·i / (1 − (1 + i)^−n) | CFPB, sample Loan Estimate H-24(B): 162,000 over 30 years at 3.875% | 761.78 a month; 15,773 of it paid off in 5 years |
| `investment`, net present value | flow / (1 + i)^t, OMB Circular A-94, Appendix B | the same, ten years at 7% | 36.01 |
| `investment`, payback | the least whole number of years after which what came in covers what went out, simple and discounted, NIST Handbook 135 (2020), equation 6-11 | Table 6-3: 27,000 now, savings of 4,820, 4,760, 4,700, 4,700, 4,700, 4,760, 4,820 a year, 3% | year 6 simple, year 7 discounted |
| `investment`, rate of return | the rate at which the net present value is 0, A-94, Appendix A | Microsoft's documentation of `IRR`: −70,000, then 12,000, 15,000, 18,000, 21,000 and 26,000 | 8.7% after five years, −2.1% after four |

`m36-trials/known_answers.py` works each out from its formula, without statsmodels; all agree with
what is printed, to its last digit (`output-known_answers.txt`). The market study comes to 12.955,
which the notes print as 12.96. A-94's flows start at the end of year 1, so the first flow, now, is 0.

Two things rest on a formula and not on a published example of their own. **Welch's test for three or
more groups** (Welch 1951): the examples read are of two groups, so the test compares it with a
separate transcription of the formula. **Samples of unlike size on a p chart**: the handbook's
example has 50 chips in each, and its centre, all defectives over all pieces, and its limits, which
hold each sample's n, take unlike sizes as they stand.

Newsom's handout prints the means and standard errors and not the data. The errors give the
variances, 4, 1 and 0.5, and the test uses five numbers of its own for each.

### What was not used

- **OpenStax, Principles of Finance.** Its investment example fits, but the book is CC BY-NC-SA and
  asks not to be used in AI products without permission. OMB's circular is a US government work.
- **An X̄ and s chart, and an X̄ and R chart.** Handbook 6.3.2.1 gives the formulas and no worked
  example, so neither is built until one is found.

### statsmodels

- statsmodels 0.15.0, BSD-3-Clause, resolves beside the locked numpy, scipy and pandas on Python
  3.13. It adds 45 MB, and `patsy`, `formulaic` and `interface-meta`, 2.6 MB together.
- **Longley comes out right either way**, to ten digits or more. Its columns as given have a
  condition number of 4.9e9, and 110 once each is centred and scaled. Ithax does that before the fit
  and turns the coefficients back, because a column that is large beside its own variation (a time
  stamp, a year) can cost a fit all its digits. A test holds that a factor moved by 10⁹ keeps its slope.
- Its import takes seconds the first time, so it runs in the calculators' child process, as scipy's
  fit does, and is never imported by the service.

## Decision

- Eight calculators in three domains: **statistics** (`compare_groups`, `linear_regression`),
  **quality** (`individuals_chart`, `defects_chart`, `defectives_chart`) and **money**
  (`decision_tree`, `loan`, `investment`).
- **An answer says what it does not show**, as `not_shown`: sentences beside the values, some fixed
  and some from the data (few points, factors that move together, a difference too small to see).
- **No difference found is not "no".** `compare_groups` says "no" only when the user has said how
  small a difference does not matter and every interval lies within it. Otherwise it says "not
  enough data".
- The readings are in `docs/decisions/2026-12-25-m36-calculators.md`.

## Tested

On 2026-12-25, Python 3.13.18, Linux: statsmodels 0.15.0, numpy 2.5.5, scipy 1.18.1, pandas 3.1.2.
statsmodels gave the answers of the first four rows; the rest were worked out by the trial alone.

Not tested: statsmodels on Windows.

## Sources

- NIST/SEMATECH e-Handbook of Statistical Methods, https://www.itl.nist.gov/div898/handbook/:
  `prc/section3/prc31.htm`, `prc/section4/prc433.htm`, `prc436.htm`, `prc471.htm`, `pmc/section3/pmc32.htm`, `pmc322.htm`,
  `pmc331.htm`, `pmc332.htm` and the chart `pmc/section3/gifs/pchart.gif`.
- NIST Statistical Reference Datasets, https://www.itl.nist.gov/div898/strd/:
  `lls/data/LINKS/DATA/Longley.dat` and `anova/SiRstv.dat`.
- M. A. Trick, "Decision Trees", Carnegie Mellon University, 1998,
  https://mat.tepper.cmu.edu/classes/QUANT/NOTES/chap9/node4.html (its numbers are in images).
- Consumer Financial Protection Bureau, sample form H-24(B), 7 February 2014,
  https://files.consumerfinance.gov/f/201403_cfpb_loan-estimate_fixed-rate-loan-sample-H24B.pdf
- Office of Management and Budget, Circular A-94 (1992), Appendices A and B,
  https://www.whitehouse.gov/wp-content/uploads/legacy_drupal_files/omb/circulars/A94/a094.pdf
- B. L. Welch, "On the comparison of several mean values: an alternative approach", Biometrika 38 (1951).
- J. T. Newsom, "Post Hoc Test Example", Portland State University, winter 2026,
  https://web.pdx.edu/~newsomj/uvclass/ho_posthoc%20example.pdf
- J. Kneifel and D. Webb, Life Cycle Costing Manual, NIST Handbook 135 (2020), section 6.4,
  https://doi.org/10.6028/NIST.HB.135-2020
- Microsoft, "IRR function",
  https://support.microsoft.com/en-us/office/irr-function-64925eaa-9988-495b-b290-3ad0c163c1bc
