/**
 * Where a block carried from the palette will land (`docs/design/canvas-interactions.md`
 * "Adding a block"; issue 715): over the canvas, the block in its own shape and size at the
 * place it will take, on the 8 px grid; anywhere else, its name beside the pointer. A block
 * with one input and one output that is held over a connection lands in it: `lineAt` finds
 * the connection and `throughPorts` says which ports would join it.
 */
import { type Edge, type Node, useViewport, ViewportPortal } from "@xyflow/react";
import { useEffect } from "react";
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

/**
 * How far `path` runs from `to`, exact when it is within `reach` and more than that otherwise.
 * The distance changes by no more than the length walked, so a far line takes a few steps.
 */
function distance(path: SVGPathElement, to: Point, reach: number, step: number): number {
  const length = path.getTotalLength();
  let nearest = Number.POSITIVE_INFINITY;
  let along = 0;
  while (along <= length) {
    const at = path.getPointAtLength(along);
    const away = Math.hypot(at.x - to.x, at.y - to.y);
    nearest = Math.min(nearest, away);
    along += Math.max(step, away - reach);
  }
  return nearest;
}

function endsOf({ source, sourceHandle, target, targetHandle }: Edge): Connection {
  return { from: `${source}.${sourceHandle}`, to: `${target}.${targetHandle}` };
}

/** Whether `edge` still draws the connection `line`. */
export function sameLine(line: Connection, edge: Edge): boolean {
  const { from, to } = endsOf(edge);
  return line.from === from && line.to === to;
}

/**
 * The connection whose drawn line is nearest to (x, y) and within reach on the screen; none
 * where a block lies there. `at` is the same point in the canvas's own units, which the lines
 * are drawn in: not `elementFromPoint`, which finds React Flow's unseen wide line, whose
 * width on the screen changes with the zoom.
 */
export function lineAt(
  x: number,
  y: number,
  at: Point,
  zoom: number,
  edges: readonly Edge[],
): LandingPlace["joins"] {
  if (under(x, y)?.closest(".react-flow__node")) return null;
  const paths = new Map(
    [...document.querySelectorAll(".canvas-flow .react-flow__edge")].map((line) => [
      line.getAttribute("data-id"),
      line.querySelector<SVGPathElement>(".react-flow__edge-path"),
    ]),
  );
  const reach = REACH_PX / zoom;
  let nearest = reach;
  let found: LandingPlace["joins"] = null;
  for (const edge of edges) {
    // A reference line and the ghost of a removed connection have no index in the model.
    const path = edge.data?.index === undefined ? null : paths.get(edge.id);
    if (!path) continue;
    const away = distance(path, at, reach, 1 / zoom);
    if (away > nearest) continue;
    nearest = away;
    found = { edge: edge.id, ...endsOf(edge) };
  }
  return found;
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

export function Landing({
  carried,
  place,
  nodes,
  edges,
  onRedrawn,
}: {
  carried: Carried;
  place: LandingPlace | null;
  nodes: readonly Node[];
  edges: readonly Edge[];
  /** What lies under a still pointer may be another now: the place is to be found again. */
  onRedrawn: () => void;
}) {
  const { x, y, zoom } = useViewport();
  // biome-ignore lint/correctness/useExhaustiveDependencies: each is a reason to look again
  useEffect(() => {
    // React Flow draws a change of these after this effect.
    const frame = requestAnimationFrame(onRedrawn);
    return () => cancelAnimationFrame(frame);
  }, [nodes, edges, x, y, zoom, onRedrawn]);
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
