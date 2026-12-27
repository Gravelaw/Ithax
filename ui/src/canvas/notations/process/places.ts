/**
 * Where the blocks of a `process` model stand when it holds no place for them (spec 3 "Canvas
 * behaviour", Positions). The blocks that items flow through go from left to right, one rank for
 * each step, and a line that skips a rank has its own row there, so that it passes no block. A
 * pool, a schedule or a failure stands under or over the block it serves.
 * Pure: the same model always gives the same picture, and no two blocks overlap.
 */
import type { Component, Model } from "../../../api/types";
import type { Box } from "../../graph/box";
import { besideHeld, followers, type Item, type Line, ranksOf } from "../../graph/layout";
import {
  BLOCK_HEIGHT,
  BLOCK_WIDTH,
  components,
  connections,
  type Point,
  pointAt,
  references,
  snap,
  splitEnd,
} from "../../model";
import { own } from "../../own";

/**
 * The places of models are for blocks of this size (`BLOCK_WIDTH`, `BLOCK_HEIGHT`), and all that is
 * counted here and in `routes.ts` is in that size. The blocks are drawn larger, with room for
 * their results (issue 1064), and so is all between them.
 */
export const SPREAD = { x: 1.2, y: 1.5 };

/** A block's height in that size: a branch grows with its routes. */
export const heightOf = (routes: number) => BLOCK_HEIGHT + Math.max(0, routes - 2) * ROUTE_HEIGHT;
const ROUTE_HEIGHT = 20;

function sizeOf({ type, params }: Component) {
  const routes = type === "branch" ? own(params, "routes") : undefined;
  return { width: BLOCK_WIDTH, height: heightOf(Array.isArray(routes) ? routes.length : 0) };
}

/** From one block to the next: room for a line's bend, and above a block for a reference's word. */
const STEP = { x: BLOCK_WIDTH + 64, y: BLOCK_HEIGHT + 56 };
const START = 40;
/** How many blocks that nothing joins stand in a row. */
const IN_ROW = 4;
/** How many steps can be read side by side when the whole model is in view. */
const IN_VIEW = 5;

/** A block's column and row; a row can be a part of one, since each column is centred. */
type Cell = { rank: number; row: number };

