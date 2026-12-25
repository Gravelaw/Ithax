# M24 research: a published formula and worked example for each calculator

## Question

Guide rule 7 lets Ithax hold a calculator only when it cites its formula and reproduces a
published worked example, and the guide's M24 row asks for both, with the edition, before the
calculator is accepted (#778). The newsvendor, (r, Q), safety stock and lot sizing had no
verified example (#630). stockpyl also gives a `SyntaxWarning` on Python 3.13, which the tests
treat as an error. What does each calculator cite, and how is stockpyl installed and called?

## Finding

### The examples

| Calculator | Formula | Worked example | Known answer | What was read |
| --- | --- | --- | --- | --- |
| NIOSH lifting equation | Applications Manual (1994, revised 2021), section 1.3 | Example 1, section 3.2.1 | 16.3, 14.5, 35.1 and 24.6 lb, within 2% | the manual (`spec-5-people-methods.md`) |
| SPAR-H | NUREG/CR-6883 (2005), section 2.5 | Examples 1 and 2, section 2.5.1 | 0.8016 and 6.40E-5 | the report (same note) |
| Life data | maximum likelihood with right censoring | NIST/SEMATECH e-Handbook 8.4.1.3 | η 606.5280, β 1.7208 | the page (`spec-5-reliability.md`) |
| Block diagram | NIST 8.1.8.2 to 8.1.8.4; Rausand ch. 4 | inputs chosen in spec 5 | 0.8208, 0.9720; availability 0.8, 0.96 | the pages (same note) |
| MTTF of redundant units | Rausand ch. 4, slides 29 and 33 | Example 4.9 | 1500 h | the slides (same note) |
| Fault tree | Lundteigen and Rausand ch. 5 | its cut sets; probabilities chosen in spec 5 | 0.027005725 | the slides (same note) |
| Economic order quantity | Snyder and Shen, equations 3.4 and 3.5 | Example 3.1 | Q 304.05, cost 68.41 | stockpyl's documentation |
| Newsvendor, normal demand | equations 4.30 and 4.37 | Example 4.3 | order up to 56.60, cost 2.00 | stockpyl's documentation |
| (r, Q), expected-inventory-level approximation | equations 5.16 to 5.18, algorithm 5.1 | Example 5.2 | r 213.97, Q 318.59, cost 95.45 | stockpyl's documentation |
| Lot sizing, Wagner–Whitin | equation 3.39 | Example 3.9 | order 210 and 150 in periods 1 and 3, cost 1380 | stockpyl's documentation |
| Guaranteed-service safety stock on a tree | section 6.3; Graves and Willems (2000) | Example 6.5 | service times 0, 0, 0, 1; cost 8.2779 | stockpyl's documentation |
| Safety stock for a service level | R = E[D] + z·σ[D], P(D < R) = α | MIT 15.760B, (R, Q) example: weekly demand N(400, 80), two weeks, 95% | R printed 986 | the lecture's PDF |

"Snyder and Shen" is L. V. Snyder and Z.-J. M. Shen, "Fundamentals of Supply Chain Theory",
2nd edition, Wiley, 2019. **The book's own pages were not read.** The examples' inputs, results
and equation numbers come from stockpyl's documentation, which says its equations, sections and
examples are that edition's; Snyder writes both. So that the check is not stockpyl against
itself, each answer was also worked out from the formula without stockpyl
(`m24-trials/inventory_formulas.py`): by closed form, by enumerating every plan (lot sizing,
guaranteed service), or by one root found by SciPy ((r, Q)). All agree with stockpyl to at least
seven significant figures. The calculators' tests keep such a check.

**The lot-sizing example of the guide's row is replaced.** The 12-period example (501.20) still
has no published source; Example 3.9 has one, so the calculator cites that.

**The lecture rounds.** MIT's 986 uses z = 1.65, which gives 986.68, printed as 986. With
z = 1.6449 the answer is 986.09 and the safety stock 186.09. The test allows one unit, and says
so beside the number.

### stockpyl

- **The warnings are harmless and come from its docstrings**: `invalid escape sequence '\l'` and
  the like in `eoq`, `newsvendor`, `loss_functions` and `wagner_whitin`, given when Python
  compiles the module (once, then cached). They change no value. An error only under
  `-W error`.
- **It declares its documentation tools as requirements**: `build`, `sphinx==4.5.0`,
  `sphinx-rtd-theme`, `sphinx-toolbox`, `setuptools`, `matplotlib`, `tabulate`, `jsonpickle`,
  `tqdm`. A plain install brings some 50 packages, and one of them (`sphinx-jinja2-compat`)
  runs at every start of Python through a `.pth` file. The modules the calculators use import
  only `numpy`, `scipy` and `networkx`. The trial needs `jsonpickle` too, because it reads
  Example 6.5's tree from `stockpyl.instances`, which no calculator imports.
- **Two loops need a bound.** `r_q_eil_approximation` iterates until two values stop moving,
  with no limit, and the tree's dynamic programme grows with the square of the longest
  replenishment time.
- Licence: MIT (`stockpyl-1.0.2.dist-info/LICENSE`).

## Decision

- Each calculator cites the source of the table above, with its edition. A citation shown to a
  user names the book's example, and this note says how it was checked.
- stockpyl is installed without the packages its calculators never import, by
  `[tool.uv] override-dependencies`, as matplotlib already is (`2026-12-05-pymoo-dependency.md`).
- Every calculator that calls a library that iterates, or whose work grows faster than its
  input, runs in `ithax.model.bounded_child.run_child`, limited to 20 seconds and 1 GiB. stockpyl
  is then never imported in the service, and the child silences its `SyntaxWarning` around the
  import alone.
- Safety stock for a service level has no stockpyl function. It is a closed form, so the
  calculator uses SciPy's normal quantile and cites the lecture.
- (r, Q) is the expected-inventory-level approximation, which stockpyl's documentation calls
  one of the oldest and most widely known. The answer
  says that it is an approximation.

## Tested

On 2026-12-25, Python 3.13.18, Linux: stockpyl 1.0.2, numpy 2.5.5, scipy 1.18.1, networkx 3.7.
`m24-trials/inventory_formulas.py` gave `output-inventory_formulas.txt`. The life-data, block
diagram and fault tree answers are those of `spec-5-reliability.md`, not run again here.

Not tested: stockpyl on Windows or Python 3.14; its functions other than the six above.

## Sources

- stockpyl documentation, https://stockpyl.readthedocs.io/en/latest/api/seio/newsvendor.html (read
  2026-12-25), and the docstrings of stockpyl 1.0.2.
- J. Gallien, "(R,Q) Parameters", 15.760B Introduction to Operations Management, spring 2004, MIT
  OpenCourseWare, lecture 6, inventory example (PDF read 2026-12-25):
  https://www.ocw.mit.edu/courses/15-760b-introduction-to-operations-management-spring-2004/6d87c4feb476f9109fdf14e69fa9ed74_lec6_inv_ex.pdf
- `docs/research/spec-5-people-methods.md`, `docs/research/spec-5-reliability.md`,
  `docs/research/supply-chain-planning.md`.
