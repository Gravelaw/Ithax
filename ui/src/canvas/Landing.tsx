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
import type { Carried } from "./carry";
import type { Stretch } from "./graph/textScale";
import type { GraphNotation } from "./graph/types";
import { categoryOf, type Point, portsOf, typeName } from "./model";
import { iconOf } from "./notations/process/BlockNode";

/** How far from a line, on the screen, a block is still held over it. */
const REACH_PX = 8;

/** The connection a carried block will join, as the model had it when the block came over it. */
interface Join extends Connection {
  /** The id of its line. */
  edge: string;
  /** What it was drawn from: the join ends when another program changes that. */
  drawnFrom: string;
  /** The line itself, before the blocks shown making room bent it. */
  path: SVGPathElement;
}

export interface LandingPlace {
  at: Point;
  joins: Join | null;
  /** Where the blocks that make room for it go. */
  moves: ReadonlyMap<string, Point>;
}

/** Where the pointer is, in the canvas's own units, and what the model has there. */
export interface Over {
  at: Point;
  zoom: number;
  nodes: readonly Node[];
  edges: readonly Edge[];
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

/** What the line of `edge` is drawn from: its ports, and the place and size of their blocks. */
function drawnFrom(edge: Edge, nodes: readonly Node[]): string {
  const blocks = nodes.filter(({ id }) => id === edge.source || id === edge.target);
  return JSON.stringify([
    endsOf(edge),
    blocks.map(({ position, measured }) => [position, measured]),
  ]);
}

function onBlock({ at, nodes }: Over): boolean {
  return nodes.some(({ position: { x, y }, measured: { width = 0, height = 0 } = {} }) => {
    return at.x >= x && at.x <= x + width && at.y >= y && at.y <= y + height;
  });
}

/** Whether the pointer is still over the line it found, wherever that is drawn meanwhile. */
export function stillOver(join: Join, over: Over): boolean {
  const edge = over.edges.find(({ id }) => id === join.edge);
  if (edge === undefined || drawnFrom(edge, over.nodes) !== join.drawnFrom) return false;
  const reach = REACH_PX / over.zoom;
  return !onBlock(over) && distance(join.path, over.at, reach, 1 / over.zoom) <= reach;
}

/**
 * The connection whose drawn line is nearest to the pointer and within reach on the screen;
 * none where a block lies there. To be asked only while the lines are drawn as the model has
 * them. Not by `elementFromPoint`, which finds React Flow's unseen wide line, whose width on
 * the screen changes with the zoom.
 */
export function lineAt(over: Over): Join | null {
  if (onBlock(over)) return null;
  const paths = new Map(
    [...document.querySelectorAll(".canvas-flow .react-flow__edge")].map((line) => [
      line.getAttribute("data-id"),
      line.querySelector<SVGPathElement>(".react-flow__edge-path"),
    ]),
  );
  const reach = REACH_PX / over.zoom;
  let nearest = reach;
  let found: { edge: Edge; path: SVGPathElement } | null = null;
  for (const edge of over.edges) {
    // A reference line and the ghost of a removed connection have no index in the model.
    const path = edge.data?.index === undefined ? null : paths.get(edge.id);
    if (!path) continue;
    const away = distance(path, over.at, reach, 1 / over.zoom);
    if (away > nearest) continue;
    nearest = away;
    found = { edge, path };
  }
  if (found === null) return null;
  const { edge, path } = found;
  return {
    ...endsOf(edge),
    edge: edge.id,
    drawnFrom: drawnFrom(edge, over.nodes),
    path: path.cloneNode() as SVGPathElement,
  };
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
  stretch,
  nodes,
  edges,
  onRedrawn,
  Item,
}: {
  carried: Carried;
  place: LandingPlace | null;
  /** How far places lie apart in the drawing. */
  stretch: Stretch;
  nodes: readonly Node[];
  edges: readonly Edge[];
  /** What lies under a still pointer may be another now: the place is to be found again. */
  onRedrawn: () => void;
  /** The item in its own shape and size. */
  Item: GraphNotation["Landing"];
}) {
  const { x, y, zoom } = useViewport();
  // A line let go of is drawn as the model has it again, and so are the others.
  const joined = place?.joins?.edge;
  // biome-ignore lint/correctness/useExhaustiveDependencies: each is a reason to look again
  useEffect(() => {
    // React Flow draws a change of these after this effect.
    const frame = requestAnimationFrame(onRedrawn);
    return () => cancelAnimationFrame(frame);
  }, [nodes, edges, joined, x, y, zoom, onRedrawn]);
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
        className="item-landing"
        style={{ left: place.at.x * stretch.x, top: place.at.y * stretch.y }}
        aria-hidden="true"
      >
        <Item type={carried.type} joins={place.joins !== null} />
      </div>
    </ViewportPortal>
  );
}
