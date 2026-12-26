# What the adversarial council of 2026-12-26 changes in the plan

## Status

Accepted, 2026-12-26, as the work the owner asked for: "Do adversarial council review ... you can accordingly the
update specs and GitHub issues and prioritise working on thebsame. Update md files , docs and spec on gaps, fixes
and improvement". The order below is a reading (reversible) of "prioritise".

## Context

Six seats tried to break `main` at 840411f and a critic tried to refute them
(`docs/research/council-2026-12-26/README.md`). The engines held. Several sentences and screens around their
numbers did not.

## Decision

- **M23f stays open and takes nine fixes,** #1017 to #1025, beside #887, and closes with them. It takes nothing else.
- **M21c comes before M21b.** A false first answer stops a person before they edit an indexed model. #822 moves to
  M21c. The beta follows both, as before.
- **#844, #1028 and #1029 are in the beta checkpoint.** One faulty folder must not stop the app for a tester, and
  journeys 3 and 20 are in the beta's gate.
- **An issue with a line "In the interface" is closed only after someone has looked at the named screen,** or a
  browser test holds it (`docs/agents/rules.md`). #803 and #805 were closed without that.
- **No stored number changes meaning.** `dual` keeps its value and gets a truer name. The format's default for a
  lower bound stays, and the app writes 0.

## Consequences

- Eighteen issues were added (#1017 to #1033 and #1035), and 19 existing ones carry a note.
- M23f's fixes touch Results while M21a rebuilds it. The two threads agreed on files: M23f makes the small fixes
  first, and M21a keeps #1026, #1027, #593 and #819.
- Awaiting the owner: the larger change of the Model screen, and whether Ithax may hold the loop of an agent model
  itself (#1033).

## Dependencies added

None.
