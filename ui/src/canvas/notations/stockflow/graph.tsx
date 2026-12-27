/**
 * A `system_dynamics` model as a stock-and-flow diagram (spec 3 "Canvas behaviour", System
 * dynamics models; `docs/design/wireframes/10-stock-and-flow.svg`). Pure: the same model,
 * issues and marks give the same graph.
 */
import { type Edge, MarkerType, type Node } from "@xyflow/react";
import type { ComponentType, Issue, Model } from "../../../api/types";
import { itemData } from "../../graph/ItemMarks";
import { graphMarks } from "../../graph/marks";
import { isSelected, itemFlags, knownNodes, placed, STILL } from "../../graph/nodes";
import type { GraphMarks, GraphNotation } from "../../graph/types";
import { issuesByComponent, positionOf, readComponent } from "../../model";
import { addEdits, addFlow, deleteEdits, moveEdits, moveEnd, placesOf, planDelete } from "./edits";
import {
  Cloud,
  type CloudNode,
  Gone,
  type GoneNode,
  itemName,
  type StockFlowData,
  StockFlowItem,
  StockFlowLanding,
  type StockFlowNode,
} from "./Items";
import { InformationLink, type LinkEdgeType, Pipe, type PipeEdgeType } from "./Lines";
import { BlankStockFlow, FlowDialog, Reverse } from "./parts";
import {
  drawingOf,
  END_NAMES,
  type EndName,
  expressionSetting,
  type FlowEnd,
  type Pipe as PipeOf,
  SIZES,
  shapeOf,
  stockFlowBoxes,
} from "./stocks";
import "./stockflow.css";

const SAID: Readonly<Record<EndName, string>> = { from: "from", to: "to" };

function endWords(end: FlowEnd): string {
  if (end.kind === "stock") return end.id;
  if (end.kind === "cloud") return "outside the model";
  return end.name === null ? "nowhere yet" : `${end.name}, which is no stock`;
}

/** Where a flow runs, and what is wrong with an end that names no stock. */
function flowData(pipe: PipeOf): Pick<StockFlowData, "runs" | "broken"> {
  const broken: StockFlowData["broken"] = {};
  for (const end of END_NAMES) {
    const at = pipe[end];
    if (at.kind === "broken") broken[end] = `Goes ${SAID[end]} ${endWords(at)}`;
  }
  return { runs: END_NAMES.map((end) => `${SAID[end]} ${endWords(pipe[end])}`).join(" "), broken };
}

function buildNodes(
  model: Model,
  _types: Record<string, ComponentType>,
  issues: Issue[],
  previous: Node[],
  wanted: string[] | null,
  locked: boolean,
  renamed: Readonly<Record<string, string>>,
  marks: GraphMarks,
  learn: { id: string; tag: string } | null,
  landing: string | null,
): Node[] {
  const before = knownNodes(previous, renamed);
  const drawing = drawingOf(model);
  const at = stockFlowBoxes(model);
  const mine = issuesByComponent(issues, model);
  const pipes = new Map(drawing.pipes.map((pipe) => [pipe.flow, pipe]));
  const items = drawing.items.map(({ component, shape, expression }): StockFlowNode => {
    const { id } = component;
    const pipe = pipes.get(id);
    const data: StockFlowData = {
      ...itemData(component, mine.get(id) ?? [], marks.live.get(id), learn, model),
      shape,
      expression,
      uses: drawing.uses.get(id) ?? [],
      ...(pipe === undefined ? { broken: {} } : flowData(pipe)),
    };
    const old = before.get(id);
    return {
      ...placed(at.get(id) ?? { x: 0, y: 0 }, old),
      ...itemFlags(id, locked, landing),
      connectable: false,
      id,
      type: shape,
      data,
      ariaLabel: itemName(data),
      selected: isSelected(id, wanted, old),
    };
  });
  const clouds = drawing.pipes.flatMap((pipe) =>
    END_NAMES.flatMap((end): CloudNode[] => {
      const cloud = pipe[end];
      if (cloud.kind !== "cloud") return [];
      const { id } = cloud;
      return [
        {
          ...placed(at.get(id) ?? { x: 0, y: 0 }, before.get(id)),
          ...STILL,
          draggable: !locked,
          id,
          type: "cloud",
          data: { flow: pipe.flow, end },
          ariaLabel: `Outside the model, where ${pipe.flow} ${end === "from" ? "starts" : "ends"}`,
        },
      ];
    }),
  );
  const gone = marks.removed.flatMap((review): GoneNode[] => {
    const component = readComponent(review.before);
    if (component === null) return [];
    const shape = shapeOf(component);
    const id = `ghost:${component.id}`;
    const where = positionOf(component, review.index ?? 0);
    const data = { id: component.id, shape, review };
    return [{ ...placed(where, before.get(id)), ...STILL, id, type: "gone", data }];
  });
  return [...items, ...clouds, ...gone];
}

