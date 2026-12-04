# Spec 7 research: open material data that Ithax may redistribute

## Question

Spec 7's research item "Open material data" asks for sources of flow stress curves, transformation diagrams and thermodynamic databases that may be redistributed, with their licences. Its acceptance test asks for "a starter material library [that] covers the materials used in all templates, with the source of every value recorded". The owner's reference case is a rolling mill: flow stress of AA5052 aluminium and of steels, and roll materials. Which sources may Ithax ship from, on what terms, and how should a material record carry its source?

## Finding

Read on 2026-12-03. Terms were read where the page could be fetched; where it could not, the table says so. This is not legal advice.

### Sources by kind

| Kind | Source | Licence or terms, as read | What Ithax may ship |
| --- | --- | --- | --- |
| Thermodynamic database | MatCalc open databases `mc_fe` 2.062, `mc_al` 2.037, `mc_ni` 2.036 (TU Wien) | ODbL 1.0 for the database, DbCL 1.0 for its contents; statement in each file and on the download page | The files or derived subsets, with attribution, under ODbL (share-alike for derived databases). `mc_al` covers Al–Mg, relevant to AA5052. See `spec-6-annex-e-materials.md` |
| Thermodynamic database | Supplementary TDBs of journal papers, e.g. Naraghi et al. 2014 Fe–C | Per paper; Naraghi's is CC BY 4.0 per the ScienceDirect research-data box (page itself not readable here) | The file, with attribution, once the statement is confirmed |
| Thermodynamic database | NIMS CPDDB files; Hallstedt's Fe–C collection; COST 507 | NIMS copyright in headers; no licence in Hallstedt's files; COST 507 "may be used freely but on your own risk" | Not without permission (COST 507: ask a lawyer whether "used freely" includes redistribution) |
| Flow stress, constitutive constants | Open-access papers under CC BY 4.0 (MDPI *Materials* and *Metals*, *Scientific Reports*, many others); licence read from the PMC full-text XML `<license>` element | CC BY 4.0: copy and adapt with attribution | Coefficients and tables with attribution, DOI and table number. Examples read: AA5052 Arrhenius constants, as cast and homogenised (Materials 17 (2024) 3182, Table 3); Al-4.8Mg (AA5083-type) model constants (Materials 13 (2020) 4982, Tables 2–7); AA5754 Arrhenius constants (Metals 7 (2017) 331, Table 2, CC BY per the page text returned by search); AA5052-O at 293–473 K and 0.001–3000 s⁻¹ (Metals 13 (2023) 1948, CC BY per page text); DH460 continuous-cast steel, modified Johnson–Cook and Zerilli–Armstrong (Materials 18 (2025) 453, Tables 2–4) |
| Flow curves (raw data) | Zenodo datasets | Licence field read through the Zenodo API: CC BY 4.0 for AA6082 compression at 490–560 °C and 0.1–10 s⁻¹ (doi:10.5281/zenodo.6362950), C45 steel dynamic compression at high temperatures (doi:10.5281/zenodo.7445990), AA6061 hot torsion (doi:10.5281/zenodo.20697244), SS316L dynamic compression (doi:10.5281/zenodo.24204009); CC BY-SA 4.0 for HCT590X steel and EN AW-6014 across temperatures and strain rates (doi:10.5281/zenodo.21993433) | Curves with attribution; CC BY-SA requires the derived data set to stay CC BY-SA. No AA5052 or AA5083 hot flow-curve data set was found on Zenodo (query on "5052", "5083", "5754") |
| Flow stress | NIMS MatNavi | Self-use for education and R&D only; NIMS keeps control of the data; "acquisition of large amounts of data … is prohibited" (MatNavi terms and the August 2024 comparison table, as returned by search) | Nothing |
| Flow stress, data sets | NIMS Materials Data Repository (MDR) | Licence set per data set (MDR terms page exists; not read in full) | Per data set, after reading it |
| Properties | MatWeb | Terms page answered HTTP 403 to the research container; not read | Nothing until read; spec 7 already treats MatWeb as unusable |
| Properties | NIST Standard Reference Data (SRD) | Copyright secured under the Standard Reference Data Act (15 U.S.C. 290e); licensing per database at nist.gov/srd | Per SRD database licence |
| Properties | NIST data that is not SRD | Not subject to copyright in the United States; worldwide right to copy and modify; "explicitly acknowledge the National Institute of Standards and Technology as the source"; modified works carry a notice | Values with acknowledgement and a change notice |
| Properties | MMPDS (aerospace design allowables), Engineering ToolBox | Not read in this pass; MMPDS is sold | Nothing until read |
| Thermal properties | Zenodo, e.g. thermal conductivity of cast iron at various temperatures (doi:10.5281/zenodo.7239968, CC BY 4.0) | CC BY 4.0 | With attribution |
| Johnson–Cook constants | Johnson and Cook 1983, Proc. 7th Int. Symp. Ballistics, The Hague, 541–547 (no DOI; proceedings copyright) | Not read; the constants are facts in a short table, but the proceedings are not openly licensed | Ask a lawyer before copying the table; open-access papers under CC BY are the safe route |
| Transformation diagrams (CCT, TTT) | Proprietary atlases and JMatPro | Not read; sold | Nothing |
| Transformation diagrams | Collins, Piemonte, Taylor, Fellowes, supplementary data for "A Rapid, Open-Source CCT Predictor for Low Alloy Steels…" (doi:10.5281/zenodo.7770264) | CC BY 4.0 (Zenodo licence field); dilatometry, hardness, prior-austenite grain size, modelled CCT data and full chemical analyses | Measured CCT data and hardness with attribution: a candidate for the end-quench benchmark's steel |
| Transformation diagrams | Calculated from composition with closed-form models (Kirkaldy–Venugopalan, Andrews Ms) | Model equations are not copyright works; the coefficients come from the original papers | Calculator output, citing the model (see `spec-7-microstructure.md`) |
| Roll materials (high-chromium iron, high-speed steel, indefinite chill iron) | None found in this pass | — | A gap: the reference case needs elastic, thermal and wear data for roll materials |

