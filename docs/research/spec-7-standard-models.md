# Spec 7 research: the standard model behind each catalogue row

## Question

Spec 7's research item "Standard models" asks, for each catalogue entry, for the textbook or review paper that defines the model and its range of validity. Which reference should each row cite, what range does it hold over, and is the row a calculator or a field engine?

## Finding

Read on 2026-12-03. Every DOI below was resolved through the Crossref API (`api.crossref.org/works/<doi>` or its bibliographic search) and every ISBN was looked up in the K10plus union catalogue (`sru.k10plus.de`, query `pica.isb`), on 2026-12-03; the title, author and edition the lookup returned matched the reference. Older works without a DOI (pre-1940 papers, conference proceedings, standards) are cited by their bibliographic details and marked "no DOI".

How to read the table:

- **Kind.** "Field" means a field engine integrates the model (rule 7: the product never does). "Calc" means a closed-form or published empirical model, under spec 7's calculator rule 6. "Field, calc" means the engine does the field and a calculator post-processes it.
- **Validity.** The range the reference states or the model's assumptions imply, in words. A number appears only where the cited source states it.
- **The rows are spec 7's rows**, in its order. New rows proposed by this research are in `spec-7-unresearched-domains.md` and `spec-7-machine-elements.md`. Precipitation is left to the precipitation note; friction in forming and recrystallization only name the anchor paper, as the friction and microstructure notes cover them.

### Loads and forces

| Row | Model | Reference | Validity | Kind |
| --- | --- | --- | --- | --- |
| Gravity, inertia, centrifugal force | Body forces in the equilibrium equations | Timoshenko & Goodier, *Theory of Elasticity*, 3rd ed., McGraw-Hill (ISBN 978-0-07-064720-6); Bathe, *Finite Element Procedures*, 2nd ed. 2014 (ISBN 978-0-9790049-5-7) | Linear: small strains and rotations; large rotations need the geometrically nonlinear option. Centrifugal load in a static step ignores Coriolis and gyroscopic terms | Field |
| Point force, moment, pressure, traction | Boundary conditions of the elasticity problem | As above | A point load is singular in a continuum: stresses at the point are mesh-dependent, valid away from it (Saint-Venant) | Field |
| Bolt pre-tension | Pre-tension section in the shank; joint diagram | Budynas & Nisbett, *Shigley's Mechanical Engineering Design*, 10th ed. 2015, ch. 8 (ISBN 978-0-07-339820-4); VDI 2230 Part 1 (paywalled, see machine elements note) | Elastic joint; preload from torque has wide scatter that the model does not carry | Field, calc |
| Springs and dampers | Linear or tabulated force-displacement elements; viscous dashpot | Bathe (as above); Shabana, *Dynamics of Multibody Systems*, 4th ed. 2014 (ISBN 978-1-107-04265-0) | Massless elements; linear dashpot only for velocity-proportional damping | Field |
| Joint and constraint forces | Multibody equations of motion with constraints | Shabana (as above) | Rigid bodies unless flexible bodies are added | Field |
| Thermal expansion | Thermal strain α ΔT added to the strain | Boley & Weiner, *Theory of Thermal Stresses*, Dover 1997 (ISBN 978-0-486-69579-2) | One-way coupling unless the engine couples both ways; α constant or tabulated against temperature | Field |
| Drag, lift and pressure loads from flow | Surface integral of pressure and shear | Batchelor, *An Introduction to Fluid Dynamics* (ISBN 978-0-521-66396-0); Ferziger, Perić & Street, *Computational Methods for Fluid Dynamics*, 4th ed. 2020 (ISBN 978-3-319-99691-2) | As good as the flow solution: turbulence model and near-wall mesh decide drag | Field |
| Buoyancy and natural convection | Boussinesq approximation | Bergman, Lavine, Incropera & DeWitt, 7th ed. (ISBN 978-0-470-50197-9 as catalogued), ch. 9 | Small density changes relative to the mean; otherwise a variable-density solver | Field |
| Surface tension and free surfaces | Volume of fluid with continuum surface force | Hirt & Nichols 1981, doi:10.1016/0021-9991(81)90145-5; Brackbill, Kothe & Zemach 1992, doi:10.1016/0021-9991(92)90240-Y | Interface sharpness limited by the mesh; spurious currents at low capillary numbers | Field |
| Impact and shock | Explicit central-difference time integration | Belytschko, Liu, Moran & Elkhodary, *Nonlinear Finite Elements for Continua and Structures*, 2nd ed. 2014 (ISBN 978-1-118-63270-3) | Conditionally stable: time step below the element wave-transit time | Field |
| Magnetic and electric forces | Maxwell stress tensor or virtual work | Jin, *The Finite Element Method in Electromagnetics*, 3rd ed. 2014 (ISBN 978-1-118-57136-1) | Low frequency (quasi-static) for the annex G solvers | Field |
| Trusses, beams and frames | Euler-Bernoulli and Timoshenko beams | Timoshenko 1921, doi:10.1080/14786442108636264; Timoshenko & Goodier (as above) | Slender members; Euler-Bernoulli neglects shear, Timoshenko keeps it for short beams | Field |

