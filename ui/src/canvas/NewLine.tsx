/**
 * A connection the user has just made, drawn once from its output to its input
 * (docs/design/design-system.md "Motion"). It is the plain connection line with a length of
 * 1, so that one rule draws a line of any length; when it is drawn it says so, and the canvas
 * shows the plain line from then on.
 */
import { BaseEdge, type Edge, type EdgeProps, getSmoothStepPath } from "@xyflow/react";
import { useLayoutEffect, useRef } from "react";
import { whenSettled } from "../theme/motion";
import { useTextScale } from "./graph/textScale";
import { turned } from "./notations/process/ConnectionLine";
import type { Turn } from "./notations/process/routes";

type NewLineEdge = Edge<{ index: number; turn?: Turn; onDrawn?: () => void }, "new">;

export function NewLine(props: EdgeProps<NewLineEdge>) {
  const line = useRef<SVGGElement>(null);
  const onDrawn = props.data?.onDrawn;
  useLayoutEffect(() => whenSettled(line.current, () => onDrawn?.()), [onDrawn]);
  const scale = useTextScale();
  const [path] = getSmoothStepPath({ ...props, ...turned(props.data?.turn, scale) });
  return (
    <g ref={line} className="new-line">
      <BaseEdge
        id={props.id}
        path={path}
        pathLength={1}
        {...(props.markerEnd ? { markerEnd: props.markerEnd } : {})}
      />
    </g>
  );
}
