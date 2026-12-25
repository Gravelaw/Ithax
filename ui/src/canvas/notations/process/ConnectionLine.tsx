/**
 * A connection: React Flow's stepped line, which turns where `routes.ts` says when a block
 * stands in its way. The place it says is for 100% text, as every place is.
 */
import { BaseEdge, type Edge, type EdgeProps, getSmoothStepPath } from "@xyflow/react";
import { memo } from "react";
import { useTextScale } from "../../graph/textScale";
import type { Turn } from "./routes";

/** Drawn over another client's review: the ends of a removed line may be ghosts, without a turn. */
export type ConnectionEdge = Edge<{ index?: number; turn?: Turn }, "smoothstep">;

/** Where the line turns, for React Flow's path. */
export function turned(
  turn: Turn | undefined,
  scale: number,
): { centerX?: number; centerY?: number } {
  if (turn === undefined) return {};
  return "x" in turn ? { centerX: turn.x * scale } : { centerY: turn.y * scale };
}

function ConnectionLineView(props: EdgeProps<ConnectionEdge>) {
  const { id, data, label, style, markerEnd } = props;
  const scale = useTextScale();
  const [path, labelX, labelY] = getSmoothStepPath({ ...props, ...turned(data?.turn, scale) });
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
