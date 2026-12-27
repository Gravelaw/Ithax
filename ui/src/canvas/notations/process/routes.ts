/**
 * How the lines of a `process` drawing go round its blocks (spec 3 "Canvas behaviour"). A
 * connection runs right, down or up, and right again; one that leads back runs under or over. It
 * turns where React Flow would turn it unless a block stands there. Pure, in the size of the places.
 */
import type { Model } from "../../../api/types";
import { type Box, centreOf } from "../../graph/box";
import { connections, references, splitEnd } from "../../model";

/** Where a line turns, when not halfway: the x of its one fall, or the y of the row it runs along,
 * from `stub` behind the one port to `stub` before the other. */
export type Turn = { x: number } | { y: number; stub: number };

/** How far a line runs straight from a port, as React Flow has it. */
const STUB = 20;
/** From a block to a line that turns beside it, clear of the port's circle and the arrow. */
const BESIDE = 32;
/** From a block to a line that runs back past it, and between two such lines. */
const PAST = 18;
const LANE = 10;
/** The room a block keeps from a line that goes by. */
const ROOM = 4;
/** How many ways back are tried, the nearest first. */
const WAYS = 12;

type Piece = readonly [left: number, right: number, top: number, bottom: number];

const piece = (x1: number, y1: number, x2: number, y2: number): Piece => [
  Math.min(x1, x2),
  Math.max(x1, x2),
  Math.min(y1, y2),
  Math.max(y1, y2),
];

const hits = ([left, right, top, bottom]: Piece, box: Box) =>
  right > box.x - ROOM &&
  left < box.x + box.width + ROOM &&
  bottom > box.y - ROOM &&
  top < box.y + box.height + ROOM;

const clear = (pieces: readonly Piece[], boxes: readonly Box[]) =>
  !boxes.some((box) => pieces.some((one) => hits(one, box)));

type Boxes = ReadonlyMap<string, Box>;

/** How far below its block's top a port stands. */
export type PortAt = (id: string, side: "inputs" | "outputs", port: string) => number;

/** The heights at which a line that runs across `boxes` passes them all and keeps off `lanes`,
 * the nearest to `half` first. */
function freeRows(half: number, boxes: readonly Box[], lanes: readonly number[]): number[] {
  const taken = boxes.map(({ y, height }) => [y - PAST, y + height + PAST] as const);
  for (const at of lanes) taken.push([at - LANE, at + LANE]);
  taken.sort(([a], [b]) => a - b);
  const edges: number[] = [];
  let end = Number.NEGATIVE_INFINITY;
  for (const [top, bottom] of taken) {
    if (top >= end) edges.push(end, top);
    end = Math.max(end, bottom);
  }
  return [...edges, end]
    .filter(Number.isFinite)
    .sort((a, b) => Math.abs(a - half) - Math.abs(b - half) || b - a)
    .slice(0, WAYS);
}

/** The turn of each connection that needs one of its own, by its index in the model. */
export function turnsOf(model: Model, boxes: Boxes, portAt: PortAt): ReadonlyMap<number, Turn> {
  const turns = new Map<number, Turn>();
  const all = [...boxes];
  const lanes: Piece[] = [];
  for (const [index, { from, to }] of connections(model).entries()) {
    const [one, other] = [splitEnd(from), splitEnd(to)];
    const [source, target] = [boxes.get(one?.[0] ?? ""), boxes.get(other?.[0] ?? "")];
    if (!one || !other || !source || !target) continue;
    const [sx, sy] = [source.x + source.width, source.y + portAt(one[0], "outputs", one[1])];
    const [tx, ty] = [target.x, target.y + portAt(other[0], "inputs", other[1])];
    const isBack = sx + STUB >= tx - STUB;
    const stub = isBack ? STUB : BESIDE;
    const [out, into] = [sx + stub, tx - stub];
    const [left, right] = [Math.min(sx, into) - ROOM, Math.max(tx, out) + ROOM];
    const near = all.flatMap(([id, box]) =>
      box.x < right && box.x + box.width > left ? [{ id, ...box }] : [],
    );
    const others = near.filter(({ id }) => id !== one[0] && id !== other[0]);
    const half = (sy + ty) / 2;
    if (!isBack) {
      const falls = (x: number) =>
        clear([piece(sx, sy, x, sy), piece(x, sy, x, ty), piece(x, ty, tx, ty)], others);
      if (falls((sx + tx) / 2)) continue;
      const x = [out, into].find(falls);
      if (x !== undefined) turns.set(index, { x });
      if (x !== undefined || out >= into) continue;
    }
    // It runs along a row that is free, a way back past its own two blocks as well.
    const row = (y: number) => piece(out, y, into, y);
    const passed = near.filter(({ x, width }) => {
      const [from, until] = row(half);
      return x - ROOM < until && x + width + ROOM > from;
    });
    const beside = lanes.flatMap(([from, until, at]) =>
      from < Math.max(out, into) && until > Math.min(out, into) ? [at] : [],
    );
    const isFree = (y: number) =>
      clear([row(y)], passed) &&
      clear([piece(sx, sy, out, sy), piece(out, sy, out, y)], others) &&
      clear([piece(into, y, into, ty), piece(into, ty, tx, ty)], others);
    const isHalfFree = isBack && !beside.some((at) => Math.abs(at - half) < LANE) && isFree(half);
    const y = isHalfFree ? half : freeRows(half, passed, beside).find(isFree);
    if (y === undefined) continue;
    lanes.push(row(y));
    if (y !== half || !isBack) turns.set(index, { y, stub });
  }
  return turns;
}

/** The lines from a helper to a block over or under it that would run behind another block, by
 * `<helper>><block>`: they go round, beside the column. */
export function roundOf(model: Model, boxes: Boxes): ReadonlySet<string> {
  const all = [...boxes];
  const round = new Set<string>();
  for (const { from, to } of references(model)) {
    const [one, other] = [boxes.get(from), boxes.get(to)];
    if (!one || !other || Math.abs(one.x - other.x) >= one.width / 2) continue;
    const [start, end] = [centreOf(one), centreOf(other)];
    const line = piece(start.x, start.y, end.x, end.y);
    if (all.some(([id, box]) => id !== from && id !== to && hits(line, box))) {
      round.add(`${from}>${to}`);
    }
  }
  return round;
}
