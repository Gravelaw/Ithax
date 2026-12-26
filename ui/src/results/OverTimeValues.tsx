/**
 * A run's values over time, averaged over its repeat runs (Results; spec 3 "Screens" 6).
 */
import { type RefObject, useEffect, useMemo, useRef, useState } from "react";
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
/** How long a choice rests before its values are read, as the arrow keys pass many. */
const SETTLED_MS = 200;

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
  isReady,
}: {
  client: ApiClient;
  rid: string;
  replications: readonly TableRow[] | null;
  /** Whether `replications` were read, or refused: they tell which values to ask for. */
  isReady: boolean;
}) {
  const [names, setNames] = useState<ApiResult<TableRow[]> | null>(null);
  const [picked, setPicked] = useState("");
  const [read, setRead] = useState<Record<string, TableRow[]>>({});
  const [refused, setRefused] = useState<ApiResult<TableRow[]> | null>(null);
  const metrics = useMemo(() => timeseriesMetrics(dataOf(names) ?? []), [names]);
  const metric = metrics.includes(picked) ? picked : (metrics[0] ?? "");
  const points = useMemo(() => linePoints(replications), [replications]);
  const missing = metric !== "" && read[metric] === undefined && refused === null;

  useEffect(() => {
    if (names !== null || !isReady) return;
    let open = true;
    void client.getTable(rid, "timeseries", namesPart(replications)).then((result) => {
      if (open) setNames(result);
    });
    return () => {
      open = false;
    };
  }, [client, rid, replications, names, isReady]);
  useEffect(() => {
    if (!missing) return;
    let open = true;
    const ask = async () => {
      // One more than is shown tells a run of just that many times from a longer one.
      const result = await client.getTable(rid, "timeseries", { metric, points: points + 1 });
      if (!open) return;
      if (result.kind === "ok") setRead((before) => ({ ...before, [metric]: result.data }));
      else setRefused(result);
    };
    const timer = picked === "" ? undefined : window.setTimeout(ask, SETTLED_MS);
    if (picked === "") void ask();
    return () => {
      open = false;
      window.clearTimeout(timer);
    };
  }, [client, rid, metric, points, missing, picked]);

  // The button that asks again goes away, so the list of values takes its focus, and a button
  // that comes back in the list's place takes it again.
  const list = useRef<HTMLSelectElement>(null);
  const again = useRef<HTMLButtonElement>(null);
  const isAsked = useRef(false);
  const isRefused = names !== null && names.kind !== "ok";
  // biome-ignore lint/correctness/useExhaustiveDependencies: each is a time that one goes away
  useEffect(() => {
    if (!isAsked.current || document.activeElement !== document.body) return;
    (list.current ?? again.current)?.focus();
  }, [isRefused, refused]);

  if (names !== null && names.kind !== "ok") {
    const onAgain = () => {
      isAsked.current = true;
      setNames(null);
    };
    return <Refused result={names} onAgain={onAgain} again={again} />;
  }
  if (names !== null && metrics.length === 0) return null;
  return (
    <OverTimeChart
      metrics={metrics}
      metric={metric}
      onPick={(name) => {
        setPicked(name);
        setRefused(null);
      }}
      rows={read[metric] ?? null}
      refused={refused}
      onAgain={() => {
        isAsked.current = true;
        setRefused(null);
      }}
      list={list}
      points={points}
    />
  );
}

function dataOf(result: ApiResult<TableRow[]> | null): TableRow[] | null {
  return result?.kind === "ok" ? result.data : null;
}

/** Why nothing was read, which may pass, as when other files are being read. */
function Refused({
  result,
  onAgain,
  again,
}: {
  result: ApiResult<TableRow[]>;
  onAgain: () => void;
  again?: RefObject<HTMLButtonElement | null>;
}) {
  return (
    <>
      <ServiceProblem result={result} />
      <button ref={again} type="button" className="secondary" onClick={onAgain}>
        Read the values again
      </button>
    </>
  );
}

function OverTimeChart({
  metrics,
  metric,
  onPick,
  rows,
  refused,
  onAgain,
  points,
  list,
}: {
  metrics: readonly string[];
  metric: string;
  onPick: (metric: string) => void;
  rows: TableRow[] | null;
  refused: ApiResult<TableRow[]> | null;
  onAgain: () => void;
  points: number;
  list: RefObject<HTMLSelectElement | null>;
}) {
  const light = useRowLight();
  const data = useMemo(() => overTime(rows ?? [], metric), [rows, metric]);
  const draw = useMemo(() => overTimeOption(data), [data]);
  const title = `Over time: ${metricWords(metric)}, average of the repeat runs`;
  return (
    <figure className="result-chart">
      <figcaption className="subheading">Over time, average of the repeat runs</figcaption>
      <label className="inline-field">
        <span>Value</span>
        <select ref={list} value={metric} onChange={(event) => onPick(event.target.value)}>
          {metrics.map((name) => (
            <option key={name} value={name}>
              {metricWords(name)}
            </option>
          ))}
        </select>
      </label>
      {rows !== null ? (
        <>
          <Chart draw={draw} label={`${title}. Show as table gives the numbers.`} light={light} />
          <p className="chart-caption">
            {data.times.length <= points
              ? "The value at each recorded time"
              : `The value at ${counted(data.times.length)} of the recorded times, evenly spread`}
            , averaged over the repeat runs; the settling-in time is included.
          </p>
        </>
      ) : refused !== null ? (
        <Refused result={refused} onAgain={onAgain} />
      ) : (
        <Waiting key={metric} why="A long run records many values.">
          Reading the values over time…
        </Waiting>
      )}
      <ShowAsTable label={title} isReady={rows !== null}>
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
                  return <td key={line.scenario}>{value === null ? "—" : figures(value, 4)}</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </ShowAsTable>
    </figure>
  );
}
