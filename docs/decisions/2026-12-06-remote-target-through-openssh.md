# The remote target reaches its host through the system's OpenSSH client

## Status

Accepted, 2026-12-06, M22 (#431, under #105). Reading (reversible): the research item "Phase 2
· Remote submission" of spec 1 left the library open. The orchestrating session or the owner
may overrule it.

## Context

Spec 1 "Run targets" runs a `remote` run's `run` step on another machine over SSH (owner
decision A1). `docs/research/spec-1-remote-target.md` compared the system OpenSSH client run
as a subprocess with paramiko (LGPL-2.1), asyncssh (EPL-2.0 OR GPL-2.0-or-later), fabric (BSD,
over paramiko) and ssh2-python and parallel-ssh (LGPL-2.1-only).

## Decision

The remote target runs the `ssh` program found on PATH (a setting of the transport, so tests
can replace it), with `BatchMode=yes`, `StrictHostKeyChecking=yes`, a connect timeout and
keep-alives, and the remote end of every command is Ithax's own `python -m
ithax.runs.remote_host`. No SSH library is added: each would bring a licence to F4's review
and cryptography's wheels to the package, and would read the user's SSH configuration
differently from the `ssh` the user has already set up for the host. `ssh` is a program the
user's system provides, not code Ithax ships or links.

## Consequences

- A host is reached exactly as the user's own `ssh <host>` reaches it: `~/.ssh/config`,
  `known_hosts`, agent, keys and jump hosts apply.
- The service machine needs an `ssh` on PATH; without one a `remote` run is refused with E172.
- What failed is read from `ssh`'s exit status (255 for an SSH failure) and its standard
  error, which goes to `log.txt`.
- Spec 1 "Research before building", "Phase 2 · Remote submission", names this record.

## Dependencies added

None. CI installs Ubuntu's `openssh-server` package for the tests marked `remote`; it is a
test tool, not part of the product.
