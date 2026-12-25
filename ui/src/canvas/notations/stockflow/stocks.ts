/**
 * A `system_dynamics` model read as a stock-and-flow diagram (spec 3 "Canvas behaviour",
 * System dynamics models; `docs/design/wireframes/10-stock-and-flow.svg`): its items, the ends
 * of its flows, and the links its expressions give, which are read and never stored. Pure.
 */
import type { Component, Model } from "../../../api/types";
import type { Box } from "../../graph/box";
import { type Item, type Line, placesOf } from "../../graph/layout";
import { components, type Point, pointAt } from "../../model";
import { own } from "../../own";
import { usesIn } from "../../sdExpression";

/** An end of a flow: which setting it is. */
export type EndName = "from" | "to";
export const END_NAMES: readonly EndName[] = ["from", "to"];

/** The setting of each type that holds its expression. */
const EXPRESSION: ReadonlyMap<string, string> = new Map([
  ["stock", "initial"],
  ["flow", "rate"],
  ["auxiliary", "equation"],
]);

/** The sizes the drawing keeps room for, in pixels at 100% zoom; the styles draw them so. */
export const SIZES = {
  stock: { width: 160, height: 72 },
  flow: { width: 136, height: 96 },
  auxiliary: { width: 120, height: 120 },
  cloud: { width: 32, height: 24 },
} as const;
export type Shape = keyof typeof SIZES;

/** The shape a component is drawn as; `null` for a type the diagram has none for. */
export function shapeOf(component: Component): Exclude<Shape, "cloud"> | null {
  const { type } = component;
  return type === "stock" || type === "flow" || type === "auxiliary" ? type : null;
}

/** The id of the cloud at a flow's open end: no component's id holds a ":". */
export function cloudId(flow: string, end: EndName): string {
  return `cloud:${flow}:${end}`;
}

/** Where an end of a flow is: a stock, outside the model (a cloud), or neither. */
export type FlowEnd =
  | { kind: "stock"; id: string }
  | { kind: "cloud"; id: string }
  /** What it names is no stock, or it is not set: the pipe ends broken, with the service's issue. */
  | { kind: "broken"; name: string | null };

export interface Pipe {
  flow: string;
  from: FlowEnd;
  to: FlowEnd;
}

/** An information link: `to`'s expression names `from`. */
export interface Link {
  from: string;
  to: string;
  /** Whether only a stock's `initial` names it: "starts from". */
  starts: boolean;
}

export interface StockFlow {
  items: { component: Component; shape: Exclude<Shape, "cloud">; expression: string }[];
  /** Components of a type the diagram has no shape for, listed beside it. */
  others: Component[];
  pipes: Pipe[];
  links: Link[];
  /** The parameters each item's expression names. */
  uses: ReadonlyMap<string, readonly string[]>;
}

/** The expression a component holds, as text; "" when it holds none or it is not text. */
export function expressionOf(component: Component): string {
  const setting = EXPRESSION.get(component.type);
  const value = setting === undefined ? undefined : own(component.params, setting);
  return typeof value === "string" ? value : typeof value === "number" ? String(value) : "";
}

export function stockFlowOf(model: Model): StockFlow {
  const drawing: StockFlow = { items: [], others: [], pipes: [], links: [], uses: new Map() };
  const uses = new Map<string, readonly string[]>();
  const stocks = new Set<string>();
  const items = new Set<string>();
  for (const component of components(model)) {
    const shape = shapeOf(component);
    if (shape === null || items.has(component.id)) {
      drawing.others.push(component);
      continue;
    }
    items.add(component.id);
    if (shape === "stock") stocks.add(component.id);
    drawing.items.push({ component, shape, expression: expressionOf(component) });
  }
  const endOf = (flow: Component, end: EndName): FlowEnd => {
    const value = own(flow.params, end);
    if (value === null) return { kind: "cloud", id: cloudId(flow.id, end) };
    if (typeof value === "string" && stocks.has(value)) return { kind: "stock", id: value };
    return { kind: "broken", name: typeof value === "string" ? value : null };
  };
  for (const { component, shape, expression } of drawing.items) {
    if (shape === "flow") {
      drawing.pipes.push({
        flow: component.id,
        from: endOf(component, "from"),
        to: endOf(component, "to"),
      });
    }
    const names = usesIn(expression);
    const named = (parameter: boolean) => [
      ...new Set(names.filter((use) => use.parameter === parameter).map(({ id }) => id)),
    ];
    uses.set(component.id, named(true));
    for (const from of named(false)) {
      if (items.has(from) && from !== component.id) {
        drawing.links.push({ from, to: component.id, starts: shape === "stock" });
      }
    }
  }
  return { ...drawing, uses };
}

/** The place `ui` holds for a component, or for the cloud at an end of a flow. */
export function heldPlace(component: Component, end?: EndName): Point | undefined {
  const ui = component.ui;
  return pointAt(end === undefined ? ui : own(ui, `${end}_at`));
}

const drawings = new WeakMap<Model, StockFlow>();

/** `stockFlowOf`, kept for each model, since its places, items and lines are drawn apart. */
export function drawingOf(model: Model): StockFlow {
  const known = drawings.get(model);
  if (known !== undefined) return known;
  const drawing = stockFlowOf(model);
  drawings.set(model, drawing);
  return drawing;
}

/** Between a valve's box and a cloud laid out beside it, and how far down the box it stands. */
const BESIDE = 40;
const LEVEL = 8;

const CLOUD_ROOM = SIZES.cloud.width + BESIDE;