function mean(values: readonly number[]): number {
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

/** The columns of the blocks that items flow through, each in the order that keeps the lines
 * from crossing: by where the blocks before them stand. */
function columnsOf(ids: readonly string[], lines: readonly Line[]): Map<number, string[]> {
  const ranks = ranksOf(ids, followers(ids, lines));
  const before = new Map<string, string[]>();
  const columns = new Map<number, string[]>();
  const add = (id: string, rank: number) => {
    const column = columns.get(rank);
    if (column === undefined) columns.set(rank, [id]);
    else column.push(id);
  };
  for (const id of ids) add(id, ranks.get(id) ?? 0);
  const lead = (from: string, to: string) => {
    const all = before.get(to);
    if (all === undefined) before.set(to, [from]);
    else all.push(from);
  };
  for (const [from, to] of lines) {
    const [first, last] = [ranks.get(from) ?? 0, ranks.get(to) ?? 0];
    if (last <= first) continue; // it closes a loop
    let previous = from;
    let isJoined = false;
    // Lines to one block run together from where they meet: one row, however many they are.
    for (let rank = first + 1; rank < last && !isJoined; rank += 1) {
      const passing = ` ${rank}:${to}`; // no block's id starts with a space
      isJoined = before.has(passing);
      if (!isJoined) add(passing, rank);
      lead(previous, passing);
      previous = passing;
    }
    if (!isJoined) lead(previous, to);
  }
  const height = new Map<string, number>();
  for (const rank of [...columns.keys()].sort((a, b) => a - b)) {
    const wanted = new Map(
      (columns.get(rank) ?? []).map((id) => {
        const heights = (before.get(id) ?? []).flatMap((one) => height.get(one) ?? []);
        return [id, heights.length === 0 ? 0 : mean(heights)];
      }),
    );
    const column = [...wanted.keys()].sort((a, b) => (wanted.get(a) ?? 0) - (wanted.get(b) ?? 0));
    columns.set(rank, column);
    for (const [place, id] of column.entries()) height.set(id, place - (column.length - 1) / 2);
  }
  return columns;
}

/** A long line of blocks as rows under each other, as text is, so that it can be read when all of
 * it is in view. It is cut only where a single line runs from one step to the next, and the
 * rows stand so far apart that this line goes back between them. */
function folded(
  columns: ReadonlyMap<number, string[]>,
  lines: readonly Line[],
  cells: Map<string, Cell>,
) {
  const ranks = [...columns.keys()].sort((a, b) => a - b);
  const wide = Math.max(IN_VIEW, Math.ceil(Math.sqrt(1.5 * ranks.length)));
  if (ranks.length <= wide) return;
  const each = Math.ceil(ranks.length / Math.ceil(ranks.length / wide));
  const passing = new Map<number, number>();
  for (const [from, to] of lines) {
    const ends = [cells.get(from)?.rank ?? 0, cells.get(to)?.rank ?? 0];
    for (let rank = Math.min(...ends); rank < Math.max(...ends); rank += 1) {
      passing.set(rank, (passing.get(rank) ?? 0) + 1);
    }
  }
  const alone = (rank: number) => columns.get(rank)?.length === 1;
  const starts = [ranks[0] ?? 0];
  for (const rank of ranks.slice(1)) {
    const isCut = alone(rank - 1) && alone(rank) && passing.get(rank - 1) === 1;
    if (isCut && rank - (starts.at(-1) ?? 0) >= each) starts.push(rank);
  }
  const bandOf = ({ rank }: Cell) => starts.findLastIndex((start) => start <= rank);
  const above = starts.map(() => 0);
  const below = starts.map(() => 0);
  for (const cell of cells.values()) {
    const band = bandOf(cell);
    above[band] = Math.max(above[band] ?? 0, -cell.row);
    below[band] = Math.max(below[band] ?? 0, cell.row);
  }
  const middles = [0];
  for (let band = 1; band < starts.length; band += 1) {
    const reach = Math.max(below[band - 1] ?? 0, above[band] ?? 0);
    middles.push((middles[band - 1] ?? 0) + 2 * reach + 1);
  }
  for (const [id, cell] of cells) {
    const band = bandOf(cell);
    const first = starts[Math.max(0, band)] ?? 0;
    cells.set(id, { rank: cell.rank - first, row: cell.row + (middles[band] ?? 0) });
  }
}

/** The pools, schedules and failures that no item flows through, each with the blocks it serves. */
function helpersOf(model: Model, flows: ReadonlySet<string>): Map<string, string[]> {
  const helpers = new Map<string, string[]>();
  for (const { from, to } of references(model)) {
    if (from === to || flows.has(from)) continue;
    helpers.set(from, [...(helpers.get(from) ?? []), to]);
  }
  return helpers;
}

/** The cells nearest to one, below it first. */
const AROUND = [
  [0, 1],
  [0, -1],
  [1, 1],
  [1, -1],
  [-1, 1],
  [-1, -1],
  [0, 2],
  [0, -2],
] as const;

function cellsOf(model: Model): Map<string, Cell> {
  const ids = components(model).map(({ id }) => id);
  const known = new Set(ids);
  const lines = connections(model).flatMap(({ from, to }): Line[] => {
    const [one, other] = [splitEnd(from)?.[0] ?? "", splitEnd(to)?.[0] ?? ""];
    return known.has(one) && known.has(other) && one !== other ? [[one, other]] : [];
  });
  const flows = new Set(lines.flat());
  // By how many rows a block is taller than most.
  const tall = new Map(
    components(model).map((one) => [one.id, (sizeOf(one).height - BLOCK_HEIGHT) / STEP.y]),
  );
  const helpers = helpersOf(model, flows);
  const columns = columnsOf(
    ids.filter((id) => flows.has(id)),
    lines,
  );
  const rankOf = new Map([...columns].flatMap(([rank, column]) => column.map((id) => [id, rank])));
  // The first under a block and the second over it have a row of their own in its column.
  const under = new Map<string, string>();
  const over = new Map<string, string>();
  for (const [helper, served] of helpers) {
    const hosts = served
      .filter((id) => flows.has(id))
      .sort((a, b) => (rankOf.get(a) ?? 0) - (rankOf.get(b) ?? 0));
    const middle = rankOf.get(hosts[Math.floor((hosts.length - 1) / 2)] ?? "");
    const column = columns.get(middle ?? 0) ?? [];
    // The middle one of those it serves there, as near as it can stand to each.
    const beside = column.filter((id) => hosts.includes(id));
    const host = beside[Math.floor((beside.length - 1) / 2)];
    if (host === undefined) continue;
    if (!under.has(host)) under.set(host, helper);
    else if (!over.has(host)) over.set(host, helper);
  }
  const cells = new Map<string, Cell>();
  for (const [rank, column] of columns) {
    const rows = column.flatMap((id) => [over.get(id) ?? [], id, under.get(id) ?? []].flat());
    // A row down for each, and more beside a tall one, so that all keep the same room.
    const downs = new Map<string, number>();
    let down = 0;
    for (const id of rows) {
      down += (tall.get(id) ?? 0) / 2;
      downs.set(id, down);
      down += 1 + (tall.get(id) ?? 0) / 2;
    }
    const middle = mean(column.map((id) => downs.get(id) ?? 0));
    for (const [id, row] of downs) {
      if (known.has(id)) cells.set(id, { rank, row: row - middle });
    }
  }
  const taken = (cell: Cell) =>
    [...cells.values()].some(({ rank, row }) => rank === cell.rank && Math.abs(row - cell.row) < 1);
  const below = () => 1 + Math.max(-1, ...[...cells.values()].map(({ row }) => row));
  // The other helpers stand near what they serve, which may be a helper itself.
  let waiting = [...helpers].filter(([id]) => !cells.has(id));
  for (let left = -1; waiting.length !== left; ) {
    left = waiting.length;
    waiting = waiting.filter(([id, served]) => {
      const host = served.flatMap((one) => cells.get(one) ?? [])[0];
      if (host === undefined) return true;
      const near = AROUND.map(([x, y]) => ({ rank: host.rank + x, row: host.row + y }));
      cells.set(id, near.find((cell) => !taken(cell)) ?? { rank: host.rank, row: below() });
      return false;
    });
  }
  folded(columns, lines, cells);
  // What nothing joins stands under the rest.
  const first = below();
  const ranks = [...cells.values()].map(({ rank }) => rank);
  const left = ranks.length === 0 ? 0 : Math.min(...ranks);
  const loose = ids.filter((id) => !cells.has(id));
  for (const [index, id] of loose.entries()) {
    cells.set(id, { rank: left + (index % IN_ROW), row: first + Math.floor(index / IN_ROW) });
  }
  return cells;
}

const boxes = new WeakMap<Model, ReadonlyMap<string, Box>>();

/** The box of every block, in the places of the model: where the model has it, or else where it is laid. */
export function processBoxes(model: Model): ReadonlyMap<string, Box> {
  const known = boxes.get(model);
  if (known !== undefined) return known;
  const items = components(model).map((component): Item => {
    const at = pointAt(component.ui);
    return { id: component.id, ...sizeOf(component), ...(at === undefined ? {} : { at }) };
  });
  const sizes = new Map(items.map((item) => [item.id, item]));
  const laid = new Map<string, Point>();
  if (items.some(({ at }) => at === undefined)) {
    const cells = [...cellsOf(model)];
    const left = Math.min(...cells.map(([, { rank }]) => rank));
    const top = Math.min(...cells.map(([, { row }]) => row));
    for (const [id, { rank, row }] of cells) {
      // A tall one keeps its middle, and so its line from the left, in its row.
      const taller = ((sizes.get(id)?.height ?? BLOCK_HEIGHT) - BLOCK_HEIGHT) / 2;
      const y = START + snap((row - top) * STEP.y - taller);
      laid.set(id, { x: START + (rank - left) * STEP.x, y });
    }
  }
  const places = besideHeld(items, laid, STEP.y - BLOCK_HEIGHT);
  const found = new Map(
    items.map(({ id, width, height }) => {
      const { x, y } = places.get(id) ?? { x: START, y: START };
      return [id, { x, y, width, height }];
    }),
  );
  boxes.set(model, found);
  return found;
}
