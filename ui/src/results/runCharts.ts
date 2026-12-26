/**
 * What the charts of the repeat runs draw (spec 3 "Results"; issue 269): the strip, with a dot for
 * each repeat run of one measure, and how the likely range of its average narrows as repeat runs
 * are added. The estimates are the service's: the summary's, and the `convergence` table's.
 */
import type { Estimate, TableRow } from "../api/types";
import type { Draw } from "../charts/theme";
import { plural } from "../components/counts";
import { axisWords, nameRoom, scaleOf } from "./charts";
import { type RateUnit, UNDEFINED } from "./display";
import type { Units } from "./measureUnits";
import type { Scenario } from "./summary";

/** The most dots of an option's strip, and rows of its table. */
export const MOST_DOTS = 500;
/** The most points of a line. */
export const LINE_POINTS = 200;

export interface StripRow {
  scenario: string;
  /** Each repeat run drawn, by its number, with its value in SI units; `null` where it has none. */
  runs: { replication: number; value: number | null }[];
  /** How many repeat runs the option has. */
  count: number;
  /** The least and the most of all of them, drawn or not; `null` where none has a value. */
  ends: { least: number; most: number } | null;
  estimate: Estimate | null;
}

export interface Strip {
  metric: string;
  unit: string;
  rows: StripRow[];
}

/** `most` of `items` at the most, evenly spread, with the first and the last. */
function spread<Item>(items: readonly Item[], most: number): Item[] {
  if (items.length <= most) return [...items];
  return Array.from(
    { length: most },
    (_, at) => items[Math.floor((at * (items.length - 1)) / (most - 1))] as Item,
  );
}

function endsOf(runs: StripRow["runs"]): StripRow["ends"] {
  const values = runs.flatMap(({ value }) => value ?? []);
  const [first] = values;
  if (first === undefined) return null;
  return {
    least: values.reduce((one, other) => Math.min(one, other), first),
    most: values.reduce((one, other) => Math.max(one, other), first),
  };
}

export function stripOf(
  table: readonly TableRow[],
  scenarios: readonly Scenario[],
  metric: string,
): Strip {
  const runs = new Map<unknown, StripRow["runs"]>(scenarios.map(({ id }) => [id, []]));
  let unit = "1";
  for (const { scenario, replication, metric: name, value, unit: its } of table) {
    if (name !== metric || typeof replication !== "number") continue;
    if (typeof its === "string") unit = its;
    runs.get(scenario)?.push({ replication, value: typeof value === "number" ? value : null });
  }
  return {
    metric,
    unit,
    rows: scenarios.flatMap(({ id, metrics }) => {
      const found = runs.get(id) ?? [];
      if (found.length === 0) return [];
      const estimate = metrics.find(([name]) => name === metric)?.[1] ?? null;
      const drawn = spread(found, MOST_DOTS);
      return [{ scenario: id, runs: drawn, count: found.length, ends: endsOf(found), estimate }];
    }),
  };
}

/** "15.7 min, likely 13.6 min to 17.8 min": an average and the ends of its likely range. */
function averageText(metric: string, { mean, half_width, unit }: Estimate, units: Units): string {
  if (mean === null) return UNDEFINED;
  const text = units.mean(metric, { mean, half_width, unit });
  if (half_width === null) return text;
  const end = (value: number) => units.value(metric, value, unit);
  return `${text}, likely ${end(mean - half_width)} to ${end(mean + half_width)}`;
}

/** What an option's row says: its average, and from what to what its repeat runs go. */
export function stripLines(strip: Strip, row: StripRow, units: Units): string[] {
  const text = (value: number) => units.value(strip.metric, value, strip.unit);
  const average =
    row.estimate === null ? UNDEFINED : averageText(strip.metric, row.estimate, units);
  if (row.ends === null) return [`Average ${average}`];
  const { least, most } = row.ends;
  return [
    `Average ${average}`,
    `${plural(row.count, "repeat run")}, from ${text(least)} to ${text(most)}`,
  ];
}

/** A row for each option: its repeat runs as dots, and under them the average and its range. */
export function stripOption(strip: Strip, units: Units, rate: RateUnit): Draw {
  const { metric, unit, rows } = strip;
  // In the unit of the averages, as every other place shows the measure.
  const means = rows.flatMap(({ estimate }) => estimate?.mean ?? []);
  const { symbol, shown } = scaleOf(metric, unit, means, rate, units.like(metric, null));
  const several = rows.length > 1;
  const dots = rows.flatMap(({ runs }, row) =>
    runs.flatMap(({ value }, at) =>
      value === null ? [] : [{ value: [row, shown(value), at, row], row }],
    ),
  );
  const averages = rows.flatMap(({ estimate }, row) => {
    if (estimate === null || estimate.mean === null) return [];
    const { mean, half_width: half } = estimate;
    const end = (sign: number) => (half === null ? null : shown(mean + sign * half));
    return [{ value: [row, end(-1), shown(mean), end(1), row], row }];
  });
  const ends = [...dots, ...averages].flatMap(({ value }) => value.slice(1, 2));
  return (theme) =>
    theme.chart({
      tip: (at) => {
        const row = rows[at];
        if (row === undefined) return null;
        const lines = stripLines(strip, row, units).map((text) => ({ text }));
        return several ? { title: row.scenario, lines } : { lines };
      },
      xAxis: theme.values({
        ...axisWords("", symbol),
        ...(ends.every((end) => (end ?? 0) >= 0) ? { min: 0 } : {}),
      }),
      yAxis: theme.rows(
        rows.map(({ scenario, estimate }) => ({
          name: several ? scenario : "",
          value: estimate === null ? UNDEFINED : units.mean(metric, estimate),
        })),
      ),
      series: [theme.strip("Repeat runs", dots), theme.ranges("Average", averages, STRIP_DROP)],
    });
}

