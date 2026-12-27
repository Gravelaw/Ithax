# An issue in the screen's words

## Status

Accepted, 2026-12-27: reversible readings (guide rule 5) made while building #596, on
`2026-12-17-ux-redesigns.md`, which the owner accepted.

## Context

Spec 3 "Plain words" asks for a sentence of the interface's for every issue code its actions can
cause. One code covers many cases, and some of what a sentence needs, such as the limit that a
value passes, is only in the service's message.

## Decision

- **The sentence is made in the interface from the code, the path and the model.** Where only the
  service's message holds a part, that part is read from it; when it is not found, the service's
  message is shown whole, with its code and path under "Details". `/v1` and MCP do not change.
- **An issue is worded against the model it was found in**, not the one on the screen, which may
  have changed since. A run's own warnings are shown without a model: where the sentence needs a
  name that the warning does not give (W203, W501, W520), the service's message is shown.
- **A sentence says in which case it holds** where the service does: "This is so in the scenario
  more of base." Otherwise a reader looks at a value that is right.
- **A fixture ties the two.** `ui/src/test/worded-issues.json` holds models broken in one place
  each and the issues the service finds in them. `tests/test_ui_fixtures.py` fails when the
  service says something else, and the interface's tests fail when an issue has no sentence.
  `ui/src/test/worded-issues.txt` has each sentence under the service's message, so that a change
  of either is read beside the other: a test that only asks for a sentence passed one that said
  "takes a time" of a value that was one. A new
  issue code, or a new wording, is added there (`ITHAX_WRITE_FIXTURES=1` writes the issues).
- **These keep the service's message**, with the code and path under "Details" as for any other:
  the refusals of a folder, a file, a project or a run, which name what was asked for (E183, E185,
  E186, E188, E189); how a run or a chain ended (E190 to E199, E409 to E413, E502, W205); the
  warnings of a run about its own numbers (W210, W212), whose settings are named by their labels; a finding's threshold that is not a
  number (W220); and what only a model file written elsewhere can hold (E100 to E104, E120, E176
  to E178, E421, E422, E520). What a solver cannot do or did not find (E521 to E524) goes with
  the words for plans, in the second part of #596.
- **The text and PDF reports write the code after the sentence**, as "... (W206)": paper has
  nothing to unfold.

## Consequences

- A new issue code that the interface can cause needs a sentence in `ui/src/issues/issueWords.ts`
  and a case in the fixture; without one the screen shows the service's message.
- Agents and scripts still read the service's own messages, where a key's name is the right word.

## Dependencies added

None.

### Added on 2026-12-27, shown once, and plans

- **A field says which issues it shows**, and the panel lists the others. A list of the paths that
  have a field would miss the next field added.
- **The two settings of which one is needed keep a label each**, "Interarrival (or Arrival rate:
  one is needed)". Order up to stands in for two: "(or Reorder point with Order quantity: one is
  needed)". The spec's one text for both would leave a reader to guess which field is which.
- **"Good plan found, not proven" starts at a gap of 50%**, as the council proposed. The gap stays
  in the finding's evidence.
- **A plan with several goals is proven for the first one alone**, whose result it is: other plans
  of its trade-off do better on the others, so it does not say that none does.
- **What a solver cannot take is said in one sentence** for a formula with several goals, since
  neither solver takes both. E521, E522 and E524 keep the service's message: a goal of a trade-off
  is written in the model file alone.
