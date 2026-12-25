/**
 * An `agent` model as populations with their states and transitions (spec 3 "Canvas
 * behaviour", Agent models; `docs/design/wireframes/11-agents.svg`). Pure: the same model,
 * issues and marks give the same graph.
 */
import { CircleIcon } from "@phosphor-icons/react";
import type { Edge, Node } from "@xyflow/react";
import type { Component, ComponentType, Issue, Model } from "../../../api/types";
import { itemData } from "../../graph/ItemMarks";
import { graphMarks } from "../../graph/marks";
import { isSelected, itemFlags, knownNodes, placed, STILL } from "../../graph/nodes";
import type { GraphMarks, GraphNotation } from "../../graph/types";
import { issuesByComponent, type Point, positionOf, readComponent } from "../../model";
import {
  addEdits,
  addState,
  addTransition,
  deleteEdits,
  moveEdits,
  moveEnd,
  planDelete,
  resize,
  setContact,
} from "./edits";
import {
  AgentsLanding,
  Gone,
  type GoneNode,
  OtherItem,
  type OtherNode,
  otherName,
  PopulationItem,
  type PopulationNode,
  populationName,
  StateItem,
  type StateNode,
  stateName,
  TransitionItem,
  type TransitionNode,
  transitionName,
} from "./Items";
import { Arrow, type ArrowEdgeType, Contact, type ContactEdgeType } from "./Lines";
import { BlankAgents, StateField, StatePanel, StatesField, TransitionDialog } from "./parts";
import {
  agentPlaces,
  drawingOf,
  SIZES,
  type StateSetting,
  stateOf,
  type Transition,
} from "./populations";
import "./agents.css";

const nameIn = (id: string | undefined): string | undefined =>
  id === undefined ? undefined : stateOf(id)?.name;

/** Where a transition runs, in words. */
function runs({ population, ends, missing }: Transition): string {
  const end = (setting: StateSetting): string | null => {
    const name = nameIn(ends[setting]);
    if (name !== undefined) return name;
    const wrong = missing[setting];
    if (wrong === undefined) return null;
    return population === null ? wrong : `${wrong}, which is no state of ${population}`;
  };
  const contact = end("contact");
  return [
    `from ${end("from") ?? "nowhere yet"}`,
    ` to ${end("to") ?? "nowhere yet"}`,
    contact === null ? "" : `, by contact with ${contact}`,
  ].join("");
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
  const { boxes } = agentPlaces(model);
  const mine = issuesByComponent(issues, model);
  const dataOf = (component: Component) =>
    itemData(component, mine.get(component.id) ?? [], marks.live.get(component.id), learn);
  /** What every item has, in the drawing and in the population it stands in. */
  const common = (id: string, parent: string | null) => {
    const old = before.get(id);
    return {
      ...placed(boxes.get(id) ?? { x: 0, y: 0 }, old),
      ...itemFlags(id, locked, landing),
      ...(parent === null ? {} : { parentId: parent, extent: "parent" as const }),
      connectable: false,
      id,
      selected: isSelected(id, wanted, old),
    };
  };
  const populations = drawing.populations.flatMap(({ component, states }): Node[] => {
    const { width, height } = boxes.get(component.id) ?? SIZES.population;
    const data = { ...dataOf(component), size: { width, height }, states: states.length };
    const population: PopulationNode = {
      ...common(component.id, null),
      type: "population",
      data,
      ariaLabel: populationName(data),
    };
    return [
      population,
      ...states.map(({ id, name, initial }): StateNode => {
        const state = { population: component.id, name, initial };
        return {
          ...common(id, component.id),
          type: "state",
          data: state,
          ariaLabel: stateName(state),
        };
      }),
    ];
  });
  const transitions = drawing.transitions.map((transition): TransitionNode => {
    const { component, population, rate } = transition;
    const data = { ...dataOf(component), rate, runs: runs(transition) };
    const shared = common(component.id, population);
    return {
      ...shared,
      // Its card goes where its arrow goes.
      draggable: population === null && shared.draggable === true,
      type: "transition",
      data,
      ariaLabel: transitionName(data),
    };
  });
  const gone = marks.removed.flatMap((review): GoneNode[] => {
    const component = readComponent(review.before);
    if (component === null) return [];
    const id = `ghost:${component.id}`;
    const where = positionOf(component, review.index ?? 0);
    const data = { id: component.id, type: component.type, review };
    return [{ ...placed(where, before.get(id)), ...STILL, id, type: "gone", data }];
  });
  const others = drawing.others.map((component): OtherNode => {
    const data = dataOf(component);
    return { ...common(component.id, null), type: "other", data, ariaLabel: otherName(data) };
  });
  return [...populations, ...transitions, ...others, ...gone];
}

const LINE = {
  selectable: false,
  focusable: false,
  deletable: false,
  sourceHandle: "out",
  targetHandle: "in",
} as const;

