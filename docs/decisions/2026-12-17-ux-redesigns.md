# The interface answers first, in the user's words: the product review's redesigns

## Status

Accepted, 2026-12-17. Owner decision: the owner accepted the recommendations of the
product review of 2026-12-17 (an agent's walk through the built interface at `main`
d1e7332). The points marked "reading" below are reversible readings (guide rule 5) made
while writing the spec text.

## Context

The review ran every template, built a model from nothing, imported and fitted a CSV,
compared options, ran a search and a plan. Nothing crashed. What was weak is the last step
for each audience of spec 0:

- the Results headline missed the model's point on 5 of the 7 simulation templates, and
  said "No finding rule fired at the thresholds in Settings" on three;
- Build mode ended on a canvas with someone else's numbers and no word on which to change;
- a lesson was read, not done: the learner never ran the starting model;
- messages spoke the file format (JSON pointers, `params`, issue codes, "spec 2");
- a new block, a new plan and a ticked Search each started in error, and a first plan was
  unbounded because a new decision had no lower bound;
- timestamps could not be imported, names had to be identifiers, Help held only licences,
  the Run monitor gave no time left, and several screens had layout defects.

## Decision

The redesigns are written into the specs. None is built by this record; each has its
milestone in the build guide (M21c for the High findings, M21a for the Run monitor, M28
for the assistant page, and the Medium findings closed or moved by M29).

1. **Answer first.** The Results headline always states the model's key measure. A new
   finding `answer` carries it; `not_enough_runs` becomes a caveat with a "Run again"
   button; a new finding `busiest` names the busiest server or pool when no stronger rule
   fired. A template names its key measure in `template.json`.
2. **"Your numbers".** Build mode ends on a sheet of the template's three to six inputs in
   plain words, each bound to a place in the model, with "use my data" beside it.
3. **Lessons are done.** The learner runs the starting model before the exercise, and the
   result shows before and after. A step may name the setting it is about.
4. **Plain words.** The interface's main text holds no JSON pointer, model-file key, issue
   code or spec reference; those are under "Details". The service's messages, `/v1` and
   MCP do not change. An issue is shown once by its field and once in the problems list.
   "Optional" is said only of a setting an item is valid without.
5. **Starting state.** A required setting that is absent is shown as "To fill in", not as
   an error, until the first Run attempt, as owner decision #600 sets it (option A, judge
   decision of 2026-12-17): interface only, derived from the last validation, E122 kept,
   Run unavailable, a latch that is view state. Starting values on add (option B) were
   not taken. A new decision's lower bound is 0. A time field offers minutes, or the unit
   last used in the model. Search and "Add objective" are forms that save only when
   complete; that rule is for those two forms and not for Add.
6. **Import.** A column of dates and times is read as such and gives gaps between rows or
   a count per hour of day; a text column says why it is text.
7. **Names.** The user types a name and the interface makes the id; screens, findings and
   exports show the name.
8. **Help** explains how to connect an assistant, and every "with an assistant" sentence
   links to it.
9. **Run monitor.** It shows the time taken and the time left.
10. **Layout and accessibility** rules for the defects found: one scroll region, nothing
    cut off or overlapping at 1,280 × 800, a page title per screen, a reason on every
    unavailable control.
11. **Spec 0** gains principle 7, "Answer first, in the user's words", and the four counts
    the walkthroughs record for cognitive load.

Readings:

- **Inputs name places, not parameters.** An input of "Your numbers" is one model edit
  without its value (`set_parameter`, `set_setting` or `set_path`), as an exercise's edits
  are. No template's model is changed to gain a parameter, so spec 2 is not changed. An
  owner who wants every input to be a parameter (so that options and a search vary it
  directly) changes the templates and this record.
- **"To fill in", not starting values: decided, not a reading.** The review offered two
  ways to keep a new block out of error. #600 chose the calm state (option A) on
  2026-12-17 and did not take starting values on add (option B). The verdict on the issue
  holds the limits and eight acceptance checks, which spec 3 "Canvas behaviour" (To fill
  in) and its acceptance rows restate. It is reopened only by a walkthrough in which
  first-time users still stall, by an owner decision to give spec 2 real defaults for
  every route, or by a run started with a required setting missing. #600 is closed with
  the record path when M21c's first PR lands, as the verdict asks.
- **The key measure comes from the template.** A model made from a template is found by
  its `meta.template`. A key measure a user sets for a project of their own would be a
  model format change and is not specified.
- **Where a name is kept.** A component has `label`. Where an option, experiment,
  parameter, decision or limit keeps a typed name is a model format question, to be filed
  as an owner decision before rule 7 is built for them.
- **Date and time columns** add a column type to the data index and a way to derive a
  column; the formats, limits and route fields are left to that work's research note.
- **Principle 7** is a new product principle. It restates the review's "consistency rules
  worth adopting once", and the owner accepted the review's recommendations, so it binds
  as the seventh rule. It is worded to agree with #600: a setting not yet filled is shown
  as something to fill in, and only the Search and "Add objective" forms save nothing
  until complete; Add still saves a block whose required settings are absent.

## Consequences

- Spec 0 version 0.7: principle 7; the cognitive-load measure.
- Spec 3 version 1.40: "Words, starting state and layout"; "The answer first"; the Run
  monitor's times; the "Your numbers" sheet, date and time columns and "Connect an
  assistant" under "Screens"; "To fill in" in "Canvas behaviour"; twelve acceptance rows.
- Spec 4 version 1.19: "Learn and Build modes" (Run it, Before and after, The setting a
  step is about, What next); `key_measure`, `inputs`, `next` and a step's `Setting` line in
  "Template package"; "Your numbers" in "Build mode"; `answer`, `busiest` and the reworded
  rules in "Finding rules"; "Connecting an assistant"; three acceptance rows.
- Additive `/v1` changes when built: new finding `rule` values; three `template.json` keys
  served by the template route; a column type; a route for when a client last connected.
  No model format change.
- Not specified here, with the reason: indexed plan tables and sets (M21b, #546); the
  search across scenarios warning beyond the form's; the PDF report (#270, M21a); a
  glossary and block reference in Help; the rail's regrouping and folding the Run monitor
  into Results (an opinion of the review, not a finding).
- The version numbers above are the next free ones after `main` at 4dae031.

## Dependencies added

None.
