/** What the nodes of every drawing have in common. */
import type { Node } from "@xyflow/react";
import type { Point } from "../model";
import { own } from "../own";

/** What the drawing knew of its nodes, a renamed item's under its new id. */
export function knownNodes(
  previous: readonly Node[],
  renamed: Readonly<Record<string, string>>,
): ReadonlyMap<string, Node> {
  return new Map(previous.map((node) => [own<string>(renamed, node.id) ?? node.id, node]));
}

/** Where a node stands, and what it keeps of the drawing before: its size, and a drag. */
export function placed(at: Point, old: Node | undefined): Pick<Node, "position"> & Partial<Node> {
  return {
    position: old?.dragging ? old.position : at,
    ...(old?.measured ? { measured: old.measured } : {}),
    ...(old?.dragging ? { dragging: true } : {}),
  };
}

/** The flags of an item. A node's own win over the flow's (review of PR #45): it is locked while
 * read-only or while a write awaits its answer. */
export function itemFlags(id: string, locked: boolean, landing: string | null): Partial<Node> {
  return {
    draggable: !locked,
    connectable: !locked,
    deletable: false,
    ...(id === landing ? { className: "landing" } : {}),
  };
}

/** The flags of what is shown and cannot be acted on, as a removed item is. */
export const STILL = {
  draggable: false,
  connectable: false,
  selectable: false,
  deletable: false,
  focusable: false,
} as const;

/** Whether an item is selected: one of those asked for, else as it was. */
export function isSelected(id: string, wanted: string[] | null, old: Node | undefined): boolean {
  return wanted !== null ? wanted.includes(id) : (old?.selected ?? false);
}
