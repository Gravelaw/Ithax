/**
 * Which items a key on the canvas is for (docs/design/accessibility.md "Keyboard map"): the
 * selection, or the item that has the focus when it is not selected.
 */
import type { Edge, Node } from "@xyflow/react";
import { type FocusEvent, useEffect, useMemo, useRef } from "react";
import type { Selection } from "../SidePanel";

const itemOf = (target: EventTarget | null): Element | null =>
  target instanceof Element ? target.closest(".react-flow__node, .react-flow__edge") : null;

/**
 * Whether the user has gone to the item with the focus since the selection was made. The focus
 * that the canvas gives, to the next item after a delete, and the one a pointer leaves are no
 * choice of an item: there the keys act on the selection, so that a second or a held Delete, or
 * one after Ctrl+A, takes nothing but what is selected.
 */
export function useReached() {
  const reached = useRef(false);
  const last = useRef<Element | null>(null);
  const input = useRef("");
  useEffect(() => {
    const onKey = ({ key }: KeyboardEvent) => {
      input.current = key;
    };
    const onPointer = () => {
      input.current = "pointer";
    };
    window.addEventListener("keydown", onKey, true);
    window.addEventListener("pointerdown", onPointer, true);
    return () => {
      window.removeEventListener("keydown", onKey, true);
      window.removeEventListener("pointerdown", onPointer, true);
    };
  }, []);
  return useMemo(
    () => ({
      isReached: () => reached.current,
      /** The selection has just been made, or the focus given: the keys are for the selection. */
      settle: () => {
        reached.current = false;
        last.current = itemOf(document.activeElement);
      },
      onFocusCapture: ({ target }: FocusEvent) => {
        const item = itemOf(target);
        // A dialog that closes gives the focus back to the item it was on, which changes nothing.
        const isAnother = item !== last.current || input.current === "Tab";
        if (isAnother) reached.current = item !== null && input.current !== "pointer";
        last.current = item;
      },
    }),
    [],
  );
}

/** The item the user has reached with Tab without selecting it: the selection that a key makes
 * of it. `null` when the focus is on a selected item, or on none. */
export function focusedSelection(
  target: EventTarget | null,
  nodes: readonly Pick<Node, "id" | "selected" | "selectable">[],
  edges: readonly Pick<Edge, "id" | "selected" | "type" | "data">[],
): Selection | null {
  const item = itemOf(target);
  const id = item?.getAttribute("data-id");
  if (item?.classList.contains("react-flow__node")) {
    const node = nodes.find((one) => one.id === id);
    // The mark of a removed item can be looked at, not acted on.
    return node && !node.selected && node.selectable !== false
      ? { blocks: [node.id], connections: [] }
      : null;
  }
  const edge = edges.find((one) => one.id === id && one.type !== "reference");
  return edge && !edge.selected
    ? { blocks: [], connections: [(edge.data as { index: number }).index] }
    : null;
}
