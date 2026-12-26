/**
 * Where the items of a drawing go when the model holds no place for them (spec 3 "Canvas
 * behaviour", Positions): a layered placement, ranks from the lines and order from the model.
 * Pure: the same items and lines always give the same picture, and no two items overlap.
 */
import type { Point } from "../model";
import type { Box } from "./box";

export interface Item {
  id: string;
  width: number;
  height: number;
  /** The place the model holds, which is kept as it is. */
  at?: Point;
}

/** A line from one item to another, which stands one rank further on. */
export type Line = readonly [from: string, to: string];

/** The space between ranks, and between the items of one rank. */
export interface Gaps {
  across: number;
  down: number;
}
const GAPS: Gaps = { across: 64, down: 40 };
const START = 40;

/** What follows each of `ids`, from the lines between two of them. */
export function followers(ids: Iterable<string>, lines: readonly Line[]): Map<string, string[]> {
  const known = new Set(ids);
  const after = new Map<string, string[]>();
  for (const [from, to] of lines) {
    if (from !== to && known.has(from) && known.has(to)) {
      after.set(from, [...(after.get(from) ?? []), to]);
    }
  }
  return after;
}

/** The rank of each item: one more than the highest before it, lines that close a loop aside. */
export function ranksOf(ids: readonly string[], after: ReadonlyMap<string, string[]>) {
  const order: string[] = [];
  const state = new Map<string, "open" | "done">();
  const kept = new Map<string, string[]>();
  for (const start of ids) {
    if (state.has(start)) continue;
    // Depth first with its own stack: a chain of thousands of items is not a deep call.
    const stack: { id: string; next: number }[] = [{ id: start, next: 0 }];
    state.set(start, "open");
    while (stack.length > 0) {
      const top = stack[stack.length - 1] as { id: string; next: number };
      const to = after.get(top.id)?.[top.next];
      top.next += 1;
      if (to === undefined) {
        state.set(top.id, "done");
        order.push(top.id);
        stack.pop();
      } else if (state.get(to) !== "open") {
        kept.set(top.id, [...(kept.get(top.id) ?? []), to]);
        if (!state.has(to)) {
          state.set(to, "open");
          stack.push({ id: to, next: 0 });
        }
      }
    }
  }
  const ranks = new Map(ids.map((id) => [id, 0]));
  for (const id of order.reverse()) {
    const rank = ranks.get(id) ?? 0;
    for (const to of kept.get(id) ?? []) ranks.set(to, Math.max(ranks.get(to) ?? 0, rank + 1));
  }
  // An item nothing comes before stands beside the first it leads to, not far behind it.
  const led = new Set([...kept.values()].flat());
  for (const id of ids) {
    const next = kept.get(id) ?? [];
    if (led.has(id) || next.length === 0) continue;
    ranks.set(id, Math.min(...next.map((to) => ranks.get(to) ?? 0)) - 1);
  }
  return ranks;
}

/** Where in `placed`, which goes by the tops, the first one stands whose top is below `y`. */
function firstBelow(placed: readonly Box[], y: number): number {
  let low = 0;
  let high = placed.length;
  while (low < high) {
    const middle = (low + high) >> 1;
    if ((placed[middle] as Box).y <= y) low = middle + 1;
    else high = middle;
  }
  return low;
}

/** Where every item goes as if the model held no places, so that the item a user moves is the
 * only one that moves. */
export function layered(
  items: readonly Item[],
  lines: readonly Line[],
  { across, down }: Gaps = GAPS,
): Map<string, Point> {
  const byId = new Map(items.map((item) => [item.id, item]));
  const ranks = ranksOf([...byId.keys()], followers(byId.keys(), lines));
  const columns = new Map<number, Item[]>();
  for (const item of byId.values()) {
    const rank = ranks.get(item.id) ?? 0;
    columns.set(rank, [...(columns.get(rank) ?? []), item]);
  }
  const laid = new Map<string, Point>();
  let x = START;
  for (const rank of [...columns.keys()].sort((a, b) => a - b)) {
    const column = columns.get(rank) ?? [];
    let y = START;
    for (const item of column) {
      laid.set(item.id, { x, y });
      y += item.height + down;
    }
    x += Math.max(...column.map((item) => item.width)) + across;
  }
  return laid;
}

/** The places the model holds, as they are, and those `laid` out for the other items: one that a
 * held place has come to stand on makes room downwards. */
export function besideHeld(
  items: readonly Item[],
  laid: ReadonlyMap<string, Point>,
  down = GAPS.down,
): Map<string, Point> {
  const places = new Map<string, Point>();
  // By their tops, so that one pass from the top down finds the room for an item.
  const placed: Box[] = [];
  const place = ({ id, width, height }: Item, at: Point) => {
    places.set(id, at);
    placed.splice(firstBelow(placed, at.y), 0, { ...at, width, height });
  };
  for (const item of items) {
    if (item.at !== undefined) place(item, item.at);
  }
  for (const item of items) {
    if (item.at !== undefined) continue;
    const { x, y } = laid.get(item.id) ?? { x: START, y: START };
    let top = y;
    for (const other of placed) {
      if (other.y >= top + item.height) break;
      if (other.x >= x + item.width || x >= other.x + other.width) continue;
      const under = other.y + other.height;
      // Once it has to move, it keeps the gap to all it goes under.
      if (under + (top > y ? down : 0) > top) top = under + down;
    }
    place(item, { x, y: top });
  }
  return places;
}

/** A place for every item: the model's own where it holds one. */
export function placesOf(
  items: readonly Item[],
  lines: readonly Line[],
  gaps: Gaps = GAPS,
): Map<string, Point> {
  const once = [...new Map(items.map((item) => [item.id, item])).values()];
  return besideHeld(once, layered(once, lines, gaps), gaps.down);
}
