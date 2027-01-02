/**
 * A block: one model component (`docs/design/design-system.md` "Block styles", "Block
 * states", "Port styles"). Its shape says its category (capsule, rounded box, tag), an icon
 * disc and a title say what it is, badges count its issues (a round badge for errors, a
 * triangle for warnings), and its ports are the type's (a branch's routes on the right).
 * After an outside change a block carries its review mark (Added, Changed) with
 * Accept and Reject on hover or focus; a removed block is drawn as a ghost (`GhostNode`).
 */

import {
  ArrowRightIcon,
  ArrowsMergeIcon,
  ArrowsSplitIcon,
  BoxArrowDownIcon,
  BoxArrowUpIcon,
  CalendarDotsIcon,
  CircleIcon,
  ClockIcon,
  CubeIcon,
  FunctionIcon,
  type Icon,
  PipeIcon,
  RectangleIcon,
  RowsIcon,
  RulerIcon,
  SignInIcon,
  SignOutIcon,
  TimerIcon,
  UserGearIcon,
  UsersFourIcon,
  UsersThreeIcon,
  WarehouseIcon,
  WrenchIcon,
} from "@phosphor-icons/react";
import { Handle, type Node, type NodeProps, Position, useUpdateNodeInternals } from "@xyflow/react";
import { type CSSProperties, memo, useEffect } from "react";
import type { Component } from "../../../api/types";
import { RunMarks } from "../../AfterRun";
import {
  Badge,
  type ItemData,
  ItemMarks,
  markWords,
  namesOf,
  stateClasses,
} from "../../graph/ItemMarks";
import { type Category, shown, typeLine } from "../../model";
import { own } from "../../own";
import { MarkButtons, MarkChip } from "../../ReviewParts";
import type { Change } from "../../review";
import { heightOf, SPREAD } from "./places";

export const ICONS: Record<string, Icon> = {
  source: SignInIcon,
  sink: SignOutIcon,
  delay: TimerIcon,
  assign: FunctionIcon,
  measure: RulerIcon,
  branch: ArrowsSplitIcon,
  server: UserGearIcon,
  queue: RowsIcon,
  batch: BoxArrowDownIcon,
  unbatch: BoxArrowUpIcon,
  assemble: ArrowsMergeIcon,
  store: WarehouseIcon,
  resource_pool: UsersThreeIcon,
  schedule: CalendarDotsIcon,
  opening_hours: ClockIcon,
  failure: WrenchIcon,
  stock: RectangleIcon,
  flow: PipeIcon,
  auxiliary: CircleIcon,
  population: UsersFourIcon,
  transition: ArrowRightIcon,
};

export function iconOf(type: string): Icon {
  return own<Icon>(ICONS, type) ?? CubeIcon;
}

export interface BlockData extends ItemData {
  category: Category;
  inputs: string[];
  outputs: string[];
  /** For each port, the end it is connected to, for its title. */
  connected: Record<string, string[]>;
}

export type BlockNodeType = Node<BlockData, "block">;

/** A removed block, drawn where it was until its change is reviewed. */
export interface GhostData extends Record<string, unknown> {
  component: Component;
  category: Category;
  review: Change;
}

export type GhostNodeType = Node<GhostData, "ghost">;

/** "till, server, capacity 1, 1 error" (`docs/design/accessibility.md` "Screen readers"). */
export function blockName(data: BlockData): string {
  return [...namesOf(data.component), typeLine(data.component), ...markWords(data)]
    .join(", ")
    .replace(" · ", ", ");
}

function portTop(index: number, count: number): string {
  return `${portShare(index, count) * 100}%`;
}

/** How far down its block's side a port stands, as a part of the block's height. */
export const portShare = (index: number, count: number) => (index + 1) / (count + 1);

/** The room a branch keeps for its routes: a line each, and the width of the longest name. */
function routesStyle(routes: readonly string[]): CSSProperties {
  return {
    ...(routes.length > 2 ? { minHeight: `${(heightOf(routes.length) * SPREAD.y) / 16}rem` } : {}),
    "--route-chars": Math.max(0, ...routes.map((route) => [...route].length)),
  } as CSSProperties;
}