### Vibration, stability and dynamics

| Row | Model | Reference | Validity | Kind |
| --- | --- | --- | --- | --- |
| Natural frequencies and mode shapes | Generalised eigenproblem K φ = ω² M φ | Bathe (as above), ch. 10-11 | Linear, undamped, about the reference state (or a pre-stressed state) | Field |
| Buckling load | Linear eigenvalue buckling | Timoshenko & Gere, *Theory of Elastic Stability*, 2nd ed., Dover 2012 (ISBN 978-0-486-47207-2) | Perfect structure: overestimates the load of imperfection-sensitive shells; post-buckling needs a nonlinear analysis | Field |
| Response at a set frequency | Steady-state harmonic analysis, modal or direct, with damping | Bathe (as above) | Linear; damping model (modal, Rayleigh, structural) must be stated | Field |
| Response to a time-varying load | Newmark or HHT implicit integration; modal superposition | Newmark 1959, doi:10.1061/JMCEA3.0000098; Hilber, Hughes & Taylor 1977, doi:10.1002/eqe.4290050306 | Unconditionally stable for the average-acceleration parameters; accuracy needs a step well below the shortest period of interest | Field |

### Contact, friction and wear

| Row | Model | Reference | Validity | Kind |
| --- | --- | --- | --- | --- |
| Contact between bodies | Penalty, Lagrange or augmented-Lagrange contact | Wriggers, *Computational Contact Mechanics*, 2nd ed. 2006 (ISBN 978-3-540-32608-3); Hertz 1882, doi:10.1515/crll.1882.92.156 (the classic check) | Penalty allows small interpenetration; Hertz check valid for small, frictionless, elastic contacts | Field |
| Sliding friction | Coulomb law | Johnson, *Contact Mechanics*, CUP (ISBN 978-0-521-34796-9) | Dry or boundary friction; fails at contact pressures near the flow stress (see Tresca) | Field |
| Friction in forming at high pressure | Shear-factor (Tresca) law m k | Kobayashi, Oh & Altan, *Metal Forming and the Finite-Element Method*, OUP (ISBN 978-0-19-504402-7); detail in the friction-in-forming note | Interface shear limited by the material shear strength; m fitted per process | Field |
| Heat from friction | Frictional power τ v split between bodies | Wriggers (as above); Johnson (as above) | Partition coefficient is an input, not predicted | Field |
| Wear of tools and surfaces | Archard law V = K F s / H | Archard 1953, doi:10.1063/1.1721448 | K is fitted for one material pair and regime; mild-wear regime | Calc on field output |
| Lubricated contact | Reynolds equation | Reynolds 1886, doi:10.1098/rstl.1886.0005; Hamrock, Schmid & Jacobson, *Fundamentals of Fluid Film Lubrication*, 2nd ed. 2004 (ISBN 978-0-8247-5371-9) | Thin film: film thickness much smaller than the bearing length, laminar, inertia neglected; rupture needs a cavitation condition | Field or calc (see unresearched domains note) |

### Material behaviour

