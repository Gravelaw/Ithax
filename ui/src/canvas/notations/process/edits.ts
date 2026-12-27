/**
 * The edits of the canvas's actions on a `process` model (spec 3 "Canvas behaviour", Add and
 * Delete; `canvas-interactions.md`): each built from the model shown, sent as one batch.
 */
import type { Connection, Edge } from "@xyflow/react";
import type { Edit, Model } from "../../../api/types";
import type { BlockDelete, Through } from "../../graph/types";
import type { LandingPlace } from "../../Landing";
import { connections, movesIn, splitEnd } from "../../model";
import type { Selection } from "../../SidePanel";

/** What a new block of a type starts with, where it is not left to be filled in: a branch the
 * rule that counts the items in service too (spec 2 "Branch rules"; issue 827). */
const STARTS: ReadonlyMap<string, Record<string, unknown>> = new Map([
  ["branch", { rule: "least_busy" }],
]);

/**
 * Adds a block at its place, on the connection it was let go on, if any, whose blocks that are
 * too close make room.
 */
export function addEdits(
  current: Model,
  made: string,
  type: string,
  { at, joins: line, moves }: LandingPlace,
  ports: Through | null,
): Edit[] {
  const edits: Edit[] = [
    {
      edit: "add_component",
      id: made,
      type,
      params: { ...STARTS.get(type) },
      ui: { x: at.x, y: at.y },
    },
  ];
  if (line !== null && ports !== null) {
    edits.push(
      { edit: "connect", from: line.from, to: `${made}.${ports.input}` },
      { edit: "connect", from: `${made}.${ports.output}`, to: line.to },
      ...movesIn(current, moves),
    );
  }
  return edits;
}

/** What deleting the selection removes; `null` when nothing is selected. */
export function planDelete(model: Model, selection: Selection): BlockDelete | null {
  const blocks = selection.blocks;
  const removed = new Set(blocks);
  const all = connections(model);
  const own = all.filter(
    (item) =>
      removed.has(splitEnd(item.from)?.[0] ?? "") || removed.has(splitEnd(item.to)?.[0] ?? ""),
  ).length;
  const others = selection.connections.filter((index) => {
    const item = all[index];
    return (
      item !== undefined &&
      !removed.has(splitEnd(item.from)?.[0] ?? "") &&
      !removed.has(splitEnd(item.to)?.[0] ?? "")
    );
  });
  if (blocks.length === 0 && others.length === 0) return null;
  return { blocks, connections: own + others.length, edges: others };
}

export function deleteEdits(model: Model, plan: BlockDelete): { label: string; edits: Edit[] } {
  const all = connections(model);
  const edits: Edit[] = [
    ...plan.blocks.map((id): Edit => ({ edit: "remove_component", id })),
    ...plan.edges
      .map((index) => all[index])
      .filter((item) => item !== undefined)
      .map((item): Edit => ({ edit: "disconnect", from: item.from })),
  ];
  const label =
    plan.blocks.length > 0
      ? `delete ${plan.blocks.join(", ")}`
      : `disconnect ${plan.edges.map((index) => all[index]?.from).join(", ")}`;
  return { label, edits };
}

/** `connect`; when it replaces a connection, a notice says so (`canvas-interactions.md`). */
export function linkEdits(
  model: Model,
  from: string,
  to: string,
): { label: string; edits: Edit[]; notice: string | null } {
  const was = connections(model).find((item) => item.from === from)?.to;
  return {
    label: `connect ${from} to ${to}`,
    edits: [{ edit: "connect", from, to }],
    notice: was !== undefined && was !== to ? `${from} now goes to ${to} (was ${was}).` : null,
  };
}

/** Whether both ends are ports: a reference line's ends are not. */
export function canLink({ sourceHandle, targetHandle }: Edge | Connection): boolean {
  return (
    sourceHandle !== "ref-out" &&
    targetHandle !== "ref-in" &&
    Boolean(sourceHandle) &&
    Boolean(targetHandle)
  );
}
