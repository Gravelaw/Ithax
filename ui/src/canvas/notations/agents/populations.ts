/**
 * An `agent` model read as populations with their states and transitions (spec 3 "Canvas
 * behaviour", Agent models; `docs/design/wireframes/11-agents.svg`). A state is an entry of
 * its population's `states`, not a component; a transition is a component drawn as an arrow
 * with a label. `statesNamed` is the one reader of which settings of a transition name a
 * state, for the drawing and for the edits that rename and remove one. Pure.
 */
import type { Component, Model } from "../../../api/types";
import { type Box, centreOf } from "../../graph/box";
import { besideHeld, type Item, type Line, layered, placesOf } from "../../graph/layout";
import { components, type Point, paramOf, pointAt, shown } from "../../model";
import { own } from "../../own";
import { contactCurve } from "./path";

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
/** The room between states that hold no place: a transition's card fits between two. */
const GAPS = { across: 120, down: 104 } as const;
/** From a line to the near side of its transition's card. */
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

/** The centre of a transition's card: beside the middle of its line, moved by `out` further from
 * the line and `along` it, or on the line's other side. */
function cardCentre(from: Box, to: Box, { bow, side }: Bend, { out, along, turn }: Offset): Point {
  const [a, b] = [centreOf(from), centreOf(to)];
  const { width, height } = SIZES.transition;
  const near =
    from === to
      ? from.height / 2 + RISE + height / 2
      : (turn > 0 ? bow : 0) +
        RISE +
        (Math.abs(side.x) * width) / 2 +
        (Math.abs(side.y) * height) / 2;
  const away = turn * (near + out);
  return {
    x: (a.x + b.x) / 2 + side.x * away - side.y * along,
    y: (a.y + b.y) / 2 + side.y * away + side.x * along,
  };
}

interface Offset {
  out: number;
  along: number;
  /** 1 on the side the line bows to, -1 on the other. */
  turn: 1 | -1;
}
/** Where a card is tried, the nearest to its first place first. */
const OFFSETS: readonly Offset[] = Array.from({ length: 16 }, (_, step) => step * 16)
  .flatMap((out) =>
    [0, 32, -32, 64, -64, 96, -96].flatMap((along): Offset[] => [
      { out, along, turn: 1 },
      { out, along, turn: -1 },
    ]),
  )
  .map((offset) => ({
    offset,
    cost: offset.out + Math.abs(offset.along) + (offset.turn > 0 ? 0 : 40),
  }))
  .sort((one, other) => one.cost - other.cost)
  .map(({ offset }) => offset);

/** The room kept between a card and what stands beside it. */
const CLEAR = 4;

function meets(one: Box, other: Box): boolean {
  return (
    one.x < other.x + other.width + CLEAR &&
    other.x < one.x + one.width + CLEAR &&
    one.y < other.y + other.height + CLEAR &&
    other.y < one.y + one.height + CLEAR
  );
}

