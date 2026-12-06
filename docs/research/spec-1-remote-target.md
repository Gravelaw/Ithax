# The remote (SSH) run target (spec 1, M22)

## Question

Spec 1 "Run targets" gives the `remote` target's contract: `validate`, `translate` and
`collect` run on this machine; for `run`, "`runs/<run_id>/` is synced to the host;
`python -m ithax.runs.worker <workdir>` is invoked over SSH (package and engine installed
there; the service checks this first); the folder is synced back", and cancel is "a file
named `CANCEL` in `workdir`, created over SSH". Spec 1 "Research before building", "Phase 2 ·
Remote submission", asks for the libraries for SSH job handling from Python (owner decision
A1). The M22 row of the build guide adds: tested against a local sshd (spec 1's Phase 2
acceptance row), a run-time issue crosses SSH (the command-line worker), and E172 no longer
refuses `remote`. This note answers: which SSH library; the host-key policy; credentials; how
files reach the remote run folder and come back; cancel and time limits across SSH; how CI runs
a local sshd. #431, under #105.

## Finding

### The SSH library

| Option | Licence (PyPI, 2026-12-06) | Needs | Notes |
| --- | --- | --- | --- |
| OpenSSH client, `ssh` as a subprocess | BSD-style, not bundled: the system's own program | an `ssh` on PATH: every Linux distribution and macOS ship it; Windows 10 1809 and later ship it as an optional feature, on by default | Reads the user's `~/.ssh/config`, `known_hosts`, keys, `ssh-agent`, `ProxyJump`, certificates and FIDO keys exactly as the user's own `ssh` does; no Python dependency |
| paramiko 5.1.0 | LGPL-2.1 | bcrypt, cryptography, invoke, pynacl (wheels for Linux x86_64) | Reads `~/.ssh/config` only partly (no `Match`, partial `ProxyJump`); its own `known_hosts` handling |
| asyncssh 2.24.2 | EPL-2.0 OR GPL-2.0-or-later | cryptography | asyncio; a full server too, which would make a test server easy |
| fabric 3.2.3 | BSD | paramiko (LGPL-2.1), invoke | A layer over paramiko |
| ssh2-python 1.2.0, parallel-ssh 2.16.0 | LGPL-2.1-only | libssh2 compiled in; gevent | Binary wheels; LGPL-2.1-only |

Every library adds a dependency with a licence that joins F4's deferred legal review, and
cryptography's wheels to the Linux package; each also re-implements the user's SSH
configuration, so a host the user reaches with `ssh host` may not be reached by the library
(a `Match` block, a certificate, a hardware key, an agent other than `ssh-agent`). The system
client has none of these costs: it is the one program the user has already set up for the
host, and Ithax ships none of its code. Its cost is that its output is text: what failed is
read from its exit status, 255 for any SSH failure (`ssh(1)`, "EXIT STATUS"), and its
standard error, which goes to `log.txt`.

### Host-key policy

`ssh -o StrictHostKeyChecking=yes`: a host whose key is not in `known_hosts`, or whose key has
changed, is refused (exit 255, "Host key verification failed"). The service runs without a
terminal and cannot ask, so `accept-new` (trust on first use) would trust a key no one saw.
The user adds the host once with their own `ssh host`, as with any SSH tool. Checked in the
prototype below: an empty `known_hosts` gives exit 255 and that message.

### Credentials

