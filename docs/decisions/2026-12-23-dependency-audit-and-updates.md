# A weekly dependency audit, and Dependabot's one pull request a month

## Status

Accepted, 2026-12-23, M23h. Reading (reversible), for #572.

## Context

No workflow scanned the dependencies and nothing proposed upgrades. #572 asks for a weekly audit
of what ships, reported to an issue; one pull request a month for updates, alone, with the
benchmarks; and a canary test file for each fragile pin, which that pull request reads first.

## Decision

- **Audit.** `.github/workflows/audit.yml` runs `scripts/audit.sh` every Monday and by hand:
  `pip-audit` on `packaging/linux/requirements.lock`, `npm audit --omit=dev` in `ui/` and
  `desktop/`, and `cargo audit` on the shell's `Cargo.lock`. A finding, or a tool that could not
  run, opens or updates one issue. It does not run on pull requests: a new advisory would fail a
  change that has nothing to do with it.
- **Updates.** `.github/dependabot.yml` groups the uv, npm and cargo ecosystems in one pull
  request a month. A workflow of our own was the alternative. A pull request opened with a
  workflow's own token starts no other workflow, so it would have no checks, and it needs write
  access that Dependabot does not take from us. The benchmarks run on it because `uv.lock` is in
  their cache key. Mesa 4 is left out, since it is an upgrade of its own
  (`2026-12-06-mesa-dependency.md`).
- **Canaries.** `tests/canaries/` has a file each for PySD, pymoo, Mesa and pyarrow. Each calls
  the library alone, for what Ithax relies on, and says what to look at when it fails.

### Finishing the monthly pull request

Dependabot cannot do three things, so a session does them on its branch:

1. Read `tests/canaries/` first. A failed one names the code or the spec default to look at.
2. Bring `packaging/linux/requirements.lock` and `licences.json` to the versions in `uv.lock`,
   and read the licence of each distribution that is new or changed its terms.
3. Give the pull request a title the check `pr-title` takes, such as `M24: update the
   dependencies`.

## Consequences

- The script's first run, on 2026-12-23, found nothing in the Python and npm packages and five
  advisories in the shell's crates, each with a patched release: cookie 0.18.2
  (RUSTSEC-2026-0594, fixed in 0.18.3), serde_json 1.0.154 (RUSTSEC-2026-0649, -0650 and -0659,
  fixed in 1.0.157) and url 2.5.8 (RUSTSEC-2026-0592, fixed in 2.5.9). They are not upgraded
  here, since an upgrade is a pull request of its own. Until then the weekly run fails.
- On 2026-12-23 the package's lock was behind `uv.lock` for two distributions: fastapi 0.162.2
  against 0.162.7, and annotated-doc 0.0.5 against 0.0.6. The first monthly pull request brings
  them together. No test compares the two locks yet; one can be added then.
- Dependabot's updates start once this file is on `main`. Its separate pull requests for
  security updates are a repository setting, not changed here.
- `cargo audit` lists crates that are unmaintained as warnings and passes; only a vulnerability
  fails it.

## Dependencies added

Tools run in CI only. None is installed with Ithax or shipped.

| Tool | Version | Licence | Read from |
| --- | --- | --- | --- |
| pip-audit | 2.10.1 | Apache-2.0 | PyPI: the Apache Software License classifier |
| cargo-audit | 0.23.0 | Apache-2.0 OR MIT | crates.io: `license` |

pip-audit's own requirements were read from PyPI on 2026-12-23: all are Apache-2.0, MIT, BSD or
PSF, but for certifi, which is MPL-2.0. `npm audit` is part of npm, which the workflows already
use. No action is new.
