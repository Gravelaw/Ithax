/**
 * The lines of a stock-and-flow diagram (`docs/design/design-system.md` "Notation styles"): a
 * flow's pipe, two parallel lines from its valve to each end, and the information links, thin
 * curves read from the expressions. Neither can be selected: a pipe is its flow's, and a click on
 * a link opens the expression that gives it.
 */
import { type Edge, EdgeLabelRenderer, type EdgeProps, useInternalNode } from "@xyflow/react";
import { memo } from "react";
import { boxOf, centreOf } from "../../graph/box";
import { beforeHead, headPath, linkPath, pipePath, svgOf, valveBox } from "./path";
import { type EndName, SIZES } from "./stocks";

/** The target of a pipe's end, to drag it by. */
const GRIP = 24;

export type PipeEdgeType = Edge<{ end: EndName }, "pipe">;
export type LinkEdgeType = Edge<{ starts: boolean }, "link">;

function PipeView({ id, source, target, data }: EdgeProps<PipeEdgeType>) {
  const isInto = data?.end === "to";
  const flowNode = useInternalNode(isInto ? source : target);
  const flow = boxOf(flowNode);
  const item = boxOf(useInternalNode(isInto ? target : source));
  if (flow === null || item === null) return null;
  // The text size of the settings scales the items, and so their lines.
  const scale = flow.width / SIZES.flow.width;
  const pipe = pipePath(valveBox(flow, scale), item);
  const end = beforeHead(pipe, scale).at(-1) ?? centreOf(item);
  const line = svgOf(isInto ? beforeHead(pipe, scale) : pipe.points);
  return (
    <g id={id} className={`sf-pipe${flowNode?.selected ? " selected" : ""}`}>
      <path d={line} className="sf-pipe-walls" />
      <path d={line} className="sf-pipe-inside" />
      {isInto ? <path d={headPath(pipe, scale)} className="sf-pipe-head" /> : null}
      {flowNode?.selected ? (
        <circle
          className="sf-pipe-end"
          data-end-of={flowNode.id}
          data-end={data?.end}
          cx={end.x}
          cy={end.y}
          r={(GRIP * scale) / 2}
        >
          <title>Drag this end to a stock, or to empty canvas</title>
        </circle>
      ) : null}
    </g>
  );
}

export const Pipe = memo(PipeView);

function LinkView({ id, source, target, data, markerEnd }: EdgeProps<LinkEdgeType>) {
  const fromNode = useInternalNode(source);
  const toNode = useInternalNode(target);
  const from = boxOf(fromNode);
  const to = boxOf(toNode);
  if (from === null || to === null) return null;
  const { path, middle } = linkPath(from, to, {
    from: fromNode?.type === "auxiliary",
    to: toNode?.type === "auxiliary",
  });
  return (
    <>
      <path d={path} className="sf-link-target">
        <title>{`Open the expression of ${target}`}</title>
      </path>
      <path
        id={id}
        d={path}
        className={`sf-link${data?.starts ? " sf-link-starts" : ""}`}
        {...(markerEnd === undefined ? {} : { markerEnd })}
      />
      {data?.starts ? (
        <EdgeLabelRenderer>
          <span
            className="sf-link-words small"
            style={{ transform: `translate(-50%, -50%) translate(${middle.x}px, ${middle.y}px)` }}
          >
            starts from
          </span>
        </EdgeLabelRenderer>
      ) : null}
    </>
  );
}

export const InformationLink = memo(LinkView);