`ssh -o BatchMode=yes`: no password or passphrase prompt, so a key must be usable without
one (an agent, or a key without a passphrase, the user's choice). Ithax stores no credential:
the model file names only `run.target` (`remote`), never a host, a user or a key, so a model
file shared with someone else carries nothing of the sender's machines; the host is a
setting of the user's service (`settings.json`), and the key stays in the user's SSH
configuration.

### Files there and back

The remote side needs Ithax and the engine installed (spec 1), so the remote end of every
transfer is Ithax's own code, run as `python -m ithax.runs.remote_host <command>`, and needs
neither `rsync` (absent on Windows and on many minimal hosts) nor `scp`:

- An adapter reads and writes only inside `workdir` (spec 1 "Engine adapter interface"), and
  the command-line worker reads `engine.name` from `<workdir>/../manifest.json`. So what the
  remote side needs for one call of `run` is the run's `manifest.json` and `workdir`, sent as
  one tar archive on the SSH connection's standard input, prefixed by its length in bytes.
  `<folder>/<run_id>/<n>/` on the host receives `manifest.json` and `engine/`, `n` counting
  the calls of `run` (one for a plain run, one per candidate evaluation for a search, whose
  workdirs are `engine/search-<n>` and `engine/confirm-<n>`).
- The same connection then runs the command-line worker in `engine/` and carries its progress
  lines back on standard output.
- A second connection brings `engine/` back as a tar archive on standard output, extracted into
  the local workdir, and removes the remote folder.
- Both ends extract with Python's `tarfile` `data` filter (Python 3.12 and later), which
  refuses absolute paths, `..`, links leaving the folder and device files, so neither side
  can be made to write outside its folder.
- `validate`, `translate` and `collect` stay on this machine, as spec 1's table says. The
  remote target replaces only the step that runs `run`, so it is engine-neutral: an adapter
  added later (M23) runs on it with nothing extra, provided it is installed on the host.

### Cancel, time limits and a lost connection

- Cancel: the local side closes the run connection's standard input. The remote helper reads
  that end of input as "stop": it creates `CANCEL` in `workdir`, which the worker's
  `FileCancelToken` reads (spec 1), gives the worker the cancel grace, then ends the worker's
  process group. The local side, after its own cancel grace, ends the `ssh` process. So
  `CANCEL` is created over SSH, as spec 1 says, without a second connection.
- The same end of input arrives when the connection is lost or the service stops (`sshd`
  closes the command's standard input when the channel closes; checked in the prototype by
  ending the client), so a worker never outlives the service that drove it, as a local
  worker's `WatchedToken` does not.
- Time limit: counted on this machine from `started` (spec 1 E192), as for `local`; on it the
  run is cancelled as above and fails with E192.
- Memory limit: the limit is the service machine's (half its memory by default) and the remote
  worker's memory cannot be read through `/proc` here, so it is not enforced on a remote run,
  and `log.txt` says so, as spec 1 already says for a platform without `/proc`.
- Keep-alive: `ServerAliveInterval=15`, `ServerAliveCountMax=4`, so a silently dropped
  connection is noticed on this side within a minute and the run fails with E190 instead of
  waiting for the time limit.
- A dropped connection on the host's side (the review of #448): sshd's `ClientAliveInterval`
  defaults to 0 (`sshd_config(5)`), so a connection whose packets are lost without a close
  may never give the remote command an end of input, and the worker would run on. The host
  cannot be configured by Ithax, so the helper holds a lease instead: the service writes a
  line to the run connection's standard input every 5 s, and the helper stops the worker as
  for a cancel when its input has been silent for longer than 60 s. A signal to the helper
  (TERM, INT, HUP, as sshd or the host's administrator may send) stops the worker the same
  way, so the worker, in a process group of its own, never outlives the helper (the review of
  #453).

### The command-line worker and a run-time issue

`python -m ithax.runs.worker` (AKS-103, M13 #74's `RunIssue`) turns an adapter's `RunIssue`,
such as E196, into exit status 1 and a traceback, so across SSH the model's own issue would
become E190. The worker prints it as one more JSON line, `{"type": "issue", "issue": {...}}`
(the spec 1 issue object), and exits with a status of its own, 4; the local side fails the
run with that issue, as `child_main`'s `("issue", ...)` report does for `local`.

### The check before a run

Spec 1: "the service checks this first". `python -m ithax.runs.remote_host check` prints the
host's Ithax version, its installed engines with their versions, and its processor count. A
`remote` run is refused with E172, before anything is created, when no host is configured,
when SSH fails (unreachable, host key, credentials), or when the host's Ithax version or the
run engine's version differ from this machine's: `collect` reads the host's output here, and
the manifest records one engine version, so the two must be the same.

### How CI runs a local sshd

OpenSSH's `sshd` runs as an ordinary user with a configuration file of its own: its own host
key, port, `AuthorizedKeysFile` and `PidFile`, `UsePAM no` and `StrictModes no`; it then lets
only that user log in, which is all a test needs. Run as root, it needs its privilege
separation folder `/run/sshd`. A test fixture writes the host key, a client key, the
configuration, a `known_hosts` and a client `ssh_config` into a temporary folder, starts
`sshd -D -e -f <config>` on a free port of `127.0.0.1`, and stops it after the tests. CI
installs `openssh-server` from Ubuntu's archive and runs `pytest -m remote` (spec 1's marker
`remote`, already declared in `pyproject.toml` and left out of `scripts/check.sh`).

The rest of the target is tested in `scripts/check.sh` without an sshd: the `ssh` program is a
setting of the transport, and the tests replace it with a small script that drops the options
and runs the command with `sh -c` on this machine, so quoting, transfers, progress, issues,
cancel and limits run through the same code.

## Prototype (2026-12-06, this container)

OpenSSH 9.6p1 (Ubuntu 24.04's `openssh-server` and `openssh-client`). A private `sshd` with
the configuration above on `127.0.0.1:2299` (as root, after creating `/run/sshd`):

- `ssh -F ssh_config -o BatchMode=yes -o StrictHostKeyChecking=yes -- testhost 'echo hi; cat;
  echo done' <<< input` printed `hi`, `input`, `done`, exit 0, in 0.2 s.
- The same with `UserKnownHostsFile=/dev/null`: "No ED25519 host key is known for
  [127.0.0.1]:2299 and you have requested strict checking. Host key verification failed.",
  exit 255.

## Recommendation

The `ssh` program as a subprocess, no new dependency
(`docs/decisions/2026-12-06-remote-target-through-openssh.md`); the readings on host keys,
credentials, transfer, cancel, limits and the check in
`docs/decisions/2026-12-06-remote-target-readings.md`.

## Sources

- OpenSSH manual pages `ssh(1)`, `ssh_config(5)` (`BatchMode`, `StrictHostKeyChecking`,
  `ConnectTimeout`, `ServerAliveInterval`) and `sshd(8)`, `sshd_config(5)`, OpenSSH 9.6.
- PyPI JSON metadata, read 2026-12-06: paramiko 5.1.0, asyncssh 2.24.2, fabric 3.2.3,
  ssh2-python 1.2.0.post1, parallel-ssh 2.16.0.post1.
- Python documentation, `tarfile`, "Extraction filters" (the `data` filter, 3.12).
- Microsoft Learn, "Get started with OpenSSH for Windows" (the OpenSSH client in Windows 10
  1809 and later).
