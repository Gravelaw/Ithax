/** The lines of a stock-and-flow diagram as paths. Pure. */
import { type Box, borderPoint, centreOf } from "../../graph/box";
import type { Point } from "../../model";

/** The square target round a flow's valve, at the top of the flow's box. */
export const VALVE = 36;
/** The length of a pipe's arrowhead, which its lines stop before. */
export const HEAD = 10;

/** The valve's box in the box of its flow, whose words stand under it. */
export function valveBox(flow: Box, scale: number): Box {
  const size = VALVE * scale;
  return { x: flow.x + flow.width / 2 - size / 2, y: flow.y, width: size, height: size };
}

/** A pipe's end at an item: where it meets the border, and the way it goes in, as a unit step. */
export interface PipePath {
  points: Point[];
  into: Point;
}

/**
 * The right-angled pipe between a valve and a stock or cloud, from the valve's centre. It runs
 * straight where the item stands level with the valve or above or below it, else along and then
 * up or down.
 */
export function pipePath(valve: Box, item: Box): PipePath {
  const from = centreOf(valve);
  const to = centreOf(item);
  const isLevel = from.y > item.y && from.y < item.y + item.height;
  if (isLevel) {
    const right = to.x >= from.x;
    const x = right ? item.x : item.x + item.width;
    return { points: [from, { x, y: from.y }], into: { x: right ? 1 : -1, y: 0 } };
  }
  const down = to.y >= from.y;
  const end = { x: to.x, y: down ? item.y : item.y + item.height };
  const into = { x: 0, y: down ? 1 : -1 };
  if (from.x > item.x && from.x < item.x + item.width) {
    return { points: [from, { x: from.x, y: end.y }], into };
  }
  return { points: [from, { x: to.x, y: from.y }, end], into };
}

export function svgOf(points: readonly Point[]): string {
  return points.map(({ x, y }, index) => `${index === 0 ? "M" : "L"}${x} ${y}`).join(" ");
}

/** The pipe's points with its last one drawn back by the arrowhead. */
export function beforeHead({ points, into }: PipePath, scale: number): Point[] {
  const end = points[points.length - 1] as Point;
  const back = { x: end.x - into.x * HEAD * scale, y: end.y - into.y * HEAD * scale };
  return [...points.slice(0, -1), back];
}

/** The filled arrowhead where a pipe goes into an item. */
export function headPath({ points, into }: PipePath, scale: number): string {
  const { x, y } = points[points.length - 1] as Point;
  const long = HEAD * scale;
  const half = 7 * scale;
  const [bx, by] = [x - into.x * long, y - into.y * long];
  return `M${x} ${y} L${bx - into.y * half} ${by - into.x * half} L${bx + into.y * half} ${by + into.x * half} Z`;
}

/** Where a line from the centre of a round item towards another leaves it. */
function roundPoint(from: Box, towards: Box): Point {
  const centre = centreOf(from);
  const other = centreOf(towards);
  const far = Math.hypot(other.x - centre.x, other.y - centre.y);
  if (far === 0) return centre;
  const part = from.width / 2 / far;
  return {
    x: centre.x + (other.x - centre.x) * part,
    y: centre.y + (other.y - centre.y) * part,
  };
}

/** An information link: a curve from border to border, bent to its left so two do not meet;
 * and its middle, for its words. */
export function linkPath(
  from: Box,
  to: Box,
  round: { from: boolean; to: boolean },
): { path: string; middle: Point } {
  const start = round.from ? roundPoint(from, to) : borderPoint(from, to);
  const end = round.to ? roundPoint(to, from) : borderPoint(to, from);
  const bend = 0.2;
  const middle = {
    x: (start.x + end.x) / 2 + (end.y - start.y) * bend,
    y: (start.y + end.y) / 2 - (end.x - start.x) * bend,
  };
  return {
    path: `M${start.x} ${start.y} Q${middle.x} ${middle.y} ${end.x} ${end.y}`,
    // Halfway along the curve, not where its handle is.
    middle: {
      x: (start.x + end.x) / 4 + middle.x / 2,
      y: (start.y + end.y) / 4 + middle.y / 2,
    },
  };
}
