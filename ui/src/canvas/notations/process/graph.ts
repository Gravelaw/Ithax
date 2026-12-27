/**
 * A `process` model as a picture (spec 3 "Canvas behaviour"; `design-system.md` "Block
 * styles", "Line styles"): its components as blocks, its connections and references as lines,
 * and the review's marks on both. Pure: the same model, types, issues and marks give the same
 * graph.
 */
import { type Edge, MarkerType, type Node } from "@xyflow/react";
import type { ComponentType, Issue, Model } from "../../../api/types";
import type { Box } from "../../graph/box";
import { itemData } from "../../graph/ItemMarks";
import { graphMarks } from "../../graph/marks";
import { isSelected, itemFlags, knownNodes, placed, STILL } from "../../graph/nodes";
import type { Drawing, GraphMarks, GraphNotation } from "../../graph/types";
import { throughPorts } from "../../Landing";
import {
  BLOCK_HEIGHT,
  BLOCK_WIDTH,
  categoryOf,
  components,
  connections,
  issuesByComponent,
  movesIn,
  portsOf,
  positionOf,
  readComponent,
  references,
  splitEnd,
} from "../../model";
import { NewLine } from "../../NewLine";
import { own, record } from "../../own";
import {
  type BlockData,
  BlockNode,
  type BlockNodeType,
  blockName,
  GhostNode,
  type GhostNodeType,
  portShare,
} from "./BlockNode";
import { ConnectionLine } from "./ConnectionLine";
import { addEdits, canLink, deleteEdits, linkEdits, planDelete } from "./edits";
import { BlankCanvas, BlockLanding, Fidelity, LinkDialog } from "./parts";
import { processBoxes, SPREAD } from "./places";
import { REFERENCE_STYLE, ReferenceEdge } from "./ReferenceEdge";
import { type PortAt, roundOf, turnsOf } from "./routes";

type CanvasNode = BlockNodeType | GhostNodeType;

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
  const before = knownNodes(previous, renamed);
  const all = components(model);
  const linked = connections(model);
  const byBlock = issuesByComponent(issues, model);
  const boxes = processBoxes(reviewed(model, marks));
  const blocks = all.map((component, index): BlockNodeType => {
    const ports = portsOf(component, own(types, component.type));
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
      ...itemData(
        component,
        byBlock.get(component.id) ?? [],
        marks.live.get(component.id),
        learn,
        model,
      ),
      category: categoryOf(component.type),
      inputs: ports.inputs,
      outputs: ports.outputs,
      connected,
    };
    const old = before.get(component.id);
    return {
      ...placed(boxes.get(component.id) ?? positionOf(component, index), old),
      ...itemFlags(component.id, locked, landing),
      id: component.id,
      type: "block",
      data,
      ariaLabel: blockName(data),
      selected: isSelected(component.id, wanted, old),
    };
  });
  // A removed block stays as a ghost where it was, until its change is reviewed.
  const ghosts = marks.removed.flatMap((item): GhostNodeType[] => {
    const component = readComponent(item.before);
    if (component === null) return [];
    const id = `ghost:${component.id}`;
    const data = { component, category: categoryOf(component.type), review: item };
    const at = boxes.get(component.id) ?? positionOf(component, item.index ?? 0);
    return [{ ...placed(at, before.get(id)), ...STILL, id, type: "ghost", data }];
  });
  return [...blocks, ...ghosts];
}

/** The last answer of `reviewed` for each model: the nodes, lines and places each ask for it. */
const reviews = new WeakMap<Model, { marks: GraphMarks; earlier: Model }>();

/** The model with what a change under review took out of it, so that the blocks without places
 * stand as they stood, and a removed one where it was. */
function reviewed(model: Model, marks: GraphMarks): Model {
  if (marks.removed.length === 0) return model;
  const last = reviews.get(model);
  if (last?.marks === marks) return last.earlier;
  const all = [...components(model)];
  for (const item of marks.removed) {
    const component = readComponent(item.before);
    if (component === null || all.some(({ id }) => id === component.id)) continue;
    all.splice(item.index ?? all.length, 0, component);
  }
  const gone = marks.gone.flatMap(({ before }) => connections({ connections: [before] } as Model));
  // A connection that now leads elsewhere, as it was.
  const stood = connections(model).map((connection) => {
    const was = marks.connections.get(connection.from)?.before;
    return connections({ connections: [was] } as Model)[0] ?? connection;
  });
  const earlier = { ...model, components: all, connections: [...stood, ...gone] };
  reviews.set(model, { marks, earlier });
  return earlier;
}

/** The last turns of the lines between the boxes of a model: a selection finds them again. */
const ways = new WeakMap<
  ReadonlyMap<string, Box>,
  { types: Record<string, ComponentType>; turns: ReturnType<typeof turnsOf> }
>();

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
  const boxes = processBoxes(reviewed(model, marks));
  const portAt: PortAt = (id, side, port) => {
    const component = byId.get(id);
    if (component === undefined) return 0;
    const ports = portsOf(component, own(types, component.type));
    const height = boxes.get(id)?.height ?? BLOCK_HEIGHT;
    return height * portShare(Math.max(0, ports[side].indexOf(port)), ports[side].length);
  };
  const last = ways.get(boxes);
  const turns = last?.types === types ? last.turns : turnsOf(model, boxes, portAt);
  ways.set(boxes, { types, turns });
  const round = roundOf(model, boxes);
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
    const turn = turns.get(index);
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
      data: {
        index,
        ...(turn === undefined ? {} : { turn }),
        ...(isNew ? { onDrawn: drawing.onDrawn } : {}),
      },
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
      ariaLabel: `${reference.from} ${REFERENCE_STYLE[reference.kind].word} ${reference.to}`,
      data: {
        kind: reference.kind,
        round: round.has(`${reference.from}>${reference.to}`),
      },
      selectable: false,
      focusable: false,
      deletable: false,
    });
  }
  return edges;
}

const BLOCK = { width: BLOCK_WIDTH, height: BLOCK_HEIGHT };

export const processGraph: GraphNotation = {
  noun: "block",
  hasNames: false,
  hasRunMarks: true,
  places: (model, marks) => processBoxes(marks === undefined ? model : reviewed(model, marks)),
  moves: movesIn,
  placesOf: ({ id }) => [{ id, words: "Position" }],
  sizeOf: () => BLOCK,
  spread: SPREAD,
  leastText: 13,
  leadsTo: (model, component, types) =>
    portsOf(component, own(types, component.type)).outputs.length === 0
      ? null
      : connections(model)
          .filter(({ from }) => splitEnd(from)?.[0] === component.id)
          .map(({ to }) => to),
  nodeTypes: { block: BlockNode, ghost: GhostNode },
  edgeTypes: { smoothstep: ConnectionLine, reference: ReferenceEdge, new: NewLine },
  marks: graphMarks,
  nodes: buildNodes,
  edges: buildEdges,
  through: (type, types) => throughPorts(type, own(types, type)),
  add: addEdits,
  planDelete,
  remove: deleteEdits,
  links: { canLink, link: linkEdits, LinkDialog },
  Landing: BlockLanding,
  Blank: BlankCanvas,
  Tools: Fidelity,
};
