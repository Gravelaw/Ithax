# Spec 7 research: machine elements, design standards and PyRolL

## Question

Spec 7's research item "Machine elements" asks which design standards may be referenced freely, and which open implementations could be reused. Which standards are paywalled, may Ithax implement a formula from a paid standard, which open libraries exist (with licences read), what published worked example tests each calculator, and does PyRolL, an open rolling simulation library, carry the rolling-mill reference case?

## Finding

Read on 2026-12-03.

### 1. Design standards

| Standard | Subject | Access | What iso.org or the publisher shows |
| --- | --- | --- | --- |
| ISO 6336-1:2019 (and parts 2, 3, 5, 6) | Spur and helical gear load capacity | Sold by ISO and national bodies | Edition 3, 2019-11, confirmed 2025. States its validation range (pressure angle 15° to 25°, helix angle up to 30°, transverse contact ratio 1.0 to 2.5) and that it "is not intended for use by the general engineering public" |
| ISO 281:2007 | Rolling bearing dynamic load ratings and rating life | Sold | Edition 2, 51 pages, confirmed 2021, stage 90.92 "to be revised", "expected to be replaced by ISO/DIS 281 within the coming months" |
| DIN 743 parts 1-4 | Shaft and axle load capacity | Sold (DIN Media) | Not read |
| VDI 2230 Part 1 | Bolted joints | Sold (DIN Media for VDI) | Not read |
| EN 13906-1 | Helical compression springs | Sold | Not read |
| ANSI/AGMA 2001-D04 and 2101-D04 | Gear rating, US and metric | Sold (AGMA) | Not read; Shigley's 8th ed. quotes it on the dynamic factor |
| NASA-STD-5020 | Threaded fastening systems | Public (US government) | Not read; a candidate free source for bolted joints |
| NASA RP-1152 "Gearing" (1985) | Gear design | Public (NTRS id 19860005142) | Found on NTRS, not read |
| NASA/TP-2013-215305 | Rolling bearing life prediction (Zaretsky) | Public (NTRS id 20130011515) | Found on NTRS, not read |

**None of the ISO, DIN, VDI, EN or AGMA texts may be referenced freely in the sense of copying.** What the rights holders say:

- **DIN** (licenses DIN and ISO standards in Germany): its FAQ says you may "reference the existence and content of standards using your own wording" but must not "copy text, tables, or images verbatim". Its software conditions cover putting standards into software "to give users of the software read-access" and charge 4 % of the sale price per named user per standard. That licence is for embedding the text, not for implementing a method.
- **ISO**: the store's terms (updated 2026-05-29) license, not sell, each edition; "digital, automated, or AI-related uses" are restricted and may need further licences under the End Customer Licence Agreement. No ISO policy on implementing a method in software was found.

**May Ithax implement a formula from a paid standard?** Generally, a formula or method is not protected by copyright, while the standard's text, tables, figures and examples are. A calculator that implements a method in its own code, with its own wording and without the standard's tables, is the common practice of commercial gear and bearing software. But three points need a lawyer before the first public release, in line with spec 1's licence rule:

1. **Tables are the hard part.** ISO 6336 and ISO 281 depend on tabulated factors (for example the bm and fc factors of ISO 281, material and quality tables of ISO 6336). Re-typing those tables into an AGPL program may copy protected expression. National law differs (EU database right).
2. **The licence terms bind the buyer.** Whoever buys the standard to write the code accepts ISO's licence; whether its "automated use" restriction reaches implementation is unclear.
3. **Naming.** Claiming "ISO 6336 compliant" without testing against the standard's own examples (ISO/TR 6336-30) invites liability; spec 7's rule 2 already asks for a benchmark.

The low-risk path is the textbook form: Lundberg-Palmgren L10 = (C/P)^p is in the 1949 paper and in every textbook; Shigley's chapters give Lewis, AGMA-style, frustum stiffness, Goodman and spring formulas with worked examples. The calculator implements those and cites the standard as the design basis the user holds.

### 2. Open implementations

