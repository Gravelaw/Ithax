# The desktop shell's capabilities, plugins and folder picker (#271)

M21, 2026-12-17. Issue #271 (M11-32, AKS-142 reading 6): the Tauri shell runs with no
capability and has no native folder picker. Done when the shell declares the capabilities and
plugins it needs and no more, a native folder picker opens projects, and the Linux package
tests still pass.

## What the shell is now

`desktop/src-tauri` (spec 3 "Service rules", Desktop shell): one window that loads the
interface from the service, `http://127.0.0.1:<port>/v1/ui/`. No capability is granted, so the
interface can call no Tauri command; navigation to another origin and new windows are refused.
"Open a project folder" (`ui/src/screens/OpenProjectDialog.tsx`) takes a full path typed by
hand, and its comment already expects "the desktop shell's folder picker".

## How Tauri 2 grants a page native calls

- A **capability** (Tauri 2 security model: capabilities, permissions, scopes) names the
  windows or webviews it applies to and the permissions they get. A page from an origin the
  app does not bundle, such as the service's, gets nothing unless the capability lists that
  origin under `remote.urls`.
- A capability can be **added at run time** (`Manager::add_capability`), so the origin can be
  the exact address the launcher printed, port included, rather than a pattern for every local
  port.
- The **dialog plugin** (`tauri-plugin-dialog`, MIT OR Apache-2.0; `rfd` on Linux, GTK 3)
  offers `dialog:allow-open`, the open dialog only; `directory: true` makes it a folder
  picker. Its JavaScript side is one call, `invoke("plugin:dialog|open", { options })` from
  `@tauri-apps/api`, through the IPC bridge Tauri injects into the webview.

## Options

1. **A "Choose folder…" button in the dialog, through the dialog plugin, for the service's
   origin only.** After the launcher prints the address, the shell adds one capability: window
   `main`, `remote.urls` the service's exact origin, the single permission `dialog:allow-open`.
   The interface shows the button only when the IPC bridge is there (in the shell), opens the
   folder picker and puts the chosen path in the field; Open then sends
   `POST /v1/projects/open` as before. In a browser nothing changes.
2. **A native menu item in the shell** ("Open project folder…"): the shell opens the picker
   itself and sends the path to the service with the token. The page gets no native call at
   all, but the shell then makes `/v1` calls of its own and the interface must learn about a
   project it did not open; the dialog's issues (E185, E186) would need a second display.
3. **A wider grant**: `core:default` and the dialog plugin's default permissions for every
   local origin. Simplest to write; grants save dialogs and messages the interface never uses,
   to any page on any local port.

**Chosen: 1.** One permission, one origin, one window: the least the picker needs, and the
interface keeps its one way of opening a project. The capability is declared in code next to
the launcher's address, not in `tauri.conf.json`, because the port is known only at run time;
`tauri.conf.json` keeps `"capabilities": []`.

## Tested

- Rust unit tests: the capability names only the service's origin and `dialog:allow-open`.
- Interface tests: the button appears only with the bridge, and a chosen folder fills the path;
  cancelling the picker leaves the field as it was.
- `pytest -m desktop` drives the shell to Home as before; `pytest -m package` builds and starts
  the Linux package.

## Sources

- Tauri 2 documentation, "Capabilities", "Permissions" and "Using Plugin Permissions"
  (`remote` URLs for remote pages).
- `tauri-plugin-dialog` 2.8.4 on crates.io and `@tauri-apps/plugin-dialog` 2.8.4 on npm (its JavaScript):
  `open({ directory: true })`, permission `dialog:allow-open`.
