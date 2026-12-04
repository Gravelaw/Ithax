# Spec 7 research: friction and heat in forming, and forming benchmarks

## Question

Spec 7 lists "Friction in forming" as a research item: which friction laws the forming literature recommends for cold, warm and hot processes. Its rows "Friction in forming at high pressure" (shear-factor, Tresca), "Heat from friction" and "Heat from plastic work" name no engine yet, and the Johnson-Cook and Hensel-Spittel row names OpenRadioss "line to confirm". Which open engines implement each, and which published benchmarks (cylinder upsetting, Taylor impact, flat rolling) can annexes C and D use? The owner's reference case is a rolling mill.

## Finding

Read on 2026-12-03.

### Friction laws

With τ the friction shear stress, p the contact pressure, k the shear yield stress of the workpiece (σ̄/√3 for von Mises):

| Law | Form | Where the literature uses it |
| --- | --- | --- |
| Amontons-Coulomb | τ = μp | Low pressure: sheet forming, lubricated cold rolling (μ about 0.07 to 0.12 for cold rolling of aluminium, tuned to measured roll forces in an LS-DYNA study). Over-predicts τ when p exceeds the flow stress, since τ cannot exceed k |
| Constant friction factor (Tresca, shear factor) | τ = mk, 0 ≤ m ≤ 1 | Bulk forming at high pressure, hot forging; "constant friction model is suitable for modelling a hot forging process" (hot-forging literature found in the search). m is read from the ring compression test (Male and Cockcroft calibration curves) |
| Combined Coulomb-Tresca | τ = min(μp, mk) | Bulk forming spanning low and high pressure; Zhang and Ou (2016) relate μ and m through ring-test calibration and find the ratio differs between lubricated and dry conditions (m ≈ 2μ is a common rule of thumb; m ≈ 2.3μ reported under lubrication) |
| General friction model (Wanheim and Bay 1978) | τ = f α k, with the real-contact-area ratio α rising with p/σ̄ to 1 | Cold forging and other high-pressure contact; the model of choice in Nielsen and Bay's review (2018), which bases friction on the real contact area and its dependence on pressure, bulk strain and surface |
| Levanov law | τ = mk[1 − exp(−1.25 p/σ̄)] (form as used in commercial forging codes; original not read) | Hot and cold bulk forming in some commercial codes; reported, not verified here |
| Sticking | τ = k (m = 1) | Hot rolling near the neutral point; Sims (1954) assumes sticking in hot rolling |

Proposed reading of the literature for spec 7: Coulomb for sheet forming and lubricated cold rolling; Tresca shear factor (or combined Coulomb-Tresca) for hot and warm bulk forming and hot rolling; the general friction model where a cold bulk process needs accuracy at high pressure. The choice moves the predicted forming load by tens of per cent in some applications (search finding: "nearly 30 %"), so it is a user-visible choice and the template must state it.

### What the open engines implement

| Feature | OpenCourant (annex C) | CalculiX 2.22 (annex A) | Code\_Aster | Kratos |
| --- | --- | --- | --- | --- |
| Coulomb | Yes, `Ifric=0` on `/INTER/TYPE7` (and `TYPE24`, `TYPE25`), or `/FRICTION` | Yes, `*FRICTION` μ and stick slope λ, slip bound μp | Yes (`DEFI_CONTACT`, reported, not read) | Yes (ContactStructuralMechanicsApplication, reported) |
| Other pressure- or velocity-dependent laws | Viscous, Darmstadt, Renard, exponential decay (`Ifric` 1 to 4) | No; no user friction routine found in the 2.22 manual | Not checked | Not checked |
| Tresca shear factor or combined | Not found | Not found | Not found | Not found |
| Wanheim-Bay or Levanov | Not found | Not found | Not found | Not found |
| Heat from friction | Yes: thermal contact with `Fheats`, `Fheatm` frictional heating factors (`inter_type7.cfg`) | Yes: `*GAP HEAT GENERATION`, W = fηF·v, face-to-face penalty contact, coupled temperature-displacement steps only | Not checked | Not checked |
| Heat from plastic work | Yes, adiabatic: LAW2 (Johnson-Cook) puts all plastic work into heat through `rhoC_p`; LAW103 (Hensel-Spittel) has `ETA`, "Heat conversion parameter" | Not found in the 2.22 manual | Not checked | Not checked |
| Johnson-Cook flow stress | LAW2 | `*PLASTIC, HARDENING=JOHNSON COOK` (6.8.10) | Not checked | ConstitutiveLawsApplication (reported) |
| Hensel-Spittel flow stress | LAW103 | No | Not checked | Not checked |

