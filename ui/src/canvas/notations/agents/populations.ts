/**
 * An `agent` model read as populations with their states and transitions (spec 3 "Canvas
 * behaviour", Agent models; `docs/design/wireframes/11-agents.svg`). A state is an entry of
 * its population's `states`, not a component; a transition is a component drawn as an arrow
 * with a label. `statesNamed` is the one reader of which settings of a transition name a
 * state, for the drawing and for the edits that rename and remove one. Pure.
 */
import type { Component, Model } from "../../../api/types";
import { type Box, centreOf } from "../../graph/box";
import { type Item, type Line, placesOf } from "../../graph/layout";
import { components, type Point, paramOf, pointAt, shown } from "../../model";
import { own } from "../../own";

/** The settings of a transition that name a state of its population. */
export type StateSetting = "from" | "to" | "contact";
const STATE_SETTINGS: readonly StateSetting[] = ["from", "to", "contact"];

export interface State {
  /** Its id in the drawing (`stateId`). */
  id: string;
  name: string;
  /** Its place in the population's `states`. */
  index: number;
  /** What `initial` holds for it; `undefined` when it holds nothing. */
  initial: unknown;
}

export interface Population {
  component: Component;
  states: State[];
}

export interface Transition {
  component: Component;
  /** The population it is drawn in, or `null` when it names none. */
  population: string | null;
  /** The ids of the states it names, where its population has them. */
  ends: Partial<Record<StateSetting, string>>;
  /** What it names that its population does not have. */
  missing: Partial<Record<StateSetting, string>>;
  /** Its `rate` as text. */
  rate: string;
  /** How many before it go from the same state to the same state. */
  nth: number;
}

export interface Agents {
  populations: Population[];
  transitions: Transition[];
  /** Components of a type the drawing has no shape for, listed beside it. */
  /** Components of a type the domain has not. */
  others: Component[];
}

/** The id of a state in the drawing: no component's id holds a ":". */
export function stateId(population: string, name: string): string {
  return `state:${population}:${name}`;
}

/** The population and the name a state's id is made of; `null` for any other id. */
export function stateOf(id: string): { population: string; name: string } | null {
  const [, population, name] = /^state:([^:]*):(.*)$/s.exec(id) ?? [];
  return population === undefined || name === undefined ? null : { population, name };
}

/** The states of a population, each once, with their places in the file's own list. */
export function statesOf(component: Component): State[] {
  const listed = own(component.params, "states");
  const initial = own(component.params, "initial");
  const seen = new Set<string>();
  return (Array.isArray(listed) ? listed : []).flatMap((name: unknown, index): State[] => {
    if (typeof name !== "string" || seen.has(name)) return [];
    seen.add(name);
    return [{ id: stateId(component.id, name), name, index, initial: own(initial, name) }];
  });
}

/** Each setting of a transition that names a state, with the name. */
export function statesNamed(transition: Component): [StateSetting, string][] {
  return STATE_SETTINGS.flatMap((setting): [StateSetting, string][] => {
    const name = own(transition.params, setting);
    return typeof name === "string" ? [[setting, name]] : [];
  });
}

/** The transitions of a population. */
export function transitionsOf(model: Model, population: string): Component[] {
  return components(model).filter(
    (component) =>
      component.type === "transition" && own(component.params, "population") === population,
  );
}

function rateOf(component: Component): string {
  const rate = own(component.params, "rate");
  const param = paramOf(rate);
  return param === null ? shown(rate) : `$${param}`;
}

function agentsOf(model: Model): Agents {
  const drawing: Agents = { populations: [], transitions: [], others: [] };
  const seen = new Set<string>();
  const waiting: Component[] = [];
  const states = new Map<string, ReadonlySet<string>>();
  for (const component of components(model)) {
    const { id, type } = component;
    // The second of two with one id cannot be told from the first: its issue says so.
    if (seen.has(id)) continue;
    seen.add(id);
    if (type !== "population" && type !== "transition") {
      drawing.others.push(component);
      continue;
    }
    if (type === "transition") {
      waiting.push(component);
      continue;
    }
    const mine = statesOf(component);
    drawing.populations.push({ component, states: mine });
    states.set(id, new Set(mine.map(({ name }) => name)));
  }
  const pairs = new Map<string, number>();
  for (const component of waiting) {
    const named = own(component.params, "population");
    const population = typeof named === "string" && states.has(named) ? named : null;
    const ends: Transition["ends"] = {};
    const missing: Transition["missing"] = {};
    for (const [setting, name] of statesNamed(component)) {
      if (population !== null && states.get(population)?.has(name)) {
        ends[setting] = stateId(population, name);
      } else missing[setting] = name;
    }
    const pair = JSON.stringify([ends.from, ends.to]);
    const nth = pairs.get(pair) ?? 0;
    pairs.set(pair, nth + 1);
    drawing.transitions.push({
      component,
      population,
      ends,
      missing,
      rate: rateOf(component),
      nth,
    });
  }
  return drawing;
}

