/**
 * The edits of the canvas's actions on an `agent` model (spec 3 "Agent models";
 * `docs/design/canvas-interactions.md` "Agents"). Pure.
 */
import type { Component, Edit, Model } from "../../../api/types";
import { plural } from "../../../components/counts";
import type { BlockDelete, Ends } from "../../graph/types";
import type { LandingPlace } from "../../Landing";
import { components, type Point, pointer, snap } from "../../model";
import { hasOwn, own } from "../../own";
import type { Selection } from "../../SidePanel";
import {
  agentPlaces,
  drawingOf,
  heldState,
  SIZES,
  type StateSetting,
  stateId,
  stateOf,
  statesNamed,
  statesOf,
  TITLE,
  transitionsOf,
} from "./populations";

type Json = unknown;
interface Plan {
  label: string;
  edits: Edit[];
}

const find = (model: Model, id: string): Component | undefined =>
  components(model).find((component) => component.id === id);

export function addEdits(
  _current: Model,
  id: string,
  type: string,
  { at }: Pick<LandingPlace, "at">,
): Edit[] {
  return [{ edit: "add_component", id, type, params: {}, ui: { x: at.x, y: at.y } }];
}

/** The population's `ui` with its states' places changed: `set_ui` replaces it whole. */
function withStates(
  component: Component,
  change: (states: Record<string, Json>) => Record<string, Json>,
): Edit {
  const held = own<Record<string, Json>>(component.ui, "states");
  const states = change(typeof held === "object" && held !== null ? { ...held } : {});
  return { edit: "set_ui", id: component.id, ui: { ...(component.ui ?? {}), states } };
}

/** A state's place inside its population: never over the title bar. */
function inside({ x, y }: Point): Point {
  return { x: Math.max(0, snap(x)), y: Math.max(TITLE + 8, snap(y)) };
}

/** Beside the last of a population's states, where the next one goes without a pointer. */
function nextPlace(model: Model, component: Component): Point {
  const { boxes } = agentPlaces(model);
  const all = statesOf(component).flatMap(({ id }) => boxes.get(id) ?? []);
  const last = all.reduce<(typeof all)[number] | null>(
    (far, box) => (far === null || box.x > far.x ? box : far),
    null,
  );
  return last === null
    ? { x: 24, y: 128 }
    : { x: snap(last.x + last.width + SIZES.state.width), y: snap(last.y) };
}

/** Adds a state to a population, centred on `at` (from its corner), or beside the last one. */
export function addState(
  model: Model,
  population: string,
  at: Point | null,
): (Plan & { id: string }) | null {
  const component = find(model, population);
  if (component?.type !== "population") return null;
  const states = statesOf(component);
  const highest = states.reduce(
    (most, { name }) => Math.max(most, Number(/^state_(\d+)$/.exec(name)?.[1] ?? 0)),
    0,
  );
  const name = `state_${highest + 1}`;
  const { width, height } = SIZES.state;
  const place =
    at === null
      ? nextPlace(model, component)
      : inside({ x: at.x - width / 2, y: at.y - height / 2 });
  // A path's parent must exist: the first state writes the whole list.
  const add: Edit = Array.isArray(own(component.params, "states"))
    ? { edit: "set_setting", id: population, path: "/states/-", value: name }
    : { edit: "set_setting", id: population, path: "/states", value: [name] };
  return {
    id: stateId(population, name),
    label: `add ${name} to ${population}`,
    edits: [add, withStates(component, (held) => ({ ...held, [name]: { ...place } }))],
  };
}

/** Sets how many agents start in a state; `undefined` leaves it out. */
export function setInitial(model: Model, id: string, count: Json | undefined): Plan | null {
  const at = stateOf(id);
  const component = at === null ? undefined : find(model, at.population);
  if (at === null || component === undefined) return null;
  const { population, name } = at;
  const initial = own(component.params, "initial");
  const path = pointer(["initial", name]);
  const label = `set how many start ${name}`;
  if (count === undefined) {
    return hasOwn(initial, name)
      ? { label, edits: [{ edit: "remove_setting", id: population, path }] }
      : null;
  }
  const edit: Edit =
    typeof initial === "object" && initial !== null && !Array.isArray(initial)
      ? { edit: "set_setting", id: population, path, value: count }
      : { edit: "set_setting", id: population, path: "/initial", value: { [name]: count } };
  return { label, edits: [edit] };
}

