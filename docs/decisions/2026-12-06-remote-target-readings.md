# How a remote run reaches its host, moves its files and stops

## Status

Accepted, 2026-12-06, M22 (#431, under #105). Reading (reversible), from
`docs/research/spec-1-remote-target.md`; the orchestrating session or the owner may overrule
any item.

## Context

Spec 1 "Run targets" fixes the remote target's contract (where each method runs, the worker
command, a `CANCEL` file created over SSH) and leaves the details open: host keys, where
credentials live, how files go there and back, cancel and limits across SSH, and what the
service checks first.

## Decision

1. **Host keys.** Strict: a host whose key is not in the user's `known_hosts`, or has changed,
   is refused with E172. The user adds a host once with their own `ssh`.
2. **Credentials.** None stored by Ithax, and none in the model file, which names only
   `run.target`. The host (an SSH destination, which may be an alias of `~/.ssh/config`), the
   Python command on the host and the folder for runs there are a setting of the user's
   service; keys and agents stay in the user's SSH configuration, used without prompts
   (`BatchMode=yes`).
3. **Files.** For each call of `run` (one per run, one per candidate evaluation of a search),
   the run's `manifest.json` and the workdir go as one tar archive on the run connection's
   standard input to `<folder>/<run_id>/<n>/` on the host, and `engine/` comes back as a tar
   archive on a second connection, which then removes `<n>/`. Both sides extract with
   `tarfile`'s `data` filter. `validate`, `translate` and `collect` stay local, so the
   target is engine-neutral.
4. **Cancel and a lost connection.** The local side closes the run connection's standard
   input; the remote helper then creates `CANCEL` in the workdir, gives the worker the cancel
   grace (5 s) and ends the worker's process group. A lost connection or a stopped service
   ends it the same way. So does a connection dropped without a close, which sshd may not
   notice (its `ClientAliveInterval` is off by default): the service writes a line to the run
   connection every 5 s, and the helper stops the worker when its input has been silent for
   60 s (a lease). TERM, INT and HUP to the helper stop it the same way (reviews of #448 and
   #453).
5. **Limits.** The time limit is enforced here, from `started`; the memory limit is not
   enforced on a remote run (the host's memory is not this machine's), and `log.txt` says so.
6. **The check.** Before a `remote` run is created, after every other check passes, the
   service runs `python -m ithax.runs.remote_host check` on the host. E172 when no host is
   configured, `ssh` is missing or fails, or the host's Ithax version or the run engine's
   version differ from this machine's. `workers` for a remote run is the host's processor
   count, which the check reports.
7. **Failures during a run.** An SSH failure while the run is running (exit status 255, or a
   transfer that fails) fails the run with E190, `ssh`'s standard error in `log.txt`; no new
   issue code.
8. **A run-time issue.** The command-line worker prints an adapter's `RunIssue` as a JSON line
   `{"type": "issue", "issue": {...}}` and exits with status 4, and the run fails with that
   issue, as a local run does.

## Consequences

- Spec 1 "Run targets", the worker entry point and "How the `local` target runs a run" gain the
  remote target's rules as each part is built (#432 to #434), with dated lines.
- Spec 3 gains the remote host setting (#434); spec 4's `run_model` takes a `target` (#435).
- Tests marked `remote` run against a private `sshd` on `127.0.0.1`; the rest of the target is
  tested in `scripts/check.sh` with a stand-in `ssh` that runs the command on this machine.

## Dependencies added

None.
