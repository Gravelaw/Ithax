# Ithax runs natively on Windows: a preview before the beta, an installer in M27

## Status

Accepted, 2026-12-25. Owner decision on #848: asked in the project chat whether Ithax should run directly on
Windows, with "a preview before the beta and a proper installer later" recommended and WSL 2 or waiting until
after 1.0 as the alternatives, the owner answered "go ahead". It replaces the owner decision of 2026-11-16 on
#207 (Windows through WSL 2 until after Phase 3).

## Context

Most desktops run Windows, and the beta asks ordinary people to try the app; installing WSL 2 first is a step
most of them would not take. Release 1.0 runs on Windows
(`2026-12-25-what-release-1-0-holds.md`), which left open whether natively. In a dry run,
every locked package resolved for Windows x64, but nobody had run Ithax there
(`docs/research/council-2026-12-25/packages.md`, PKG-1 and PKG-2).

## Decision

- **Before the beta, a preview (#833).** A `windows-latest` CI job, saves and limits that work on Windows, and
  a wheel that carries the interface, so that one command starts Ithax in a browser.
- **In M27, a proper installer.** Whether it is signed, and with whose certificate, is the owner's to decide
  then (B5).
- **WSL 2 stays as the fallback**, with the Linux package or the AppImage.
- **Readings (reversible).** The preview has no desktop window: Tauri's Windows build comes with the
  installer. The remote run target and a stop that lets an engine finish its step stay as each platform allows.

## Consequences

- Spec 0 "Scope and build order", "Platform and hardware" and its risks, spec 3 "Architecture" and
  "Packaging", the overview, and the guide's M27 row say so.
- Spec 5's M27 row asks for native Windows. Spec 6's physics engines stay on WSL 2 on Windows until Phase 3
  looks at each one (a reading).
- M27's issue (#106) and its GitHub milestone are renamed.
- The CI job is allowed to fail at first and becomes a gate once it passes.

## Dependencies added

None.