| Row | Model | Reference | Validity | Kind |
| --- | --- | --- | --- | --- |
| Elastic deformation | Linear elasticity, isotropic or anisotropic | Timoshenko & Goodier (as above) | Small strains, below yield | Field |
| Permanent deformation | Von Mises yield with isotropic and kinematic hardening; return mapping | Hill, *The Mathematical Theory of Plasticity* (1950; OUP reprint ISBN 978-0-19-850367-5); Simo & Hughes, *Computational Inelasticity*, Springer 1998, doi:10.1007/b98904 (ISBN 0-387-97520-9); von Mises 1913, Göttinger Nachrichten (no DOI) | Rate-independent, pressure-insensitive metals; anisotropic sheet needs Hill 1948, doi:10.1098/rspa.1948.0045 | Field |
| Flow stress with rate and temperature | Johnson-Cook | Johnson & Cook 1983, Proc. 7th Int. Symp. Ballistics, The Hague, pp. 541-547 (no DOI); Johnson & Cook 1985, doi:10.1016/0013-7944(85)90052-9 | Fitted range of the tests (rate, temperature); multiplicative form cannot couple rate and temperature | Field |
| (same row) | Hensel-Spittel (Freiberg) | Hensel & Spittel 1978, *Kraft- und Arbeitsbedarf bildsamer Formgebungsverfahren*, VEB Deutscher Verlag für Grundstoffindustrie, Leipzig (no ISBN found); coefficients: Spittel & Spittel 2009, Landolt-Börnstein VIII/2C1, doi:10.1007/978-3-540-44760-3 (ISBN 978-3-540-44758-0) | Each coefficient set states its strain, rate and temperature range; extrapolation outside it diverges quickly (exponential terms). Used by PyRolL (machine elements note) | Field or calc |
| Slow deformation under load | Norton power-law creep | Norton 1929, *The Creep of Steel at High Temperatures*, McGraw-Hill (no ISBN); Frost & Ashby, *Deformation-Mechanism Maps*, 1982 (ISBN 978-0-08-029338-7) | Secondary (steady) creep in one mechanism regime; the map shows where the exponent holds | Field |
| Rubber-like behaviour | Neo-Hookean, Mooney-Rivlin, Ogden hyperelasticity | Mooney 1940, doi:10.1063/1.1712836; Rivlin 1948, doi:10.1098/rsta.1948.0024; Ogden 1972, doi:10.1098/rspa.1972.0026; Treloar, *The Physics of Rubber Elasticity*, 3rd ed. 1975 (ISBN 978-0-19-851355-1); Holzapfel, *Nonlinear Solid Mechanics*, Wiley (ISBN 978-0-471-82319-3) | Near-incompressible, isothermal, no Mullins effect or rate; Mooney-Rivlin is poor at large stretch, Ogden fits wider ranges | Field |
| Time-dependent stiffness | Generalised Maxwell (Prony series); WLF time-temperature shift | Ferry, *Viscoelastic Properties of Polymers*, 3rd ed. 1980 (ISBN 978-0-471-04894-7); Park & Schapery 1999, doi:10.1016/S0020-7683(98)00055-9; Williams, Landel & Ferry 1955, doi:10.1021/ja01619a008 | Linear viscoelasticity: small strains; Prony fit valid over the fitted time or frequency window | Field |
| Damage and fracture | Johnson-Cook failure strain; Gurson porous plasticity; continuum damage | Johnson & Cook 1985 (as above); Gurson 1977, doi:10.1115/1.3443401; Lemaitre & Chaboche, *Mechanics of Solid Materials*, CUP 1990, doi:10.1017/cbo9781139167970 | Mesh-dependent with element removal unless regularised; fitted triaxiality range | Field |
| Fatigue life | Basquin (stress-life), Coffin-Manson (strain-life), Miner summation | Basquin 1910, Proc. ASTM 10, 625 (no DOI); Coffin 1954, doi:10.1115/1.4015020; Manson 1953, NACA TN 2933 (no DOI); Miner 1945, doi:10.1115/1.4009458; Stephens et al., *Metal Fatigue in Engineering*, 2nd ed. 2001 (ISBN 978-0-471-51059-8) | Constant-amplitude curves of the tested material and surface; Miner ignores sequence effects | Calc on field output |
| Grain-scale deformation and texture | Crystal plasticity, phenomenological or dislocation-density | Roters et al. 2010, doi:10.1016/j.actamat.2009.10.058; Roters, Eisenlohr, Bieler & Raabe, *Crystal Plasticity Finite Element Methods*, Wiley 2010, doi:10.1002/9783527631483 | Representative volume of many grains; parameters per alloy | Field |
| Layered and directional materials | Orthotropic elasticity; classical lamination theory | Jones, *Mechanics of Composite Materials*, 2nd ed. (ISBN 978-1-56032-712-7); Reddy, *Mechanics of Laminated Composite Plates and Shells*, 2nd ed. 2004 (ISBN 978-0-8493-1592-1) | Thin laminates; interlaminar stresses need solid or layerwise models | Field |

