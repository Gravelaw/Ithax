/**
 * The lines of an agent model's drawing (`docs/design/design-system.md` "Notation styles"): a
 * transition's arrow from state to state, joined to its card by a hairline, and the dashed line
 * from the state its agents meet. Neither can be selected: both are their transition's.
 */
import { type Edge, EdgeLabelRenderer, type EdgeProps, useInternalNode } from "@xyflow/react";
import { memo } from "react";
import { borderPoint, boxOf } from "../../graph/box";
import type { Point } from "../../model";
import { arrowOf, contactCurve, GRIP } from "./path";
import { type Bend, SIZES } from "./populations";

export type ArrowEdgeType = Edge<{ transition: string; bend: Bend }, "arrow">;
export type ContactEdgeType = Edge<{ words: Point | null }, "contact">;

function ArrowView({ id, source, target, data }: EdgeProps<ArrowEdgeType>) {
  const cardNode = useInternalNode(data?.transition ?? "");
  const from = boxOf(useInternalNode(source));
  const to = boxOf(useInternalNode(target));
  const card = boxOf(cardNode);
  if (from === null || to === null || data === undefined) return null;
  const isLoop = source === target;
  // The text size of the settings scales the items, and so their lines.
  const scale = from.width / SIZES.state.width;
  const { path, head, middle, ends } = arrowOf(from, to, data.bend, isLoop, scale);
  const joint = card === null ? null : borderPoint(card, { ...middle, width: 0, height: 0 });
  const grip = (end: "from" | "to", at: Point) => (
    <circle
      className="ag-arrow-end"
      data-end-of={data.transition}
      data-end={end}
      cx={at.x}
      cy={at.y}
      r={GRIP * scale}
    >
      <title>Drag this end to another state</title>
    </circle>
  );
  return (
    <g id={id} className={`ag-arrow${cardNode?.selected ? " selected" : ""}`}>
      <path d={path} className="ag-arrow-line" />
      <path d={head} className="ag-arrow-head" />
      {joint === null ? null : (
        <path d={`M${middle.x} ${middle.y} L${joint.x} ${joint.y}`} className="ag-stem" />
      )}
      {cardNode?.selected ? (
        <>
          {grip("from", ends.from)}
          {grip("to", ends.to)}
        </>
      ) : null}
    </g>
  );
}
export const Arrow = memo(ArrowView);

function ContactView({ id, source, target, data }: EdgeProps<ContactEdgeType>) {
  const state = boxOf(useInternalNode(source));
  const card = boxOf(useInternalNode(target));
  if (state === null || card === null || data === undefined) return null;
  const scale = state.width / SIZES.state.width;
  const { start, over, end } = contactCurve(state, card, scale);
  const { words } = data;
  const at = words === null ? null : { x: card.x + words.x * scale, y: card.y + words.y * scale };
  return (
    <>
      <path
        id={id}
        d={`M${start.x} ${start.y} Q${over.x} ${over.y} ${end.x} ${end.y}`}
        className="ag-contact"
      />
      <circle cx={end.x} cy={end.y} r={4} className="ag-contact-dot" />
      {at === null ? null : (
        <EdgeLabelRenderer>
          <span
            className="ag-contact-words small"
            style={{
              transform: `translate(-50%, -50%) translate(${at.x}px, ${at.y}px)`,
            }}
          >
            by contact with
          </span>
        </EdgeLabelRenderer>
      )}
    </>
  );
}
export const Contact = memo(ContactView);
