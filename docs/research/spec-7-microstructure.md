# Spec 7 research: microstructure models and precipitation in alloys

## Question

Spec 7 lists two research items this note answers:

- **Microstructure models:** "Published recrystallization and grain growth models, and the alloys they were fitted to." The catalogue row "Recrystallization and grain growth in hot forming" names "Product code (calculator) on solver output", and the row "Phase change during cooling and heating" names JMAK and Koistinen–Marburger in Code\_Aster.
- **Precipitation in alloys** (an unresearched domain): "open KWN-type nucleation and growth implementations … a research pass decides whether an engine exists and whether a calculator suffices."

The owner's reference case is a rolling mill (AA5052 and steels), so hot-rolling models come first.

## Finding

Read and run on 2026-12-03.

### Recrystallisation and grain growth in hot forming

These are semi-empirical models: closed-form functions of strain, strain rate, temperature, time and initial grain size, applied pass by pass to a thermal and deformation history taken from the forming solver. Each fits one family of alloys.

| Model | What it gives | Alloys fitted | Source | Access |
| --- | --- | --- | --- | --- |
| Sellars and Whiteman 1979 | Static recrystallisation time t₀.₅ as a power law in strain and initial grain size with an Arrhenius term; JMAK fraction; recrystallised grain size; grain growth law d^m = d₀^m + k t exp(−Q/RT) | C–Mn steels | Metal Science 13 (1979) 187–194, doi:10.1179/msc.1979.13.3-4.187 | Paywalled |
| Sellars 1990 | Review and consolidated equations for hot rolling | C–Mn and microalloyed steels | Mater. Sci. Technol. 6 (1990) 1072–1081, doi:10.1179/mst.1990.6.11.1072 | Paywalled |
| Beynon and Sellars 1992 (SLIMMER) | Multipass hot-rolling model: static, dynamic and metadynamic recrystallisation, grain growth, strain accumulation between passes, rolling load | C–Mn and Nb steels | ISIJ Int. 32 (1992) 359–367, doi:10.2355/isijinternational.32.359 | Free on J-STAGE (PDF downloaded; its text layer is scanned and not reliable for coefficients) |
| Hodgson and Gibbs 1992 | Recrystallisation constants (their Table 1), grain growth constants (Table 2), ferrite grain size and mechanical properties after cooling; JMAK written X = 1 − exp(−0.693 (t/t₀.₅)ⁿ) | C–Mn, C–Mn–Ti–V and Nb microalloyed steels, 0.3–1.7 Mn | ISIJ Int. 32 (1992) 1329–1338, doi:10.2355/isijinternational.32.1329 | Free on J-STAGE (same text-layer caveat) |
| Dutta and Sellars 1987 | Start time of strain-induced Nb(C,N) precipitation in austenite | Nb microalloyed steels | Mater. Sci. Technol. 3 (1987) 197–206, doi:10.1179/mst.1987.3.3.197 | Paywalled |
| Sellars and Zhu 2000 | Microstructure models for aluminium thermomechanical processing | Al alloys, Al–Mg in particular | Mater. Sci. Eng. A 280 (2000) 1–7, doi:10.1016/s0921-5093(99)00648-6; Zhu and Sellars, Mater. Sci. Forum 331–337 (2000) 409–420, doi:10.4028/www.scientific.net/msf.331-337.409 | Paywalled |
| Vatne, Furu, Ørsund, Nes 1996 | Physically based recrystallisation after hot deformation (nucleation sites from cube bands, grain boundaries, particles) | Commercial aluminium alloys | Acta Mater. 44 (1996) 4463–4473, doi:10.1016/1359-6454(96)00078-X | Paywalled |
| Wells et al. 1998, Parts I and II | Microstructure during hot tandem rolling | AA5xxx aluminium alloys | Metall. Mater. Trans. B 29 (1998) 611–620 and 621–633, doi:10.1007/s11663-998-0096-9 and 10.1007/s11663-998-0097-8 | Paywalled |
| Dai et al. 2020 | Dynamic recrystallisation critical conditions and kinetics, X_D = 1 − exp(−k_D ((ε − ε_c)/ε_p)^n_D) with k_D = 0.331, n_D = 1.246 (their Eq. 31), with dynamic recovery flow stress | Al-4.82Mg-0.49Mn (AA5083-type), 280–520 °C, 0.01–10 s⁻¹ | Materials 13 (2020) 4982, doi:10.3390/ma13214982 | CC BY 4.0 (PMC licence element) |

