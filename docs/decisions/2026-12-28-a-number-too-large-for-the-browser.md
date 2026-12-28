# A whole number too large for the browser is not written back

## Status

Accepted, 2026-12-28, M21b. Reading (reversible), #873.

## Context

Undo and Redo send the whole model from the browser's copy. JavaScript holds every number as a
double, so 9007199254740993 in a model file came back as 9007199254740992, with no word of it. #798
refuses this in a scenario's rename alone.

Options: (a) refuse in words; (b) keep such numbers in a form of their own through the whole
interface; (c) put the file's digits back into the text that is sent, wherever its number stands.

## Decision

Option (a), for every write of the session. The client remembers each whole number of a model that
it reads as another (`ui/src/api/exact.ts`), and `CanvasSession` sends no write that holds one: a
whole model, or an edit that takes such a number along. A typed one that the browser would round is
sent as the text that was typed, so the problem list shows it as text; one that it holds exactly is
sent as a number.

(b) touches every reader of a number for a case that is rare: seeds and counters past 2^53. (c)
cannot tell two numbers that are read as one, and would change one of them in silence.

## Consequences

A plan or model with such a number can be edited, but a step in it cannot be undone on the screen
until the number is out of the step. The notice says to use the model file or an assistant.
What was read is forgotten when a project is opened. Until then, a number put right in the file
outside counts as large still, for it may be in a step to undo.

## Dependencies added

None.
