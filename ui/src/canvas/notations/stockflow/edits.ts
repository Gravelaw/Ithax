/**
 * The edits of the canvas's actions on a `system_dynamics` model (spec 3 "System dynamics
 * models"; `docs/design/canvas-interactions.md` "System dynamics"). Pure.
 */
import type { Component, Edit, Model } from "../../../api/types";
import { centreOf } from "../../graph/box";
import type { BlockDelete, End, Ends } from "../../graph/types";
import type { LandingPlace } from "../../Landing";
import { components, freePlace, type Point, pointer, snap } from "../../model";
import { own } from "../../own";
import type { Selection } from "../../SidePanel";
import { VALVE } from "./path";
import {
  cloudId,
  drawingOf,
  END_NAMES,
  type EndName,
  SIZES,
  shapeOf,
  stockFlowBoxes,
} from "./stocks";

type Json = unknown;

/** Adds an item with nothing filled in; a flow comes from outside the model and goes there. */
export function addEdits(
  _current: Model,
  id: string,
  type: string,
  { at }: Pick<LandingPlace, "at">,
): Edit[] {
  const params = type === "flow" ? { from: null, to: null } : {};
  return [{ edit: "add_component", id, type, params, ui: { x: at.x, y: at.y } }];
}

const CLOUD = SIZES.cloud;
/** How far beside a stock the valve of a flow goes whose other end is anywhere outside. */
const AWAY = 176;

/** The corner of the cloud drawn round `at`, on the grid. */
function cloudAt(at: Point): Point {
  return { x: snap(at.x - CLOUD.width / 2), y: snap(at.y - CLOUD.height / 2) };
}

/** Adds a flow from one end to the other, its valve halfway and clear of what is there. */
export function addFlow(model: Model, id: string, type: string, ends: Ends, centre: Point): Edit[] {
  const places = stockFlowBoxes(model);
  const pointOf = (end: End): Point | null => {
    if (!("item" in end)) return end.at;
    const box = places.get(end.item);
    return box === undefined ? null : centreOf(box);
  };
  const [from, to] = [pointOf(ends.from), pointOf(ends.to)];
  const halfway =
    from !== null && to !== null
      ? { x: (from.x + to.x) / 2, y: (from.y + to.y) / 2 }
      : from !== null
        ? { x: from.x + AWAY, y: from.y }
        : to !== null
          ? { x: to.x - AWAY, y: to.y }
          : centre;
  const size = SIZES.flow;
  // The valve is at the top of the flow's box, over its words.
  const middle = { x: halfway.x, y: halfway.y + (size.height - VALVE) / 2 };
  const ui: Record<string, Json> = { ...freePlace(places.values(), middle, size) };
  const params: Record<string, Json> = {};
  for (const name of END_NAMES) {
    const end = ends[name];
    params[name] = "item" in end ? end.item : null;
    if (!("item" in end) && end.at !== null) ui[`${name}_at`] = { ...cloudAt(end.at) };
  }
  return [{ edit: "add_component", id, type, params, ui }];
}

/** Whether an end stays as it is: at the same stock, with no place of its own to give up. */
const isThere = (flow: Component, end: EndName, item: string): boolean =>
  own(flow.params, end) === item && own(flow.ui, `${end}_at`) === undefined;

function setEnd(id: string, end: EndName, value: string | null): Edit {
  return { edit: "set_setting", id, path: pointer([end]), value };
}

/** Moves one end of a flow to a stock, or outside the model to a place of its own; "same" where
 * it would run from a stock to itself. */
export function moveEnd(model: Model, id: string, end: EndName, to: End) {
  const label = `set ${end} of ${id}`;
  const flow = components(model).find((component) => component.id === id);
  if (flow === undefined) return { label, edits: [] };
  if ("item" in to) {
    if (own(flow.params, end === "from" ? "to" : "from") === to.item) return "same";
    if (isThere(flow, end, to.item)) return { label, edits: [] };
  }
  const { [`${end}_at`]: was, ...rest } = (flow.ui ?? {}) as Record<string, Json>;
  if ("item" in to) {
    const place: Edit[] = was === undefined ? [] : [{ edit: "set_ui", id, ui: rest }];
    return { label, edits: [setEnd(id, end, to.item), ...place] };
  }
  const place: Edit[] =
    to.at === null
      ? []
      : [{ edit: "set_ui", id, ui: { ...rest, [`${end}_at`]: { ...cloudAt(to.at) } } }];
  return { label, edits: [setEnd(id, end, null), ...place] };
}