### Heat

| Row | Model | Reference | Validity | Kind |
| --- | --- | --- | --- | --- |
| Conduction | Fourier's law | Bergman et al. (as above), ch. 2-5 | Continuum, local equilibrium; not for very short times or lengths | Field |
| Convection, radiation, flux on surfaces | Newton cooling h(T - T∞), grey-body ε σ T⁴ to ambient | Bergman et al. (as above) | h is an input correlation, not predicted | Field |
| Radiation between surfaces | View-factor (radiosity) method, grey diffuse surfaces | Modest, *Radiative Heat Transfer*, 3rd ed. 2013 (ISBN 978-0-12-386944-9); Howell et al., *Thermal Radiation Heat Transfer*, 7th ed. 2021 (ISBN 978-0-367-34707-0) | Non-participating medium; grey, diffuse, opaque surfaces | Field |
| Heat exchange between fluid and solid | Conjugate heat transfer: continuity of temperature and flux | Bergman et al. (as above); preCICE: Chourdakis et al. 2022, doi:10.12688/openreseurope.14445.2 | Partitioned coupling needs a stable scheme (under-relaxation or quasi-Newton) | Field |
| Melting and solidification | Enthalpy method with porosity (mushy) zone | Voller & Prakash 1987, doi:10.1016/0017-9310(87)90317-6 | Mushy-zone constant is a tuning input; no undercooling | Field |
| Heat from plastic work | Taylor-Quinney fraction β of plastic power | Taylor & Quinney 1934, doi:10.1098/rspa.1934.0004 | β is usually taken constant; it varies with strain and material | Field |
| Induction and resistance heating | Eddy-current (time-harmonic A-φ) coupled to heat | Rudnev et al., *Handbook of Induction Heating*, 2nd ed. 2017 (ISBN 978-1-4665-5395-8); Jin (as above) | Quasi-static; temperature-dependent properties need iteration between field and heat | Field |

### Fluids

| Row | Model | Reference | Validity | Kind |
| --- | --- | --- | --- | --- |
| Laminar and turbulent flow | Navier-Stokes; RANS k-ε, k-ω, SST | Batchelor (as above); Wilcox, *Turbulence Modeling for CFD*, 3rd ed. (ISBN 978-1-928729-08-2); Pope, *Turbulent Flows* (ISBN 978-0-521-59886-6); Launder & Spalding 1974, doi:10.1016/0045-7825(74)90029-2; Menter 1994, doi:10.2514/3.12149 | Each closure has its validated flow classes; RANS is poor for separation and transition | Field |
| High-speed flow, shape optimisation | Compressible Euler/RANS; continuous adjoint | Jameson 1988, doi:10.1007/BF01061285 | Adjoint gives local gradients; shocks need care | Field |
| Two fluids with an interface | Volume of fluid | Hirt & Nichols 1981 (as above) | As for free surfaces | Field |
| Non-Newtonian, porous, rotating | Generalised Newtonian viscosity (Cross, Carreau); Darcy-Forchheimer; moving reference frame | Cross 1965, doi:10.1016/0095-8522(65)90022-x; porous and rotating: reference to add at annex B | Inelastic fluids only (no viscoelastic memory) | Field |
| Fluid-structure interaction | Partitioned coupling | Chourdakis et al. 2022 (as above) | Added-mass instability for light structures in dense fluids | Field |
| Particles carried by a fluid | Two-fluid averaged equations; CFD-DEM | Anderson & Jackson 1967, doi:10.1021/i160024a007; Crowe et al., *Multiphase Flows with Droplets and Particles*, 2nd ed. 2012 (ISBN 978-1-4398-4050-4); Cundall & Strack 1979, doi:10.1680/geot.1979.29.1.47 | Unresolved CFD-DEM needs cells larger than particles | Field |

