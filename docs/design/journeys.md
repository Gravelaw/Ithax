# Journeys in full

Seven journeys of `docs/release/journey-map.md`, drawn step by step. The expert council's
user researcher drew the first five on 2026-12-25. The bakery, the clinic and the small manufacturer were
walked in the app on `main` e61ea2a; the teacher's stopped at its first step, and the design engineer's needs
Phase 3. The last two come from the owner's requests on blending and are not walked: the screens they need
are planned in spec 8.

"Thinks or feels" is a designer's reading of the persona, not something a user said. The outside testers of
#828 are the first real check. When a screen on a path changes, its row here changes in the same pull request.

### 19. Bakery owner: "Do I need a second oven?"
| Stage | Goal | Action | Screen | Thinks or feels | Pain today | Opportunity | Measure |
|---|---|---|---|---|---|---|---|
| Arrive | See if this is for me | Reads two cards | Home | "I have a question, not a model" | Build offers coffee tills | "Do I need another machine?" with the user's words | Right start in 1 click |
| Describe | Draw the bakery | Drops and names blocks | Canvas | "Why is it red already?" | 8 errors; names refused late | Calm "to fill in" list; free names | 0 errors before Run |
| Real hours | Open 06:00 to 14:00 | Adds a shift | Side panel | "Where is the clock?" | Shift for one block; hours from midnight | One "opening hours" for the model | One field pair |
| First answer | Know today's output | Runs | Results | Worried: "We do keep up!" | The run missed most of the shift | Whole days; loads per day first | First answer true |
| Ask | Try two ovens | Raises capacity | Canvas | "So it makes no difference" | **Wrong conclusion** | "Try a change" on the oven sets the shift too | Right on first try |
| Decide | Is it worth it? | Compares | Results | Wants money, not waits | 1.7 days' wait; no cost | Extra loads × margin against oven cost | Decision in one sentence |

### 20. Clinic manager: from a visits file to staffing
| Stage | Goal | Action | Screen | Thinks or feels | Pain today | Opportunity | Measure |
|---|---|---|---|---|---|---|---|
| Bring data | Use what I have | Imports the export | Data | "It is all there" | Timestamp and "n/a" columns become text | "861 of 862 rows are numbers; ignore row 78?" | 0 trips to Excel |
| Understand | Busy hours, visit length | Fits a column | Data | Reassured by the curve | No arrivals by hour | Arrivals per hour chart, used directly | Pattern in the model |
| Build | My clinic | Uses template | Canvas | "Why does it say till?" | Shop words; 200 h nonstop | Clinic words; opening hours from the file | 0 foreign words |
| Compare | 2 or 3 doctors | Adds options | Experiment | Confident | A hidden search replaces both | Options win over a search | Both options shown as typed |
| Trust | Is it like real life? | Looks for a check | Results | Doubtful | False "cannot keep up"; no check against measured waits | "Your file says 18 min, the model says 19.7" | Difference shown |
| Persuade | Convince the board | Exports | PDF | Exposed | No inputs; zip carries patient rows | One-page report; data left out by choice | Shared with no patient data |

### 23. Small manufacturer: plan, break, understand, fix
| Stage | Goal | Action | Screen | Thinks or feels | Pain today | Opportunity | Measure |
|---|---|---|---|---|---|---|---|
| Bring data | Start from my sheet | Imports, pastes | Data, Canvas | "It read it. Now what?" | Only distribution fitting | Sheet to plan in one step | 0 cells retyped |
| Check | Is it my problem? | Reads the goal line | Canvas | Pleased: "that is it" | 0 is not the default minimum | Say "at least 0, any amount" in words | 0 negative plans |
| Answer | What to make | Runs | Results | "Minus 8 cabinets?" Trust gone | Nonsense stated firmly | Whole units; profit in money | Usable without editing |
| Break | Accept a big order | Sets minimums | Canvas | Hopeful | Nothing until Run | Show hours needed against available | Seen before Run |
| Diagnose | Why impossible? | Reads Results | Results | Stuck, blames self | One sentence, no cause | "Welding is 6 hours short with these three minimums" | Cause named in 10 s |
| Fix | What must give? | Guesses | Canvas | Tired | Trial and error | "Smallest change that works", one click | 1 try |

### 24. Teacher: one epidemic, two ways
| Stage | Goal | Action | Screen | Thinks or feels | Pain today | Opportunity | Measure |
|---|---|---|---|---|---|---|---|
| Prepare | Find an SIR model | Searches Home | Home | "Surely this has one" | Hidden; no search | Subject filter; paired lesson | Found in 30 s |
| Averages | Show flows | Draws stocks | Canvas | Expects textbook boxes | Cannot start one | Stock-and-flow notation (M23a) | Matches the textbook picture |
| Individuals | Same rates, people | Switches view | Canvas | Curious | Separate, unlinked model | "Make the agent version" with the same numbers | Same inputs, checked |
| Compare | Curves together | Overlays | Results | This is the lesson | One run per page | Smooth curve over 30 random ones | One chart |
| Teach | Let the class try | Shares | File | Nervous about 30 laptops | Zip will not open | One lesson file | Class running in 5 min |
| Mark | See who understood | Collects | none | Dread | Copies refused | A list of answers and explanations | 30 in 10 min |