/** How far under its dots an average stands, in pixels. */
const STRIP_DROP = 14;

export interface Narrowing {
  metric: string;
  /** The numbers of repeat runs, a row of the table each. */
  counts: number[];
  /** For each option, the estimate over its first repeat runs, by their number. */
  lines: { scenario: string; estimates: Map<number, Estimate> }[];
}

/** The rows of the `convergence` table that are of `metric`. */
export function narrowingOf(table: readonly TableRow[], metric: string): Narrowing {
  const lines = new Map<string, Map<number, Estimate>>();
  const counts = new Set<number>();
  for (const row of table) {
    const { scenario, replications, n, mean, half_width, unit } = row;
    if (row.metric !== metric || typeof scenario !== "string") continue;
    if (typeof replications !== "number" || typeof n !== "number") continue;
    const estimates = lines.get(scenario) ?? new Map<number, Estimate>();
    lines.set(scenario, estimates);
    estimates.set(replications, {
      mean: typeof mean === "number" ? mean : null,
      half_width: typeof half_width === "number" ? half_width : null,
      unit: typeof unit === "string" ? unit : "1",
      n,
    });
    counts.add(replications);
  }
  return {
    metric,
    counts: [...counts].sort((one, other) => one - other),
    lines: [...lines].map(([scenario, estimates]) => ({ scenario, estimates })),
  };
}

/** The first repeat runs' ranges are so wide that the rest would lie flat along the axis. */
const [SETTLED, LONG] = [5, 10];

/** The least of 1, 2, 2.5, 5 or 10 times a power of ten that is `value` or more. */
function roundUp(value: number): number {
  const ten = 10 ** Math.floor(Math.log10(value));
  return ten * ([1, 2, 2.5, 5].find((times) => times * ten >= value) ?? 10);
}

/** The axis's end, in display units, or `undefined` where every range fits on it as it is. */
function endOf({ counts, lines }: Narrowing, shown: (value: number) => number): number | undefined {
  if ((counts.at(-1) ?? 0) <= LONG) return undefined;
  const later = lines.flatMap(({ estimates }) =>
    [...estimates].flatMap(([count, { half_width }]) =>
      count >= SETTLED && half_width !== null ? [shown(half_width)] : [],
    ),
  );
  const widest = Math.max(0, ...later);
  return widest > 0 && Number.isFinite(widest) ? roundUp(widest) : undefined;
}

/** Whether there is a range to see narrow: a run with one repeat, or without chance, has none. */
export function narrows({ counts, lines }: Narrowing): boolean {
  return (
    counts.length > 1 &&
    lines.some(({ estimates }) => [...estimates.values()].some(({ half_width }) => half_width))
  );
}

/** A line for each option: ± how much, after each number of repeat runs. */
export function narrowingOption(data: Narrowing, units: Units, rate: RateUnit): Draw {
  const { metric, counts, lines } = data;
  const all = lines.flatMap(({ estimates }) => [...estimates.values()]);
  const halves = all.flatMap(({ half_width }) => half_width ?? []);
  // In the unit of the average, so that the end of the line reads as the key number does.
  const reached = all.flatMap(({ mean }) => mean ?? []);
  const { symbol, shown } = scaleOf(
    metric,
    all[0]?.unit ?? "1",
    reached,
    rate,
    units.like(metric, null),
  );
  const drawn = halves.every((half) => Number.isFinite(shown(half)));
  const max = drawn ? endOf(data, shown) : undefined;
  const several = lines.length > 1;
  return (theme) =>
    theme.chart({
      tip: (row) => {
        const count = counts[row];
        if (count === undefined) return null;
        return {
          title: `After ${plural(count, "repeat run")}`,
          lines: lines.flatMap(({ scenario, estimates }, series) => {
            const found = estimates.get(count);
            if (found === undefined) return [];
            const text = estimateText(metric, found, units);
            return several ? [{ text: `${scenario}: ${text}`, series }] : [{ text }];
          }),
        };
      },
      xAxis: theme.along({
        name: "Repeat runs",
        whole: true,
        min: 0,
        max: counts.at(-1) ?? 1,
        endInside: several,
      }),
      yAxis: theme.up({
        ...axisWords("±", symbol),
        min: 0,
        ...(max === undefined ? {} : { max }),
      }),
      right: several ? nameRoom(lines.map(({ scenario }) => scenario)) : 24,
      series: lines.map(({ scenario, estimates }, index) =>
        theme.line(
          index,
          scenario,
          counts.flatMap((count, row) => {
            const half = estimates.get(count)?.half_width ?? null;
            return half === null ? [] : [{ value: [count, shown(half)], row }];
          }),
          several,
        ),
      ),
    });
}

/** "15.7 min ± 2.09 min". */
export function estimateText(metric: string, estimate: Estimate, units: Units): string {
  if (estimate.mean === null) return UNDEFINED;
  const mean = units.mean(metric, estimate);
  return estimate.half_width === null ? mean : `${mean} ${units.range(metric, estimate)}`;
}

/** What the chart leaves out at its top, if anything. */
export function clippedText({ counts, lines }: Narrowing): string {
  const isLong = (counts.at(-1) ?? 0) > LONG;
  const widest = (count: number) =>
    Math.max(0, ...lines.map(({ estimates }) => estimates.get(count)?.half_width ?? 0));
  const settled = counts.find((count) => count >= SETTLED);
  const early = Math.max(0, ...counts.filter((count) => count < SETTLED).map(widest));
  if (!isLong || settled === undefined || early <= widest(settled)) return "";
  return " The ranges of the first few can be wider than the chart; the table has them.";
}
