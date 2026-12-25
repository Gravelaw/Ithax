/**
 * Which items a key on the canvas is for (docs/design/accessibility.md "Keyboard map"): the
 * selection, or the item that has the focus when it is not selected.
 */
import type { Edge, Node } from "@xyflow/react";
import type { Selection } from "../SidePanel";

/** The item the user has reached with Tab without selecting it: the selection that a key makes
 * of it. `null` when the focus is on a selected item, or on none. */
export function focusedSelection(
  target: EventTarget | null,
  nodes: readonly Pick<Node, "id" | "selected">[],
  edges: readonly Pick<Edge, "id" | "selected" | "type" | "data">[],
): Selection | null {
  const item =
    target instanceof Element ? target.closest(".react-flow__node, .react-flow__edge") : null;
  const id = item?.getAttribute("data-id");
  if (item?.classList.contains("react-flow__node")) {
    const node = nodes.find((one) => one.id === id);
    return node && !node.selected ? { blocks: [node.id], connections: [] } : null;
  }
  const edge = edges.find((one) => one.id === id && one.type !== "reference");
  return edge && !edge.selected
    ? { blocks: [], connections: [(edge.data as { index: number }).index] }
    : null;
}
