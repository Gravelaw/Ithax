/**
 * The repeat runs of a run (spec 3 "Results"; issue 269): for the measure picked, a dot for each
 * repeat run, how the likely range of the average narrows as they are added, and all the values.
 */
import { useEffect, useMemo, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { Finding, Summary, TableRow } from "../api/types";
import { Chart } from "../charts/Chart";
import { useRowLight } from "../charts/RowLight";
import { counted, plural } from "../components/counts";
import { ServiceProblem } from "../components/ServiceProblem";
import { Waiting } from "../components/Waiting";
import { UNDEFINED } from "./display";
import { type Units, unitsOf } from "./measureUnits";
import { Repeats } from "./Repeats";
import { keyMeasure } from "./report";
import {
  clippedText,
  estimateText,
  LINE_POINTS,
  MOST_DOTS,
  type Narrowing,
  narrowingOf,
  narrowingOption,
  narrows,
  type Strip,
  stripOf,
  stripOption,
} from "./runCharts";
import { ShowAsTable } from "./ShowAsTable";
import { dependsOnStep, keyNumbersOf, rateUnitOf, scenariosOf } from "./summary";

/** How long a choice rests before its ranges are read, as the arrow keys pass many. */
const SETTLED_MS = 200;

export function RepeatRuns({
  client,
  rid,
  rows,
  summary,
  findings,
}: {
  client: ApiClient;
  rid: string;
  rows: readonly TableRow[];
  summary: Summary;
  findings: readonly Finding[];
}) {
  const scenarios = useMemo(() => scenariosOf(summary), [summary]);
  const units = useMemo(() => unitsOf(summary), [summary]);
  const measures = useMemo(() => {
    const told = new Set(rows.map((row) => row.metric));
    const all = scenarios.flatMap((each) => keyNumbersOf(each));
    return new Map(all.flatMap(([metric, words]) => (told.has(metric) ? [[metric, words]] : [])));
  }, [scenarios, rows]);
  const [picked, setPicked] = useState(() => keyMeasure(summary, findings)?.name ?? "");
  const metric = measures.has(picked) ? picked : ([...measures.keys()][0] ?? "");
  const words = measures.get(metric) ?? metric;
  const strip = useMemo(() => stripOf(rows, scenarios, metric), [rows, scenarios, metric]);
  const rate = rateUnitOf(summary);
  if (metric === "" || strip.rows.length === 0) return <Repeats rows={rows} units={units} />;
  const isRepeated = strip.rows.some(({ count }) => count > 2);
  return (
    <>
      <label className="inline-field">
        <span>Measure</span>
        <select value={metric} onChange={(event) => setPicked(event.target.value)}>
          {[...measures].map(([name, each]) => (
            <option key={name} value={name}>
              {each}
            </option>
          ))}
        </select>
      </label>
      <StripFigure strip={strip} words={words} units={units} rate={rate} />
      {isRepeated ? (
        <NarrowingFigure
          client={client}
          rid={rid}
          metric={metric}
          words={words}
          units={units}
          rate={rate}
          needed={dependsOnStep(summary) ? "" : neededText(findings, metric, scenarios.length > 1)}
        />
      ) : null}
      <Repeats rows={rows} units={units} />
    </>
  );
}

type Rate = ReturnType<typeof rateUnitOf>;

function StripFigure({
  strip,
  words,
  units,
  rate,
}: {
  strip: Strip;
  words: string;
  units: Units;
  rate: Rate;
}) {
  const light = useRowLight();
  const draw = useMemo(() => stripOption(strip, units, rate), [strip, units, rate]);
  const title = `Each repeat run: ${words}`;
  const numbers = useMemo(
    () =>
      [
        ...new Set(strip.rows.flatMap(({ runs }) => runs.map(({ replication }) => replication))),
      ].sort((one, other) => one - other),
    [strip],
  );
  const values = strip.rows.map(
    ({ runs }) => new Map(runs.map(({ replication, value }) => [replication, value])),
  );
  const isThinned = strip.rows.some(({ runs, count }) => runs.length < count);
  return (
    <figure className="result-chart">
      <figcaption className="subheading">{title}</figcaption>
      <Chart
        draw={draw}
        label={`${title}. Show as table gives the numbers.`}
        light={light}
        height={`${strip.rows.length * 3.5 + 2}rem`}
      />
      <p className="chart-caption">
        Each dot is one repeat run{isThinned ? `; at most ${MOST_DOTS} are drawn` : ""}. Under them,
        the average and its likely range: more repeat runs narrow the range, not the spread of the
        dots.
      </p>
      <ShowAsTable label={title}>
        <table className="data-table">
          <caption className="visually-hidden">{title}</caption>
          <thead>
            <tr>
              <th scope="col">Repeat run</th>
              {strip.rows.map(({ scenario }) => (
                <th key={scenario} scope="col" className="mono">
                  {scenario}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {numbers.map((number) => (
              <tr key={number}>
                <th scope="row">{counted(number + 1)}</th>
                {strip.rows.map(({ scenario }, at) => {
                  const value = values[at]?.get(number);
                  return (
                    <td key={scenario}>
                      {value === undefined
                        ? "—"
                        : value === null
                          ? UNDEFINED
                          : units.value(strip.metric, value, strip.unit)}
                    </td>
                  );
                })}
              </tr>
            ))}
            <tr>
              <th scope="row">Average</th>
              {strip.rows.map(({ scenario, estimate }) => (
                <td key={scenario}>
                  {estimate === null ? UNDEFINED : estimateText(strip.metric, estimate, units)}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </ShowAsTable>
    </figure>
  );
}

/** How the likely range narrows, read apart for the measure picked. */
function NarrowingFigure({
  client,
  rid,
  metric,
  words,
  units,
  rate,
  needed,
}: {
  client: ApiClient;
  rid: string;
  metric: string;
  words: string;
  units: Units;
  rate: Rate;
  needed: string;
}) {
  const [read, setRead] = useState<Record<string, ApiResult<TableRow[]>>>({});
  const found = read[metric];
  const isFirst = Object.keys(read).length === 0;
  useEffect(() => {
    if (found !== undefined) return;
    let open = true;
    const ask = async () => {
      const result = await client.getTable(rid, "convergence", { metric, points: LINE_POINTS });
      if (open) setRead((before) => ({ ...before, [metric]: result }));
    };
    const timer = isFirst ? undefined : window.setTimeout(ask, SETTLED_MS);
    if (isFirst) void ask();
    return () => {
      open = false;
      window.clearTimeout(timer);
    };
  }, [client, rid, metric, found, isFirst]);
  const data = useMemo(
    () => (found?.kind === "ok" ? narrowingOf(found.data, metric) : null),
    [found, metric],
  );
  if (data !== null && !narrows(data)) return null;
  const title = `How the likely range narrows: ${words}`;
  return (
    <figure className="result-chart">
      <figcaption className="subheading">{title}</figcaption>
      {data !== null ? (
        <Narrowed data={data} title={title} units={units} rate={rate} needed={needed} />
      ) : found === undefined ? (
        <Waiting key={metric} why="A run with many repeats takes a few seconds.">
          Working out the ranges…
        </Waiting>
      ) : (
        <>
          <ServiceProblem result={found} />
          <button
            type="button"
            className="secondary"
            onClick={() => setRead(({ [metric]: _, ...rest }) => rest)}
          >
            Read the ranges again
          </button>
        </>
      )}
    </figure>
  );
}

function Narrowed({
  data,
  title,
  units,
  rate,
  needed,
}: {
  data: Narrowing;
  title: string;
  units: Units;
  rate: Rate;
  needed: string;
}) {
  const light = useRowLight();
  const draw = useMemo(() => narrowingOption(data, units, rate), [data, units, rate]);
  return (
    <>
      <Chart draw={draw} label={`${title}. Show as table gives the numbers.`} light={light} />
      <p className="chart-caption">
        The likely range (±) that the run would have had after its first repeat runs; the last is
        the key number's.{clippedText(data)}
        {needed}
      </p>
      <ShowAsTable label={title}>
        <table className="data-table">
          <caption className="visually-hidden">{title}</caption>
          <thead>
            <tr>
              <th scope="col">Repeat runs</th>
              {data.lines.map(({ scenario }) => (
                <th key={scenario} scope="col" className="mono">
                  {scenario}
                </th>
              ))}
            </tr>
          </thead>
          <tbody {...light.body}>
            {data.counts.map((count, row) => (
              <tr key={count} data-row={row}>
                <th scope="row">{counted(count)}</th>
                {data.lines.map(({ scenario, estimates }) => {
                  const estimate = estimates.get(count);
                  return (
                    <td key={scenario}>
                      {estimate === undefined ? "—" : estimateText(data.metric, estimate, units)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </ShowAsTable>
    </>
  );
}

/** How many repeat runs the "Not enough runs" finding asks for, where it names this measure: a
 * number for all that it names, so it says so where there are others. */
export function neededText(
  findings: readonly Finding[],
  metric: string,
  hasOptions: boolean,
): string {
  let isForMore = false;
  const wanted = findings.flatMap(({ rule, scenario, evidence }) => {
    const required = evidence.n_required;
    if (rule !== "not_enough_runs" || typeof required !== "number" || !(metric in evidence)) {
      return [];
    }
    isForMore ||= Object.keys(evidence).length > 2;
    return [`about ${plural(required, "repeat run")}${hasOptions ? ` for ${scenario}` : ""}`];
  });
  if (wanted.length === 0) return "";
  const what = isForMore ? " of every measure that needs more" : "";
  return ` To be sure enough${what} takes ${wanted.join(", ")} (see What to watch out for).`;
}
