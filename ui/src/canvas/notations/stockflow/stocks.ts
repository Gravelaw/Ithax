/**
 * A `system_dynamics` model read as a stock-and-flow diagram (spec 3 "Canvas behaviour",
 * System dynamics models; `docs/design/wireframes/10-stock-and-flow.svg`): its items, the ends
 * of its flows, and the links its expressions give, which are read and never stored. Pure.
 */
import type { Component, Model } from "../../../api/types";
import type { Box } from "../../graph/box";
import { besideHeld, type Item, type Line, layered } from "../../graph/layout";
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

/** The setting that holds the expression of a component of `type`, if it has one. */
export const expressionSetting = (type: string): string | undefined => EXPRESSION.get(type);

/** The sizes the drawing keeps room for, in pixels at 100% zoom; the styles draw them so. */
export const SIZES = {
  stock: { width: 160, height: 72 },
  flow: { width: 136, height: 96 },
  auxiliary: { width: 120, height: 120 },
  cloud: { width: 32, height: 24 },
  /** A component of a type the domain has not, which can still be read, fixed and deleted. */
  other: { width: 160, height: 72 },
} as const;
export type Shape = keyof typeof SIZES;

/** The shape a component is drawn as; "other" for a type the domain has not. */
export function shapeOf(component: Component): Exclude<Shape, "cloud"> {
  const { type } = component;
  return type === "stock" || type === "flow" || type === "auxiliary" ? type : "other";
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
  const drawing: StockFlow = { items: [], pipes: [], links: [], uses: new Map() };
  const uses = new Map<string, readonly string[]>();
  const stocks = new Set<string>();
  const items = new Set<string>();
  for (const component of components(model)) {
    // The second of two with one id cannot be told from the first: its issue says so.
    if (items.has(component.id)) continue;
    const shape = shapeOf(component);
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

/** A flow with what its layout needs: the place it holds, and the clouds that hold none. */
interface Valve {
  component: Component;
  pipe: Pipe;
  at: Point | undefined;
  loose: readonly EndName[];
}

/** The room a cloud's end takes on its side of the valve, the start's on the left. */
const roomFor = (isTaken: boolean): number => (isTaken ? CLOUD_ROOM : 0);

/** The lines a layout follows: along the pipes, and along the links of what has no pipe. */
function linesOf(drawing: StockFlow): Line[] {
  const lines: Line[] = [];
  const piped = new Set<string>();
  for (const pipe of drawing.pipes) {
    piped.add(pipe.flow);
    for (const end of END_NAMES) {
      const to = pipe[end];
      if (to.kind !== "stock") continue;
      piped.add(to.id);
      lines.push(end === "from" ? [to.id, pipe.flow] : [pipe.flow, to.id]);
    }
  }
  // An item without a pipe goes before what names it; one that nothing names, after what it names.
  const named = new Set(drawing.links.map(({ from }) => from));
  for (const { from, to } of drawing.links) {
    if (!piped.has(from) || (!piped.has(to) && !named.has(to))) lines.push([from, to]);
  }
  return lines;
}

/** Where every item goes as if the model held no places, with room beside each valve for the
 * clouds of its flow: the same whatever the user has moved. */
function laidOut(drawing: StockFlow, valves: ReadonlyMap<string, Valve>): Map<string, Point> {
  const isCloud = (id: string, end: EndName) => valves.get(id)?.pipe[end].kind === "cloud";
  const items = drawing.items.map(({ component: { id }, shape }) => {
    const { width, height } = SIZES[shape];
    return { id, width: roomFor(isCloud(id, "from")) + width + roomFor(isCloud(id, "to")), height };
  });
  const laid = layered(items, linesOf(drawing));
  for (const [id, { x, y }] of laid) laid.set(id, { x: x + roomFor(isCloud(id, "from")), y });
  return laid;
}

/** The places beside a valve for the cloud at `end`, best first: across from the flow's other end,
 * so that the pipe does not run over it. */
function spotsBeside(at: Point, end: EndName, other: Point | undefined): Point[] {
  const { width, height } = SIZES.flow;
  const { cloud } = SIZES;
  const left = { x: at.x - CLOUD_ROOM, y: at.y + LEVEL };
  const right = { x: at.x + width + BESIDE, y: at.y + LEVEL };
  const middle = at.x + (width - cloud.width) / 2;
  const across = (other?.x ?? 0) - at.x - width / 2;
  const isLeft = other === undefined || across === 0 ? end === "from" : across > 0;
  return [
    ...(isLeft ? [left, right] : [right, left]),
    { x: middle, y: at.y - BESIDE - cloud.height },
    { x: middle, y: at.y + height + BESIDE },
  ];
}

const isClear = ({ x, y }: Point, taken: readonly Box[]): boolean =>
  !taken.some(
    (box) =>
      x < box.x + box.width &&
      box.x < x + SIZES.cloud.width &&
      y < box.y + box.height &&
      box.y < y + SIZES.cloud.height,
  );

/** The valves of a drawing, by the id of their flow. */
function valvesOf(drawing: StockFlow): Map<string, Valve> {
  const pipes = new Map(drawing.pipes.map((pipe) => [pipe.flow, pipe]));
  const valves = new Map<string, Valve>();
  for (const { component } of drawing.items) {
    const pipe = pipes.get(component.id);
    if (pipe === undefined) continue;
    const loose = END_NAMES.filter(
      (end) => pipe[end].kind === "cloud" && heldPlace(component, end) === undefined,
    );
    valves.set(component.id, { component, pipe, at: heldPlace(component), loose });
  }
  return valves;
}

/** The middle, from left to right, of a flow's other end; none for a cloud without a place. */
function otherEnd(
  { component, pipe }: Valve,
  end: EndName,
  places: ReadonlyMap<string, Point>,
): Point | undefined {
  const name = end === "from" ? "to" : "from";
  const other = pipe[name];
  if (other.kind !== "stock" && other.kind !== "cloud") return undefined;
  const at = other.kind === "stock" ? places.get(other.id) : heldPlace(component, name);
  return at && { x: at.x + SIZES[other.kind].width / 2, y: at.y };
}

/** Puts the clouds without a place beside the flows without one, clear of all that is `taken`. */
function placeLoose(
  valves: ReadonlyMap<string, Valve>,
  places: Map<string, Point>,
  taken: Box[],
): void {
  for (const [id, valve] of valves) {
    if (valve.at !== undefined) continue;
    const at = places.get(id) as Point;
    for (const end of valve.loose) {
      const [first, second] = spotsBeside(at, end, otherEnd(valve, end, places)) as [Point, Point];
      // The flow's own room is on the side of the cloud's end, and always clear.
      const isOwn = first.x < at.x === (end === "from");
      const isFirst = isOwn || isClear(first, taken);
      places.set(cloudId(id, end), isFirst ? first : second);
      if (isFirst && !isOwn) taken.push({ ...first, ...SIZES.cloud });
    }
  }
}

/**
 * Where every item and cloud goes: its own place, or one laid out along the pipes. A cloud
 * without a place of its own stands beside its flow and goes where the flow goes. What the user
 * moves is the only item that moves, unless it comes to stand on another.
 */
export function stockFlowPlaces(drawing: StockFlow): Map<string, Point> {
  const valves = valvesOf(drawing);
  const laid = laidOut(drawing, valves);
  const held: (Item & { at: Point })[] = [];
  const free: Item[] = [];
  const known = new Map(laid);
  for (const { component, shape } of drawing.items) {
    const { id } = component;
    const at = heldPlace(component);
    const valve = valves.get(id);
    for (const end of valve === undefined ? [] : END_NAMES) {
      const cloud = valve?.pipe[end].kind === "cloud" ? heldPlace(component, end) : undefined;
      if (cloud) held.push({ id: cloudId(id, end), ...SIZES.cloud, at: cloud });
    }
    if (at !== undefined) {
      held.push({ id, ...SIZES[shape], at });
      known.set(id, at);
      continue;
    }
    const { width, height } = SIZES[shape];
    const [before, behind] = END_NAMES.map((end) => roomFor(valve?.loose.includes(end) ?? false));
    const { x, y } = laid.get(id) as Point;
    laid.set(id, { x: x - (before ?? 0), y });
    free.push({ id, width: (before ?? 0) + width + (behind ?? 0), height });
  }
  // The clouds of a flow with a place go with it, and what is laid out makes room for them.
  const boxOf = ({ id, width, height, at }: Item): Box => ({
    ...((at ?? laid.get(id)) as Point),
    width,
    height,
  });
  const fixed = held.map(boxOf);
  // Where the others go before those clouds are there, so that none is kept off a spot that
  // what was laid out leaves in any case.
  const around = besideHeld([...held, ...free], laid);
  const others = free.map((item) => ({ ...boxOf(item), ...around.get(item.id) }));
  for (const [id, valve] of valves) {
    if (valve.at === undefined) continue;
    for (const end of valve.loose) {
      const spots = spotsBeside(valve.at, end, otherEnd(valve, end, known));
      const clear = spots.filter((spot) => isClear(spot, fixed));
      const at = clear.find((spot) => isClear(spot, others)) ?? clear[0] ?? (spots[0] as Point);
      held.push({ id: cloudId(id, end), ...SIZES.cloud, at });
      fixed.push({ ...at, ...SIZES.cloud });
    }
  }
  const places = besideHeld([...held, ...free], laid);
  const taken = [...fixed, ...free.map((item) => ({ ...boxOf(item), ...places.get(item.id) }))];
  for (const [id, valve] of valves) {
    if (valve.at !== undefined) continue;
    const { x, y } = places.get(id) as Point;
    places.set(id, { x: x + roomFor(valve.loose.includes("from")), y });
  }
  placeLoose(valves, places, taken);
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
