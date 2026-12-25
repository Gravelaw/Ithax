/**
 * A `process` model as a picture (spec 3 "Canvas behaviour"; `design-system.md` "Block
 * styles", "Line styles"): its components as blocks, its connections and references as lines,
 * and the review's marks on both. Pure: the same model, types, issues and marks give the same
 * graph.
 */
import { type Edge, MarkerType, type Node } from "@xyflow/react";
import type { ComponentType, Issue, Model } from "../../../api/types";
import type { Drawing, GraphMarks, GraphNotation } from "../../graph/types";
import { throughPorts } from "../../Landing";
import {
  categoryOf,
  components,
  connections,
  issuesByComponent,
  portsOf,
  positionOf,
  readComponent,
  references,
  splitEnd,
} from "../../model";
import { NewLine } from "../../NewLine";
import { own, record } from "../../own";
import type { Change } from "../../review";
import {
  type BlockData,
  BlockNode,
  type BlockNodeType,
  blockName,
  GhostNode,
  type GhostNodeType,
} from "./BlockNode";
import { addEdits, canLink, deleteEdits, linkEdits, planDelete } from "./edits";
import { BlankCanvas, Fidelity, LinkDialog } from "./parts";
import { ReferenceEdge } from "./ReferenceEdge";

type CanvasNode = BlockNodeType | GhostNodeType;

/** The marks on blocks, by the block's id now; and the removed blocks, by their old id. */
function blockMarks(marks: readonly Change[]): GraphMarks {
  const live = new Map<string, Change>();
  const removed: Change[] = [];
  const linked = new Map<string, Change>();
  const gone: Change[] = [];
  for (const item of marks) {
    const { ref } = item;
    if (ref.kind === "list" && ref.key === "components") {
      if (item.after === undefined) removed.push(item);
      else live.set(ref.id, item);
    } else if (ref.kind === "list" && ref.key === "connections") {
      if (item.after === undefined) gone.push(item);
      else linked.set(ref.id, item);
    }
  }
  return { live, removed, connections: linked, gone };
}

/** The blocks as React Flow nodes, each keeping what the drawing knew of it before. */
function buildNodes(
  model: Model,
  types: Record<string, ComponentType>,
  issues: Issue[],
  previous: Node[],
  wanted: string[] | null,
  locked: boolean,
  renamed: Readonly<Record<string, string>>,
  marks: GraphMarks,
  learn: { id: string; tag: string } | null,
  landing: string | null,
): CanvasNode[] {
  // A renamed block keeps its selection and size under its new id.
  const before = new Map(previous.map((node) => [own<string>(renamed, node.id) ?? node.id, node]));
  const all = components(model);
  const linked = connections(model);
  const byBlock = issuesByComponent(issues, model);
  const blocks = all.map((component, index): BlockNodeType => {
    const ports = portsOf(component, own(types, component.type));
    const mine = byBlock.get(component.id) ?? [];
    const errors = mine.filter((issue) => issue.severity === "error").length;
    const connected = record<string[]>();
    for (const connection of linked) {
      const from = splitEnd(connection.from);
      const to = splitEnd(connection.to);
      if (from?.[0] === component.id)
        connected[from[1]] = [...(connected[from[1]] ?? []), connection.to];
      if (to?.[0] === component.id)
        connected[to[1]] = [...(connected[to[1]] ?? []), connection.from];
    }
    const data: BlockData = {
      component,
      category: categoryOf(component.type),
      inputs: ports.inputs,
      outputs: ports.outputs,
      connected,
      errors,
      warnings: mine.length - errors,
      messages: mine.map((issue) => `${issue.code} ${issue.message}`).join("\n"),
    };
    const mark = marks.live.get(component.id);
    if (mark) data.review = mark;
    if (learn?.id === component.id) data.learn = learn.tag;
    const old = before.get(component.id);
    const node: BlockNodeType = {
      id: component.id,
      type: "block",
      position: old?.dragging ? old.position : positionOf(component, index),
      data,
      ariaLabel: blockName(data),
      selected: wanted !== null ? wanted.includes(component.id) : (old?.selected ?? false),
      // Locked while read-only or while a write awaits its answer: a node's own flags win
      // over the flow's (review of PR #45).
      draggable: !locked,
      connectable: !locked,
      deletable: false,
    };
    if (component.id === landing) node.className = "landing";
    if (old?.measured) node.measured = old.measured;
    if (old?.dragging) node.dragging = true;
    return node;
  });
  // A removed block stays as a ghost where it was, until its change is reviewed.
  const ghosts = marks.removed.flatMap((item): GhostNodeType[] => {
    const component = readComponent(item.before);
    if (component === null) return [];
    const id = `ghost:${component.id}`;
    const node: GhostNodeType = {
      id,
      type: "ghost",
      position: positionOf(component, item.index ?? 0),
      data: { component, category: categoryOf(component.type), review: item },
      draggable: false,
      connectable: false,
      selectable: false,
      deletable: false,
      focusable: false,
    };
    const old = before.get(id);
    if (old?.measured) node.measured = old.measured;
    return [node];
  });
  return [...blocks, ...ghosts];
}