The Taylor-Quinney fraction (share of plastic work that becomes heat) is commonly taken near 0.9; OpenCourant's LAW103 exposes it, LAW2 fixes it at 1.

No open engine found implements the shear-factor law that hot bulk forming and hot rolling need. Options for annex D: (1) approximate it in OpenCourant by a Coulomb coefficient chosen so that μp ≈ mk at the expected pressure, stated as an approximation; (2) ask OpenCourant upstream for a Tresca option (`Ifric` 5); (3) use an engine with user friction routines (not found yet); (4) state the gap in the catalogue. Writing the friction law into Ithax would be writing solver code, which rule 7 forbids.

### Benchmarks with known answers

| Case | Known answer | Source and licence | Use |
| --- | --- | --- | --- |
| Frictionless upsetting of a cylinder | Homogeneous compression: F = σ̄(ε) A₀h₀/h with ε = ln(h₀/h); no barrelling | Closed form (any metal-forming text) | Exact gate for annex D, and for remeshing (force unchanged across a remesh) |
| Upsetting with friction, slab method | Average pressure, cylinder of diameter d and height h: p̄ = σ̄[1 + m d/(3√3 h)] for constant friction factor m; p̄ ≈ σ̄[1 + μ d/(3h)] for small Coulomb μ (both follow from dp/dr = −2τ/h) | Hosford and Caddell, Metal Forming, 4th ed. (2011), slab analysis | Approximate check (slab method ignores barrelling); tolerance about 10 % |
| Upsetting with barrelling, experiment | Force-stroke curves and barrel profiles for Al1050 cylinders and rings at several temperatures and rates | J. Manuf. Mater. Process. 2(4), 83 (2018), open access (MDPI, CC BY 4.0) | Validation, friction and flow stress fitted together; data reuse under CC BY with attribution |
| Ring compression test | Male and Cockcroft calibration curves give m from the change in inner diameter | Male and Cockcroft (1964), J. Inst. Metals 93, 38–46 (no DOI) | Calibrating m; the curves are published figures, so re-derive with the engine rather than copy |
| Taylor impact | Published final length and mushroom diameter of OFHC copper (Wilkins and Guinan 1973, test Cu-1: L₀ 23.47 mm, D₀ 7.62 mm, 210 m/s) | J. Appl. Phys. 44, 1200 (1973) | Annex C validation; numbers to be read from the paper (they appear only as figures in the reports read) |
| Copper rod impact, code-to-code | Shortening 13.10 to 13.18 mm at 80 µs, perfectly plastic copper, 32.4 mm by 3.2 mm radius, 227 m/s | Abaqus Benchmarks Manual 1.3.10 (proprietary manual; the numbers may be cited, the input files not copied) | Annex C regression; OpenCourant gave 13.4451 mm (`spec-6-annex-c-explicit.md`) |
| Flat rolling, closed forms | Roll pressure distribution and roll force from the slab method: Orowan (1943, general), Bland and Ford (1948, cold strip with tensions), Sims (1954, hot rolling with sticking friction; "close agreement between the calculated and measured roll loads") | Proc. IMechE papers, cited | Approximate check on roll force for the rolling template; each rests on slab assumptions and neglects or simplifies roll flattening (Hitchcock), so tolerance of 10 to 15 % |
| Flat rolling, careful FE | Cold rolling with at least 60 elements through thickness for converged through-thickness stress; roll force and torque converge much sooner and are weak checks | Flanagan et al. (2024), arXiv:2408.03242, CC BY 4.0 | Mesh guidance for the rolling template; the paper's own numbers may be reused under CC BY |
| NUMIFORM benchmarks | Conference benchmark problems for forming codes | Not found in this session | To find; likely proceedings, licence unknown |

The OpenCourant QA decks (`qa-tests/`) carry "Model is licensed by Holder under CC BY-NC 4.0" (Siemens); the non-commercial clause makes them unsuitable as shipped benchmarks.

## Sources