const LINE = { selectable: false, focusable: false, deletable: false } as const;
const HANDLES = { sourceHandle: "out", targetHandle: "in" } as const;

function buildEdges(model: Model): Edge[] {
  const drawing = drawingOf(model);
  const pipes = drawing.pipes.flatMap((pipe) =>
    END_NAMES.flatMap((end): PipeEdgeType[] => {
      const at = pipe[end];
      if (at.kind === "broken") return [];
      const [source, target] = end === "from" ? [at.id, pipe.flow] : [pipe.flow, at.id];
      const id = `pipe:${pipe.flow}:${end}`;
      return [{ ...LINE, ...HANDLES, id, type: "pipe", source, target, data: { end } }];
    }),
  );
  const links = drawing.links.map(
    ({ from, to, starts }): LinkEdgeType => ({
      ...LINE,
      ...HANDLES,
      id: `link:${from}>${to}`,
      type: "link",
      source: from,
      target: to,
      data: { starts },
      markerEnd: { type: MarkerType.Arrow },
    }),
  );
  return [...pipes, ...links];
}

/** What the undo step of a move calls what moved. */
function wordsOf(model: Model, id: string): string {
  for (const { flow, ...ends } of drawingOf(model).pipes) {
    for (const end of END_NAMES) {
      const at = ends[end];
      if (at.kind === "cloud" && at.id === id) {
        return `the ${end === "from" ? "start" : "end"} of ${flow}`;
      }
    }
  }
  return id;
}

/** Where what an item holds goes: a stock's flows out, a flow's end, and what uses its name. */
function leadsTo(model: Model, { id }: { id: string }): string[] {
  const { pipes, links } = drawingOf(model);
  const led = pipes.flatMap(({ flow, from, to }) => {
    if (flow === id) return [endWords(to)];
    return from.kind === "stock" && from.id === id ? [flow] : [];
  });
  return [...new Set([...led, ...links.filter((link) => link.from === id).map(({ to }) => to)])];
}

export const stockFlowGraph: GraphNotation = {
  noun: "item",
  hasNames: true,
  between: {
    type: "flow",
    outside: true,
    takes: (model, id) =>
      drawingOf(model).items.some(
        ({ component, shape }) => shape === "stock" && component.id === id,
      ),
    refusal: "A flow starts and ends at a stock, or outside the model.",
    same: "A flow from a stock to itself changes nothing. Choose another end.",
    add: addFlow,
    move: moveEnd,
    Dialog: FlowDialog,
  },
  Actions: Reverse,
  places: stockFlowBoxes,
  moves: moveEdits,
  placesOf,
  wordsOf,
  opens: (model, { type, target }) => {
    if (type !== "link") return null;
    const item = drawingOf(model).items.find(({ component }) => component.id === target);
    const setting = item && expressionSetting(item.component.type);
    return setting === undefined ? null : { item: target, setting };
  },
  sizeOf: (type) => SIZES[shapeOf({ id: "", type, params: {} })],
  leadsTo,
  nodeTypes: {
    stock: StockFlowItem,
    flow: StockFlowItem,
    auxiliary: StockFlowItem,
    other: StockFlowItem,
    cloud: Cloud,
    gone: Gone,
  },
  edgeTypes: { pipe: Pipe, link: InformationLink },
  marks: graphMarks,
  nodes: buildNodes,
  edges: buildEdges,
  through: () => null,
  add: addEdits,
  planDelete,
  remove: deleteEdits,
  Landing: StockFlowLanding,
  Blank: BlankStockFlow,
};
