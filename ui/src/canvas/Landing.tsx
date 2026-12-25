/**
 * Where a block carried from the palette will land (`docs/design/canvas-interactions.md`
 * "Adding a block"; issue 715): over the canvas, the block in its own shape and size at the
 * place it will take, on the 8 px grid; anywhere else, its name beside the pointer. A block
 * with one input and one output that is held over a connection lands in it: `lineAt` finds
 * the connection and `throughPorts` says which ports would join it.
 */
import { type Edge, ViewportPortal } from "@xyflow/react";
import { createPortal } from "react-dom";
import type { ComponentType, Connection } from "../api/types";
import { iconOf } from "./BlockNode";
import type { Carried } from "./carry";
import { categoryOf, type Point, portsOf, typeName } from "./model";

/** How far from a line, on the screen, a block is still held over it. */
const REACH_PX = 8;

export interface LandingPlace {
  at: Point;
  /** The connection the block will join, and the id of its line. */
  joins: (Connection & { edge: string }) | null;
}

function under(x: number, y: number): Element | null {
  return document.elementFromPoint(x, y);
}

/** Whether (x, y) is on the canvas itself, not on a control or a panel that lies over it. */
export function onCanvas(x: number, y: number): boolean {
  const element = under(x, y);
  return Boolean(element?.closest(".canvas-flow") && !element.closest(".react-flow__panel"));
}

/** The connection whose line is at (x, y); none where a block lies there. */
export function lineAt(x: number, y: number, edges: readonly Edge[]): LandingPlace["joins"] {
  if (under(x, y)?.closest(".react-flow__node")) return null;
  const near = [0, -REACH_PX, REACH_PX].flatMap((by) => [
    [x + by, y],
    [x, y + by],
  ]) as [number, number][];
  for (const [atX, atY] of near) {
    const id = under(atX, atY)?.closest(".react-flow__edge")?.getAttribute("data-id");
    // A reference line and the ghost of a removed connection have no index in the model.
    const edge = edges.find((item) => item.id === id && item.data?.index !== undefined);
    if (edge === undefined) continue;
    const { source, sourceHandle, target, targetHandle } = edge;
    return { edge: edge.id, from: `${source}.${sourceHandle}`, to: `${target}.${targetHandle}` };
  }
  return null;
}

/** The input and output a new block of `type` would join a line by; `null` unless it has
 * exactly one of each (a source, a sink, a resource; a branch has no route yet). */
export function throughPorts(
  type: string,
  known: ComponentType | undefined,
): { input: string; output: string } | null {
  const { inputs, outputs } = portsOf({ id: "", type, params: {} }, known);
  const [input] = inputs;
  const [output] = outputs;
  if (inputs.length !== 1 || outputs.length !== 1) return null;
  return input === undefined || output === undefined ? null : { input, output };
}

export function Landing({ carried, place }: { carried: Carried; place: LandingPlace | null }) {
  const Glyph = iconOf(carried.type);
  const category = categoryOf(carried.type);
  if (place === null) {
    return createPortal(
      <div
        className={`palette-ghost cat-${category}`}
        style={{ left: carried.x, top: carried.y }}
        aria-hidden="true"
      >
        <span className="palette-disc">
          <Glyph size={16} weight="duotone" />
        </span>
        {typeName(carried.type)}
      </div>,
      document.body,
    );
  }
  return (
    <ViewportPortal>
      <div
        className={`block block-${category} block-landing`}
        style={{ left: place.at.x, top: place.at.y }}
        aria-hidden="true"
      >
        <span className="block-disc">
          <Glyph size={20} weight="duotone" />
        </span>
        <span className="block-text">
          <span className="block-title">{typeName(carried.type)}</span>
          {place.joins === null ? null : <span className="block-type small">Joins this line</span>}
        </span>
      </div>
    </ViewportPortal>
  );
}
