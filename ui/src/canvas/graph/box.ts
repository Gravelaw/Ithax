/** The boxes of drawn items, for lines that run from border to border. */
import type { useInternalNode } from "@xyflow/react";
import type { Point } from "../model";

export interface Box extends Point {
  width: number;
  height: number;
}

export function boxOf(node: ReturnType<typeof useInternalNode>): Box | null {
  if (!node) return null;
  return {
    x: node.internals.positionAbsolute.x,
    y: node.internals.positionAbsolute.y,
    width: node.measured.width ?? 0,
    height: node.measured.height ?? 0,
  };
}

export function centreOf(box: Box): Point {
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}

/** Where the line from one box's centre towards another's leaves the first box. */
export function borderPoint(from: Box, towards: Box): Point {
  const centre = centreOf(from);
  const other = centreOf(towards);
  const dx = other.x - centre.x;
  const dy = other.y - centre.y;
  if (dx === 0 && dy === 0) return centre;
  const scale = Math.min(
    dx === 0 ? Number.POSITIVE_INFINITY : from.width / 2 / Math.abs(dx),
    dy === 0 ? Number.POSITIVE_INFINITY : from.height / 2 / Math.abs(dy),
  );
  return { x: centre.x + dx * scale, y: centre.y + dy * scale };
}
