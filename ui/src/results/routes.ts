/**
 * The answer of a `routing` model (`docs/specs/domains/routing.md` "The run and its summary"; issue
 * 627): its routes with their stops, where the places are, and both in words.
 */

import type { Draw, MapMark, MapRoute, Tip } from "../charts/theme";
import { counted, plural } from "../components/counts";
import { dayTime, NOT_KNOWN, planNumber, quantity } from "./display";

export interface Visit {
  stop: string;
  /** Seconds from the moment that the model's times count from; `null` when not known. */
  arrives: number | null;
  starts: number | null;
  leaves: number | null;
}

export interface VehicleRoute {
  vehicle: string;
  /** The depots that it leaves from and comes back to. */
  start: string;
  end: string;
  leaves: number | null;
  returns: number | null;
  distance: number;
  load: number;
  cost: number;
  visits: Visit[];
}

export interface Place {
  isDepot: boolean;
  x: number;
  y: number;
}

export interface RoutePlan {
  cost: number | null;
  distance: number | null;
  /** The time that the vehicles are out, added up. */
  time: number | null;
  stops: number;
  vehicles: number;
  /** Whether time ended the search, so that another run may find another plan. */
  isTimed: boolean;
  routes: VehicleRoute[];
  /** Empty when the model says of no place, or not of every place, where it is. */
  places: Map<string, Place>;
}

/** The most stops whose names a plot can hold; the table has them all. */
const NAMED = 25;

type Json = Record<string, unknown>;

const isRecord = (value: unknown): value is Json =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const isNumber = (value: unknown): value is number =>
  typeof value === "number" && Number.isFinite(value);

const orNull = (value: unknown) => (isNumber(value) ? value : null);

function visitOf(value: unknown): Visit | null {
  if (!isRecord(value) || typeof value.stop !== "string") return null;
  return {
    stop: value.stop,
    arrives: orNull(value.arrives_s),
    starts: orNull(value.starts_s),
    leaves: orNull(value.leaves_s),
  };
}

function routeOf(value: unknown): VehicleRoute | null {
  if (!isRecord(value) || !Array.isArray(value.visits)) return null;
  const { vehicle, start, end, distance, load, cost } = value;
  const visits = value.visits.map(visitOf).filter((visit) => visit !== null);
  if (typeof vehicle !== "string" || typeof start !== "string" || typeof end !== "string") {
    return null;
  }
  if (!isNumber(distance) || !isNumber(load) || !isNumber(cost)) return null;
  if (visits.length === 0 || visits.length < value.visits.length) return null;
  const [leaves, returns] = [orNull(value.leaves_s), orNull(value.returns_s)];
  return { vehicle, start, end, leaves, returns, distance, load, cost, visits };
}

/** The routing answer that `summary` holds; `null` for any other summary, never a guess. */
export function routePlanOf(summary: Json): RoutePlan | null {
  const { status, routes, places, stops, vehicles, objective, distance, time_s, stopped } = summary;
  if (!Array.isArray(routes) || !isRecord(places) || !isNumber(stops) || !isNumber(vehicles)) {
    return null;
  }
  // "No plan" is what it says, not what is missing.
  const [isFound, isNone] = [status === "feasible", status === "no_plan"];
  if (isFound ? !isNumber(objective) || routes.length === 0 : !isNone || routes.length > 0) {
    return null;
  }
  const read = routes.map(routeOf).filter((route) => route !== null);
  if (read.length < routes.length) return null;
  const found = Object.entries(places).flatMap(([name, place]): [string, Place][] =>
    isRecord(place) && isNumber(place.x) && isNumber(place.y)
      ? [[name, { isDepot: place.type === "depot", x: place.x, y: place.y }]]
      : [],
  );
  return {
    ...{ cost: orNull(objective), distance: orNull(distance), time: orNull(time_s) },
    ...{ stops, vehicles, isTimed: stopped === "time_limit", routes: read },
    places: new Map(found),
  };
}