| Library | Version | Licence (how read) | Upkeep | Scope | Fit |
| --- | --- | --- | --- | --- | --- |
| python-gearbox (efirvida) | Git `master` 2026-12-03; PyPI 0.1.2.a.dev from 2015 | MIT (`LICENSE` in a shallow clone) | Active refactor | ISO 6336 (parts 1-3) and AGMA 2001-D04 rating, profile shift, geometry export, FEM meshes | Candidate to study, not to adopt yet: `KNOWN_ISSUES.md` lists 27+ defects against the standards, most marked fixed in this refactor; it reproduces the standards' tables in code (the risk in point 1) |
| gearpy | 1.3.1 (2026-10-19) | GPL-3.0-only (PyPI `license_expression`) | Active | Transmission dynamics, not rating | Process only; not a rating calculator |
| freecad.gears | Git 2026-11-07 | GPL-3.0-or-later (`LICENSE`, `package.xml`) | Active | Involute and other tooth geometry for FreeCAD | Geometry only; process only |
| ROSS (Petrobras) | 3.2.0 | Apache-2.0 (dist-info) | Active | Rotordynamics with fluid-film bearings | See the unresearched domains note (lubrication) |
| fluids, ht (ChEDL) | 1.3.1, 1.2.0 | MIT (PyPI) | Active | Pipe, fitting and heat-exchanger correlations | Useful for injection moulding runners and coolant calculators |
| OpenMDAO | 3.45.2 | Apache-2.0 (PyPI) | Active | Optimisation framework, no machine elements | Not a source of calculators |
| `gears` (PyPI) | 0.7.2 | ISC | — | A JavaScript asset compiler, unrelated | — |
| `bolted`, a spring library, an ISO 281 library | — | — | — | Not found on PyPI | — |

No open library was found that covers bolted joints (VDI 2230), shafts (DIN 743) or springs (EN 13906) with tests against published examples. These are short closed forms; Ithax's own calculators under rule 6 are simpler than adopting a library.

### 3. Worked examples per calculator

Each calculator needs one published worked example (spec 7 rule 2). Shigley's examples are the most widely available. The inputs and printed answers below were read from copies of the examples found on 2026-12-03 (Sources) and recomputed in the trial.

| Calculator | Example | Printed answer used |
| --- | --- | --- |
| Gear bending (Lewis with Barth factor) | Shigley 8th ed., Example 14-1: P = 8 teeth/in, 16 teeth, 1.5 in face, 20°, AISI 1020, n_d = 3, 1200 rev/min | V = 628 ft/min, Wt = 365 lbf, 6.95 hp |
| Gear AGMA or ISO rating | Shigley 10th ed., Examples 14-4 and 14-5 (AGMA); ISO/TR 6336-30 (paywalled) | Not read; to take at annex time |
| Bearing life | Shigley 8th ed. (also 10th), Example 11-1: 5000 h at 1725 rev/min, 400 lbf, ball bearing | C10 = 3211 lbf = 14.3 kN |
| Bolted joint | Shigley 8th ed., Example 8-2 (frustum and Wileman member stiffness); Example 8-4 (kb, km, C) | 8-2: km = 15.97 and 15.73 Mlbf/in; 8-4: kb = 5.21, km = 8.95 Mlbf/in, C = 0.368 |
| Spring | Shigley 9th-10th ed., Example 10-1: No. 16 music wire, 7/16 in OD, 12.5 coils squared | Sut = 324 kpsi, Fy = 6.44 lbf, k = 4.12 lbf/in |
| Shaft | Shigley 10th ed., ch. 7 examples (DE-Goodman) | Not read; to take at annex time |
| Journal bearing (Raimondi-Boyd) | Shigley Example 12-1 | h0/c = 0.42 read from the l/d = 1 chart (a quiz quoting the example); the chart itself is Raimondi & Boyd 1958, doi:10.1080/05698195808972330 |
| Belt drive | Shigley 10th ed., ch. 17 examples | Not read |

### 4. PyRolL

PyRolL is an open rolling simulation framework from TU Bergakademie Freiberg (Weiner, Renzing, Stirl et al., JOSS 2024, doi:10.21105/joss.06200).

