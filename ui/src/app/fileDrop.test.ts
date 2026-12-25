import { createEvent, fireEvent, renderHook } from "@testing-library/react";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { ignoreDroppedFiles, useFileDrop } from "./fileDrop";

/** Fires a drag event on `on`; whether it was stopped, and the effect the drag then shows. */
function drag(kind: "dragEnter" | "dragOver" | "drop", on: Element, types: string[]) {
  const dataTransfer = { types, dropEffect: "copy" };
  const event = createEvent[kind](on, { dataTransfer });
  fireEvent(on, event);
  return { stopped: event.defaultPrevented, effect: dataTransfer.dropEffect };
}

describe("a file dropped on the window", () => {
  beforeAll(() => ignoreDroppedFiles(window));

  it.each(["dragEnter", "dragOver", "drop"] as const)(
    "is ignored outside a drop area (%s)",
    (kind) => {
      expect(drag(kind, document.body, ["Files"])).toEqual({ stopped: true, effect: "none" });
    },
  );

  it.each(["dragOver", "drop"] as const)("reaches a drop area that takes it (%s)", (kind) => {
    const area = document.createElement("div");
    document.body.append(area);
    area.addEventListener(kind.toLowerCase(), (event) => event.preventDefault());
    expect(drag(kind, area, ["Files"])).toEqual({ stopped: true, effect: "copy" });
    area.remove();
  });

  it("reaches a file input, unless it is off", () => {
    const input = document.createElement("input");
    input.type = "file";
    document.body.append(input);
    expect(drag("drop", input, ["Files"])).toEqual({ stopped: false, effect: "copy" });
    input.disabled = true;
    expect(drag("drop", input, ["Files"])).toEqual({ stopped: true, effect: "none" });
    input.remove();
  });

  it("leaves a drag that holds no file alone", () => {
    expect(drag("drop", document.body, ["text/plain"])).toEqual({
      stopped: false,
      effect: "copy",
    });
  });
});

describe("a drop area for files", () => {
  it("covers itself as the drag enters, before the next event", () => {
    const { result } = renderHook(() => useFileDrop<HTMLDivElement>(vi.fn()));
    const area = document.body.appendChild(document.createElement("div"));
    result.current.area.ref.current = area;
    // Not through `fireEvent`, which draws what waits: a drop may come first on a busy page.
    const enter = new Event("dragenter", { bubbles: true });
    area.dispatchEvent(Object.assign(enter, { dataTransfer: { types: ["Files"] } }));
    expect(result.current.over).toBe(true);
    area.remove();
  });
});