/** Why a state cannot be called so; `null` when it can. */
export function nameProblem(model: Model, id: string, name: string): string | null {
  const at = stateOf(id);
  const component = at === null ? undefined : find(model, at.population);
  if (at === null || component === undefined || name === at.name) return null;
  if (name === "") return "A state needs a name.";
  return statesOf(component).some((state) => state.name === name)
    ? `${at.population} already has a state ${name}.`
    : null;
}

/** Renames a state wherever its population and its transitions name it, in one batch. */
export function renameState(model: Model, id: string, to: string): (Plan & { id: string }) | null {
  const at = stateOf(id);
  const component = at === null ? undefined : find(model, at.population);
  const state = component && statesOf(component).find((one) => one.id === id);
  if (at === null || component === undefined || state === undefined) return null;
  const { population, name } = at;
  if (to === name || nameProblem(model, id, to) !== null) return null;
  const edits: Edit[] = [
    { edit: "set_setting", id: population, path: pointer(["states", state.index]), value: to },
  ];
  if (state.initial !== undefined) {
    edits.push(
      { edit: "remove_setting", id: population, path: pointer(["initial", name]) },
      { edit: "set_setting", id: population, path: pointer(["initial", to]), value: state.initial },
    );
  }
  for (const transition of transitionsOf(model, population)) {
    for (const [setting, named] of statesNamed(transition)) {
      if (named === name) edits.push(setState(transition.id, setting, to));
    }
  }
  if (hasOwn(own(component.ui, "states"), name)) {
    edits.push(withStates(component, ({ [name]: place, ...rest }) => ({ ...rest, [to]: place })));
  }
  return { id: stateId(population, to), label: `rename ${name} to ${to}`, edits };
}

function setState(id: string, setting: StateSetting, value: string): Edit {
  return { edit: "set_setting", id, path: pointer([setting]), value };
}

/** The two states a transition joins, when they are of one population. */
function joined(from: Ends["from"], to: Ends["to"]) {
  const [one, other] = [from, to].map((end) => ("item" in end ? stateOf(end.item) : null));
  if (!one || !other || one.population !== other.population) return null;
  return { population: one.population, from: one.name, to: other.name };
}

export function addTransition(_model: Model, id: string, type: string, ends: Ends): Edit[] {
  const params = joined(ends.from, ends.to);
  return params === null ? [] : [{ edit: "add_component", id, type, params }];
}

/** Moves one end of a transition to another state of its population; `null` elsewhere. */
export function moveEnd(
  model: Model,
  id: string,
  end: keyof Ends,
  to: Ends["to"],
): Plan | "same" | null {
  const state = "item" in to ? stateOf(to.item) : null;
  const transition = find(model, id);
  if (state === null || own(transition?.params, "population") !== state.population) return null;
  if (own(transition?.params, end === "from" ? "to" : "from") === state.name) return "same";
  const isThere = own(transition?.params, end) === state.name;
  return { label: `set ${end} of ${id}`, edits: isThere ? [] : [setState(id, end, state.name)] };
}

/** A state let go on a transition is what its agents meet: `contact`. */
export function setContact(model: Model, from: string, id: string): Plan | null {
  const state = stateOf(from);
  const transition = find(model, id);
  if (state === null || transition?.type !== "transition") return null;
  if (own(transition.params, "population") !== state.population) return null;
  const isThere = own(transition.params, "contact") === state.name;
  const edits = isThere ? [] : [setState(id, "contact", state.name)];
  return { label: `set contact of ${id}`, edits };
}

