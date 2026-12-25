/**
 * The items of a stock-and-flow diagram (`docs/design/design-system.md` "Notation styles"): a
 * stock is a rectangle, a flow a valve with its words under it, an auxiliary a circle, and an
 * end outside the model a cloud. They differ by shape, so they read without colour.
 */
import { Handle, type Node, type NodeProps, Position } from "@xyflow/react";
import { memo } from "react";
import { Badge, type ItemData, ItemMarks, stateClasses } from "../../graph/ItemMarks";
import { MarkButtons, MarkChip } from "../../ReviewParts";
import type { Change } from "../../review";
import type { EndName, Shape } from "./stocks";

export interface StockFlowData extends ItemData {
  shape: Exclude<Shape, "cloud">;
  /** What the item holds as text: a stock's start, a flow's rate, an auxiliary's equation. */
  expression: string;
  /** The parameters its expression names. */
  uses: readonly string[];
  /** The ends of a flow that name no stock. */
  broken: readonly EndName[];
}

export type StockFlowNode = Node<StockFlowData, "stock" | "flow" | "auxiliary">;
export type CloudNode = Node<{ flow: string; end: EndName }, "cloud">;
export type GoneNode = Node<{ id: string; shape: StockFlowData["shape"]; review: Change }, "gone">;

/** Where the lines meet an item: they are drawn to its border, so it is one unseen point. */
function Ends() {
  return (
    <>
      <Handle
        id="in"
        type="target"
        position={Position.Left}
        className="ref-handle"
        isConnectable={false}
      />
      <Handle
        id="out"
        type="source"
        position={Position.Right}
        className="ref-handle"
        isConnectable={false}
      />
    </>
  );
}

function Uses({ names }: { names: readonly string[] }) {
  if (names.length === 0) return null;
  const said = `uses ${names.join(", ")}`;
  return (
    <span className="sf-uses small" title={said}>
      {said}
    </span>
  );
}

/** The bow-tie of a flow's valve. */
function Valve() {
  return (
    <span className="sf-valve" aria-hidden="true">
      <svg viewBox="0 0 20 18" aria-hidden="true">
        <path d="M1 1 L19 17 L19 1 L1 17 Z" />
      </svg>
    </span>
  );
}

function ItemView({ data, selected }: NodeProps<StockFlowNode>) {
  const { component, shape, expression } = data;
  const said = shape === "stock" ? `starts at ${expression}` : expression;
  return (
    <div className={`sf-item sf-${shape}${stateClasses(data, selected)}`}>
      <Ends />
      {shape === "flow" ? <Valve /> : null}
      <span className="sf-title" title={component.label ? component.id : undefined}>
        {component.label ?? component.id}
      </span>
      {expression === "" ? null : (
        <span className={`sf-value small${shape === "stock" ? "" : " mono"}`} title={said}>
          {said}
        </span>
      )}
      <Uses names={data.uses} />
      <Badge data={data} />
      <ItemMarks data={data} noun={shape} />
    </div>
  );
}

export const StockFlowItem = memo(ItemView);

function CloudView() {
  return (
    <div className="sf-cloud">
      <Ends />
      <svg viewBox="0 0 32 24" aria-hidden="true">
        <path d="M8 21 a6 6 0 0 1 -1 -11.9 a7 7 0 0 1 13 -3.4 a5.5 5.5 0 0 1 7 6 a4.8 4.8 0 0 1 -2 9.3 Z" />
      </svg>
    </div>
  );
}

export const Cloud = memo(CloudView);

/** An item another client removed, where it was until its change is reviewed. */
function GoneView({ data }: NodeProps<GoneNode>) {
  return (
    <div className={`sf-item sf-${data.shape} block-ghost`}>
      <Ends />
      {data.shape === "flow" ? <Valve /> : null}
      <span className="sf-title">{data.id}</span>
      <span className="visually-hidden">, removed by another client, to review</span>
      <span className="block-review-mark">
        <MarkChip kind="removed" />
        <MarkButtons item={data.review} subject={`${data.shape} ${data.id}`} />
      </span>
    </div>
  );
}

export const Gone = memo(GoneView);
