# M37 research: a published formula and worked example for each calculator of machine parts and rolling

## Question

Guide rule 7 lets Ithax hold a calculator only when it cites its formula and reproduces a published
worked example, and #906 lets none start before its example is read at its source. Spec 7's own
examples (Shigley) came from third-party copies and wait for a purchased book. Which sources that
anyone may read answer "will this shaft, bolt or gear last?" and "what force does this cold pass need?"

## Finding

### The examples

Every source was read on 2026-12-25, at the address under "Sources".

| Calculator | Formula | Worked example | Known answer |
| --- | --- | --- | --- |
| `shaft_fatigue` | a straight line on log-log axes from the true fracture strength at 1 cycle to the shaft's fatigue limit, with Miner's rule; NASA RP-1123, equations 28 to 31 | "Application Example", pages 18 and 19: SAE 1045 steel, 3,000 N·m steady, bending of 2,000, 1,500 and 1,000 N·m over 100,000 cycles, factor of safety 2 | diameter 0.056 m; 0.054 m with the largest moment alone |
| `bolted_joint`, stiffness of the clamped parts | cones of 30° in series, NASA/TM-20250005284, equation F.27 | the same, Appendix C: a 3/8 in bolt through three flanges and a washer | 4,761,678 lb/in; load introduction factor 0.2958 |
| `bolted_joint`, loads | preload + n·φ·load, the same, Table J.2 | Table J.2: preload 3,000 lb, load 2,500 lb, bolt 1,557,000 lb/in | bolt 3,182.222 lb, joint 682.2219 lb |
| `bolted_joint`, preload from torque | torque / (nut factor · diameter), NASA 20080015659, equation 1 | the same: 400 ft-lb, 0.15, 7/8 in | 36,500 lb |
| `gear_strength`, bending | AGMA's form with the geometry factor J, IIT Madras, Machine Design II, lecture 9, equation 9.1 | problem 1: 18 and 36 teeth, module 2.5 mm, 1,720 rpm | 947 N and 962 N; 3.84 kW |
| `gear_strength`, contact | AGMA's form with the geometry factor I, the same, equations 9.9 and 9.11 | problem 2 | I 0.1071; 931 N |
| `gear_life` | Lundberg and Palmgren's law for gears, NASA RP-1152, equations 67 to 73 | section 5.1: two gears of 28 teeth, 149 kW at 10,000 rpm | 627 million cycles, 1,045 h, and 408 h at 99% |
| `cold_rolling`, force and power | the mean pressure of a slab with friction, IIT Bombay, ME 206, "Rolling", slides 20 to 23 | slides 24 to 26: 75 to 60 mm, 250 mm wide | 778.96 MPa, 18.74 MN, 7.36 MW a roll |
| `cold_rolling`, flattened roll | Hitchcock, Nascimento and others (2016), equations 2 and 3 | the same, Tables 1 to 3, from the loads printed there | radius 888.27 and 1,330.07 mm, contact 9.57 and 11.70 mm |
| `cold_rolling`, neutral point | Bland and Ford, the same, equations 7, 15 and 16 | IIT Guwahati, Plastic Working of Metallic Materials, lecture 23: 4 to 3.3 mm, friction 0.06 | 0.014286 rad |

`m37-trials/known_answers.py` works each out from its formula (`output-known_answers.txt`).

### Where the printed answers are rounded, or wrong

- **RP-1123** starts from a guess of 0.055 m and stops after one turn, at 0.056 m. The diameter that gives
  itself is 0.0557 m, which rounds to the same. For the largest moment alone its guess gives 0.0546 m and the
  diameter that gives itself is 0.05461 m, both printed as 0.054.
- **NASA 20080015659** prints 36,500 lb where its formula gives 36,571.
- **RP-1152** rounds as it goes: the length of involute it prints, 1.333 mm, is 1.235 mm from
  unrounded lengths, and the life 637 million cycles, 1.7% above its 627. Its problem is about a steel
  that lasts three times as long as AISI 9310, but the 627 million leave that factor out, so the example is
  reproduced with a material factor of 1.
- **Lecture 9, problem 2,** prints a power of 3.51 kW for 931 N at 4.051 m/s. The product is
  3.77 kW, so its load is the known answer and its power is not. The load follows from a contact strength of
  954 MPa, which it uses without deriving: its own formula, 2.8 times 340 less 69, gives 883 MPa, and the
  life factor of 0.9 it names is not applied. The strength is an input here, so the example gives 954.
