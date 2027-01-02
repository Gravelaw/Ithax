# The address a browser is started with holds a one-time code, never the token

## Status

Accepted, 2027-01-02, M21c (#832). Reading (reversible).

## Context

The launcher opened the default browser at an address that held the token, and every user of a
Linux computer can read another user's command lines (SWE-6). The issue allows a private file that
redirects, or a one-time code.

## Decision

- **A one-time code.** A browser installed as a snap or a flatpak may be unable to read a hidden
  folder or `/tmp`, so a private file would fail where browsers are most often sandboxed.
- **The code alone is not enough.** Whoever reads it first could give it back before the page
  does. So on Linux the service takes a code only over a connection that the kernel says is its own
  user's, or root's (`/proc/net/tcp`). It refuses when the kernel does not say.
- **Root counts** because root can read `service.json` in any case, and because a WSL with a network of
  its own (NAT mode) relays a browser of Windows as root.
- **In a WSL that shares the network of Windows (`networkingMode=mirrored`)** the kernel lists the
  service's end and nothing of the browser's. There, and only there, such a connection counts: the
  service's end is open, and no line in any state is the client's. A local user always has a line, also
  after closing half of the connection, so this lets none of them in. One who starts a program of Windows
  through WSL has none, but acts as the Windows user, who may enter the distribution as root. WSL is known
  by the name of its kernel, or by the interface `loopback0`.
- **A refused page has a way in that needs no code:** the launcher's `--print-url` prints the address with
  the token, which the user pastes into the address bar of a browser, so it is on no command line; a
  link clicked in the terminal would be. The page and the launcher's output say so.
- **A refused request leaves the code usable**, so another user cannot keep the page from opening,
  and it is logged, once a minute at most, since another user could send any number.
- **Elsewhere the code alone counts.** Windows does not let a user read the command line of
  another user's process, so the code is not seen there. A code that someone took first is refused to
  the page, which says so.

## Consequences

- The launcher never opens an address with the token. When the service gives no code it prints the
  address instead.
- On macOS, which has no package, another user who is faster than the page gets the token, and the
  page says that its address was used.

## Dependencies added

None.