- **Version.** `pyroll-core` 3.1.18 (uploaded 2026-11-08), `pyroll-basic` 3.1.0, a meta-package that installs the core and eleven plugins.
- **Licence.** BSD-3-Clause for the core and every plugin installed: `License-Expression: BSD-3-Clause` in `METADATA` where present, and the BSD-3-Clause text in each `licenses/LICENSE` (read for `pyroll_core`, `pyroll_freiberg_flow_stress`, `pyroll_gripping_analysis`, `pyroll_zouhar_contact`; the last three have no licence field in `METADATA`, only the file). Compatible with AGPL-3.0 for a combined work.
- **Bundled code.** Pure Python. Its dependencies include shapely 2.2.0, whose wheel bundles GEOS 3.14.1 (`shapely.libs/libgeos*.so`, LGPL-2.1-or-later upstream), and lxml 5.4.0 with `lxml.libs`. Every other dependency in the environment is MIT, BSD, Apache or PSF by its metadata. The scratch environment took 381 MB (matplotlib, plotly, pandas and scipy come in through `pyroll-report` and `pyroll-export`).
- **Python.** `requires_python >=3.9`, so it installs beside Ithax.
- **How it works.** A pass sequence of units (roll passes, transports) is solved by hook functions that plugins add to the core classes when imported (`pyroll.basic` imports them all). Results therefore depend on which plugins are installed and imported: the report plugin, for example, registers extra hooks only when `pyroll.pillar_model` is present. This argues for running PyRolL in its own process with a pinned plugin list, even though the licence allows in-process import.
- **Models in `pyroll-basic` 3.1.0** (from the plugin summaries and code): Freiberg flow stress (the Hensel-Spittel equation, with coefficient sets from Spittel & Spittel 2009 for C20/C22, C45 and others); Lippmann-Mahrenholz roll force and torque; Wusatowski spread; Lendl equivalent rectangle; Zouhar contact area; integral thermal model; gripping (bite) condition; interface friction (Coulomb coefficient or friction factor, converted into each other); elastic mill spring; linear thermal expansion.
- **Further plugins on PyPI** (53 `pyroll-*` projects in the PyPI simple index on 2026-12-03; names such as `pyrollup` are unrelated): Hensel force and torque, Sims power and labour, von Kármán slab force and torque, Hitchcock roll flattening, JMAK recrystallisation, Lee, Shida and Misaka flow stress, pillar (strip discretisation) model with an Archard wear plugin, Byon-Lee wear, a 2D thermal FEM, forward slip, neutral point estimators, work-roll elastic deformation, phase transformation, transient roll temperature. Of the 23 checked, 12 are BSD-3-Clause by `license_expression`; 11 show no licence field on PyPI and need their `LICENSE` read before use (as was done for the three installed ones).
- **Scope.** PyRolL targets groove rolling of bars, rods and sections (many groove types) and handles flat passes through `FlatGroove`. The owner's prototype is cold flat rolling of aluminium strip (`spec-6-rolling-mill-case.md`); PyRolL has no lubrication (inlet film) plugin.

**Trial.** One hot flat pass of a C45 strip, 20 mm × 200 mm at 1100 °C, to 16 mm, rolls of 200 mm radius at 1 rev/s, Coulomb friction 0.3 (`spec-7-trials/pyroll/`):

| Quantity | PyRolL | Check | Difference |
| --- | --- | --- | --- |
| Out height | 16.0000 mm | Gap | — |
| Out width | 197.7646 mm | Should not narrow in flat rolling | Spread factor 0.989: Wusatowski's default coefficients give negative spread for this wide strip |
| Flow stress (out) | 115.133797 MPa | Hensel-Spittel equation with the C45 coefficients at PyRolL's strain 0.264392, rate 11.756689 1/s, 1105.849 °C: 114.920920 MPa | +1.85e-03 (consistent with evaluation inside the thermal iteration; not traced) |
| Contact length | 28.213 mm | sqrt(R Δh) = 28.284 mm | −0.25 % |
| Roll force | 845.02 kN | Slab estimate 1.15 k̄f w L (1 + μL/2h̄) (Kalpakjian & Schmid, 7th ed., ISBN 978-0-13-312874-1) = 886.47 kN | Ratio 0.953; different models, plausibility only |
| Roll torque | 11.709 kNm | — | — |

The run took 1.5 s. The width result is a finding to raise with the PyRolL maintainers and a reason for Ithax to choose the spread model per case (a flat strip case would fix spread at 1 or use another plugin).

### 5. What PyRolL means for Ithax

- **Annex D at Sketch level.** PyRolL is a wrapped engine, not product code: it contains its own iterations, a slab ODE plugin and a thermal FEM plugin, which Ithax may not write (rule 7) but may wrap. It gives roll force, torque, power, temperature and spread per pass for whole pass schedules in seconds, which fits spec 6's Sketch level and spec 5's design studies (pass schedule optimisation).
- **The rolling-mill case.** For the owner's cold strip case PyRolL needs: a Hollomon or Voce flow stress (none of the listed plugins is a plain power law; a user-defined `flow_stress` hook works, which is a calculator in Ithax's terms), a lubrication or friction model (Wilson-Walowit inlet film; see the unresearched domains note), and roll flattening (the Hitchcock plugin exists). The Shao et al. 2015 AA5052 passes used by the prototype are the natural benchmark.

## Sources