const drawings = new WeakMap<Model, Agents>();

/** The drawing of a model, kept for each, since its places, items and lines are drawn apart. */
export function drawingOf(model: Model): Agents {
  const known = drawings.get(model);
  if (known !== undefined) return known;
  const drawing = agentsOf(model);
  drawings.set(model, drawing);
  return drawing;
}

/** The sizes the drawing keeps room for, in pixels at 100% zoom; the styles draw them so. */
export const SIZES = {
  population: { width: 336, height: 200 },
  state: { width: 120, height: 56 },
  transition: { width: 112, height: 40 },
} as const;

/** The height of a population's title bar, and the room kept inside its border. */
export const TITLE = 40;
const EDGE = 8;
const PAD = 24;
/** The room between states that hold no place: a transition's label fits between two. */
const GAPS = { across: 120, down: 104 } as const;
/** From a line to the near side of its transition's label. */
const RISE = 24;
/** How far a line bows out for each one more between the same states, or for the way back. */
const BOW = 48;

export interface Bend {
  /** How far the line's middle is from the straight line between its states. */
  bow: number;
  /** One unit to the side the line bows to and its label stands on. */
  side: Point;
}

/** Whether the straight line between two points passes through a box. */
function crosses(a: Point, b: Point, box: Box): boolean {
  // The part of the line, from 0 to 1, that is between the box's sides, one axis at a time.
  let [enter, leave] = [0, 1];
  for (const [start, end, low, high] of [
    [a.x, b.x, box.x, box.x + box.width],
    [a.y, b.y, box.y, box.y + box.height],
  ] as const) {
    if (start === end) {
      if (start <= low || start >= high) return false;
      continue;
    }
    const [one, other] = [(low - start) / (end - start), (high - start) / (end - start)];
    enter = Math.max(enter, Math.min(one, other));
    leave = Math.min(leave, Math.max(one, other));
  }
  return enter < leave;
}

/** How a transition's line bends between the boxes of its states, clear of the others. */
export function bendOf(
  from: Box,
  to: Box,
  others: readonly Box[],
  { nth, hasReturn }: { nth: number; hasReturn: boolean },
): Bend {
  const [a, b] = [centreOf(from), centreOf(to)];
  const length = Math.hypot(b.x - a.x, b.y - a.y);
  const side =
    length === 0 ? { x: 0, y: -1 } : { x: (b.y - a.y) / length, y: (a.x - b.x) / length };
  const isBlocked = others.some((box) => crosses(a, b, box));
  const bow = nth * BOW + (hasReturn ? BOW / 2 : 0) + (isBlocked ? BOW * 1.75 : 0);
  return { bow, side };
}

/** The centre of a transition's label: beside the middle of its line. */
function labelCentre(from: Box, to: Box, { bow, side }: Bend): Point {
  const [a, b] = [centreOf(from), centreOf(to)];
  const { width, height } = SIZES.transition;
  const away =
    from === to
      ? from.height / 2 + RISE + height / 2
      : bow + RISE + (Math.abs(side.x) * width) / 2 + (Math.abs(side.y) * height) / 2;
  return { x: (a.x + b.x) / 2 + side.x * away, y: (a.y + b.y) / 2 + side.y * away };
}

/** The place and the size a population's `ui` holds for itself, and its states' places. */
export function heldPlace(component: Component): Point | undefined {
  return pointAt(component.ui);
}
export function heldState(component: Component, name: string): Point | undefined {
  return pointAt(own(own(component.ui, "states"), name));
}
function heldSize(component: Component, side: "width" | "height"): number {
  const held = own(component.ui, side);
  return typeof held === "number" ? held : 0;
}

