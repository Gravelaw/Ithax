/**
 * A connection: React Flow's stepped line, which turns where `routes.ts` says when a block
 * stands in its way. The place it says is drawn as every place is.
 */
import { BaseEdge, type Edge, type EdgeProps, getSmoothStepPath } from "@xyflow/react";
import { memo } from "react";
import { type Stretch, stretchOf, useTextScale } from "../../graph/textScale";
import { SPREAD } from "./places";
import type { Turn } from "./routes";

/** Drawn over another client's review: the ends of a removed line may be ghosts, without a turn. */
export type ConnectionEdge = Edge<{ index?: number; turn?: Turn }, "smoothstep">;

type Ends = Parameters<typeof getSmoothStepPath>[0];

/** The path of a line and the middle of it, where its words stand. */
export function linePath(ends: Ends, turn: Turn | undefined, by: Stretch) {
  if (turn === undefined) return getSmoothStepPath(ends);
  if ("x" in turn) return getSmoothStepPath({ ...ends, centerX: turn.x * by.x });
  const { sourceX, sourceY, targetX, targetY } = ends;
  const [y, stub] = [turn.y * by.y, turn.stub * by.x];
  const [out, into] = [sourceX + stub, targetX - stub];
  const path = `M${sourceX},${sourceY}${corners([
    [sourceX, sourceY],
    [out, sourceY],
    [out, y],
    [into, y],
    [into, targetY],
    [targetX, targetY],
  ])}L${targetX},${targetY}`;
  return [path, (out + into) / 2, y] as const;
}

type At = readonly [x: number, y: number];

/** The corners between the first and the last point, rounded as React Flow's are. */
function corners(points: readonly At[]): string {
  return points
    .slice(1, -1)
    .map((corner, index) => {
      const [before, after] = [points[index] as At, points[index + 2] as At];
      const [start, end] = [towards(corner, before), towards(corner, after)];
      return `L${start[0]},${start[1]}Q${corner[0]},${corner[1]} ${end[0]},${end[1]}`;
    })
    .join("");
}

const RADIUS = 5;

/** The point a corner's radius from it, or halfway when the other is near. */
function towards([x, y]: At, [toX, toY]: At): At {
  const length = Math.hypot(toX - x, toY - y);
  const share = length === 0 ? 0 : Math.min(RADIUS, length / 2) / length;
  return [x + (toX - x) * share, y + (toY - y) * share];
}

function ConnectionLineView(props: EdgeProps<ConnectionEdge>) {
  const { id, data, label, style, markerEnd } = props;
  const stretch = stretchOf(useTextScale(), SPREAD);
  const [path, labelX, labelY] = linePath(props, data?.turn, stretch);
  return (
    <BaseEdge
      id={id}
      path={path}
      labelX={labelX}
      labelY={labelY}
      {...(label === undefined ? {} : { label })}
      {...(style === undefined ? {} : { style })}
      {...(markerEnd === undefined ? {} : { markerEnd })}
    />
  );
}

export const ConnectionLine = memo(ConnectionLineView);