### Facts, copyright and database rights

- **Facts are not copyright works in the United States.** A single published coefficient set is a fact; copyright protects the selection and arrangement of a compilation only where it is original (Feist Publications v. Rural Telephone Service, 499 U.S. 340 (1991)).
- **The EU has a separate database right.** Directive 96/9/EC, Article 7, gives the maker of a database a sui generis right against extraction or re-use of "a substantial part" where there was substantial investment in obtaining, verifying or presenting the contents. A handful of coefficients from one paper is unlikely to be substantial; copying a whole property database (MatWeb, MatNavi, MMPDS, an atlas of CCT diagrams) is the case the right was made for. Ithax is developed and used in the EU (owner's reference case), so this right applies.
- **Open licences cover both rights.** CC BY 4.0 licenses sui generis database rights as well as copyright (its section 4); ODbL is written for databases; DbCL licenses the individual contents. Data under these licences can be shipped with attribution, and ODbL adds share-alike for derived databases.
- **Where a lawyer is needed:** (1) whether coefficient tables copied from paywalled papers with attribution are acceptable in a shipped library; (2) whether ODbL share-alike on a derived database shipped inside an AGPL-3.0 product creates any obligation beyond publishing that database; (3) COST 507's "may be used freely".

### A material record format

One record per property value, so that every value carries its own source (spec 7 acceptance). Units are converted at load (CLAUDE.md: no unit strings past the model layer), so the record keeps the source's unit and the loader converts it.

| Field | Meaning | Example |
| --- | --- | --- |
| `material` | Library name and designation standard | `AA5083-type Al-4.8Mg` |
| `property` | Name from spec 7's property list | `activation_energy_hot_working` |
| `model` | For a constitutive or kinetic model: the model id and the coefficient's name in it | `arrhenius_sinh` / `Q` |
| `value` | Number as printed | `174.7` |
| `unit` | Unit as printed | `kJ/mol` |
| `valid` | Ranges over which the source fitted it: temperature, strain rate, strain, composition | `{"temperature": [553.15, 793.15], "strain_rate": [0.01, 10]}` (from 280–520 °C, 0.01–10 s⁻¹) |
| `source` | DOI or URL, and where in the source: table, equation, figure | `doi:10.3390/ma13214982`, `section 3.2 text` |
| `licence` | SPDX id or terms name of the source | `CC-BY-4.0` |
| `read` | Date the value was copied, and by whom (session) | `2026-12-03` |
| `checked` | Calculator check that reproduces a printed value from this record, if any | `spec-7-trials/flow-stress: Table 2 reproduced` |
| `note` | Known errata in the source | `Table 3's 460 °C column is Eq. 14 at 440 °C` |

Example in the spec 1 JSON style (written and read only through `ithax.strict_json`):

```json
{"material": "AA5083-type Al-4.8Mg", "property": "activation_energy_hot_working",
 "model": {"id": "arrhenius_sinh", "coefficient": "Q"}, "value": 174.7, "unit": "kJ/mol",
 "valid": {"temperature": {"min": 553.15, "max": 793.15, "unit": "K"},
           "strain_rate": {"min": 0.01, "max": 10, "unit": "1/s"}},
 "source": {"doi": "10.3390/ma13214982", "where": "section 3.2"},
 "licence": "CC-BY-4.0", "read": "2026-12-03", "checked": "spec-7-trials/flow-stress"}
```

### What the calculator trial showed about published coefficients

`spec-7-trials/flow-stress/trial_al48mg.py` reproduces the printed tables of Dai et al. 2020 from the paper's own equations (`output.txt`):

- Table 2 (ln Z with the average Q = 174.7 kJ/mol): 20 of 20 values reproduced.
- Table 4 (ln Z with Q from Eq. 14): 20 of 20 with K = °C + 273 (17 of 20 with 273.15).
- Table 3 (Q from Eq. 14): 16 of 20; the four values printed under 460 °C are Eq. 14 evaluated at 440 °C (183.4, 170.6, 157.8, 145.0 reproduced exactly), while Table 4 at 460 °C uses the correct Q.
- Table 5 (critical strain from Eq. 16): 0 of 12; Eq. 16 as printed does not give the table.
- Eq. 24 and Table 6 disagree on the sign of one coefficient (−0.18729 in Eq. 24, +0.18729 in Table 6); at 400 °C and 10 s⁻¹, σ_sat is 156.89 MPa with Table 6's sign and 154.91 MPa with Eq. 24's. The paper prints no flow-stress value to decide between them, so the trial evaluates Eq. 24 (σ = 118.09 MPa at strain 0.1, 400 °C, 1 s⁻¹) without a check.

So a published coefficient set can carry typing errors that only a reproduction finds. Each coefficient set entered into the library should come with a calculator check against a value printed in the same source, and a set that cannot be checked is marked unchecked.

## Sources

- MatCalc open databases page <https://www.matcalc.at/index.php/databases/open-databases> and file headers, read 2026-12-03.
- PMC full-text XML through the PMC OAI service (`https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/`), read 2026-12-03, licence element of each: Q. Dai et al., Materials 13 (2020) 4982, doi:10.3390/ma13214982 (PMC7663936); "Hot Deformation Constitutive Analysis and Processing Maps of Ultrasonic Melt Treated A5052 Alloy", Materials 17 (2024) 3182, doi:10.3390/ma17133182 (PMC11242539); "Research on Constitutive Modeling of DH460 Continuous Casting Steel with the Solidification End Reduction Process", Materials 18 (2025) 453, doi:10.3390/ma18020453 (PMC11767051); Materials 12 (2019) 2327, doi:10.3390/ma12142327 (PMC6678647).
- C.-Q. Huang, L. Liu, Metals 7 (2017) 331, doi:10.3390/met7090331; H. Ma et al., Metals 13 (2023) 1948, doi:10.3390/met13121948: licence lines as returned by search on 2026-12-03 (mdpi.com answered HTTP 403 to the container).
- Zenodo REST API `https://zenodo.org/api/records`, searches and record metadata, read 2026-12-03 (records cited in the table).
- NIMS: MatNavi terms comparison table <https://mits.nims.go.jp/MatNavi_agreement_comparative_table_20240801_en.pdf>; MDR terms <https://mdr.nims.go.jp/terms>; NIMS site policy <https://www.nims.go.jp/eng/siteinfo/site-policy.html>; as returned by search on 2026-12-03, not read in full.
- NIST, "Copyright, Fair Use, and Licensing Statements for SRD, Data, Software, and Technical Series Publications", <https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications>, read 2026-12-03.
- MatWeb terms <https://www.matweb.com/reference/terms.aspx>: HTTP 403, not read.
- Directive 96/9/EC of the European Parliament and of the Council of 11 March 1996 on the legal protection of databases, Article 7. Feist Publications, Inc. v. Rural Telephone Service Co., 499 U.S. 340 (1991). Creative Commons Attribution 4.0 International, section 4 (sui generis database rights). Open Data Commons ODbL 1.0 and DbCL 1.0.
- G. R. Johnson, W. H. Cook, "A constitutive model and data for metals subjected to large strains, high strain rates and high temperatures", Proc. 7th Int. Symp. on Ballistics, The Hague (1983) 541–547 (not read).

## Decision

Proposed (owner to confirm):

- **Licence classes for the starter library.** Accept CC0, CC BY 4.0, public-domain (non-SRD NIST) and ODbL/DbCL sources; accept CC BY-SA only for data kept in a separate file under the same licence; refuse "self-use only" sources (MatNavi), sources whose terms could not be read, and paywalled tables until the lawyer has answered.
- **One record per value**, in the format above, with `source`, `licence`, `read` and `checked` required. The loader rejects a library value without a source (an issue with a code, per spec 1).
- **A calculator check per coefficient set** against a value printed in the same source, as in the trial. Errata found are recorded in the record's `note`, never silently corrected.
- **Starter library for the rolling-mill case:** AA5052 hot flow from the CC BY Arrhenius constants (Materials 17 (2024) 3182, Table 3) and AA5083-type from Dai et al. 2020; steel hot flow from a CC BY C–Mn source still to be chosen; roll materials are a gap.

Open questions:

- **Blocking (licence acceptance):** the licence classes above, in particular ODbL and CC BY-SA. Options: (a) as proposed; (b) CC0 and CC BY only; (c) no bundled data, the user supplies every value. Recommended default (a), effective when the annex E spec is written, subject to the lawyer review.
- **Blocking (user-visible answer):** whether the library may hold coefficients copied, with attribution, from paywalled papers (facts versus the EU database right). Default: no, until a lawyer confirms.
- **Reversible:** roll-material data: search CC BY papers on high-chromium iron and high-speed steel rolls, or ask the owner for supplier data sheets that may be shipped.
- **Reversible:** whether the record format is one JSON file per material or one table per property.

## Tested

`docs/research/spec-7-trials/flow-stress/trial_al48mg.py` (standard library only), output in `output.txt`. Results as listed under "What the calculator trial showed". The source search used the Europe PMC and Zenodo APIs; no data set was downloaded in full.
