/** The arrow of a transition, from the border of one state to the border of another. Pure. */
import { type Box, borderPoint, centreOf } from "../../graph/box";
import type { Point } from "../../model";
import type { Bend } from "./populations";

/** The radius of the target an end is dragged by. */
export const GRIP = 12;
const HEAD = { length: 12, width: 12 } as const;

/** The dashed line of a contact: out of the state's top or bottom, and into the side of the card
 * that faces it. */
export function contactCurve(state: Box, card: Box, scale: number) {
  const [a, b] = [centreOf(state), centreOf(card)];
  const isAbove = b.y < a.y;
  const start = { x: a.x, y: isAbove ? state.y : state.y + state.height };
  const end = { x: a.x < b.x ? card.x : card.x + card.width, y: b.y };
  const over = { x: start.x, y: b.y + (isAbove ? -8 : 8) * scale };
  const pointAt = (part: number): Point => {
    const [one, two, three] = [(1 - part) ** 2, 2 * part * (1 - part), part ** 2];
    return {
      x: one * start.x + two * over.x + three * end.x,
      y: one * start.y + two * over.y + three * end.y,
    };
  };
  return { start, over, end, isAbove, pointAt };
}

export interface Arrow {
  path: string;
  /** The filled head, its point on the state's border. */
  head: string;
  /** The middle of the line, where its card is joined. */
  middle: Point;
  /** Where each end is held to be dragged: on the line, just clear of the state. */
  ends: { from: Point; to: Point };
}

/** `reach` from `start` towards `next`. */
function along(start: Point, next: Point, reach: number): Point {
  const length = Math.hypot(next.x - start.x, next.y - start.y) || 1;
  return {
    x: start.x + ((next.x - start.x) * reach) / length,
    y: start.y + ((next.y - start.y) * reach) / length,
  };
}

const at = ({ x, y }: Point) => `${x} ${y}`;

/** A head that ends at `tip`, coming from `before`; and where the line stops at its back. */
function headAt(tip: Point, before: Point, scale: number): { head: string; back: Point } {
  const length = Math.hypot(tip.x - before.x, tip.y - before.y) || 1;
  const along = { x: (tip.x - before.x) / length, y: (tip.y - before.y) / length };
  const long = HEAD.length * scale;
  const back = { x: tip.x - along.x * long, y: tip.y - along.y * long };
  const half = (HEAD.width * scale) / 2;
  const one = { x: back.x - along.y * half, y: back.y + along.x * half };
  const other = { x: back.x + along.y * half, y: back.y - along.x * half };
  return { head: `M${at(tip)} L${at(one)} L${at(other)} Z`, back };
}

/** `scale` is the text size of the settings, which the boxes are drawn at. */
export function arrowOf(
  from: Box,
  to: Box,
  { bow: bent, side }: Bend,
  isLoop: boolean,
  scale: number,
): Arrow {
  const bow = bent * scale;
  const reach = GRIP * scale;
  if (isLoop) {
    // Out of the state's top and back into it.
    const start = { x: from.x + from.width * 0.3, y: from.y };
    const end = { x: from.x + from.width * 0.7, y: from.y };
    const top = from.y - 24 * scale;
    const { head, back } = headAt(end, { x: end.x, y: top }, scale);
    return {
      path: `M${at(start)} C${start.x} ${top} ${end.x} ${top} ${at(back)}`,
      head,
      middle: { x: (start.x + end.x) / 2, y: top + 6 * scale },
      ends: {
        from: along(start, { x: start.x, y: top }, reach),
        to: along(end, { x: end.x, y: top }, reach),
      },
    };
  }
  const [a, b] = [centreOf(from), centreOf(to)];
  // A curve's middle is halfway to the point that pulls it.
  const pull = { x: (a.x + b.x) / 2 + side.x * bow * 2, y: (a.y + b.y) / 2 + side.y * bow * 2 };
  const towards = { ...pull, width: 0, height: 0 };
  const start = borderPoint(from, bow === 0 ? to : towards);
  const end = borderPoint(to, bow === 0 ? from : towards);
  const { head, back } = headAt(end, bow === 0 ? start : pull, scale);
  const ends = {
    from: along(start, bow === 0 ? end : pull, reach),
    to: along(end, bow === 0 ? start : pull, reach),
  };
  const middle = {
    x: (start.x + 2 * pull.x + end.x) / 4,
    y: (start.y + 2 * pull.y + end.y) / 4,
  };
  return bow === 0
    ? {
        path: `M${at(start)} L${at(back)}`,
        head,
        middle: { x: (start.x + end.x) / 2, y: (start.y + end.y) / 2 },
        ends,
      }
    : {
        path: `M${at(start)} Q${at(pull)} ${at(back)}`,
        head,
        middle,
        ends,
      };
}