- iso.org pages for ISO 6336-1:2019 (<https://www.iso.org/standard/63819.html>) and ISO 281:2007 (<https://www.iso.org/standard/38102.html>), read 2026-12-03 through a fetch tool (direct fetch returned 403).
- DIN, "FAQ – Reproduction of Standards", <https://www.din.de/en/about-standards/standards-and-the-law/reproduction-new/reproduction-faq>, and "software purposes data" conditions, <https://www.din.de/resource/blob/889404/48532e9886e67ea5a9982e0163f92de7/software-purposes-data.pdf>, as summarised by a search tool on 2026-12-03 (not read in full).
- ISO terms and conditions, <https://www.iso.org/terms-conditions-licence-agreement.html>, as summarised by a search tool on 2026-12-03 (not read in full).
- NASA NTRS API, <https://ntrs.nasa.gov/api/citations/search>, queried 2026-12-03.
- PyPI JSON for each package named, read 2026-12-03; PyPI simple index for the `pyroll*` list.
- Clones read without running code: `github.com/efirvida/python-gearbox` (`LICENSE`, `README.md`, `KNOWN_ISSUES.md`), `github.com/looooo/freecad.gears` (`LICENSE`, `package.xml`).
- PyRolL 3.1.x as installed: `pyroll_*.dist-info/METADATA` and `licenses/LICENSE`, `pyroll/basic.py`, `pyroll/freiberg_flow_stress/*.py`, `pyroll/lippmann_mahrenholz_force_torque.py`, `pyroll/interface_friction.py`.
- Shigley examples: 8th ed. chapter 14 copy at <http://mguler.etu.edu.tr/Spur%5FGear%5FExample.pdf> (Example 14-1); 8th ed. chapter 8 copy at <https://pdfcoffee.com/screws-fasteners-and-the-design-of-nonpermanent-joints-pdf-free.html> (Examples 8-2, 8-4); 10th ed. chapter 11 reading at <https://bamason2.github.io/miet2510-module/lectures/week_4/readings/Bearing%20Design%20-%20Note%201.pdf> (Example 11-1); Example 10-1 as reproduced at <https://www.scribd.com/document/1011151140/Wk8d-Spring-Example-Textbook> and <https://engineeringbible.com/mechanical/helical-spring/>; Example 12-1 h0/c at <https://learncatch.com/library/subjects/k3fF6bKiUM3SGlxq4p6s/engineering/books/KaQXkYX7nlv78f2EBWXY/shigley-s-mechanical-engineering-design/chapters/vhip9ZpQ6iJcfjdgdBNm/lubrication-and-journal-bearings/questions/F97vYViW7llRN95xrMqV>. All read 2026-12-03. These are copies on third-party sites; the test data should be re-read from a purchased copy of the edition Ithax cites.
- Shigley editions: 8th ed. 2008, ISBN 978-0-07-312193-2; 10th ed. 2015, ISBN 978-0-07-339820-4 (K10plus).

## Decision

Proposed (owner to confirm):

- **Calculators implement textbook forms and cite standards as the design basis.** Gear (Lewis, then AGMA-style), bearing (Lundberg-Palmgren L10), bolted joint (Shigley joint diagram and frustum), spring (Shigley ch. 10), shaft (Goodman family with Peterson factors), belt (Euler-Eytelwein). No table from a paid standard is typed into Ithax.
- **Worked examples:** the Shigley examples above, re-read from a purchased copy; tolerance 0.5 % relative to the printed value, because the book rounds intermediate values (the trial's largest difference was −2.06e-03, from Kv rounded to 1.52).
- **python-gearbox is studied, not adopted,** until its refactor settles and the table question is answered.
- **PyRolL is the Sketch-level rolling engine for annex D,** `Capabilities.licence` `BSD-3-Clause`, `invocation` `process` (pinned plugin set, see above), `distribution` `pyroll-core`.

Open questions:

- **Blocking (licence acceptance, owner question):** may Ithax ship calculators that implement methods from ISO 6336, ISO 281, DIN 743, VDI 2230 or EN 13906, with tables re-entered, if a buyer of the standard writes them? Options: (a) textbook forms only, standards named as basis (recommended default, no lawyer needed first); (b) implement standard methods without tables, users enter the factors; (c) full standard implementations after a lawyer's opinion. Default (a) applies from the date the owner sets.
- **Blocking (licence acceptance):** PyRolL BSD-3-Clause and its plugin set, to record in `docs/DECISIONS.md`.
- **Reversible:** the edition of Shigley used for tests (10th or 11th); whether NASA public reports replace Shigley for bolted joints and gears; reporting PyRolL's negative spread upstream.

## Tested

- `docs/research/spec-7-trials/shigley-examples/trial_examples.py`, output in `output.txt`, Python 3 standard library. Every printed answer in section 3 that has a number was recomputed from the book's equations: relative differences between −2.06e-03 (Ex. 14-1 hp) and +9.21e-04 (Ex. 10-1 Fy), all from the book's rounding.
- `docs/research/spec-7-trials/pyroll/trial_flat_pass.py`, output in `output.txt`. PyRolL 3.1.18 core, `pyroll-basic` 3.1.0, Python 3.12, scratch virtual environment; results in section 4.
- **Not tried:** python-gearbox's examples (Git version only); PyRolL's groove passes and its CLI `pyroll new` example (it stopped with "Please provide either Coulomb's friction coefficient or a friction factor": the CLI template lacks a friction input for the installed friction plugin); the AA5052 benchmark in PyRolL.
