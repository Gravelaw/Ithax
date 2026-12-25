/**
 * Room for a block that joins a line (`docs/design/canvas-interactions.md` "Adding a block";
 * `docs/decisions/2026-12-25-a-joining-block-makes-room.md`). The new block goes between the
 * line's two ends, past the blocks before it; only when the gap is too short do the blocks
 * after it give way, each no further than it must.
 */
import type { Connection } from "../api/types";
import { BLOCK_HEIGHT, BLOCK_WIDTH, GRID, type Point, splitEnd } from "./model";

export interface Box extends Point {
  id: string;
  width: number;
  height: number;
}

/** Between blocks along the line, and beside it: what the grid of an unplaced model has. */
const ALONG = { x: 48, y: 40 };
const BESIDE = 16;

const OTHER = { x: "y", y: "x" } as const;
const SIZE = { x: "width", y: "height" } as const;
type Axis = keyof typeof ALONG;

const centre = (box: Box, axis: Axis) => box[axis] + box[SIZE[axis]] / 2;

/** On the grid, never short of `value`. */
const up = (value: number) => Math.ceil(value / GRID) * GRID;
const down = (value: number) => Math.floor(value / GRID) * GRID;

/** Whether `a` and `b` lie beside each other across `axis`, so that they can meet along it. */
function level(a: Box, b: Box, axis: Axis): boolean {
  const across = OTHER[axis];
  const size = SIZE[across];
  return a[across] < b[across] + b[size] + BESIDE && b[across] < a[across] + a[size] + BESIDE;
}

function meets(a: Box, b: Box, axis: Axis): boolean {
  const gap = ALONG[axis];
  const size = SIZE[axis];
  return (
    level(a, b, axis) && a[axis] < b[axis] + b[size] + gap && b[axis] < a[axis] + a[size] + gap
  );
}

/**
 * Where a block let go at `at` on the line from `from` to `to` goes, and where each block that
 * has to move goes. A line to the right makes room to the right; one that turns back or runs
 * down makes it downwards. `null` when an end is not drawn.
 */
export function roomOnLine(
  at: Point,
  from: string,
  to: string,
  boxes: readonly Box[],
): { at: Point; moves: Map<string, Point> } | null {
  const source = boxes.find((box) => box.id === from);
  const target = boxes.find((box) => box.id === to);
  if (source === undefined || target === undefined) return null;
  const axis: Axis = target.x >= source.x + source.width ? "x" : "y";
  const size = SIZE[axis];
  const placed: Box = { id: "", ...at, width: BLOCK_WIDTH, height: BLOCK_HEIGHT };
  if (axis === "x") {
    // In one row with an end it is let go beside.
    const row = [source, target].find((end) => Math.abs(end.y - at.y) <= 2 * GRID);
    if (row !== undefined) placed.y = row.y;
  }
  const middle = centre(placed, axis);
  // The line's own ends bound it whichever side of them it was let go, and in any row.
  const [start, end] = axis === "y" && target.y < source.y ? [target, source] : [source, target];
  const others = boxes.filter((box) => box !== start && box !== end && level(box, placed, axis));
  const before = [start, ...others.filter((box) => centre(box, axis) < middle)];
  const after = [end, ...others.filter((box) => centre(box, axis) >= middle)];
  const first = up(Math.max(...before.map((box) => box[axis] + box[size] + ALONG[axis])));
  const last = down(Math.min(...after.map((box) => box[axis] - ALONG[axis])) - placed[size]);
  placed[axis] = Math.max(Math.min(placed[axis], last), first);

  const moves = new Map<string, Point>();
  const settled = [placed];
  let left = [...boxes].sort((a, b) => a[axis] - b[axis]);
  // bound: each turn settles one block of `left`.
  while (true) {
    const next = left.find((box) => settled.some((other) => meets(box, other, axis)));
    if (next === undefined) break;
    left = left.filter((box) => box !== next);
    const moved = { ...next };
    const inTheWay = () => settled.filter((other) => meets(moved, other, axis));
    // bound: each turn goes past one settled block for good.
    for (let other = inTheWay()[0]; other !== undefined; other = inTheWay()[0]) {
      moved[axis] = up(other[axis] + other[size] + ALONG[axis]);
    }
    settled.push(moved);
    moves.set(next.id, { x: moved.x, y: moved.y });
  }
  return { at: { x: placed.x, y: placed.y }, moves };
}

/** `roomOnLine` for a connection, by its two ends. */
export function lineRoom(line: Connection, at: Point, boxes: readonly Box[]) {
  const from = splitEnd(line.from)?.[0];
  const to = splitEnd(line.to)?.[0];
  return from === undefined || to === undefined ? null : roomOnLine(at, from, to, boxes);
}

/** Whether a new block at `at` lies under `point`. */
export function holds(at: Point, point: Point): boolean {
  return (
    point.x >= at.x &&
    point.x <= at.x + BLOCK_WIDTH &&
    point.y >= at.y &&
    point.y <= at.y + BLOCK_HEIGHT
  );
}
