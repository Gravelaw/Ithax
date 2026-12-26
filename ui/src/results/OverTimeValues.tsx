/**
 * A run's values over time, averaged over its repeat runs (Results; spec 3 "Screens" 6).
 */
import { useEffect, useMemo, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { TablePart, TableRow } from "../api/types";
import { Chart } from "../charts/Chart";
import { useRowLight } from "../charts/RowLight";
import { counted } from "../components/counts";
import { ServiceProblem } from "../components/ServiceProblem";
import { Waiting } from "../components/Waiting";
import { overTime, overTimeOption, timeseriesMetrics } from "./charts";
import { figures, metricWords } from "./display";
import { ShowAsTable } from "./ShowAsTable";

/** The most points of a line, and the most rows asked for at once. */
const LINE_POINTS = 400;
const LINE_ROWS = 1_000_000;

/** The part of `timeseries` that has every metric's name: a row of each in one repeat run. */
function namesPart(replications: readonly TableRow[] | null): TablePart {
  const first = replications?.[0]?.replication;
  return typeof first === "number" ? { points: 1, replication: first } : { points: 1 };
}

/** How many points of each repeat run's line are asked for: fewer when there are many runs. */
export function linePoints(replications: readonly TableRow[] | null): number {
  const runs = new Set(replications?.map((row) => `${row.replication} ${row.scenario}`));
  return Math.max(2, Math.min(LINE_POINTS, Math.floor(LINE_ROWS / Math.max(1, runs.size))));
}

/**
 * The values over time, read apart from the rest of the screen (issue 606): first their names,
 * then the rows of the one that is shown, so that a long run's table is never read whole.
 */
export function OverTimeValues({
  client,
  rid,
  replications,
}: {
  client: ApiClient;
  rid: string;
  replications: readonly TableRow[] | null;
}) {
  const [names, setNames] = useState<ApiResult<TableRow[]> | null>(null);
  const [picked, setPicked] = useState("");
  const [read, setRead] = useState<Record<string, ApiResult<TableRow[]>>>({});
  const metrics = useMemo(() => timeseriesMetrics(dataOf(names) ?? []), [names]);
  const metric = metrics.includes(picked) ? picked : (metrics[0] ?? "");
  const points = useMemo(() => linePoints(replications), [replications]);
  const missing = metric !== "" && read[metric] === undefined;

  useEffect(() => {
    let open = true;
    void client.getTable(rid, "timeseries", namesPart(replications)).then((result) => {
      if (open) setNames(result);
    });
    return () => {
      open = false;
    };
  }, [client, rid, replications]);
  useEffect(() => {
    if (!missing) return;
    let open = true;
    void client.getTable(rid, "timeseries", { metric, points }).then((result) => {
      if (open) setRead((before) => ({ ...before, [metric]: result }));
    });
    return () => {
      open = false;
    };
  }, [client, rid, metric, points, missing]);

  if (names !== null && names.kind !== "ok") return <ServiceProblem result={names} />;
  if (names !== null && metrics.length === 0) return null;
  return (
    <OverTimeChart
      metrics={metrics}
      metric={metric}
      onPick={setPicked}
      result={read[metric] ?? null}
      points={points}
    />
  );
}

function dataOf(result: ApiResult<TableRow[]> | null): TableRow[] | null {
  return result?.kind === "ok" ? result.data : null;
}

function OverTimeChart({
  metrics,
  metric,
  onPick,
  result,
  points,
}: {
  metrics: readonly string[];
  metric: string;
  onPick: (metric: string) => void;
  result: ApiResult<TableRow[]> | null;
  points: number;
}) {
  const light = useRowLight();
  const rows = dataOf(result);
  const data = useMemo(() => overTime(rows ?? [], metric), [rows, metric]);
  const draw = useMemo(() => overTimeOption(data), [data]);
  const title = `Over time: ${metricWords(metric)}, average of the repeat runs`;
  return (
    <figure className="result-chart">
      <figcaption className="subheading">Over time, average of the repeat runs</figcaption>
      <label className="inline-field">
        <span>Value</span>
        <select value={metric} onChange={(event) => onPick(event.target.value)}>
          {metrics.map((name) => (
            <option key={name} value={name}>
              {metricWords(name)}
            </option>
          ))}
        </select>
      </label>
      {rows === null ? (
        result === null ? (
          <Waiting why="A long run records many values.">Reading the values over time…</Waiting>
        ) : (
          <ServiceProblem result={result} />
        )
      ) : (
        <>
          <Chart draw={draw} label={`${title}. Show as table gives the numbers.`} light={light} />
          <p className="chart-caption">
            {data.times.length < points
              ? "The value at each recorded time"
              : `The value at ${counted(data.times.length)} of the recorded times, evenly spread`}
            , averaged over the repeat runs; the settling-in time is included.
          </p>
          <ShowAsTable label={title}>
            <table className="data-table">
              <caption className="visually-hidden">{title}</caption>
              <thead>
                <tr>
                  <th scope="col">Time ({data.timeSymbol})</th>
                  {data.lines.map((line) => (
                    <th key={line.scenario} scope="col" className="mono">
                      {line.scenario}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody {...light.body}>
                {data.times.map((time, index) => (
                  <tr key={time} data-row={index}>
                    <th scope="row">{figures(time, 4)}</th>
                    {data.lines.map((line) => {
                      const value = line.values[index] ?? null;
                      return (
                        <td key={line.scenario}>{value === null ? "—" : figures(value, 4)}</td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </ShowAsTable>
        </>
      )}
    </figure>
  );
}