/** The connections and the reference lines as React Flow edges. */
function buildEdges(
  model: Model,
  types: Record<string, ComponentType>,
  previous: Edge[],
  clear: boolean,
  marks: GraphMarks,
  drawing: Drawing | null,
): Edge[] {
  const selected = new Set(previous.filter((edge) => edge.selected).map((edge) => edge.id));
  const all = components(model);
  const byId = new Map(all.map((component) => [component.id, component]));
  const edges: Edge[] = [];
  connections(model).forEach((connection, index) => {
    const from = splitEnd(connection.from);
    const to = splitEnd(connection.to);
    if (!from || !to) return;
    const source = byId.get(from[0]);
    const target = byId.get(to[0]);
    if (!source || !target) return;
    if (!portsOf(source, own(types, source.type)).outputs.includes(from[1])) return;
    if (!portsOf(target, own(types, target.type)).inputs.includes(to[1])) return;
    const id = `c${index}:${connection.from}>${connection.to}`;
    const mark = marks.connections.get(connection.from);
    const isNew = drawing?.from === connection.from && drawing.to === connection.to;
    const kind = mark ? (mark.before === undefined ? "added" : "changed") : null;
    edges.push({
      ...(kind
        ? { className: `review-${kind}`, label: kind === "added" ? "Added" : "Changed" }
        : {}),
      id,
      source: from[0],
      sourceHandle: from[1],
      target: to[0],
      targetHandle: to[1],
      type: isNew ? "new" : "smoothstep",
      markerEnd: { type: MarkerType.ArrowClosed },
      ariaLabel: `Connection from ${connection.from} to ${connection.to}`,
      selected: !clear && selected.has(id),
      deletable: false,
      data: isNew ? { index, onDrawn: drawing.onDrawn } : { index },
    });
  });
  // A removed connection is drawn as a ghost line while both its ends are drawn.
  const ghosts = new Set(marks.removed.map((item) => (item.before as { id: string }).id));
  for (const item of marks.gone) {
    const removed = item.before as { from?: unknown; to?: unknown };
    const from = typeof removed.from === "string" ? splitEnd(removed.from) : null;
    const to = typeof removed.to === "string" ? splitEnd(removed.to) : null;
    if (!from || !to) continue;
    const end = (id: string, port: string, side: "inputs" | "outputs") => {
      if (ghosts.has(id))
        return { node: `ghost:${id}`, handle: side === "outputs" ? "ghost-out" : "ghost-in" };
      const component = byId.get(id);
      if (!component || !portsOf(component, own(types, component.type))[side].includes(port))
        return null;
      return { node: id, handle: port };
    };
    const source = end(from[0], from[1], "outputs");
    const target = end(to[0], to[1], "inputs");
    if (!source || !target) continue;
    edges.push({
      id: `g:${String(removed.from)}>${String(removed.to)}`,
      source: source.node,
      sourceHandle: source.handle,
      target: target.node,
      targetHandle: target.handle,
      type: "smoothstep",
      className: "review-removed",
      label: "Removed",
      selectable: false,
      focusable: false,
      deletable: false,
    });
  }
  for (const reference of references(model)) {
    edges.push({
      id: `r:${reference.kind}:${reference.from}>${reference.to}`,
      source: reference.from,
      sourceHandle: "ref-out",
      target: reference.to,
      targetHandle: "ref-in",
      type: "reference",
      data: { kind: reference.kind },
      selectable: false,
      focusable: false,
      deletable: false,
    });
  }
  return edges;
}

export const processGraph: GraphNotation = {
  noun: "block",
  nodeTypes: { block: BlockNode, ghost: GhostNode },
  edgeTypes: { reference: ReferenceEdge, new: NewLine },
  marks: blockMarks,
  nodes: buildNodes,
  edges: buildEdges,
  through: (type, types) => throughPorts(type, own(types, type)),
  add: addEdits,
  planDelete,
  remove: deleteEdits,
  canLink,
  link: linkEdits,
  LinkDialog,
  Blank: BlankCanvas,
  Tools: Fidelity,
};
