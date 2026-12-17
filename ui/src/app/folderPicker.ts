/**
 * The desktop shell's native folder picker (#271; `docs/research/m21-desktop-shell.md`). In
 * the shell, Tauri's IPC bridge is in the page and the shell grants the dialog plugin's open
 * dialog to this origin only; in a browser there is no bridge and no picker, and the folder
 * is typed.
 */

/** Asks for a folder; its full path, or `null` when none is chosen. */
export type PickFolder = () => Promise<string | null>;

/** The shell's picker, or `null` outside the shell. */
export function shellPicker(): PickFolder | null {
  if (typeof window === "undefined" || !("__TAURI_INTERNALS__" in window)) return null;
  return async () => {
    // Loaded only in the shell, when it is first used. The dialog plugin's own JavaScript is
    // this one call, `open` in `@tauri-apps/plugin-dialog` 2.8.4.
    const { invoke } = await import("@tauri-apps/api/core");
    const options = { directory: true, multiple: false, title: "Open a project folder" };
    const chosen = await invoke<unknown>("plugin:dialog|open", { options });
    return typeof chosen === "string" ? chosen : null;
  };
}