- Nielsen, C. V. and Bay, N. (2018), Review of friction modeling in metal forming processes, J. Mater. Process. Technol. 255, 234–241, doi:10.1016/j.jmatprotec.2017.12.023; accepted manuscript <https://backend.orbit.dtu.dk/ws/files/141009908/1_s2.0_S0924013617306143_main.pdf>, read 2026-12-03.
- Wanheim, T. and Bay, N. (1978), A model for friction in metal forming processes, Annals of the CIRP 27, 189–194 (as cited by Nielsen and Bay).
- Zhang, D.-W. and Ou, H. (2016), Relationship between friction parameters in a Coulomb-Tresca friction model for bulk metal forming, Tribol. Int. 95, 13–18, doi:10.1016/j.triboint.2015.10.030 (abstract only).
- Determination of local friction conditions in hot forging and application to the flash section of die in crankshaft forging, Lubricants 14(3), 133, <https://www.mdpi.com/2075-4442/14/3/133> (search excerpt: Coulomb μ 0.15 to 0.2 typical in hot forging).
- A finite element study of thermo-mechanical fields and their relation to friction conditions in Al1050 ring compression tests, J. Manuf. Mater. Process. 2(4), 83 (2018), <https://www.mdpi.com/2504-4494/2/4/83>.
- Male, A. T. and Cockcroft, M. G. (1964), A method for the determination of the coefficient of friction of metals under conditions of bulk plastic deformation, J. Inst. Metals 93, 38–46.
- Hosford, W. F. and Caddell, R. M. (2011), Metal Forming: Mechanics and Metallurgy, 4th ed., Cambridge University Press.
- Orowan, E. (1943), The calculation of roll pressure in hot and cold flat rolling, Proc. IMechE 150, 140–167, doi:10.1243/PIME_PROC_1943_150_025_02.
- Bland, D. R. and Ford, H. (1948), The calculation of roll force and torque in cold strip rolling with tensions, Proc. IMechE 159, 144–163, doi:10.1243/PIME_PROC_1948_159_015_02.
- Sims, R. B. (1954), The calculation of roll force and torque in hot rolling mills, Proc. IMechE 168, 191–200, doi:10.1243/PIME_PROC_1954_168_023_02.
- Flanagan, F. et al. (2024), Careful finite element simulations of cold rolling with accurate through-thickness resolution and prediction of residual stress, arXiv:2408.03242, <https://arxiv.org/abs/2408.03242>, read 2026-12-03.
- Cold rolling of aluminium with LS-DYNA, friction 0.07 to 0.12: Springer chapter <https://link.springer.com/chapter/10.1007/978-3-031-58006-2_2> (search excerpt).
- Wilkins and Guinan (1973), Abaqus Benchmarks Manual 1.3.10: as in `spec-6-annex-c-explicit.md`.
- CalculiX 2.22 manual, sections 6.7 (contact), 6.8.10, 7.63 `*FRICTION`, 7.66 `*GAP HEAT GENERATION`, <https://www.dhondt.de/ccx_2.22.pdf>, read 2026-12-03.
- OpenCourant release `latest-20261011`, `hm_cfg_files/config/CFG/radioss2026/INTER/inter_type7.cfg`, `radioss2020/MAT/matl103_hensel_spittel.cfg`, `radioss2025/MAT/matl2_plas_johns.cfg`.

## Decision

Proposed (owner to confirm):

- **Spec 7 friction rows:** "Sliding friction, Coulomb": CalculiX, OpenCourant (confirmed from their input definitions). "Friction in forming at high pressure, shear factor": no open engine found; the row says so and offers the Coulomb approximation with a stated pressure. "Heat from friction": CalculiX (`*GAP HEAT GENERATION`, coupled steps) and OpenCourant (frictional heating factors). "Heat from plastic work": OpenCourant (LAW2 all work, LAW103 with a fraction); CalculiX not found.
- **Flow stress row:** Johnson-Cook in OpenCourant (LAW2) and CalculiX (`HARDENING=JOHNSON COOK`); Hensel-Spittel in OpenCourant only (LAW103).
- **Templates state their friction law and value**, with the process class (cold, warm, hot) choosing the default law as in the table above.
- **Benchmarks for annex D:** frictionless upsetting (exact) as a gate; slab-method upsetting with friction and Sims's hot-rolling roll force as approximate checks with stated tolerances; the Al1050 data (CC BY) as validation.

Open questions:

- **Blocking (user-visible answer):** hot rolling and hot forging need a shear-factor friction law that no open engine found provides. Options: (a) Coulomb approximation, labelled; (b) wait for or contribute a Tresca option upstream in OpenCourant; (c) leave hot bulk forming out of annex D's first release. Recommended default: (a) for the first release, with (b) proposed upstream, and the label shown in results.
- **Reversible:** whether Levanov's law is worth adding to the catalogue (original reference not read).
- **Reversible:** Taylor-Quinney fraction default (0.9) for laws that expose it.

## Tested

No engine was run for this note. Engine features were read from the engines' own input definitions (OpenCourant `hm_cfg_files`, CalculiX 2.22 manual); none of the friction or heating options was exercised. The bar impact runs in `spec-6-trials/opencourant/` used a frictionless rigid wall.