/** Turns a flow round: its ends exchanged, with the places of its clouds. */
export function reverseEdits(flow: Component): Edit[] {
  const { from_at, to_at, ...rest } = (flow.ui ?? {}) as Record<string, Json>;
  const held = {
    ...(to_at === undefined ? {} : { from_at: to_at }),
    ...(from_at === undefined ? {} : { to_at: from_at }),
  };
  /** An end that is not set stays unset at the other side: `null` would be a cloud. */
  const turned = (end: EndName, other: EndName): Edit[] => {
    const value = own<string | null>(flow.params, other);
    if (value !== undefined) return [setEnd(flow.id, end, value)];
    if (own(flow.params, end) === undefined) return [];
    return [{ edit: "remove_setting", id: flow.id, path: pointer([end]) }];
  };
  return [
    ...turned("from", "to"),
    ...turned("to", "from"),
    ...(Object.keys(held).length === 0
      ? []
      : [{ edit: "set_ui" as const, id: flow.id, ui: { ...rest, ...held } }]),
  ];
}

/** Puts items and clouds at new places: a cloud's is held by its flow. */
export function moveEdits(model: Model, to: ReadonlyMap<string, Point>): Edit[] {
  return drawingOf(model).items.flatMap(({ component }): Edit[] => {
    const at = to.get(component.id);
    const held = Object.fromEntries(
      END_NAMES.flatMap((end) => {
        const cloud = to.get(cloudId(component.id, end));
        return cloud === undefined ? [] : [[`${end}_at`, { x: cloud.x, y: cloud.y }]];
      }),
    );
    if (at === undefined && Object.keys(held).length === 0) return [];
    const own = at === undefined ? {} : { x: at.x, y: at.y };
    return [{ edit: "set_ui", id: component.id, ui: { ...(component.ui ?? {}), ...own, ...held } }];
  });
}

/** The places a component holds, with the words of their fields. */
export function placesOf(component: Component): { id: string; words: string }[] {
  const ends = shapeOf(component) === "flow" ? END_NAMES : [];
  return [
    { id: component.id, words: "Position" },
    ...ends
      .filter((end) => own(component.params, end) === null)
      .map((end) => ({
        id: cloudId(component.id, end),
        words: `Position of its ${end === "from" ? "start" : "end"}, outside the model`,
      })),
  ];
}

/** What deleting the selection removes, and the flows it leaves without a stock. */
export function planDelete(model: Model, { blocks }: Selection): BlockDelete | null {
  if (blocks.length === 0) return null;
  const flows = drawingOf(model)
    .pipes.filter(
      ({ flow, from, to }) =>
        !blocks.includes(flow) &&
        [from, to].some((end) => end.kind === "stock" && blocks.includes(end.id)),
    )
    .map(({ flow }) => flow);
  return { blocks, edges: [], flows };
}

/** Removes the items; with `detach`, their flows then end outside the model. */
export function deleteEdits(
  model: Model,
  { blocks }: BlockDelete,
  detach: boolean,
): { label: string; edits: Edit[] } {
  const detached = drawingOf(model).pipes.flatMap(({ flow, ...ends }) =>
    blocks.includes(flow)
      ? []
      : END_NAMES.flatMap((end): Edit[] => {
          const at = ends[end];
          if (at.kind !== "stock" || !blocks.includes(at.id)) return [];
          return [setEnd(flow, end, null)];
        }),
  );
  return {
    label: `delete ${blocks.join(", ")}`,
    edits: [
      ...(detach ? detached : []),
      ...blocks.map((id): Edit => ({ edit: "remove_component", id })),
    ],
  };
}
