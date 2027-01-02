/**
 * A reference line: a server's `pool`, or a `schedule`'s or `failure`'s `target`
 * (`docs/design/design-system.md` "Line styles"). It is not a connection: drawn in the
 * resource colour with no arrowhead and a dot on the block it names, it differs by kind in
 * pattern (long dashes, dots, dash-dot), icon and word, and it cannot be selected; it
 * changes only when the setting changes in the side panel.
 */
import { CalendarDotsIcon, type Icon, UsersThreeIcon, WrenchIcon } from "@phosphor-icons/react";
import {
  BaseEdge,
  type Edge,
  EdgeLabelRenderer,
  type EdgeProps,
  getStraightPath,
  useInternalNode,
} from "@xyflow/react";
import { memo } from "react";
import { type Box, borderPoint, boxOf, centreOf } from "../../graph/box";
import { type Stretch, stretchOf, useTextScale } from "../../graph/textScale";
import type { ReferenceKind } from "../../model";
import { SPREAD } from "./places";

export const REFERENCE_STYLE: Record<ReferenceKind, { dash: string; word: string; icon: Icon }> = {
  pool: { dash: "10 5", word: "staffs", icon: UsersThreeIcon },
  repair: { dash: "10 5", word: "repairs", icon: UsersThreeIcon },
  schedule: { dash: "1.5 4", word: "sets hours", icon: CalendarDotsIcon },
  failure: { dash: "8 4 2 4", word: "breaks down", icon: WrenchIcon },
};

export type ReferenceEdgeType = Edge<{ kind: ReferenceKind; round?: boolean }, "reference">;

/** How far beside a column the line runs that goes round a block, and how far from the block it
 * names its word stands: between two rows, clear of both. */
const BESIDE = 14;
const WORD = 28;

/** The line from a helper to a block beyond another one of its column: out to the left of it,
 * along it, and in under the block's input. */
function roundPath(from: Box, to: Box, by: Stretch) {
  const x = Math.min(from.x, to.x) - BESIDE * by.x;
  const out = centreOf(from).y;
  const end = { x: to.x, y: to.y + to.height * 0.8 };
  const wordAt = from.y > to.y ? to.y + to.height + WORD * by.y : to.y - WORD * by.y;
  return { path: `M${from.x},${out}H${x}V${end.y}H${end.x}`, end, word: { x, y: wordAt } };
}

/** A reference line runs between the two blocks' borders, on the line joining their centres,
 * unless another block of their column stands between them. */
function ReferenceEdgeView({ id, source, target, data }: EdgeProps<ReferenceEdgeType>) {
  const kind = data?.kind ?? "pool";
  const style = REFERENCE_STYLE[kind];
  const from = boxOf(useInternalNode(source));
  const to = boxOf(useInternalNode(target));
  const stretch = stretchOf(useTextScale(), SPREAD);
  if (from === null || to === null) return null;
  const start = borderPoint(from, to);
  const end = borderPoint(to, from);
  const [straight, middleX, middleY] = getStraightPath({
    sourceX: start.x,
    sourceY: start.y,
    targetX: end.x,
    targetY: end.y,
  });
  const round = data?.round === true ? roundPath(from, to, stretch) : null;
  const path = round?.path ?? straight;
  const { x: targetX, y: targetY } = round?.end ?? end;
  const { x: labelX, y: labelY } = round?.word ?? { x: middleX, y: middleY };
  const Glyph = style.icon;
  return (
    <>
      <BaseEdge
        id={id}
        path={path}
        className={`reference reference-${kind}`}
        style={{ strokeDasharray: style.dash }}
      />
      <circle cx={targetX} cy={targetY} r={3.5} className="reference-dot" />
      <EdgeLabelRenderer>
        <span
          className={`reference-chip small reference-chip-${kind}`}
          style={{ transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)` }}
        >
          <Glyph size={12} weight="regular" aria-hidden="true" />
          {style.word}
        </span>
      </EdgeLabelRenderer>
    </>
  );
}

export const ReferenceEdge = memo(ReferenceEdgeView);