### 38. Design engineer: STEP bracket to a stress I can trust (Phase 3)
| Stage | Goal | Action | Screen | Thinks or feels | Pain expected | Opportunity | Measure |
|---|---|---|---|---|---|---|---|
| Install | Get the solver | Chooses "Structures" | Settings | Wary of a large download | Engine on request; licences | Size, licence and time before the click | Working in 10 min |
| Import | See my part | Opens STEP | 3D view | "Units?" | Wrong scale unnoticed | Show overall size and ask | Size confirmed |
| Name | Where held, where loaded | Clicks faces | 3D view | At ease | Names lost when shape changes | Rules that survive a rebuild | Kept after a change |
| Prepare | Will it run here? | Picks coarse or fine | Prepare | Afraid of freezing the laptop | Cost unknown | Memory and time before Run | Within a factor of 2 |
| Solve | Peak stress | Runs | Monitor, viewer | Impressed by colours | Corner peak mistaken for the answer | "This peak grows as the mesh is refined" | Singular point flagged |
| Trust | Is it right? | Refines | Results | Must sign for it | No reference | Built-in mesh check and nearest hand formula | Error stated |

### 48. Blend planner at a copper smelter: "What do we feed this week?"
| Stage | Goal | Action | Screen | Thinks or feels | Pain today | Opportunity | Measure |
|---|---|---|---|---|---|---|---|
| Arrive | See my work | Opens the metals pack | Home | "Someone knows what a concentrate is" | No blending start; a blank plan | A pack's first page in the trade's words | Right start in 1 click |
| Bring data | Use the assay sheet | Imports lots, assays, prices | Data | "Which column is copper?" | A sheet can only be fitted | The sheet fills the material modules | 0 cells retyped |
| Enter our rules | Our limits, not the textbook's | Opens the rule set | Canvas | "Every smelter is different" | Each limit is a row built by hand | One rule file, kept and reused | Entered once |
| Draw the yard | Piles, unit, bins | Places six kinds of module | Canvas | Recognises the plant | No such blocks for a plan | Generic modules with the pack's names | Under 15 minutes |
| Answer | What to buy and blend | Runs | Results | "Will the furnace take it?" | Rows, not piles; "Best found" in every case | Each limit with its room; proven or not | Answer in one sentence |
| Question | What does arsenic cost me? | Compares two rule sets | Results | Curious, then pleased | Two plans cannot be compared (#800) | "This limit costs 40 k a week" | One click |
| Trust | Assays are uncertain | Adds a margin | Study | Careful | Nothing carries the uncertainty | "Holds in 95 of 100 cases" | Margin shown |
| Act | When does each pile move? | Hands over the plan | none | "Now I need times" | Not in Ithax | Scheduling, after M31 | Said plainly, no false plan |

### 51. Paint formulator: "The same white, for less"
| Stage | Goal | Action | Screen | Thinks or feels | Pain today | Opportunity | Measure |
|---|---|---|---|---|---|---|---|
| Arrive | Work in ingredients | Opens a recipe sheet | Plan | "Like my spreadsheet" | Decisions and coefficients | Rows are ingredients; the total is 100% | No plan word on screen |
| Describe | Costs, densities | Pastes from the lab sheet | Plan | At ease | Paste puts a row in one cell | A block of cells pastes | 0 cells retyped |
| Rules | Viscosity, hiding, volatile content | Types a formula, or picks trials | Plan, Data | "We never had a formula for hiding" | A formula cannot be typed; a rule cannot be learned | Type it, or learn it with its error | Every property has a rule or says "unknown" |
| Aim | Cheapest | Chooses per litre | Plan | "Per litre, of course" | The app does not ask | It asks, because the recipes differ | Asked once |
| Answer | A recipe | Runs | Results | "Why no talc?" | Tiny negative amounts; "fully used" at zero | Clean amounts; each property beside its limit | Readable in 10 seconds |
| Trust | Is it the best? | Reads one line | Results | Wants to believe | One wording for proven and unproven | "Proven for these rules" or "good, not proven" | Told apart by 5 of 5 readers |
| Try | Make it in the lab | Rounds to a 20 kg batch | Results | Practical | None | Pack sizes, with every limit checked again | Weighing list printed |
| Learn | The panel disagreed | Adds the result | Data | "Now it knows" | Nothing learns | The rule is refitted; the next three trials are suggested | Error goes down |
