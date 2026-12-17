# The desktop shell grants the interface one native call: a folder picker

## Status

Accepted, 2026-12-17, M21 (#271). Follows `docs/research/m21-desktop-shell.md`.

## Context

The desktop shell (spec 3 "Service rules", Desktop shell; AKS-142) granted no Tauri
capability, so "Open a project folder" took a typed path. #271 (M11-32) asks for the
capabilities and plugins the shell needs, and no more, and a native folder picker. The
interface is a remote page for Tauri: it comes from the service's own origin,
`http://127.0.0.1:<port>`, known only once the launcher has printed it.

## Decision

- The shell registers `tauri-plugin-dialog` and, after the launcher prints the address, adds
  one capability at run time (`CapabilityBuilder`): window `main`, `remote.urls` the
  interface's exact origin and port, and the single permission `dialog:allow-open`.
  `tauri.conf.json` keeps `"capabilities": []`, so nothing is granted before the address is
  known, or to any other origin or port.
- The interface offers "Choose folder…" in "Open a project folder" when Tauri's IPC bridge is
  in the page, and loads `@tauri-apps/api` only when it is pressed, to call
  `plugin:dialog|open` with `directory: true`. The plugin's own npm package is that one call
  and ships no licence text (only an SPDX file), so it is not added. The chosen folder
  fills the path; Open sends `POST /v1/projects/open` as before.
- The desktop test checks that the plugin's other commands (`message`, `save`) are refused in
  the shell and that the button is offered.

| Package | Version | Licence | Where |
| --- | --- | --- | --- |
| tauri-plugin-dialog (crate) | 2.8.4 | Apache-2.0 OR MIT | `desktop/src-tauri/Cargo.toml` |
| rfd (crate, through the plugin) | 0.17.2 | MIT | `Cargo.lock` |
| tauri-plugin-fs (crate, through the plugin) | 2.7.1 | Apache-2.0 OR MIT | `Cargo.lock` |
| tauri-plugin (crate, through the plugins) | 2.7.2 | Apache-2.0 OR MIT | `Cargo.lock` |
| @tauri-apps/api (npm) | 2.12.5 | Apache-2.0 OR MIT | `ui/package.json` |

The versions are the newest released more than two weeks before 2026-12-17 that fit the
shell's Tauri 2.12.5; each licence was read from crates.io and the npm registry. The Linux
package lists the shell's crates with their licences from `cargo metadata`
(`scripts/package_linux.py`, `shipped_crates`).

## Consequences

- Spec 3 "Service rules", Desktop shell, says what is granted, with a dated line.
- A browser is unchanged: no bridge, no button, the path is typed.

## Dependencies added

The five packages above. The interface's notices plugin now ships every licence file of a
package offered under a choice of licences (`LICENSE-MIT`, `LICENSE-APACHE-2.0`), as
`@tauri-apps/api` is.
