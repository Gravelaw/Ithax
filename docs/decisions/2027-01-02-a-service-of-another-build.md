# A service of another build makes way when it is idle, and is named when it is not

## Status

Accepted, 2027-01-02, M21c (#815). Reading (reversible).

## Context

The service outlives its window, and the launcher and the MCP server took any service that
answered, so after an upgrade the old build could go on answering (SWE-3). Every build before a
release has the same version.

## Decision

- **A build is its version and its commit.** The packages hold the commit. A source checkout has
  none, and two of one version count as one build: a developer restarts the service.
- **The newcomer wins, newer or not.** Neither a commit nor a development version says which of
  two builds is the newer, and the one that the user starts is the one they want.
- **Idle is spec 3's own word ("Lifetime")**, so an open WebSocket counts beside an unfinished run: a
  window that shows a project is not cut off. Another request in progress counts too; the one that
  asks holds nothing.
- **The look and the stop are one step**, in the lifetime's account (`Lifetime.end_if_free`), which a run,
  a WebSocket and a request each enter. A run that is being started is a request, so it is either
  found or refused with 503; it is never accepted and then ended.
- **A build is compared again after a start**, since another build may have been started at the same
  moment. Each start replaces at most two services; then the other is named.
- **An assistant does not take the app's service from under its window.** Home and Settings hold no
  WebSocket, so for the MCP server a request of the interface within the service's idle limit (30
  minutes unless set) counts as an open window. That is as long as the service would stay up for that
  window itself. It guarantees no more: a window left alone for longer may find its service gone, as
  before. A person who starts another build is not held to it, since they would be refused right after
  closing the old window; starting the new app is also the way on for the assistant.
- **The service decides, through a route**, because a signal would end it without a clean stop on
  Windows, and would end a run accepted a moment before. A service too old for the route is
  named with its process id and never ended.
- **A busy one is not opened in its place**, since that would be the silent use that the issue is
  about.
- **The MCP server replaces a service only the first time it finds one.** An assistant that stays
  open over an upgrade would otherwise stop the new app's service, and the two would take turns.
- **A run's manifest keeps the digest of the code (#1019)** and gains no commit: the digest says more,
  since it also tells two source checkouts apart.

## Consequences

- An Ithax from before this change takes a `service.json` with the two new fields for none: started
  beside a newer service, it waits for the lock and says that another service holds it.

## Dependencies added

None.