### Materials and metallurgy

| Row | Model | Reference | Validity | Kind |
| --- | --- | --- | --- | --- |
| Phase diagrams and equilibrium fractions | CALPHAD Gibbs energy minimisation | Lukas, Fries & Sundman, *Computational Thermodynamics: The Calphad Method*, CUP 2007 (ISBN 978-0-521-86811-2) | Only as good as the assessed database and its composition range | Field-like (equilibrium solver) |
| Phase change during cooling and heating | JMAK (diffusional); Koistinen-Marburger (martensite) | Avrami 1939, doi:10.1063/1.1750380; Johnson & Mehl 1939, Trans. AIME 135, 416 (no DOI); Kolmogorov 1937, Izv. Akad. Nauk SSSR (no DOI); Koistinen & Marburger 1959, doi:10.1016/0001-6160(59)90170-1; Porter, Easterling & Sherif, 3rd ed. 2009 (ISBN 978-1-4200-6210-6) | JMAK: random nucleation, isothermal (additivity rule for cooling); K-M: athermal, fitted Ms | Field (Code_Aster) |
| Hardness after heat treatment | Mixture rule over phase hardnesses (Maynier type) | Maynier et al. 1978, in *Hardenability Concepts with Applications to Steel*, AIME, pp. 518-545 (no DOI); Totten (ed.), *Steel Heat Treatment*, 2nd ed. 2007 (ISBN 978-0-8493-8455-4) | Low-alloy steels in the composition range fitted | Calc on field output |
| Residual stress and distortion from quenching | Thermo-metallurgical-mechanical coupling with transformation plasticity | Totten (as above); Bhadeshia & Honeycombe, *Steels*, 4th ed. 2017 (ISBN 978-0-08-100270-4) | Transformation plasticity parameters per steel | Field |
| Carbon diffusion in case hardening | Fick's second law with concentration-dependent D | Fick 1855, doi:10.1002/andp.18551700105; Crank, *The Mathematics of Diffusion*, 2nd ed. (ISBN 978-0-19-853411-2) | Single-phase austenite; erf solution for constant D and surface concentration (a benchmark) | Field (or calc for the erf case) |
| Recrystallisation and grain growth | Sellars-type semi-empirical kinetics (JMAK form) | Sellars & Whiteman 1979, doi:10.1179/msc.1979.13.3-4.187; detail in the microstructure note | Fitted alloy and strain-rate range | Calc on field output |
| Grain structure from solidification | Cellular automaton coupled to the thermal field | Rappaz & Gandin 1993, doi:10.1016/0956-7151(93)90065-z | Grain envelope, not dendrite detail; nucleation parameters fitted | Field |
| Precipitation and ageing | Covered by the precipitation note | | | |

### Electromagnetics and particles

| Row | Model | Reference | Validity | Kind |
| --- | --- | --- | --- | --- |
| Static fields, eddy currents | Low-frequency (magneto-quasi-static) Maxwell | Jin (as above) | Displacement current neglected: object much smaller than the wavelength | Field |
| Radio-frequency waves and antennas | FDTD on a staggered grid | Yee 1966, doi:10.1109/TAP.1966.1138693; Taflove & Hagness, *Computational Electrodynamics*, 3rd ed. (ISBN 978-1-58053-832-9) | Courant limit on the step; staircase errors on curved surfaces | Field |
| Contact between grains | Hertz normal, Mindlin tangential | Hertz 1882 (as above); Mindlin 1949, doi:10.1115/1.4009973; Cundall & Strack 1979 (as above) | Elastic spheres, small overlap; rolling resistance is a separate model | Field |

### Machine elements and standard calculations

