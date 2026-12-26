# The rail holds places, and a run is told in the top bar

Date: 2026-12-25. For #845 (M23a), from the council's findings DSN-10, DSN-11 and DSN-13.

## Status

Accepted.

## Context

The rail listed eight equal items, five of them steps of one project. "Run monitor" is a state,
not a place, and "Experiment" means little for a plan. The empty selection showed a form for a new
parameter. #845 gives the words and the content; it leaves open what the names in the addresses
and the specs do, when the chip goes away, what the question and the key measure of a model are,
and what "a wide window" is.

## Decision

- **Words.** Model, Data, Study and Results. The addresses (`#/canvas`, `#/experiment`,
  `#/monitor`) and the specs' names of the screens stay, so that a kept address still opens.
- **The Run monitor** keeps its screen, headed "Runs", and belongs to Results: the rail shows
  Results as current there, and each leads to the other. Run still opens it.
- **The chip** tells of runs that go on, and of the end of one that it told of, until that was
  opened or another starts. It does not tell of a run that had ended before the project was
  opened, or of one that was cancelled by hand.
- **The question** is the first sentence of the model's description. No new key is added.
- **The key measure** is the one a comparison's headline names first, until templates name their
  own (`key_measure`, M21c). With no finding the last answer is "Nothing stands out."
- **A plan and a chain** have no such panel, so nothing changes there; their screens say it.
- **A wide window** is 768 px or more, counted in px and not in the text's size: larger text
  narrows the layout too, but a wider window is no answer to give someone who needs that text.
  Editing is never refused (WCAG 1.4.4, 1.4.10).

## Consequences

Spec 3 and the design system say so. The wireframes keep the rail they were drawn with. M21c
replaces the key measure and the "Nothing stands out." of a run without findings.

## Dependencies added

None.