/** The times of `routes` as text: to the second when none is out for ten minutes. */
export function clockOf(routes: readonly VehicleRoute[]): (seconds: number | null) => string {
  const isFine = routes.every((route) => (timeOut(route) ?? 0) < 600);
  return (seconds) => dayTime(seconds, isFine);
}

/** How long the vehicle is out. */
export const timeOut = ({ leaves, returns }: VehicleRoute): number | null =>
  leaves === null || returns === null ? null : returns - leaves;

export const timeText = (seconds: number | null): string =>
  seconds === null ? NOT_KNOWN : quantity(seconds, "s");

const numberText = (value: number | null) => (value === null ? NOT_KNOWN : planNumber(value));

/** The plan in a few numbers. */
export function planTotals(plan: RoutePlan): [name: string, value: string][] {
  const { cost, distance, time, stops, vehicles, routes, isTimed } = plan;
  const search = isTimed ? "Ended by its time limit" : "Ended when it found nothing better";
  if (cost === null)
    return [
      ["Stops", counted(stops)],
      ["Search", search],
    ];
  return [
    ["Cost", numberText(cost)],
    ["Distance", numberText(distance)],
    ["Time out, all vehicles", timeText(time)],
    ["Stops", counted(stops)],
    ["Vehicles used", `${counted(routes.length)} of ${counted(vehicles)}`],
    ["Search", search],
  ];
}

/** Each route in one line: its vehicle, its stops in order with the times, and its totals. */
export function routeLines({ routes }: RoutePlan): [name: string, value: string][] {
  return routes.map((route, at) => {
    // By the route alone, so that one that two runs share reads the same in both.
    const clock = clockOf([route]);
    const when = (seconds: number | null) => (seconds === null ? "" : ` ${clock(seconds)}`);
    const visits = route.visits.map(({ stop, arrives }) => `${stop}${when(arrives)}`);
    const way = [
      `${route.start}${when(route.leaves)}`,
      ...visits,
      `${route.end}${when(route.returns)}`,
    ];
    const totals = `distance ${planNumber(route.distance)}, load ${planNumber(route.load)}, cost ${planNumber(route.cost)}`;
    return [`Route ${at + 1}`, `${route.vehicle}: ${way.join(", ")}; ${totals}`];
  });
}

/** What the plot draws, or `null` when a place of a route has no coordinates. */
export function routesOption(plan: RoutePlan): Draw | null {
  const { places, routes } = plan;
  const clock = clockOf(routes);
  const drawn: MapRoute[] = [];
  const stops: MapMark[] = [];
  for (const [row, route] of routes.entries()) {
    const names = [route.start, ...route.visits.map(({ stop }) => stop), route.end];
    const path = names.map((name) => places.get(name));
    if (!path.every((place) => place !== undefined)) return null;
    const title = `Route ${row + 1} (${route.vehicle})`;
    const tip: Tip = {
      title,
      lines: [
        { text: `${plural(route.visits.length, "stop")}, distance ${planNumber(route.distance)}` },
        { text: `Cost ${planNumber(route.cost)}` },
      ],
    };
    drawn.push({ row, path: path.map(({ x, y }) => [x, y]), tip });
    for (const [at, { stop, arrives }] of route.visits.entries()) {
      const { x = 0, y = 0 } = path[at + 1] ?? {};
      const lines = [{ text: `Stop ${at + 1} of ${title.replace("Route", "route")}` }];
      if (arrives !== null) lines.push({ text: `Arrives ${clock(arrives)}` });
      stops.push({ row, at: [x, y], name: stop, tip: { title: stop, lines } });
    }
  }
  const depots = [...places].flatMap(([name, { isDepot, x, y }]): MapMark[] =>
    isDepot
      ? [{ row: null, at: [x, y], name, tip: { title: name, lines: [{ text: "Depot" }] } }]
      : [],
  );
  if (drawn.length === 0) return null;
  return (theme) => theme.map({ routes: drawn, stops, depots, isNamed: stops.length <= NAMED });
}

/** What the plot shows, for its caption on the screen and in the report. */
export const MAP_NOTE =
  "Drawn to scale from the model's coordinates. A line joins the stops in their order; it is not the road. The number in a ring is the route's.";