| Row | Model | Reference | Validity | Kind |
| --- | --- | --- | --- | --- |
| Gear tooth bending and contact stress | Lewis bending with velocity factor; AGMA or ISO 6336 rating | Lewis 1892, Proc. Engineers' Club of Philadelphia (no DOI); Shigley 10th ed. ch. 14; ISO 6336-1:2019 (paywalled) | ISO 6336-1:2019 states its validation range: normal pressure angle 15° to 25°, helix angle up to 30°, transverse contact ratio 1.0 to 2.5 (iso.org page, read 2026-12-03). Lewis: rough estimate, the book says not for important applications | Calc |
| Rolling bearing life | L10 = (C/P)^p | Lundberg & Palmgren 1949, doi:10.1115/1.4009930; ISO 281:2007 (paywalled); Zaretsky, NASA/TP-2013-215305 (public) | Basic rating life at 90 % reliability for conventional bearing steel and design (ISO 281:2007 abstract) | Calc |
| Shaft under combined load | Fatigue (Goodman, Gerber, ASME elliptic) with stress concentration | Shigley 10th ed. ch. 6-7; Pilkey & Pilkey, *Peterson's Stress Concentration Factors*, 3rd ed. 2008 (ISBN 978-0-470-04824-5); DIN 743 (paywalled) | Infinite or high-cycle life; notch factors from charts | Calc |
| Bolted joint | Joint diagram, frustum member stiffness, separation and fatigue | Shigley 10th ed. ch. 8; VDI 2230 Part 1 (paywalled) | Concentric, elastic joint; frustum half-angle 25° to 33° per Osgood as quoted by Shigley | Calc |
| Springs | Helical spring rate and stress with Wahl or Bergsträsser factor | Shigley 10th ed. ch. 10; EN 13906-1 (paywalled) | Spring index range given by the book (4 to 12, as quoted in course copies); static or Zimmerli fatigue | Calc |
| Belt and chain drives | Euler-Eytelwein (capstan) belt tension; chain rating tables | Shigley 10th ed. ch. 17 | Flat or V-belt without creep effects; chain ratings from manufacturer or standard tables | Calc |

### Points the detailed spec 7 should state

- **Each row cites one defining reference and one textbook,** with the DOI or ISBN, and states the validity range in the app's help text for that option.
- **A row's benchmark comes from its reference where possible:** Hertz for contact, Euler for buckling, the erf solution for diffusion, Sabine and Eyring for reverberation (unresearched domains note), the Shigley examples for machine elements (machine elements note).
- **Flow stress rows must carry the fitted range.** The Hensel-Spittel and Johnson-Cook coefficient sets state the strain, rate and temperature ranges; the app should warn when a run leaves them (the PyRolL trial in the machine elements note shows the exponential terms).

## Sources

- Crossref REST API, <https://api.crossref.org/works>, queried 2026-12-03 for each DOI above (title, journal, year and authors returned and compared).
- K10plus SRU catalogue, <https://sru.k10plus.de/opac-de-627>, queried 2026-12-03 for each ISBN above (title, author and edition returned and compared). The lookup script was a scratch helper outside the repository.
- ISO 6336-1:2019 and ISO 281:2007 pages on iso.org, read through a fetch tool on 2026-12-03 (abstracts quoted above).
- Johnson & Cook 1983 and Hensel & Spittel 1978 have no DOI; cited from the references in Johnson & Cook 1985 and in PyRolL's `freiberg_flow_stress` docstrings.

## Decision

Proposed (owner to confirm at each annex):

- **The table above is the reference column for spec 7 version 0.3.** Each row gets a "Reference" and a "Validity" column in the catalogue, or a link to this note.
- **Paywalled standards are cited, not reproduced.** The calculator rows cite the textbook form (Shigley, Lundberg-Palmgren) as the implemented model and name the standard as the design basis users may hold; see the machine elements note for the licence question.

Open questions:

- **Blocking:** none from this note alone.
- **Reversible:** the reference for porous media and rotating frames (annex B research); whether the help text quotes validity ranges word for word from paywalled standards (it should not; paraphrase).

## Tested

No engine was run for this note: it is a reference list. Each reference was checked against Crossref or K10plus as described in Sources. The rows' engines are tested in their annex notes and, for the new domains and machine elements, in `spec-7-unresearched-domains.md` and `spec-7-machine-elements.md`.
