/**
 * A file dropped outside a drop area does nothing (issue 710).
 * Without this the browser opens the file, in place of the app or beside it. A drop area
 * takes a file by calling `preventDefault` on its own `dragover` and `drop`, which run before
 * these: the listeners are the window's, so they are the last an event reaches. A drag that
 * holds no file, such as a palette block or a selected text, is left alone.
 */
export function ignoreDroppedFiles(target: Window): void {
  const ignore = (event: DragEvent) => {
    const drag = event.dataTransfer;
    if (event.defaultPrevented || drag === null || !drag.types.includes("Files")) return;
    event.preventDefault();
    drag.dropEffect = "none";
  };
  target.addEventListener("dragover", ignore);
  target.addEventListener("drop", ignore);
}
