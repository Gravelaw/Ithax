/**
 * Where the items of a drawing go when the model holds no place for them (spec 3 "Canvas
 * behaviour", Positions): a layered placement, ranks from the lines and order from the model.
 * Pure: the same items and lines always give the same picture, and no two items overlap.
 */
import type { Point } from "../model";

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
const GAPS = { across: 64, down: 40 } as const;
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

function overlap(one: Item, a: Point, other: Item, b: Point): boolean {
  return (
    a.x < b.x + other.width &&
    b.x < a.x + one.width &&
    a.y < b.y + other.height &&
    b.y < a.y + one.height
  );
}

/** A place for every item: the model's own where it holds one. */
export function placesOf(
  items: readonly Item[],
  lines: readonly Line[],
  { across, down }: { across: number; down: number } = GAPS,
): Map<string, Point> {
  const byId = new Map(items.map((item) => [item.id, item]));
  const ranks = ranksOf([...byId.keys()], followers(byId.keys(), lines));
  const columns = new Map<number, Item[]>();
  for (const item of byId.values()) {
    const rank = ranks.get(item.id) ?? 0;
    columns.set(rank, [...(columns.get(rank) ?? []), item]);
  }
  // The whole layout is worked out as if no place were held, so that the item a user moves is
  // the only one that moves.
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
  return besideHeld([...byId.values()], laid, down);
}

/** The places the model holds, as they are, and those `laid` out for the other items: one that a
 * held place has come to stand on makes room downwards. */
export function besideHeld(
  items: readonly Item[],
  laid: ReadonlyMap<string, Point>,
  down: number,
): Map<string, Point> {
  const placed: Item[] = [];
  const places = new Map<string, Point>();
  for (const item of items) {
    if (item.at === undefined) continue;
    places.set(item.id, item.at);
    placed.push(item);
  }
  for (const item of items) {
    if (item.at !== undefined) continue;
    let at = laid.get(item.id) ?? { x: START, y: START };
    // bound: each pass moves below one of the items placed, and never up.
    for (;;) {
      const under = at;
      const hit = placed.find((other) =>
        overlap(item, under, other, places.get(other.id) as Point),
      );
      if (hit === undefined) break;
      at = { x: at.x, y: (places.get(hit.id) as Point).y + hit.height + down };
    }
    places.set(item.id, at);
    placed.push(item);
  }
  return places;
}