function ResourceMark({ component }: { component: Component }) {
  if (component.type === "resource_pool") {
    const capacity = component.params.capacity;
    return capacity === undefined ? null : (
      <span className="resource-count small">{shown(capacity)}</span>
    );
  }
  if (component.type === "schedule" || component.type === "opening_hours") {
    return <span className="resource-strip" aria-hidden="true" />;
  }
  if (component.type === "failure") return <span className="resource-stripes" aria-hidden="true" />;
  return null;
}

function BlockNodeView({ id, data, selected, isConnectable }: NodeProps<BlockNodeType>) {
  const { component, category } = data;
  // React Flow measures a node's handles once and keeps them; when the ports change (a
  // branch's routes renamed, added or removed) it is told to measure them again, or a new
  // port could not be connected nor a line drawn from it (review of PR #45).
  const updateInternals = useUpdateNodeInternals();
  const portKey = `${data.inputs.join(",")}|${data.outputs.join(",")}`;
  useEffect(() => {
    if (portKey) updateInternals(id);
  }, [id, portKey, updateInternals]);
  const Glyph = iconOf(component.type);
  const routes = component.type === "branch";
  return (
    <div
      className={`block block-${category}${stateClasses(data, selected)}${routes ? " block-routes" : ""}`}
      style={routes ? routesStyle(data.outputs) : undefined}
    >
      {data.inputs.map((port, index) => (
        <Handle
          key={`in-${port}`}
          id={port}
          type="target"
          position={Position.Left}
          isConnectable={isConnectable}
          className={`port${(own<string[]>(data.connected, port)?.length ?? 0) > 0 ? " port-connected" : ""}`}
          style={{ top: portTop(index, data.inputs.length) }}
          title={`Input port ${port} of ${component.id}`}
        />
      ))}
      <span className="block-disc" aria-hidden="true">
        <Glyph size={20} weight="duotone" />
      </span>
      <span className="block-text">
        <span className="block-title">{component.label ?? component.id}</span>
        <span className="block-type small">
          {component.label ? <span className="mono">{component.id} · </span> : null}
          {typeLine(component)}
        </span>
      </span>
      <ResourceMark component={component} />
      <Badge data={data} />
      {data.ran ? <RunMarks mark={data.ran} /> : null}
      <ItemMarks data={data} noun="block" />
      {data.outputs.map((port, index) => (
        <Handle
          key={`out-${port}`}
          id={port}
          type="source"
          position={Position.Right}
          isConnectable={isConnectable}
          className={`port${(own<string[]>(data.connected, port)?.length ?? 0) > 0 ? " port-connected" : ""}`}
          style={{ top: portTop(index, data.outputs.length) }}
          title={`Output port ${port} of ${component.id}${
            own<string[]>(data.connected, port)?.length
              ? `, connected to ${own<string[]>(data.connected, port)?.join(", ")}`
              : ""
          }`}
        >
          {routes ? <span className="port-label mono">{port}</span> : null}
        </Handle>
      ))}
      {/* Where reference lines meet the block; never a port. */}
      <Handle
        id="ref-out"
        type="source"
        position={Position.Bottom}
        className="ref-handle"
        isConnectable={false}
      />
      <Handle
        id="ref-in"
        type="target"
        position={Position.Top}
        className="ref-handle"
        isConnectable={false}
      />
    </div>
  );
}

export const BlockNode = memo(BlockNodeView);

function GhostNodeView({ data }: NodeProps<GhostNodeType>) {
  const { component } = data;
  const Glyph = iconOf(component.type);
  return (
    <div className={`block block-${data.category} block-ghost`}>
      <Handle
        id="ghost-in"
        type="target"
        position={Position.Left}
        className="ref-handle"
        isConnectable={false}
      />
      <span className="block-disc" aria-hidden="true">
        <Glyph size={20} weight="duotone" />
      </span>
      <span className="block-text">
        <span className="block-title">{component.label ?? component.id}</span>
        <span className="block-type small">{typeLine(component)}</span>
        <span className="visually-hidden">, removed by another client, to review</span>
      </span>
      <span className="block-review-mark">
        <MarkChip kind="removed" />
        <MarkButtons item={data.review} subject={`block ${component.id}`} />
      </span>
      <Handle
        id="ghost-out"
        type="source"
        position={Position.Right}
        className="ref-handle"
        isConnectable={false}
      />
    </div>
  );
}

export const GhostNode = memo(GhostNodeView);