- **ME 206** prints a flow stress of 778.96 MPa where its formula gives 782.15, so force and power
  differ by 0.4%. Its slide 22 puts the lever arm of the torque at half the length of contact for hot rolling
  and 0.4 of it for cold, but its cold example uses half; with 0.4 the power is 5.9 MW and not 7.36. The
  arm is therefore an input.

### Nothing here needs a root finder but the shaft's diameter

- **The flattened roll is a quadratic.** The force on a unit of width is a·L + b·L², with L the length of
  contact, and Hitchcock's radius gives L² = R·Δh + R·c·(a·L + b·L²). So (1 − R·c·b)·L² − R·c·a·L − R·Δh = 0,
  whose one root above 0 is the answer; when 1 − R·c·b is not above 0 there is none, and the strip is too
  thin for these rolls. This is spec 6's question about Hill's form, answered for the slab's.
- **The shaft's diameter** stands on both sides, since a steady torque lowers the fatigue limit by an
  amount that falls with the diameter. The factor of safety rises with the diameter. Below, the bracket is the
  diameter d0 at which the torque alone leaves no limit. From (4/3)^(1/6)·d0 up at least half of the limit is left,
  so above, the bracket is the larger of that and the diameter that suffices with half of the limit. Without
  torque d0 is 0 and equation 31 is a closed form.

### What was not found

No worked example with its answer was found for these, so none is built:

- **the inlet film of a roll bite and the ratio Λ.** Sutcliffe and Montmitonnet (2001) print the formula, the
  conditions and Λ from 0.22 to 1.76, but not the strip's entry speed. A half of the roll's speed, as the reduction
  asks, gives 0.20, so the range is not reproduced;
- **the force under strip tension**, and the gauge from the mill's stretch;
- **a stress concentration or a surface factor from a chart**: the user gives the product of the factors.

## Decision

- Five calculators in two domains: **machine parts** (`shaft_fatigue`, `bolted_joint`, `gear_strength`,
  `gear_life`) and **rolling** (`cold_rolling`).
- **Sources anyone may read**, in place of the Shigley copies: three NASA reports whose record says "public
  use permitted", open course notes of three universities, and an open journal. Inputs and answers are restated; no text or figure is copied (#312).
- **No table is typed in.** Factors that a standard tabulates, and strengths, are the user's to give.
- The readings are in `docs/decisions/2026-12-25-m37-calculators.md`.

## Tested

On 2026-12-25, Python 3.13, Linux: the trial above, with the standard library alone.

## Sources

- S. H. Loewenthal, Design of Power-Transmitting Shafts, NASA RP-1123 (1984),
  https://ntrs.nasa.gov/citations/19840018973
- J. K. Ramsey, Mechanics of Preloaded Bolt Tensile Loading With Focus on Load Introduction Factor,
  NASA/TM-20250005284 (corrected copy), https://ntrs.nasa.gov/citations/20250005284
- N. F. Knight and others, Simulating the Structural Response of a Preloaded Bolted Joint,
  https://ntrs.nasa.gov/citations/20080015659
- J. J. Coy, D. P. Townsend and E. V. Zaretsky, Gearing, NASA RP-1152 (1985),
  https://ntrs.nasa.gov/citations/19860005142
- K. Gopinath and M. M. Mayuram, Machine Design II, lecture 9, IIT Madras,
  https://archive.nptel.ac.in/content/storage2/courses/112106137/pdf/2_9.pdf
- R. Singh, ME 206, Rolling, IIT Bombay, https://www.me.iitb.ac.in/~ramesh/courses/ME206/Rolling.pdf
- H. L. F. Nascimento and others, "A study of the rolling load calculation models for flat cold rolling
  process", CILAMCE 2016, https://periodicos.unb.br/index.php/ripe/article/view/21052
- P. S. Robi, Plastic Working of Metallic Materials, lecture 23, IIT Guwahati, read in the copy at
  http://elearn.psgcas.ac.in/nptel/courses/video/112103279/lec23.pdf
- M. P. F. Sutcliffe and P. Montmitonnet, "Numerical modelling of lubricated foil rolling" (2001),
  https://minesparis-psl.hal.science/hal-00574224
