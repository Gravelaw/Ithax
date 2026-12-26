# The remote host is checked before it is saved, and chosen for each run

## Status

Accepted, 2026-12-26 (M21a, #591). A reading (guide rule 5).

## Context

The remote target was built in M22, but its host could be set only through the API or the settings
file, and the interface gave no choice of target. A host has much that can be wrong: its name, the
sign-in, its Python, its version of Ithax. A stored host is used only from the next start of the
service, so a wrong one would show only after a restart and a refused run.

## Decision

1. Settings has "Check the host", which asks the host as typed. For it the service has
   `POST /v1/settings/remote/check`: the check that every remote run makes, for a host that need
   not be stored. It stores nothing and starts no run.
2. The answer may name the host's problem in full, since it goes to the person who typed the host.
   It is no tool of the assistant, which is never told a host's name (spec 4).
3. "Run on" is beside Run only when a host is in use, not when one is only stored. It names the
   host. The choice holds while the screen is open and is not stored: the model's `run.target`
   stays what a run takes when nobody chooses.
4. The browser tests use the stand-in `ssh` of the remote target's own tests, which runs each
   command on the same machine. The target is tested against a real sshd in
   `tests/runs/test_remote_sshd.py`, so the interface's tests do not need one.

## Consequences

A saved host still needs a restart of the service. The spec's acceptance row asked for the
interface to be tested against a local sshd; the two halves are tested apart instead.

## Dependencies added

None.