/** `box`, or the nearest place under it that is clear of the others. */
function downClear(box: Box, others: readonly Box[]): Box {
  let at = box;
  for (const other of [...others].sort((a, b) => a.y - b.y)) {
    if (meets(at, other)) at = { ...at, y: other.y + other.height + EDGE };
  }
  return at;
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

/** The cards of a population's transitions, clear of its states and of each other, and how their
 * lines bend. `least` is the furthest left and up that one may stand. */
function cardsOf(mine: readonly Transition[], states: ReadonlyMap<string, Box>, least: Point) {
  const cards = new Map<string, Box>();
  const bends = new Map<string, Bend>();
  const pairs = new Set(mine.map(({ ends: { from, to } }) => JSON.stringify([from, to])));
  const all = [...states.values()];
  const { width, height } = SIZES.transition;
  let loose = 0;
  for (const { component, ends, nth } of mine) {
    const taken = [...all, ...cards.values()];
    const from = ends.from === undefined ? undefined : states.get(ends.from);
    const to = ends.to === undefined ? undefined : states.get(ends.to);
    const boxAt = ({ x, y }: Point): Box => ({ x: Math.round(x), y: Math.round(y), width, height });
    const within = ({ x, y }: Point) => boxAt({ x: Math.max(least.x, x), y: Math.max(least.y, y) });
    if (from === undefined || to === undefined) {
      // One that joins nothing yet stands beside the state it has, or under the title.
      const one = from ?? to;
      const at =
        one === undefined
          ? { x: PAD + loose * (width + PAD), y: TITLE + EDGE }
          : { x: one.x + (from ? one.width + PAD : -width - PAD), y: one.y + EDGE };
      if (one === undefined) loose += 1;
      cards.set(component.id, downClear(within(at), taken));
      continue;
    }
    const others = [...states].filter(([id]) => id !== ends.from && id !== ends.to);
    const bend = bendOf(
      from,
      to,
      others.map(([, box]) => box),
      { nth, hasReturn: from !== to && pairs.has(JSON.stringify([ends.to, ends.from])) },
    );
    bends.set(component.id, bend);
    const cornerAt = (offset: Offset): Point => {
      const centre = cardCentre(from, to, bend, offset);
      return { x: centre.x - width / 2, y: centre.y - height / 2 };
    };
    let found: Box | undefined;
    for (const offset of OFFSETS) {
      const box = boxAt(cornerAt(offset));
      if (box.x < least.x || box.y < least.y || taken.some((other) => meets(box, other))) continue;
      found = box;
      break;
    }
    const first = within(cornerAt({ out: 0, along: 0, turn: 1 }));
    cards.set(component.id, found ?? downClear(first, taken));
  }
  return { cards, bends };
}

/** The room of the words "by contact with". */
const WORDS = { width: 108, height: 20 } as const;
const BADGE = { up: 16, right: 8 } as const;
/** How far from the line of their contact the words may stand. */
const ASIDE = [0, -16, 16, -32, 32, -48, 48, -64, 64, -80, 80] as const;
const PARTS = [0.5, 0.35, 0.65, 0.2, 0.8] as const;

/** Where the words of each contact stand: on its line or near it, clear of every state, card and
 * other words, so that they hide no name. Where there is no such place near the line they are left
 * out: further off they would read as another item's, and the dashed line says the same. */
function wordsOf(
  mine: readonly Transition[],
  states: ReadonlyMap<string, Box>,
  cards: ReadonlyMap<string, Box>,
  least: Point,
) {
  const words = new Map<string, Box>();
  for (const { component, ends } of mine) {
    const state = ends.contact === undefined ? undefined : states.get(ends.contact);
    const card = cards.get(component.id);
    if (state === undefined || card === undefined) continue;
    // The badge of a card's issues stands over its upper right corner.
    const marked = [...cards.values()].map(({ x, y, width, height }) => ({
      x,
      y: y - BADGE.up,
      width: width + BADGE.right,
      height: height + BADGE.up,
    }));
    const taken = [...states.values(), ...marked, ...words.values()];
    const { pointAt, isAbove } = contactCurve(state, card, 1);
    const boxAt = (part: number, x: number, y: number): Box => {
      const at = pointAt(part);
      return { x: at.x + x - WORDS.width / 2, y: at.y + y - WORDS.height / 2, ...WORDS };
    };
    const tries = ASIDE.flatMap((away) =>
      PARTS.flatMap((part) => [
        boxAt(part, 0, isAbove ? away : -away),
        boxAt(part, away, 0),
        boxAt(part, away, isAbove ? -Math.abs(away) : Math.abs(away)),
      ]),
    );
    const isClear = (box: Box) =>
      box.x >= least.x && box.y >= least.y && !taken.some((other) => meets(box, other));
    const found = tries.find(isClear);
    if (found !== undefined) words.set(component.id, found);
  }
  return words;
}

/** Inside a population: its states and its transitions' cards, from its corner. */
function insideOf({ component, states }: Population, all: readonly Transition[]) {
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
  const boxesOf = (places: ReadonlyMap<string, Point>) =>
    new Map([...places].map(([id, at]): [string, Box] => [id, { ...at, ...SIZES.state }]));
  const moved = (places: ReadonlyMap<string, Point>, by: Point) =>
    new Map([...places].map(([id, { x, y }]) => [id, { x: x + by.x, y: y + by.y }]));
  // Laid from (40, 40); the cards of the first row stand over it, under the title.
  const laid = moved(layered(items, lines.length === 0 ? inRow : lines, GAPS), {
    x: PAD - 40,
    y: TITLE + EDGE + SIZES.transition.height + RISE - 40 + 16,
  });
  // Cards that would lie over the title or the left side move all the states laid out. That goes
  // by the drawing with no place held, so that a state the user moves is the only one that moves.
  const free = [...cardsOf(mine, boxesOf(laid), { x: -Infinity, y: -Infinity }).cards.values()];
  const least = { x: EDGE, y: TITLE + EDGE };
  const over = {
    x: Math.max(0, ...free.map(({ x }) => least.x - x)),
    y: Math.max(0, ...free.map(({ y }) => least.y - y)),
  };
  const placed = boxesOf(besideHeld(items, moved(laid, over), GAPS.down));
  const { cards, bends } = cardsOf(mine, placed, least);
  const words = wordsOf(mine, placed, cards, least);
  const inside = new Map([...placed, ...cards]);
  const sideOf = (side: "width" | "height", ends: number[]) => {
    const held = heldSize(component, side);
    return Math.max(held > 0 ? held : SIZES.population[side], ...ends.map((end) => end + PAD));
  };
  const drawn = [...inside.values(), ...words.values()];
  return {
    inside,
    bends,
    words,
    size: {
      width: sideOf(
        "width",
        drawn.map((box) => box.x + box.width),
      ),
      height: sideOf(
        "height",
        drawn.map((box) => box.y + box.height),
      ),
    },
  };
}

export interface AgentPlaces {
  /** Every item's box at 100% text: a population's on the canvas, a state's and a label's from
   * the corner of its population. */
  boxes: ReadonlyMap<string, Box>;
  bends: ReadonlyMap<string, Bend>;
  /** The middle of the words of a contact that has room for them, from the corner of its transition's card. */
  words: ReadonlyMap<string, Point>;
}

const placed = new WeakMap<Model, AgentPlaces>();

export function agentPlaces(model: Model): AgentPlaces {
  const known = placed.get(model);
  if (known !== undefined) return known;
  const { populations, transitions, others } = drawingOf(model);
  const boxes = new Map<string, Box>();
  const bends = new Map<string, Bend>();
  const words = new Map<string, Point>();
  const items = populations.map((population): Item => {
    const { inside, size, bends: mine, words: said } = insideOf(population, transitions);
    for (const [id, box] of inside) boxes.set(id, box);
    for (const [id, bend] of mine) bends.set(id, bend);
    for (const [id, box] of said) {
      const [middle, card] = [centreOf(box), inside.get(id)];
      if (card !== undefined) words.set(id, { x: middle.x - card.x, y: middle.y - card.y });
    }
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
  const found = { boxes, bends, words };
  placed.set(model, found);
  return found;
}
