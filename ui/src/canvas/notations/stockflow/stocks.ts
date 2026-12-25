/**
 * A `system_dynamics` model read as a stock-and-flow diagram (spec 3 "Canvas behaviour",
 * System dynamics models; `docs/design/wireframes/10-stock-and-flow.svg`): its items, the ends
 * of its flows, and the links its expressions give, which are read and never stored. Pure.
 */
import type { Component, Model } from "../../../api/types";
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
  flow: { width: 136, height: 72 },
  auxiliary: { width: 120, height: 120 },
  cloud: { width: 56, height: 40 },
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
  parameters: ReadonlyMap<string, readonly string[]>;
}

/** The expression a component holds, as text; "" when it holds none or it is not text. */
export function expressionOf(component: Component): string {
  const setting = EXPRESSION.get(component.type);
  const value = setting === undefined ? undefined : own(component.params, setting);
  return typeof value === "string" ? value : typeof value === "number" ? String(value) : "";
}

export function stockFlowOf(model: Model): StockFlow {
  const drawing: StockFlow = { items: [], others: [], pipes: [], links: [], parameters: new Map() };
  const parameters = new Map<string, readonly string[]>();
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
    const uses = usesIn(expression);
    const named = (parameter: boolean) => [
      ...new Set(uses.filter((use) => use.parameter === parameter).map(({ id }) => id)),
    ];
    parameters.set(component.id, named(true));
    for (const from of named(false)) {
      if (items.has(from) && from !== component.id) {
        drawing.links.push({ from, to: component.id, starts: shape === "stock" });
      }
    }
  }
  return { ...drawing, parameters };
}

/** The place `ui` holds for a component, or for the cloud at an end of a flow. */
export function heldPlace(component: Component, end?: EndName): Point | undefined {
  const ui = component.ui;
  return pointAt(end === undefined ? ui : own(ui, `${end}_at`));
}

/** Where every item and cloud goes: its own place, or one laid out along the pipes. */
export function stockFlowPlaces(drawing: StockFlow): Map<string, Point> {
  const items: Item[] = [];
  const lines: Line[] = [];
  const piped = new Set<string>();
  const byId = new Map(drawing.items.map((item) => [item.component.id, item]));
  const add = (id: string, shape: Shape, at: Point | undefined) =>
    items.push({ id, ...SIZES[shape], ...(at === undefined ? {} : { at }) });
  for (const { component, shape } of drawing.items) {
    add(component.id, shape, heldPlace(component));
  }
  for (const pipe of drawing.pipes) {
    piped.add(pipe.flow);
    for (const end of END_NAMES) {
      const { [end]: at } = pipe;
      if (at.kind === "broken") continue;
      piped.add(at.id);
      const flow = byId.get(pipe.flow)?.component;
      if (at.kind === "cloud") add(at.id, "cloud", flow && heldPlace(flow, end));
      lines.push(end === "from" ? [at.id, pipe.flow] : [pipe.flow, at.id]);
    }
  }
  // An item without a pipe goes before what names it, or after what it names.
  for (const { from, to } of drawing.links) {
    if (!piped.has(from) || !piped.has(to)) lines.push([from, to]);
  }
  return placesOf(items, lines);
}
