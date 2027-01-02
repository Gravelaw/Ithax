# Spec 9: Add-ons

> Version 0.1 · first draft from the second round of the expert council, 2026-12-25 · working copy in the repository (source of truth) · changes are listed under "Changes in this version".

Some engines are too large for the base package, or need a version of a package that clashes with Ithax's own.
An add-on installs such an engine from inside the app, also on a computer with no network.

> **Warning: not built.** M51 builds this (#920).
> A prototype installed one add-on of each route offline on Linux; nothing was tried on Windows or in a real AppImage (`docs/research/council-2026-12-25/coverage/addons.md`).

## Scope

- **In:** engines that Ithax names, pins and tests.
- **Out:** add-ons by other people, until releases are signed; engines that need root, which keep spec 6's rule of showing the commands for the user to approve.

## What an add-on is

- An entry in a catalogue that ships inside the app: an id, a plain name, what it is for, its sizes, and for each platform the exact files with address, SHA-256, size and licence.
- It holds only other people's published files.
  The adapter and the driver ship in Ithax, so an add-on holds no Ithax code.
- Files come from their publishers.
  Ithax hosts no copy (`docs/decisions/2026-12-25-base-packages-and-add-ons.md`).
- The catalogue is trusted as the app is.
  A hash proves that a file is the one Ithax pinned, not that it is harmless.

## Two routes

| Route | For | How |
| --- | --- | --- |
| Wheels in a folder of their own | Python engines | Run by the Python that Ithax ships, in a separate process, with no path stored |
| Conda packages from an exact list | CalculiX, code\_aster, OpenModelica | Installed by micromamba from that list, with no solving on the user's computer |

## Rules

- **Install:** show size, licences and free space; download to a partial folder; check every hash; unpack; run the add-on's own small check; rename once.
  That rename is the only step that makes it exist.
  A refused or stopped install leaves nothing that counts as installed, and its remains are deleted at once and at the next start.
- **Update:** a changed pin is a new folder beside the old one; the old one goes afterwards.
- **Remove:** refused while a run uses it.
  Projects and results stay.
- **Offline:** "Save for another computer" writes one file that holds bytes only.
  Names and hashes come from the other computer's own catalogue.
- **Process:** a driver imports nothing from `ithax` and runs under the memory and time limits that calculators and runs have.
  A separate process is not a sandbox.
- **Licences:** the licences page shows each add-on's full texts, before installing and after.
  No list holds ParMETIS or a CUDA build, and the check reads the libraries, not only the names.
- **Run targets:** a remote computer needs the add-on too, and the check of the remote says so.
- **At most about six add-ons,** until someone outside asks for more: each needs new pins, a licence reading and its benchmark at every release.

## A model that needs a missing add-on

It opens, draws, validates and saves.
Only Run is refused, with an issue of its own and two buttons, install and install from a file.
The message names the add-on, its download and its size on disk.
Today such a model gets E102 and advice to change its `domain`, which is wrong.
An assistant sees the same issue and cannot install by itself.

## Acceptance tests

No domain uses an add-on when M51 is built, so the rows about runs and models use a small test domain with a real add-on.

- [ ] (M51) Every hostile catalogue or carried file is refused and installs nothing: a changed byte, a short file, an unknown or path-like id, missing or extra files, duplicate names, links, a size that lies, very long or deeply nested text, a full disk.
- [ ] (M51) A kill at each step, then a restart, never leaves a half-installed add-on that counts as installed.
- [ ] (M51) A wrong hash is refused for a wheel and for a conda package, online and carried.
- [ ] (M51) Removal during a run is refused; after removal, projects and old results open.
- [ ] (M51) The whole path works with no network, on the installed package and on the AppImage started twice.
- [ ] (M51) A model that needs a missing add-on opens, validates and saves; Run gives the new issue, with no advice to change `domain`.
- [ ] (M51) An app update with an older add-on present, and two installs at once, end in a stated state.
- [ ] (M51) The licences page lists every installed file's licence.
- [ ] (M51) CI checks every list: hashes, allowed licences, no ParMETIS, no CUDA; a driver imports nothing from `ithax`.
- [ ] (M51) The same tests pass on Windows.

## Changes in this version

- 2026-12-25, version 0.1: first draft (`docs/research/council-2026-12-25/coverage/README.md`).
