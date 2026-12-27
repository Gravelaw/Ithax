/**
 * The values that a model that runs in steps is about: its stocks, or how many of a population
 * are in each state (issue 595). Which they are is the notation's to say: the results alone do not
 * tell a stock from a value worked out beside it.
 */
import type { ApiClient, ApiResult } from "../api/client";
import type { Model, Summary, TableRow } from "../api/types";
import { components } from "../canvas/model";
import { notationOf } from "../canvas/notations/registry";
import { counted } from "../components/counts";
import { type OverTime, overTime } from "./charts";
import { dependsOnStep, scenariosOf } from "./summary";

/** The most values on one chart: as many as the theme has colours and marks to tell apart. */
export const MOST_STATES = 4;
/** The most points of a line, and the most rows that a chart asks for. */
const LINE_POINTS = 400;
const LINE_ROWS = 1_000_000;
/** Of two values on one axis, the smaller looks flat where it is this many times smaller. */
const LOOKS_FLAT = 50;

/** How many points of each repeat run's line are asked for, of each of a chart's `values`: fewer
 * when there are many runs. */
export function linePoints(replications: readonly TableRow[] | null, values = 1): number {
  const runs = new Set(replications?.map((row) => `${row.replication} ${row.scenario}`));
  const lines = Math.max(1, runs.size) * values;
  return Math.max(2, Math.min(LINE_POINTS, Math.floor(LINE_ROWS / lines)));
}

/** Which of its times a chart over time shows, and what each point is. */
export function timesCaption({ times }: OverTime, points: number): string {
  const which =
    times.length <= points
      ? "The value at each recorded time"
      : `The value at ${counted(times.length)} of the recorded times, evenly spread`;
  return `${which}, averaged over the repeat runs; the settling-in time is included.`;
}

/** Whether a run may have states: it says the end of what it measures, and its numbers hold. */
export function mayHaveStates(summary: Summary): boolean {
  if (dependsOnStep(summary)) return false;
  return scenariosOf(summary).some(({ metrics }) =>
    metrics.some(([name]) => name.endsWith(".final")),
  );
}

/** The measures of the states of the model that ran; none where there is no second to set beside
 * the first, which "Over time" shows. */
export function statesOf(model: Model): string[] {
  const of = notationOf(model.domain).states;
  const found = of === undefined ? [] : components(model).flatMap(of);
  return found.length > 1 ? found : [];
}

/** The rows of `states`, one read after another, as the service reads few tables at a time; the
 * first refusal ends it, and so does `isOpen` saying that nobody waits for them any more. One
 * point more than is shown tells a longer run. */
export async function readStates(
  client: ApiClient,
  rid: string,
  states: readonly string[],
  points: number,
  isOpen: () => boolean = () => true,
): Promise<ApiResult<TableRow[]>> {
  const data: TableRow[] = [];
  for (const metric of states) {
    if (!isOpen()) break;
    const part = await client.getTable(rid, "timeseries", { metric, points: points + 1 });
    if (part.kind !== "ok") return part;
    for (const row of part.data) data.push(row);
  }
  return { kind: "ok", status: 200, data };
}

/** "body" of `body.value`, and "infected" of `people.infected` where all are of one population. */
function stateNames(states: readonly string[]): Map<string, string> {
  const split = states.map((state) => {
    const dot = state.indexOf(".");
    return { state, component: state.slice(0, dot), value: state.slice(dot + 1) };
  });
  const isOne = new Set(split.map(({ component }) => component)).size === 1;
  return new Map(
    split.map(({ state, component, value }) => {
      if (value === "value") return [state, component];
      return [state, isOne ? value : `${component} ${value}`];
    }),
  );
}

/** "susceptible, infected and recovered over time". */
export function statesTitle(states: readonly string[]): string {
  const names = [...stateNames(states).values()];
  const last = names.pop() ?? "";
  return `${names.length === 0 ? last : `${names.join(", ")} and ${last}`} over time`;
}

/** The average of each of `states` over the repeat runs of `option`, a line each. */
export function statesOverTime(
  rows: readonly TableRow[],
  states: readonly string[],
  option: string,
): OverTime {
  const names = stateNames(states);
  const metric = "states";
  const named = rows.flatMap((row) => {
    const name = typeof row.metric === "string" ? names.get(row.metric) : undefined;
    return name === undefined || row.scenario !== option
      ? []
      : [{ ...row, metric, scenario: name }];
  });
  return overTime(named, metric);
}

/** What the chart of `data` does not show by itself: which times, a line too small for the axis,
 * and that there are more than the ones drawn. `where` names the chart that has each value. */
export function statesCaption(
  data: OverTime,
  points: number,
  all: readonly string[],
  where = '"Over time"',
): string {
  const said = [timesCaption(data, points)];
  const sizes = data.lines.map(({ scenario, values }) => {
    const size = values.reduce<number>((most, value) => Math.max(most, Math.abs(value ?? 0)), 0);
    return { scenario, size };
  });
  const most = Math.max(0, ...sizes.map(({ size }) => size));
  const flat = sizes.filter(({ size }) => size > 0 && size * LOOKS_FLAT < most);
  if (flat.length > 0) {
    const names = flat.map(({ scenario }) => scenario).join(", ");
    const [look, them] = flat.length === 1 ? ["looks", "it"] : ["look", "each"];
    said.push(`Beside the others ${names} ${look} flat; ${where} shows ${them} alone.`);
  }
  if (all.length > MOST_STATES) {
    said.push(`These are the first ${MOST_STATES} of ${all.length}; ${where} has each.`);
  }
  return said.join(" ");
}
