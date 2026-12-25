import { type InputHTMLAttributes, type RefObject, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";

/** Whether an event is on a file input that is on, which takes a dropped file by itself. */
const onFileInput = (event: Event) =>
  event.target instanceof HTMLInputElement &&
  event.target.type === "file" &&
  !event.target.disabled;

/**
 * A file dropped outside a drop area does nothing (issue 710).
 * Without this the browser opens the file, in place of the app or beside it. A drop area
 * takes a file by calling `preventDefault` on its own `dragover` and `drop`, which run before
 * these: the listeners are the window's, so they are the last an event reaches. A file input
 * takes it as its default action, so that is left alone, as is a drag that holds no file, such
 * as a selected text.
 */
export function ignoreDroppedFiles(target: Window): void {
  const ignore = (event: DragEvent) => {
    const drag = event.dataTransfer;
    if (event.defaultPrevented || drag === null || !drag.types.includes("Files")) return;
    if (onFileInput(event)) return;
    event.preventDefault();
    drag.dropEffect = "none";
  };
  // Entering is answered too: where the page changes under a still pointer, the element dropped
  // on may have been entered by the drop itself, with no `dragover` before it.
  target.addEventListener("dragenter", ignore);
  target.addEventListener("dragover", ignore);
  target.addEventListener("drop", ignore);
}

/**
 * A drop area for files (issue 715): spread `area` on the element, and draw over it an
 * `<input {...input}>` that covers it while `over`, and is out of the pointer's way otherwise.
 *
 * The input takes the drop, not a `drop` listener: WebKitGTK, which the desktop shell shows
 * the interface in, tells a page neither that a drag holds files nor which (webkit.org/b/271957),
 * and gives them only to a file input. A file is then dragged as an address, so a dragged
 * address shows the cover too; the input takes nothing from it. The input covers all the area,
 * so a drag that passes from one child to the next does not look like one that leaves. It stays
 * in the page, since its files come after the drop. While `take` is `null` it is no drop area.
 *
 * A cover that stayed after the drag would take every click. So the whole window is listened to:
 * a drag is over the area while the element it entered last is in the area's own part of the
 * page, whether or not it ever reached the input, and a dialog the area opened is not in it.
 *
 * `take` also gets the names of the folders dropped, where the engine tells them (WebKitGTK does
 * not); no file is taken then. A file input ignores a folder without a word.
 */
export function useFileDrop<T extends HTMLElement>(
  take: ((files: File[], folders: string[]) => void) | null,
): {
  over: boolean;
  area: { ref: RefObject<T | null> };
  input: InputHTMLAttributes<HTMLInputElement>;
} {
  const [over, setOver] = useState(false);
  const area = useRef<T>(null);
  const on = take !== null;
  useEffect(() => {
    if (!on) return;
    let entered: EventTarget | null = null;
    const enter = (event: DragEvent) => {
      entered = event.target;
      const types = event.dataTransfer?.types ?? [];
      const held = types.includes("Files") || types.includes("text/uri-list");
      const inside = held && entered instanceof Node && area.current?.contains(entered) === true;
      // Drawn now: a drop that came before the cover would miss its input, and do nothing.
      flushSync(() => setOver(inside));
    };
    // The next element is entered before the last is left, so this is the end of the drag, or
    // its way out of the window.
    const leave = (event: DragEvent) => {
      if (event.target === entered) setOver(false);
    };
    // A press is a mouse at work again, whatever was heard of the drag.
    const end = () => setOver(false);
    window.addEventListener("dragenter", enter);
    window.addEventListener("dragleave", leave);
    window.addEventListener("drop", end);
    window.addEventListener("pointerdown", end);
    return () => {
      window.removeEventListener("dragenter", enter);
      window.removeEventListener("dragleave", leave);
      window.removeEventListener("drop", end);
      window.removeEventListener("pointerdown", end);
      // The end of a drag may come while it is no drop area.
      setOver(false);
    };
  }, [on]);
  return {
    over: over && on,
    area: { ref: area },
    input: {
      type: "file",
      // Every file dropped is told, so that what is not taken can be said.
      multiple: true,
      disabled: !on,
      tabIndex: -1,
      "aria-hidden": true,
      onDrop: (event) => {
        const folders = foldersIn(event.dataTransfer);
        if (folders.length === 0) return;
        event.preventDefault();
        take?.([], folders);
      },
      onChange: (event) => {
        const files = [...(event.target.files ?? [])];
        event.target.value = "";
        if (files.length > 0) take?.(files, []);
      },
    },
  };
}

function foldersIn({ items }: DataTransfer): string[] {
  return [...(items ?? [])]
    .map((item) => item.webkitGetAsEntry?.())
    .flatMap((entry) => (entry?.isDirectory ? [entry.name] : []));
}