function buildEdges(model: Model): Edge[] {
  const { transitions } = drawingOf(model);
  const { bends, words } = agentPlaces(model);
  return transitions.flatMap(({ component: { id }, ends }): Edge[] => {
    const { from, to, contact } = ends;
    const bend = bends.get(id);
    const arrow: ArrowEdgeType[] =
      from === undefined || to === undefined || bend === undefined
        ? []
        : [
            {
              ...LINE,
              id: `arrow:${id}`,
              type: "arrow",
              source: from,
              target: to,
              data: { transition: id, bend },
            },
          ];
    const at = words.get(id);
    const line: ContactEdgeType[] =
      contact === undefined || at === undefined
        ? []
        : [
            {
              ...LINE,
              id: `contact:${id}`,
              type: "contact",
              source: contact,
              target: id,
              data: { words: at },
            },
          ];
    return [...arrow, ...line];
  });
}

function leadsTo(model: Model, { id }: { id: string }): string[] | null {
  const transition = drawingOf(model).transitions.find(({ component }) => component.id === id);
  if (transition === undefined) return null;
  return [nameIn(transition.ends.to) ?? "nowhere yet"];
}

/** The population whose box holds a point of the canvas; the last drawn, which is on top. */
function populationAt(model: Model, { x, y }: Point): string | null {
  const { boxes } = agentPlaces(model);
  const under = drawingOf(model).populations.filter(({ component }) => {
    const box = boxes.get(component.id);
    if (box === undefined) return false;
    return x >= box.x && x < box.x + box.width && y >= box.y && y < box.y + box.height;
  });
  return under.at(-1)?.component.id ?? null;
}

/** The population of a selected item; with one population alone, that one. */
function populationOf(model: Model, id: string | null): string | null {
  const { populations, transitions } = drawingOf(model);
  const state = id === null ? null : stateOf(id);
  if (state !== null) return state.population;
  if (populations.some(({ component }) => component.id === id)) return id;
  const transition = transitions.find(({ component }) => component.id === id);
  if (transition !== undefined && transition.population !== null) return transition.population;
  return populations.length === 1 ? (populations[0]?.component.id ?? null) : null;
}

export const agentsGraph: GraphNotation = {
  noun: "item",
  hasNames: false,
  between: {
    type: "transition",
    outside: false,
    takes: (_model, id, other) => {
      const state = stateOf(id);
      if (state === null) return false;
      const from = other !== null && "item" in other ? stateOf(other.item) : null;
      return from === null || from.population === state.population;
    },
    refusal: "A transition joins two states of one population.",
    same: "A transition from a state to itself changes nothing. Choose another state.",
    add: addTransition,
    move: moveEnd,
    onto: setContact,
    Dialog: TransitionDialog,
  },
  parts: {
    noun: "state",
    description: "One of the states an agent of a population can be in.",
    Icon: CircleIcon,
    hint: "Click inside a population to place a state. Escape cancels.",
    refusal: "A state goes inside a population: click in one, or select one first.",
    of: (model, component) => {
      const { populations, transitions } = drawingOf(model);
      const population = populations.find((one) => one.component === component);
      return (population?.states ?? []).map(({ id, name }) => ({
        id,
        name,
        goes: transitions
          .filter(({ ends }) => ends.from === id)
          .map((transition) => transition.component.id),
      }));
    },
    ownerAt: populationAt,
    ownerOf: populationOf,
    add: (model, owner, at) => {
      const box = agentPlaces(model).boxes.get(owner);
      const inside = at === null || box === undefined ? null : { x: at.x - box.x, y: at.y - box.y };
      return addState(model, owner, inside);
    },
    Panel: StatePanel,
  },
  fields: new Map([
    ["population.states", StatesField],
    // The field of the states holds how many start in each.
    ["population.initial", null],
    ["transition.from", StateField],
    ["transition.to", StateField],
    ["transition.contact", StateField],
  ]),
  size: { has: (component) => component.type === "population", set: resize },
  places: (model) => agentPlaces(model).boxes,
  moves: moveEdits,
  placesOf: (component) =>
    component.type === "population" ? [{ id: component.id, words: "Position" }] : [],
  sizeOf: (type) => (type === "population" ? SIZES.population : SIZES.transition),
  wordsOf: (_model, id) => nameIn(id) ?? id,
  leadsTo,
  nodeTypes: {
    population: PopulationItem,
    state: StateItem,
    transition: TransitionItem,
    other: OtherItem,
    gone: Gone,
  },
  edgeTypes: { arrow: Arrow, contact: Contact },
  marks: graphMarks,
  nodes: buildNodes,
  edges: buildEdges,
  through: () => null,
  add: addEdits,
  planDelete,
  remove: deleteEdits,
  Landing: AgentsLanding,
  Blank: BlankAgents,
};