/** Whether a flow's end is a cloud that holds no place of its own. */
function isLoose(component: Component, pipe: Pipe, end: EndName): boolean {
  return pipe[end].kind === "cloud" && heldPlace(component, end) === undefined;
}

/** A laid out flow's box with room for its clouds, its start on the left. The room is there for a
 * cloud with a place of its own too, so that moving a cloud moves nothing else. */
function flowRoom(component: Component, pipe: Pipe): { item: Item; beside: Map<string, Point> } {
  const { width, height } = SIZES.flow;
  const left = pipe.from.kind === "cloud" ? CLOUD_ROOM : 0;
  const right = pipe.to.kind === "cloud" ? CLOUD_ROOM : 0;
  const beside = new Map<string, Point>([[component.id, { x: left, y: 0 }]]);
  if (isLoose(component, pipe, "from")) {
    beside.set(cloudId(component.id, "from"), { x: 0, y: LEVEL });
  }
  if (isLoose(component, pipe, "to")) {
    beside.set(cloudId(component.id, "to"), { x: left + width + BESIDE, y: LEVEL });
  }
  return { item: { id: component.id, width: left + width + right, height }, beside };
}

/** Where a cloud stands beside a flow with a place: across from the flow's other end, or where
 * nothing else that has a place stands. */
function besideFlow(at: Point, end: EndName, other: Point | undefined, taken: readonly Item[]) {
  const { width, height } = SIZES.flow;
  const { cloud } = SIZES;
  const left = { x: at.x - CLOUD_ROOM, y: at.y + LEVEL };
  const right = { x: at.x + width + BESIDE, y: at.y + LEVEL };
  const middle = at.x + (width - cloud.width) / 2;
  const isLeft = other === undefined ? end === "from" : other.x > at.x;
  const places = [
    ...(isLeft ? [left, right] : [right, left]),
    { x: middle, y: at.y - BESIDE - cloud.height },
    { x: middle, y: at.y + height + BESIDE },
  ];
  const isFree = ({ x, y }: Point) =>
    !taken.some(
      ({ at: box, width: across, height: down }) =>
        box !== undefined &&
        x < box.x + across &&
        box.x < x + cloud.width &&
        y < box.y + down &&
        box.y < y + cloud.height,
    );
  return places.find(isFree) ?? (places[0] as Point);
}

/**
 * Where every item and cloud goes: its own place, or one laid out along the pipes. A cloud
 * without a place of its own stands beside its flow and goes where the flow goes.
 */
export function stockFlowPlaces(drawing: StockFlow): Map<string, Point> {
  const items: Item[] = [];
  const lines: Line[] = [];
  const piped = new Set<string>();
  const flows = new Map(drawing.pipes.map((pipe) => [pipe.flow, pipe]));
  const rooms = new Map<string, Map<string, Point>>();
  const placed: { component: Component; pipe: Pipe; at: Point }[] = [];
  for (const { component, shape } of drawing.items) {
    const { id } = component;
    const pipe = flows.get(id);
    if (pipe === undefined) {
      const at = heldPlace(component);
      items.push({ id, ...SIZES[shape], ...(at === undefined ? {} : { at }) });
      continue;
    }
    const at = heldPlace(component);
    if (at === undefined) {
      const { item, beside } = flowRoom(component, pipe);
      items.push(item);
      rooms.set(id, beside);
    } else {
      items.push({ id, ...SIZES.flow, at });
      placed.push({ component, pipe, at });
    }
    piped.add(id);
    for (const end of END_NAMES) {
      const to = pipe[end];
      if (to.kind === "stock") {
        piped.add(to.id);
        lines.push(end === "from" ? [to.id, id] : [id, to.id]);
      }
      const held = to.kind === "cloud" ? heldPlace(component, end) : undefined;
      if (held !== undefined) {
        items.push({ id: cloudId(id, end), ...SIZES.cloud, at: held, of: id });
      }
    }
  }
  const holds = new Map(items.map((item) => [item.id, item.at]));
  for (const { component, pipe, at } of placed) {
    for (const end of END_NAMES) {
      if (!isLoose(component, pipe, end)) continue;
      const other = pipe[end === "from" ? "to" : "from"];
      const place = besideFlow(
        at,
        end,
        other.kind === "stock" ? holds.get(other.id) : undefined,
        items,
      );
      items.push({ id: cloudId(component.id, end), ...SIZES.cloud, at: place, of: component.id });
    }
  }
  // An item without a pipe goes before what names it; one that nothing names, after what it names.
  const named = new Set(drawing.links.map(({ from }) => from));
  for (const { from, to } of drawing.links) {
    if (!piped.has(from) || (!piped.has(to) && !named.has(to))) lines.push([from, to]);
  }
  const places = placesOf(items, lines);
  for (const [flow, beside] of rooms) {
    const room = places.get(flow);
    if (room === undefined) continue;
    for (const [id, { x, y }] of beside) places.set(id, { x: room.x + x, y: room.y + y });
  }
  return places;
}

const boxes = new WeakMap<Model, ReadonlyMap<string, Box>>();

/** The box of every item and cloud, at 100% text. */
export function stockFlowBoxes(model: Model): ReadonlyMap<string, Box> {
  const known = boxes.get(model);
  if (known !== undefined) return known;
  const drawing = drawingOf(model);
  const shapes = new Map(drawing.items.map(({ component, shape }) => [component.id, shape]));
  const found = new Map(
    [...stockFlowPlaces(drawing)].map(([id, at]) => [
      id,
      { ...at, ...SIZES[shapes.get(id) ?? "cloud"] },
    ]),
  );
  boxes.set(model, found);
  return found;
}