**Rule 7 boundary.** These models are calculators under spec 7 rule 6: they evaluate closed forms on a history (the time between passes, the pass strain, rate and temperature). Accumulating strain and fraction from pass to pass is bookkeeping over a list of passes, not integration of a field. JMAK applied to a varying temperature by the additivity rule (Scheil's sum of time fractions) is a quadrature over a given history; it stays a calculator if the history comes from the engine and the calculator only sums. A model that needs a size distribution or a coupled field (KWN, phase field, cellular automata) is an engine.

**DAMASK** (spec 6 annex E "then") covers crystal plasticity and, with its phase-field and cellular-automaton couplings, research-grade recrystallisation; it is not a substitute for the semi-empirical rolling models, which is how spec 7 already lists it ("for research use").

### Transformation kinetics during cooling

| Model | Form | Fitted to | Source |
| --- | --- | --- | --- |
| Johnson–Mehl–Avrami–Kolmogorov | X = 1 − exp(−k tⁿ), isothermal; additivity for continuous cooling | General; constants per steel and transformation | Avrami, J. Chem. Phys. 7 (1939) 1103–1112, doi:10.1063/1.1750380 (and parts II, III); Johnson and Mehl, Trans. AIME 135 (1939) 416 |
| Koistinen–Marburger 1959 | f_M = 1 − exp(−α (M_s − T)) below M_s; α "equal to 0.011 for most Fe–C alloy steels" (as quoted with this form in Materials 12 (2019) 2327, CC BY) | Pure Fe–C alloys and plain carbon steels (paper title) | Acta Metall. 7 (1959) 59–60, doi:10.1016/0001-6160(59)90170-1 |
| Leblond and Devaux 1984 | Anisothermal kinetics with austenite grain size effect | Steels | Acta Metall. 32 (1984) 137–146, doi:10.1016/0001-6160(84)90211-6 |
| Kirkaldy and Venugopalan 1984 | Ferrite, pearlite and bainite start and rates from composition, grain size and undercooling; TTT and CCT from composition | Low-alloy steels | In *Phase Transformations in Ferrous Alloys*, TMS-AIME (1984) 125–148 (no DOI); revised by Li, Niebuhr, Meekisho, Atteridge, Metall. Mater. Trans. B 29 (1998) 661–672, doi:10.1007/s11663-998-0101-3 |
| Code\_Aster (Waeckel model) | Phase fractions from tabulated CCT diagrams (`DEFI_TRC`), martensite by Koistinen–Marburger, hardness by linear mixture H_V = Σ Z_k H_Vk | Low-alloy steels (EDF) | Code\_Aster R4.04.01, U4.85.01 (see `spec-6-annex-e-materials.md`) |

Koistinen–Marburger, JMAK with given constants, Kirkaldy–Venugopalan and the hardness mixture rule are closed forms on a thermal history, so they qualify as calculators (rule 7). Inside a quench simulation the same laws are integrated at every point by Code\_Aster, which is the engine route spec 7 already names.

**Worked examples to test against** (proposed, not yet read on the page): Koistinen and Marburger's own retained-austenite measurements (paywalled); a CC BY paper that prints a martensite fraction for a stated M_s and temperature (the Materials 12 (2019) 2327 grinding paper uses the law, but no printed fraction was checked); the CC BY CCT data of Collins et al. (doi:10.5281/zenodo.7770264), whose modelled CCT and measured hardness would test a Kirkaldy-type calculator and the hardness mixture rule. For recrystallisation, Dai et al. 2020 print the critical strains (Table 5) but their Eq. 16 does not reproduce them (`spec-7-trials/flow-stress/output.txt`), so that table is not yet a usable known answer.

### Precipitation in alloys

The Kampmann–Wagner numerical (KWN) method tracks a particle size distribution: classical nucleation adds particles, growth and Gibbs–Thomson dissolution move them between size classes, and the matrix composition is updated by mass balance. It integrates a population balance over time.

| Implementation | Licence, as read | Status |
| --- | --- | --- |
| kawin 0.5.0 (Materials Genome Foundation) | MIT; `kawin-0.5.0.dist-info/licenses/LICENSE.txt`, "MIT License, Copyright (c) 2021 California Institute of Technology"; PyPI upload 2026-06-05, 16 releases | Installed and run (below). Depends on pycalphad ≥ 0.11, espei, numpy ≥ 2.0, scipy, matplotlib, setuptools\_scm; espei brings dask, distributed, emcee, corner, scikit-learn, pydantic, cerberus. All MIT, BSD, Apache-2.0, ISC or PSF by their `METADATA`. The environment with pycalphad and kawin takes 771 MB |
| PRISMS-PF (University of Michigan) | LGPL-2.1-or-later; `LICENSE` read from the `master` branch on raw.githubusercontent.com | Phase-field framework (deal.II), not KWN; an engine for research-grade precipitate morphology. Not installed |
| MatCalc, TC-PRISMA (Thermo-Calc) | Proprietary (not read in this pass) | Not usable |

**KWN is an engine, not a calculator.** kawin integrates the size distribution with its own time steppers (`kawin/solver/Iterators.py` defines `explicitEulerIterator` and `rk4Iterator`), so under rule 7 Ithax wraps kawin; it does not write its own KWN. Because kawin is MIT and its dependencies are permissive, it may be imported in-process under spec 1's rule, but a 500 h isothermal run took 46.6 to 63.1 s, so it belongs in a worker process with progress reporting.

**Relevance to the reference case.** AA5052 is non-heat-treatable, so precipitation kinetics matter less for it than for Al₃Zr or Al₃Sc dispersoids, 6xxx and 7xxx ageing, and Nb(C,N) precipitation during hot rolling of microalloyed steel (Dutta and Sellars 1987). kawin's own examples cover Al–Zr dispersoids and multicomponent systems.

## Sources

- Papers as listed in the tables; DOIs, volumes and pages checked against the Crossref API on 2026-12-03. J-STAGE PDFs of Beynon and Sellars 1992 and Hodgson and Gibbs 1992 downloaded on 2026-12-03 (`https://www.jstage.jst.go.jp/article/isijinternational1989/32/3/32_3_359/_pdf`, `.../32/12/32_12_1329/_pdf`).
- Dai et al. 2020 and Materials 12 (2019) 2327: PMC full-text XML (PMC7663936, PMC6678647), licence elements CC BY 4.0, read 2026-12-03.
- kawin 0.5.0 as installed (`dist-info`, `kawin/solver/Iterators.py`, `kawin/tests/databases.py`); example notebook `examples/01_Binary_Precipitation.ipynb` from `https://raw.githubusercontent.com/materialsgenomefoundation/kawin/main/`, read 2026-12-03. Ury et al., "Kawin: An open source Kampmann–Wagner Numerical (KWN) phase precipitation and coarsening model", Acta Mater. 255 (2023) 118988, doi:10.1016/j.actamat.2023.118988. Robson and Prangnell, Acta Mater. 49 (2001) 599–613, doi:10.1016/s1359-6454(00)00351-7 (interfacial energy used in the example). Wang, Jin, Zhao, J. Phase Equilib. 22 (2001) 544 (Al–Zr assessment in kawin's test database).
- PRISMS-PF `LICENSE`, `https://raw.githubusercontent.com/prisms-center/phaseField/master/LICENSE`, read 2026-12-03. DeWitt et al., npj Comput. Mater. 6 (2020) 29, doi:10.1038/s41524-020-0298-5.
- Myhr and Grong, Acta Mater. 48 (2000) 1605–1615, doi:10.1016/S1359-6454(99)00435-8 (KWN-type model for Al alloys).

## Decision

Proposed (owner to confirm when the annex E and annex D specs are written):

- **Hot-rolling microstructure is a calculator** applied pass by pass to solver output: static recrystallisation (t₀.₅ and JMAK), recrystallised grain size, grain growth, and strain carried between passes. Steel constants from Sellars and Whiteman 1979 and Hodgson and Gibbs 1992 (C–Mn, Nb, Ti–V steels); Al–Mg constants from a CC BY source (Dai et al. 2020 for dynamic recrystallisation) until a licensed Al–Mg static-recrystallisation set is found. Each set is tagged with the alloys it was fitted to, and the app warns outside them.
- **Cooling transformations:** Koistinen–Marburger and the hardness mixture rule as calculators for quick estimates; Code\_Aster for coupled quench analysis (spec 7's existing row).
- **Precipitation: kawin is the engine** (MIT, in-process permitted, run in a worker process); `Capabilities.licence` `MIT`, `invocation` `in-process`, `distribution` `kawin`. Spec 7's row "Precipitation and ageing" changes from "Not yet researched" to "kawin (KWN), engine; PRISMS-PF (LGPL-2.1-or-later) for phase-field research use". Benchmark: equilibrium precipitate fraction at long times against pycalphad, plus a published KWN result.

Open questions:

- **Blocking (milestone):** whether precipitation is in annex E's first scope or deferred. It adds kawin, espei and dask (771 MB environment with pycalphad). Options: (a) defer to after the Fe–C and end-quench benchmarks (recommended); (b) include in annex E's first milestone.
- **Reversible:** which published KWN result is the second precipitation benchmark (candidates: Robson and Prangnell 2001 Al₃Zr number density and radius; kawin's own published validations in Ury et al. 2023).
- **Reversible:** worked examples for the Koistinen–Marburger and JMAK calculators still need a printed value read on the page (candidates above).

## Tested

`docs/research/spec-7-trials/kawin/trial_alzr.py`, output in `output.txt`. kawin 0.5.0, pycalphad 0.12.0, numpy 2.5.5, Python 3.12.

- **Case.** kawin's Al–Zr example: Al₃Zr in fcc Al, x₀ = 0.4 at.% Zr, 723.15 K, γ = 0.1 J/m², nucleation on dislocations (10¹⁵ m⁻²), 500 h. The notebook's `AlScZr.tdb` is not in the wheel, so the trial uses `ALZR_TDB` from `kawin.tests.databases`.
- **Result.**

  | Time | Volume fraction | Number density (m⁻³) | Mean radius (nm) |
  | --- | --- | --- | --- |
  | 1.00 h | 0.00792 | 3.991e22 | 3.432 |
  | 9.87 h | 0.01546 | 4.004e22 | 4.393 |
  | 100.06 h | 0.01547 | 3.167e22 | 4.655 |
  | 500.00 h | 0.01550 | 1.374e22 | 6.113 |

- **Known answer.** The pycalphad equilibrium Al₃Zr phase fraction at the same temperature and composition is 0.01560; kawin's 0.01550 at 500 h is 0.6 % below it, as expected while coarsening continues and the Gibbs–Thomson effect keeps some Zr in solution. Number density falls and radius grows after 10 h (coarsening), the expected KWN behaviour.
- **Time.** 46.6 s and 48.5 s in two earlier runs; 63.1 s in the recorded run (`output.txt`), with other work sharing the 4 cores.
- **Not tried:** a non-isothermal history, a multicomponent case, and a comparison with a published KWN result.
