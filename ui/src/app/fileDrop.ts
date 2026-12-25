import { type HTMLAttributes, type InputHTMLAttributes, useState } from "react";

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
 */
export function useFileDrop(take: ((files: File[]) => void) | null): {
  over: boolean;
  area: Pick<HTMLAttributes<HTMLElement>, "onDragEnter">;
  input: InputHTMLAttributes<HTMLInputElement>;
} {
  const [over, setOver] = useState(false);
  const leave = () => setOver(false);
  return {
    over: over && take !== null,
    area: {
      onDragEnter: ({ dataTransfer: { types } }) => {
        if (types.includes("Files") || types.includes("text/uri-list")) setOver(take !== null);
      },
    },
    input: {
      type: "file",
      // Every file dropped is told, so that what is not taken can be said.
      multiple: true,
      disabled: take === null,
      tabIndex: -1,
      "aria-hidden": true,
      onDragLeave: leave,
      onDrop: leave,
      onChange: (event) => {
        const files = [...(event.target.files ?? [])];
        event.target.value = "";
        if (files.length > 0) take?.(files);
      },
    },
  };
}