/** Inside a population: its states and its transitions' labels, from its corner. */
function insideOf({ component, states }: Population, all: readonly Transition[]) {
  const inside = new Map<string, Box>();
  const mine = all.filter(({ population }) => population === component.id);
  const lines = mine.flatMap(({ ends: { from, to } }): Line[] =>
    from === undefined || to === undefined ? [] : [[from, to]],
  );
  // States that nothing joins yet stand in a row, in the file's order.
  const inRow = states.slice(1).map(({ id }, index): Line => [states[index]?.id ?? "", id]);
  const items = states.map(({ id, name }): Item => {
    const at = heldState(component, name);
    return { id, ...SIZES.state, ...(at === undefined ? {} : { at }) };
  });
  // Laid from (40, 40); the labels of the first row stand over it, under the title.
  const shift = { x: PAD - 40, y: TITLE + EDGE + SIZES.transition.height + RISE - 40 + 16 };
  const isHeld = new Set(items.filter(({ at }) => at !== undefined).map(({ id }) => id));
  const back = items.map((item) =>
    item.at === undefined
      ? item
      : { ...item, at: { x: item.at.x - shift.x, y: item.at.y - shift.y } },
  );
  for (const [id, at] of placesOf(back, lines.length === 0 ? inRow : lines, GAPS)) {
    inside.set(id, { x: at.x + shift.x, y: at.y + shift.y, ...SIZES.state });
  }
  const bends = new Map<string, Bend>();
  const label = () => {
    const boxes = new Map<string, Box>();
    const pairs = new Set(lines.map(([from, to]) => JSON.stringify([from, to])));
    let loose = 0;
    for (const { component: transition, ends, nth } of mine) {
      const { width, height } = SIZES.transition;
      const from = ends.from === undefined ? undefined : inside.get(ends.from);
      const to = ends.to === undefined ? undefined : inside.get(ends.to);
      if (from === undefined || to === undefined) {
        // One that joins nothing yet stands beside the state it has, or under the title.
        const one = from ?? to;
        const at =
          one === undefined
            ? { x: PAD + loose * (width + PAD), y: TITLE + EDGE }
            : { x: one.x + (from ? one.width + PAD : -width - PAD), y: one.y + EDGE };
        if (one === undefined) loose += 1;
        boxes.set(transition.id, { ...at, width, height });
        continue;
      }
      const others = [...inside].filter(([id]) => id !== ends.from && id !== ends.to);
      const bend = bendOf(
        from,
        to,
        others.map(([, box]) => box),
        { nth, hasReturn: from !== to && pairs.has(JSON.stringify([ends.to, ends.from])) },
      );
      bends.set(transition.id, bend);
      const centre = labelCentre(from, to, bend);
      boxes.set(transition.id, {
        x: Math.round(centre.x - width / 2),
        y: Math.round(centre.y - height / 2),
        width,
        height,
      });
    }
    return boxes;
  };
  let labels = label();
  // Labels that would lie over the title or the left side move everything that holds no place.
  const over = {
    x: Math.max(0, ...[...labels.values()].map(({ x }) => EDGE - x)),
    y: Math.max(0, ...[...labels.values()].map(({ y }) => TITLE + EDGE - y)),
  };
  if ((over.x > 0 || over.y > 0) && isHeld.size === 0) {
    for (const [id, box] of inside) {
      inside.set(id, { ...box, x: box.x + over.x, y: box.y + over.y });
    }
    labels = label();
  }
  for (const [id, box] of labels) {
    inside.set(id, { ...box, x: Math.max(EDGE, box.x), y: Math.max(TITLE + EDGE, box.y) });
  }
  const far = [...inside.values()];
  const { width, height } = SIZES.population;
  return {
    inside,
    bends,
    size: {
      width: Math.max(
        heldSize(component, "width"),
        far.length === 0 ? width : 0,
        ...far.map((box) => box.x + box.width + PAD),
      ),
      height: Math.max(
        heldSize(component, "height"),
        far.length === 0 ? height : 0,
        ...far.map((box) => box.y + box.height + PAD),
      ),
    },
  };
}

export interface AgentPlaces {
  /** Every item's box at 100% text: a population's on the canvas, a state's and a label's from
   * the corner of its population. */
  boxes: ReadonlyMap<string, Box>;
  bends: ReadonlyMap<string, Bend>;
}

const placed = new WeakMap<Model, AgentPlaces>();

export function agentPlaces(model: Model): AgentPlaces {
  const known = placed.get(model);
  if (known !== undefined) return known;
  const { populations, transitions, others } = drawingOf(model);
  const boxes = new Map<string, Box>();
  const bends = new Map<string, Bend>();
  const items = populations.map((population): Item => {
    const { inside, size, bends: mine } = insideOf(population, transitions);
    for (const [id, box] of inside) boxes.set(id, box);
    for (const [id, bend] of mine) bends.set(id, bend);
    const at = heldPlace(population.component);
    return { id: population.component.id, ...size, ...(at === undefined ? {} : { at }) };
  });
  // A transition of no population stands on the canvas, where its problem can be read, and so
  // does a component of a type the domain has not.
  const strays = transitions.filter(({ population }) => population === null);
  for (const component of [...strays.map((stray) => stray.component), ...others]) {
    const at = heldPlace(component);
    items.push({ id: component.id, ...SIZES.transition, ...(at === undefined ? {} : { at }) });
  }
  const sizes = new Map(items.map((item) => [item.id, item]));
  for (const [id, at] of placesOf(items, [])) {
    const { width, height } = sizes.get(id) ?? SIZES.population;
    boxes.set(id, { ...at, width, height });
  }
  const found = { boxes, bends };
  placed.set(model, found);
  return found;
}
