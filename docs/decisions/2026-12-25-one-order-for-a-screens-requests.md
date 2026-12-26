# One order for a screen's requests

Date: 2026-12-25. For #589 (M23a), from the code review of 2026-12-17.

## Status

Accepted.

## Context

Each screen ordered its requests by hand, and "an answer shown after a newer action" was the largest
class of finding in the interface: 24, of which 11 in one pull request. #589 asks for one query cache
or state machine, used by the frame of the Canvas and the Data screen.

## Decision

- **A state machine of our own**, `RequestOrder` (`ui/src/components/requestOrder.ts`), of about 60
  lines. It knows two kinds of request. An action changes something: one at a time, and one asked for
  meanwhile is not taken. A read asks for what is shown: it is sent once no action awaits its answer,
  and an answer that a newer read or an action overtook is set aside and asked for again.
- **No query cache.** A library's cache keeps answers by key and refetches them; the interface
  keeps next to none, since a project's events say when to read again. What went wrong was the order,
  which such a library leaves to its caller (its mutations run beside each other and beside its reads).
- **Who uses it.** The session of the open model, which the frame of every canvas shows: its writes,
  reloads and run starts are actions, its validation a read. The Data screen and the Run monitor, by
  `useRequestOrder`. `usePendingRequest`, which every form uses, is its actions alone.
- **Left as they are:** reads made once when a screen opens, which nothing overtakes, and
  `oneAtATime`, which queues writes that must all be sent, where an action would be refused.

## Consequences

The orders are tested once, by hand-set cases and by 500 random orders. A screen's own test
holds only that it uses the machine. A new screen sends what it changes with `act` and what it
shows with `read`.

## Dependencies added

None.
