# Product strategy and competition

## Verdict
Ithax has a real opening, but a narrow one: a free, private, commercially usable desktop tool that answers one operations question honestly and in plain words. It has no evidence of users yet: 0 stars, and each published file downloaded 1 to 3 times. Seventeen more milestones are planned before Phase 3, and none requires a person outside the project to try it. The AI advantage in the plan has mostly gone: AnyLogic, Plant Simulation and Stella now ship assistants. **Fix first:** after the council's P0 faults, put a Windows preview and ten outside people ahead of any new domain, and let the public report bugs now.

## Keep
1. **Free for commercial use, with no size cap and no account.** I found no free edition of a commercial process simulator that offers all three.
2. **Honest results:** intervals, "best found" wording, benchmarks with published answers.
3. **Simulation, optimisation and readable files in one offline app.**
4. **Lessons.** The journeys seat found the guided lesson to be the one journey that passed cleanly.
5. **Public decision records and changelog.** They already meet much of what journals and funders ask for.

## Findings

| Id | Sev | Finding | Evidence | Status | Fix | Size | Where |
|---|---|---|---|---|---|---|---|
| PRO-1 | P1 | **Nothing planned puts the product in front of real people.** The beta gate is agent walkthroughs. The three outside testers come after physics and surrogates and have no milestone. | `gh api`, 25 Dec 2026: 0 stars, 0 forks, 1 to 3 downloads per file. The newest 100 issues and PRs: 99 by the owner's account, 1 by Dependabot. Build guide "Beta" row; #126 | TRACKED BUT WRONG (#126, #601, C3) | Ten outside people before beta: 4 students, 2 lecturers, 4 small-business planners. Watch each for 30 minutes. This gates the tag. | M | Beta |
| PRO-2 | P1 | **There is no definition of v1, and nothing measures "excellent".** Success measures have no targets and gate nothing until after Phase 3. v0.2.0 waits behind physical models, multibody and reliability. | Spec 0 "Success measures"; #206; guide rows M23i to M34 | TRACKED BUT WRONG (#206) | Adopt the 1.0 scorecard and release table below | S to decide | Now |
| PRO-3 | P1 | **"An assistant can build your model" no longer sets Ithax apart.** AnyLogic has an assistant that drafts models and accepts the user's own Claude, ChatGPT, Gemini or private model. Since 15 Dec 2026 external agents can build whole models through its Python API, free in all editions until June 2027. | [8.9.10](https://www.anylogic.com/blog/anylogic-8-9-10-boost-productivity-with-the-new-ai-assistant/), [8.9.11](https://www.anylogic.com/blog/anylogic-8-9-11-full-design-time-api/), [release notes](https://anylogic.help/anylogic/introduction/release-notes.html) | NEW | Compete on *checked* AI work: validated edits, a review of each change, a seed and evidence. Publish the MCP trials as a repeatable benchmark. Bring "Connect an assistant" (#608) forward from M28. | S to M | 0.2 |
| PRO-4 | P1 | **C9 closes more than it needs to.** It is written as "no outside contributors until Phase 4", and outside bug reports were also declined for v0.2.0. Yet GitHub already limits pull requests to collaborators while issues are open to everyone. Outsiders are allowed to report, but nobody tells them so. | `gh api`: `pull_request_creation_policy: collaborators_only`, `has_issues: true`; `docs/decisions/2026-12-17-replan-releases.md:50` | TRACKED BUT WRONG (C9, #131) | Reopen C9. Use the staged opening below. Keep code closed for now. | S | Now |
| PRO-5 | P1 | **The front page describes a different product.** The README says Phase 1 is complete as of November, sends users to a CI artifact "until releases are published" although two pre-releases exist, and offers no picture. It does not mention system dynamics or agents. | `README.md`; no screenshot file in the repository; releases API. Extends SWE-11 | NEW in part | Rewrite: one sentence, one picture, three questions it answers, download, limits, how to report a fault | S | Now |
| PRO-6 | P1 | **There is no user manual.** I found no guide for users among the 321 Markdown files under `docs/`; the only user text is the lessons and the install notes. In-app help is #611, in the last Phase 2 milestone. | `docs/`; #611 in M29 | TRACKED BUT WRONG (too late, in-app only) | A small docs site: Start, 6 how-tos, 1 page per block generated from the catalogue, "How far to trust a result", FAQ. Open it offline from Help. | M | 0.2 |
| PRO-7 | P1 | **The promise is wider than the product can earn.** "Processes, machines and materials" and "every domain is in scope" invite comparison with COMSOL and FlexSim, where Ithax loses. | Spec 0 "Scope"; README line 1; the physics and simulation seats reach the same view | NEW | Adopt the message and the "does not claim" list below | S | Now |
| PRO-8 | P2 | **The templates' licence appears to contradict the promise that users own their models.** All 12 templates are marked AGPL-3.0-only, and Build mode starts from a template. A company could fairly ask whether its edited copy is covered. This is not legal advice. | `templates/*/template.json`, `licence`; spec 0 "It does not cover user work" | NEW | Put template models, examples and the format schema under CC0 or a permissive licence, and lessons under CC BY. Say so in the app. Include it in the lawyer's review. | S | Before beta |
| PRO-9 | P2 | **The name check has been overtaken by events.** It was due "before any public release"; two public pre-releases exist. `ithax.com`, `.org`, `.dev` and `.app` are registered, and `ithax.dev` shows an "Ithax Project, under construction" page. I could not tell who holds them; it may be the owner. Itasca, a long-standing numerical simulation vendor, sounds similar. | C8; RDAP lookups 25 Dec 2026; [Itasca](https://www.itascacg.com/software). `ithax.io` had no record; PyPI and npm have no package of that name | TRACKED BUT WRONG (#102) | Do the search now, before any announcement. If clear, secure one domain and the package names. A rename costs little today. | S | Now |
| PRO-10 | P2 | **AI authorship is not disclosed, and it affects funding, journals and trust.** GitHub credits 456 commits to `claude` and 382 to the owner. JOSS requires a disclosure stating that humans reviewed the work and made the core design decisions. NLnet asks about AI code in its form. | `gh api .../contributors`; [JOSS](https://joss.readthedocs.io/en/latest/submitting.html); [NLnet](https://nlnet.nl/propose/) | NEW | A plain page, "How Ithax is built and checked": who decides, what AI writes, what the benchmarks prove. | S | Before beta |
| PRO-11 | P2 | **Teaching is the most winnable audience and has no owner in the plan.** Lessons exist, but there is no teacher guide, slides, assignments or class install. Agrees with the journeys seat. | Guide table; journeys 24, 25, 44 | NEW | A course pack for one subject, "Queues and capacity": 4 lessons, answers, one-file hand-in. Pilot with 2 lecturers. | M | 0.2 |
| PRO-12 | P2 | **Researchers cannot cite Ithax.** There is no `CITATION.cff` and no DOI. JOSS also needs over six months of public development, evidence of research use, a CONTRIBUTING file, and an issue tracker open to individuals. | Repository root; [JOSS](https://joss.readthedocs.io/en/latest/submitting.html); [Zenodo through GitHub](https://docs.github.com/en/repositories/archiving-a-github-repository/referencing-and-citing-content) | NEW | `CITATION.cff` now; Zenodo at 0.2. JOSS after May 2027 at the earliest, and only once someone has used it for research. | S | 0.2, 1.0 |
| PRO-13 | P2 | **One person is the whole project.** The stated answer is that the repository holds the knowledge. That does not help if releases, the domain or security reports stall. | Spec 0 "Risks" | TRACKED BUT TOO SMALL | Name one trusted deputy with release and security access, write a one-page succession note, and aim for a second maintainer by 1.0 | S | Beta |
| PRO-14 | P3 | **GitHub presence is minimal.** The description is "Lowcode tool for simulation, modeling and optimisation". There are no topics, homepage or Discussions. Private vulnerability reporting is off, GitHub's community score is 57%, and the bug form does not ask for a version. An unused duplicate draft of `v0.2.0-alpha.2` remains. | `gh api`, 25 Dec 2026 | NEW | Settings and templates, about an hour | S | Now |

## Competitor matrix (25 Dec 2026)

**O** = page opened in this session. **S** = seen only in search results, not opened. "30 minutes" is my judgement from the vendors' material, because I ran none of these products.

| Product | Price and free tier | Platforms | A beginner in 30 minutes | Open? | AI access |
|---|---|---|---|---|---|
| **AnyLogic PLE** | Free for learning and evaluation. 10 agent types, 200 blocks per agent, 50,000 created agents, 5 model hours outside the process library [O](https://anylogic.help/anylogic/ui/editions.html). Professional by quote [O](https://www.anylogic.com/downloads/) | Windows, Mac, Linux; [browser](https://www.anylogic.com/features/cloud/) O | An animated queue model, or an AI draft | No | Assistant, own LLM, agent API; O above |
| **Simio** | 30-day trial, tied to one machine [O](https://www.simio.com/trial-edition-download/); Personal Edition deprecated [S](https://cdn.simio.com/assets/software/releaseNotes/historical/SimioHistoricalReleaseNotes.pdf) | Unverified | A 3D line | No | Third-party add-in only, S; official unverified |
| **Arena** | Free trial or student version with limited size [S](https://www.rockwellautomation.com/en-mde/products/software/arena-simulation/buying-options/download.html); the often-quoted 150 entities is unverified | Unverified | A flowchart model from the textbook | No | Unverified |
| **FlexSim** | Express: 30 objects, 35 activities, no experimenter [S](https://flexsim.cloud.answerhub.com/articles/65811/flexsim-features-by-license-type.html), possibly dated; price unverified | Unverified | An impressive 3D scene | No | Unverified |
| **Simul8** | By quote [O](https://www.simul8.com/pricing); student price unverified | Desktop or cloud O | A simple line | No | Machine learning in the top plan O; assistant unverified |
| **Plant Simulation** | Students free, 80 objects, no commercial use [O](https://resources.sw.siemens.com/en-US/download-tecnomatix-plant-simulation-student-software) | Windows O | A small line | No | Copilot writes SimTalk code; own LLM possible [S](https://blogs.sw.siemens.com/tecnomatix/ai-for-discrete-event-simulation-how-plant-simulation-x-copilot-accelerates-simtalk-programming/) |
| **JaamSim** | Free, no limit stated; Pro adds vehicles, material flow and maps [O](https://jaamsim.com/) | Windows; jar for Mac and Linux; 2026-09 [O](https://jaamsim.com/downloads.html) | A 3D queue, with a technical interface | Apache-2.0 O | None mentioned O |
| **Gurobi** | Academic free and unlimited [O](https://www.gurobi.com/academia/academic-program-and-licenses/); commercial by quote | Unverified | Little without code | No | Unverified |
| **AMPL** | Community Edition: free, no size limit, learning and prototyping [O](https://ampl.com/ce/) | Unverified | A small model, in its language | No | Unverified |
| **Hexaly** | Free for students and academics; business by quote [O](https://www.hexaly.com/pricing) | Unverified | Little without code | No | Unverified |
| **OR-Tools** | Free, 9.15 [O](https://pypi.org/pypi/ortools/json) | Library | Little without code | Apache-2.0 O | Through a coding assistant |
| **Excel Solver, OpenSolver** | Solver 200 variables [S](https://solver.com/standard-excel-solver-dealing-problem-size-limits). OpenSolver free, no size limit, last stable release March 2020 [O](https://opensolver.org/) | Excel | **A real plan in the user's own sheet** | OpenSolver GPL O | Unverified |
| **KNIME** | Desktop free; Business and Enterprise by quote [O](https://www.knime.com/pricing) | Windows, Mac, Linux [O](https://www.knime.com/downloads) | A data workflow, not a simulation | Open source O | AI gateway in paid plans O |
| **Vensim** | PLE free for academic use, $50 otherwise; Pro $1,195; DSS $1,995 [O](https://vensim.com/purchase/) | Unverified | A stock-and-flow model | No | Unverified |
| **Stella** | Professional $2,999, Architect $3,999 [O](https://iseesystems.com/resources/download/misc/pricing-list-2026.pdf) | Unverified | A stock-and-flow model from text | No | Several assistants [O](https://systemdynamics.org/project/ai-assistants/) |
| **Insight Maker** | Free [O](https://insightmaker.com/) | Browser, no install | **A shared model by link** | "Open code" O | None mentioned |
| **NetLogo** | Free | Desktop and [web](https://www.netlogo.org/) O | A library model run and changed | GPL-2.0-or-later [O](https://docs.netlogo.org/copyright.html) | Unverified |
| **Mesa** | Free, 3.5.5 [O](https://pypi.org/pypi/mesa/json) | Python library | Little without code | Apache-2.0 [O](https://mesa.readthedocs.io/latest/) | Through a coding assistant |
| **SimScale** | Free: 10 full simulations, 2,000 core hours, no private projects [O](https://www.simscale.com/pricing/) | Browser | A guided flow or stress case | No | Limited agentic AI in the free plan O |
| **COMSOL** | By quote, no free tier shown [O](https://www.comsol.com/products/licensing) | Clusters on Windows and Linux O; desktop list unverified | Little | No | Unverified |
| **Ansys Discovery student** | Free, 12 months, education only; 128,000 structural nodes, 1 million fluid cells [O](https://ansys.synopsys.com/academic/students/ansys-discovery-student) | Windows with NVIDIA graphics | A stress picture | No | Unverified |
| **FreeCAD** | Free, 26.3 of 3 Dec 2026 [O](https://www.freecad.org/downloads.php) | Windows, Mac, Linux | A part; analysis takes longer | LGPL-2.0-or-later O | Unverified |
| **Text2Sim** (AI-native) | Free; queues and system dynamics through an assistant [O](https://github.com/IamCatoBot/text2sim-MCP-server); 26 stars | MCP client | A model by conversation, no screen | MIT O | It is the AI access |
| **Ithax today** | Free, commercial use allowed, no cap | Linux only | The lesson; own model only partly (journeys seat) | AGPL-3.0-only | MCP, own assistant |

**What this shows.** Browser access and AI drafting are becoming normal. "Free" alone does not win, because JaamSim, NetLogo, Insight Maker and OpenSolver are free too. The unfilled combination is no code, commercial use, private data, honest statistics, and simulation joined to optimisation. It has no value to the 76% of desktops on Windows (packages seat) until Ithax runs there.

### Where Ithax can be the best choice

| When | Named user | Best choice for | Conditions |
|---|---|---|---|
| 6 months | Lecturer of a first operations or queueing course | Lessons students can run offline, at no cost, and check against theory | Windows preview, course pack, one-file hand-in |
| 6 months | Manager of a clinic, shop or call centre with one waiting question | "One more person or machine?", with a range and no cloud upload | SIM-1, JRN-1 to 3, SIM-4 |
| 6 months | Developer or analyst using an assistant | Checked, repeatable models built through MCP | PRO-3 |
| 18 months | Planner at a firm of 10 to 200 people who has outgrown Excel Solver | Plan or schedule from a sheet, explain why it fails, test it under variability | OPT-1, OPT-4, JRN-9, scheduling, ARC-3 |
| 18 months | Student of operations research | One tool from queue to plan to schedule | The same |

**Do not claim:** 3D material handling (FlexSim, Simio, AnyLogic); large or fast optimisation (Gurobi, Hexaly); spatial agent models (NetLogo); a planning system of record (frePPLe and larger suites); specialist CFD or FEA (Ansys, COMSOL, SimScale); safety-critical, clinical or structural sign-off. State these on the website. It earns trust.

## Positioning
- **Line:** "Find out before you spend. Ithax tests a change to your queue, line or plan on your own computer, free, and tells you how sure it is."
- **For lecturers:** "Free simulation and optimisation for your whole class, checked against the textbook."
- **Avoid:** "low-code", "digital twin", "all domains", "AI-powered".
- **Website:** one page with a 60-second silent screen recording, three questions as entry points, download, docs, limits. GitHub Pages is enough.
- **Gallery:** each template as a page with its question, picture, answer, source and file. Start with 10 excellent ones, not 50.
- **Comparisons:** honest "Ithax or JaamSim?" and "Ithax or Excel Solver?" pages, including when to choose the other.
- **Translations:** prepare the text now (DSN-9), then add one language, chosen by the first pilot lecturer.

## Community, licence and money

**Is C9 compatible with "excellent and available to all"?** Partly. Being closed to outside *code* is legitimate and protects a single maintainer. Being closed to *people* until after CFD and clusters is not compatible: users find the wrong answers, and teachers need to be heard. **Minimum safe opening:**

| Stage | Open | Needed first |
|---|---|---|
| A. Now | Bug reports, questions, private security reports | README, `SECURITY.md`, a short `CONTRIBUTING.md` saying "reports yes, code not yet", code of conduct, bug form with version. Promise a reply within 7 days, not a fix |
| B. 0.2 | Templates, lessons, translations, model files that give wrong answers | Permissive content licence (PRO-8); sign-off on each contribution; a gallery checklist |
| C. 1.0 | Small code fixes on issues marked for it, by invitation | Sign-off, licence choice made, second maintainer, checks that pass from the README alone |

- **Sign-off or agreement:** choose the Developer Certificate of Origin, not a contributor agreement, unless the owner intends to sell a separate licence. An agreement adds friction and signals that the terms may change.
- **"Or later":** decide before stage B, while there are few rights holders to ask.
- **AGPL:** keep it. It fits the owner's aim. Know the cost: [Google's policy](https://opensource.google/docs/using/agpl-policy/) (S) bans it at work without approval. A short "using Ithax at work" page helps.

| Funding | Checked today | Advice |
|---|---|---|
| GitHub Sponsors | No fee on personal sponsorships; supported regions only [O](https://docs.github.com/en/sponsors/getting-started-with-github-sponsors/about-github-sponsors) | Turn on at 0.2. Expect little |
| NLnet | €5,000 to €50,000; next deadline 3 Jan 2027, noon CET; proposals written by humans; EU funds need a European dimension [O](https://nlnet.nl/propose/) | Skip this round. Apply later for one bounded piece, such as an open model format or accessibility |
| NumFOCUS | New applications are paused; needs more than one contributor and distributed decisions [O](https://numfocus.org/projects-overview) | Not before 1.0 |
| Teaching or small-firm pilots | Not researched | Most natural long-term income: paid workshops and support, no closed features |

## Future state: the release roadmap

**Rule:** a release has one named user and one promise. A domain enters a release only when it passes the same first-use test as the queue lesson.

| Release | Named user and promise | Contains | Leaves out | Gate |
|---|---|---|---|---|
| **0.2 beta: "True"** | Ten invited people. "It will not mislead you." | All P0s; JRN-3 to 5; SWE-1 to 4; DSN-1; PRF-1; M21c; the faults in M23i; Windows CI and browser preview; stage A | M23i's remaining polish; full M23a | 8 of 10 finish; no false answer seen |
| **0.2: "One question"** | Lecturer; clinic or shop manager. "Know if one more will help." | Percentiles and service level, opening hours, run overlay, comparison, one-file sharing, one-page report, docs site, course pack, Windows package, #608 | System dynamics and agents stay "experimental" | 2 pilot courses; 3 real decisions written up |
| **0.3: "A plan that works"** | Small-firm planner. "From my sheet to a plan I can defend." | Sheet to plan, reasons for infeasibility, what-if, small M32, M31 scheduling with Gantt, plan tested by simulation | Routing, forecasting, very large models | 5 planners use their own data |
| **0.4: "Real processes"** | Process improvement analyst. "My line, not a toy." | Service time by item, set-ups, priorities, sub-models, traces, the M26 study screen; M23a for system dynamics | Multibody, physical models | 3 published models reproduced |
| **1.0: "Excellent"** | All of the above. "Safe to rely on, easy to leave." | Format promise, signed Windows installer, accessibility, second maintainer, stage C; JOSS if research use exists | Any new domain | The scorecard |
| **1.x** | Chosen by users: forecasting, routing, physical models, or "Will this part hold?" | One at a time, each with a named pilot | Everything without a pilot | Same first-use test |

**Changes to today's table**
- **Cut from the road to 1.0:** M25a, M33, M34, and M24's reliability, fault-tree and ergonomics calculators. Keep M24's inventory calculators for 0.3.
- **Move after 1.0:** M25 and all of Phase 3.
- **Replace:** M27 (WSL 2) with a native Windows package, as PKG-1 proposes.
- **Dissolve:** M28 and M29 into each release. Hardening, help and names cannot wait for the end.
- **Merge:** the useful parts of M21a and M21b into 0.2 and 0.3.
- **Pull forward:** M31; #126; #611.

This reopens the owner's order of 17 December 2026. It also differs from two other seats: the design seat wants M23a before beta, and the physics seat wants a part check straight after M29. My reason is focus. A user who gets one trustworthy answer returns, and a user who finds six unfinished domains does not. The cost is real: system dynamics and agents, already built, stay in the background for longer.

**"Excellent" means, at 1.0:**

| Measure | Target |
|---|---|
| Truth | No open P0. Every wrong answer ever found has a permanent test |
| First use | 8 of 10 new Windows users answer *their own* question within 30 minutes, unaided |
| Understanding | 8 of 10 then state the right conclusion and its uncertainty |
| Against rivals | On 6 fixed tasks with new users, faster or more often correct than AnyLogic PLE, JaamSim and Excel Solver on at least 4. Publish all 6 |
| Use | 5 courses for a full term; 10 organisations with a real decision; 3 public write-ups |
| Reliability | Every 0.2 project opens with the same answers, or says why not; the performance seat's budgets met on 4 cores and 8 GB |
| Care | Median first reply within 7 days; two people able to release |

These are proposed targets, not measurements. Ithax sends no usage data, so they need testers and pilots. Stars and milestone counts are not on the list.

## Packages
None to add for this area. A docs site generator is a development tool only; choose it when PRO-6 starts.

## Journeys
The journeys seat's set covers most needs. Five are missing:

| Persona | Task | Done when |
|---|---|---|
| Visitor | Decide from the website or README if this is for them | Within 60 seconds says what it does and does not do |
| Windows student | Download to first lesson result, on their own laptop | Under 10 minutes, no terminal |
| Any user | Report a wrong answer | Version, model and seed attached in 3 minutes, private data left out by choice |
| Company employee | Get approval to use it at work | Licence, data and network questions answered on one page |
| Template author | Offer a model to the gallery | Checklist passed and credited, no code |

## Not checked
- I ran no competitor. No prices were found for the products marked by quote or unverified, and cells marked S rest on search summaries.
- Trademark registers were not searched, only domains, package names and one web search. Domain holders are unknown.
- Whether the AI assistant works in AnyLogic PLE: the vendor's page does not say.
- The legal points (templates, licence choice, AI-written code) need a lawyer.
- No lecturer, planner or student was interviewed. The audience ranking is judgement until PRO-1 is done.