/** Puts populations and states at new places: a state's is held by its population. */
export function moveEdits(model: Model, to: ReadonlyMap<string, Point>): Edit[] {
  const moved = new Map<string, Record<string, Point>>();
  for (const [id, at] of to) {
    const state = stateOf(id);
    if (state === null) continue;
    const { population, name } = state;
    moved.set(population, { ...moved.get(population), [name]: inside(at) });
  }
  const { populations, transitions, others } = drawingOf(model);
  // What stands on the canvas beside them: a transition of no population, and an unknown type.
  const loose = [
    ...transitions.filter(({ population }) => population === null).map((one) => one.component),
    ...others,
  ];
  const all = [...populations.map((one) => one.component), ...loose];
  return all.flatMap((component): Edit[] => {
    if (component.type !== "population") {
      const at = to.get(component.id);
      if (at === undefined) return [];
      return [
        { edit: "set_ui", id: component.id, ui: { ...(component.ui ?? {}), x: at.x, y: at.y } },
      ];
    }
    const at = to.get(component.id);
    const states = moved.get(component.id);
    if (at === undefined && states === undefined) return [];
    const edit =
      states === undefined
        ? { edit: "set_ui" as const, id: component.id, ui: { ...(component.ui ?? {}) } }
        : withStates(component, (held) => ({ ...held, ...states }));
    if (edit.edit !== "set_ui") return [];
    return [{ ...edit, ui: { ...edit.ui, ...(at === undefined ? {} : { x: at.x, y: at.y }) } }];
  });
}

/** Resizes a population; it is drawn no smaller than what it holds. */
export function resize(model: Model, id: string, size: { width?: Json; height?: Json }): Edit[] {
  const component = find(model, id);
  if (component?.type !== "population") return [];
  return [{ edit: "set_ui", id, ui: { ...(component.ui ?? {}), ...size } }];
}

/** What deleting the selection removes: with a state the transitions from and to it, and with a
 * population all of its transitions. */
export function planDelete(model: Model, { blocks }: Selection): BlockDelete | null {
  if (blocks.length === 0) return null;
  const chosen = new Set(blocks);
  const isGone = (transition: Component) => {
    const population = own(transition.params, "population");
    if (typeof population !== "string") return false;
    if (chosen.has(population)) return true;
    return statesNamed(transition).some(
      ([setting, name]) => setting !== "contact" && chosen.has(stateId(population, name)),
    );
  };
  const also = components(model)
    .filter(({ id, type }) => type === "transition" && !chosen.has(id))
    .filter(isGone)
    .map(({ id }) => id);
  // A state of a population that goes, goes with it.
  const mine = blocks.filter((id) => {
    const state = stateOf(id);
    return state === null || !chosen.has(state.population);
  });
  const names = mine.map((id) => stateOf(id)?.name ?? id);
  const words =
    also.length === 0
      ? names.join(", ")
      : `${names.join(", ")}, with ${plural(also.length, "transition")} (${also.join(", ")})`;
  const nouns = new Set(mine.map((id) => (stateOf(id) === null ? "item" : "state")));
  return {
    blocks: mine,
    edges: [],
    also,
    words,
    ...(nouns.size === 1 && nouns.has("state") ? { noun: "state" } : {}),
  };
}

export function deleteEdits(model: Model, { blocks, also = [], words }: BlockDelete): Plan {
  const gone = new Map<string, string[]>();
  for (const id of blocks) {
    const state = stateOf(id);
    if (state === null) continue;
    gone.set(state.population, [...(gone.get(state.population) ?? []), state.name]);
  }
  const edits: Edit[] = [...also, ...blocks.filter((id) => stateOf(id) === null)].map((id) => ({
    edit: "remove_component",
    id,
  }));
  for (const [population, names] of gone) {
    const component = find(model, population);
    if (component === undefined) continue;
    const states = statesOf(component).filter(({ name }) => names.includes(name));
    // From the last, so that the places of those before it stay true.
    for (const { index } of states.reverse()) {
      edits.push({ edit: "remove_setting", id: population, path: pointer(["states", index]) });
    }
    for (const { name, initial } of states) {
      if (initial === undefined) continue;
      edits.push({ edit: "remove_setting", id: population, path: pointer(["initial", name]) });
    }
    if (states.some(({ name }) => heldState(component, name) !== undefined)) {
      edits.push(
        withStates(component, (held) =>
          Object.fromEntries(Object.entries(held).filter(([name]) => !names.includes(name))),
        ),
      );
    }
  }
  return { label: `delete ${words ?? blocks.join(", ")}`, edits };
}
