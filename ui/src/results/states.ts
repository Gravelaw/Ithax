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

/** One of them: its measure, and what a reader calls it. */
export interface State {
  measure: string;
  name: string;
}

/** The repeat runs of a run's options: those of its table, or as many as its `summary` says were
 * asked for where that table is refused. */
function runsOf(summary: Summary, replications: readonly TableRow[] | null): number {
  if (replications !== null) {
    return new Set(replications.map((row) => `${row.replication} ${row.scenario}`)).size;
  }
  const { replications: asked } = summary;
  return scenariosOf(summary).length * (typeof asked === "number" ? asked : 1);
}

/** How many points of each repeat run's line are asked for, of each of a chart's `values`: fewer
 * when there are many runs. */
export function linePoints(
  summary: Summary,
  replications: readonly TableRow[] | null,
  values = 1,
): number {
  const lines = Math.max(1, runsOf(summary, replications)) * values;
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

/** The states of the model that ran; none where there is no second to set beside the first, which
 * "Over time" shows. A stock is called by its id, "body", and a population's state by itself,
 * "infected", or as "people infected" where the model has another population. */
export function statesOf(model: Model): State[] {
  const of = notationOf(model.domain).states;
  if (of === undefined) return [];
  const each = components(model).map((component) => ({ id: component.id, found: of(component) }));
  const having = each.filter(({ found }) => found.length > 0);
  const states = having.flatMap(({ id, found }) =>
    found.map(({ measure, state }) => {
      if (state === null) return { measure, name: id };
      return { measure, name: having.length === 1 ? state : `${id} ${state}` };
    }),
  );
  return states.length > 1 ? states : [];
}

/** The rows of `states`, one read after another, as the service reads few tables at a time; the
 * first refusal ends it, and so does `isOpen` saying that nobody waits for them any more. One
 * point more than is shown tells a longer run. */
export async function readStates(
  client: ApiClient,
  rid: string,
  states: readonly State[],
  points: number,
  isOpen: () => boolean = () => true,
): Promise<ApiResult<TableRow[]>> {
  const data: TableRow[] = [];
  for (const { measure: metric } of states) {
    if (!isOpen()) break;
    const part = await client.getTable(rid, "timeseries", { metric, points: points + 1 });
    if (part.kind !== "ok") return part;
    for (const row of part.data) data.push(row);
  }
  return { kind: "ok", status: 200, data };
}

/** "susceptible, infected and recovered over time". */
export function statesTitle(states: readonly State[]): string {
  const names = states.map(({ name }) => name);
  const last = names.pop() ?? "";
  return `${names.length === 0 ? last : `${names.join(", ")} and ${last}`} over time`;
}

/** The average of each of `states` over the repeat runs of `option`, a line each. */
export function statesOverTime(
  rows: readonly TableRow[],
  states: readonly State[],
  option: string,
): OverTime {
  const names = new Map(states.map(({ measure, name }) => [measure, name]));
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
  all: readonly State[],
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
