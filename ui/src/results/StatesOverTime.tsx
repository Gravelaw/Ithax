/**
 * What a model that runs in steps is about: its stocks, or how many are in each state, on one
 * chart, the first of its results (spec 3 "The answer first"; issue 595).
 */
import { useEffect, useMemo, useRef, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { Summary, TableRow } from "../api/types";
import { Chart } from "../charts/Chart";
import { useRowLight } from "../charts/RowLight";
import { Waiting } from "../components/Waiting";
import { overTimeOption } from "./charts";
import { OverTimeTable, Refused } from "./OverTimeValues";
import {
  linePoints,
  MOST_STATES,
  mayHaveStates,
  readStates,
  type State,
  statesCaption,
  statesOf,
  statesOverTime,
  statesTitle,
} from "./states";
import { scenariosOf } from "./summary";

interface Props {
  client: ApiClient;
  rid: string;
  summary: Summary;
  replications: readonly TableRow[] | null;
  /** Whether `replications` were read, or refused: they tell how many points to ask for. */
  isReady: boolean;
}

/** Which the states are is in the model that ran, which is read first. */
export function StatesOverTime(props: Props) {
  const { client, rid, summary } = props;
  const isAsked = useMemo(() => mayHaveStates(summary), [summary]);
  const [ran, setRan] = useState<Awaited<ReturnType<ApiClient["getRunModel"]>> | null>(null);
  const [isAgain, setAgain] = useState(false);
  const place = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!isAsked || ran !== null) return;
    let open = true;
    void client.getRunModel(rid).then((result) => {
      if (open) setRan(result);
    });
    return () => {
      open = false;
    };
  }, [client, rid, isAsked, ran]);
  const states = useMemo(() => (ran?.kind === "ok" ? statesOf(ran.data.model) : []), [ran]);
  const isRefused = ran !== null && ran.kind !== "ok";
  if (states.length === 0 && !isRefused && !isAgain) return null;
  const onAgain = () => {
    // The button goes away as it is pressed; the place around it stays.
    place.current?.focus();
    setAgain(true);
    setRan(null);
  };
  return (
    <div ref={place} tabIndex={-1}>
      {isRefused ? <Refused result={ran} onAgain={onAgain} what="the values on one chart" /> : null}
      {isAgain && ran === null ? (
        <Waiting why="A large model takes a moment.">Reading the model that ran…</Waiting>
      ) : null}
      {states.length > 0 ? <States {...props} all={states} /> : null}
    </div>
  );
}

function States({
  client,
  rid,
  summary,
  replications,
  isReady,
  all,
}: Props & { all: readonly State[] }) {
  const drawn = useMemo(() => all.slice(0, MOST_STATES), [all]);
  const options = useMemo(() => scenariosOf(summary).map(({ id }) => id), [summary]);
  const [picked, setPicked] = useState("");
  const option = options.includes(picked) ? picked : (options[0] ?? "");
  const [read, setRead] = useState<ApiResult<TableRow[]> | null>(null);
  const points = useMemo(
    () => linePoints(summary, replications, drawn.length),
    [summary, replications, drawn.length],
  );
  useEffect(() => {
    if (!isReady || read !== null) return;
    let open = true;
    void readStates(client, rid, drawn, points, () => open).then((result) => {
      if (open) setRead(result);
    });
    return () => {
      open = false;
    };
  }, [client, rid, drawn, points, isReady, read]);
  const light = useRowLight();
  const figure = useRef<HTMLElement>(null);
  const rows = read?.kind === "ok" ? read.data : null;
  const data = useMemo(() => statesOverTime(rows ?? [], drawn, option), [rows, drawn, option]);
  const draw = useMemo(() => overTimeOption(data), [data]);
  const name = statesTitle(drawn);
  const title = `${name}${options.length > 1 ? `, option ${option}` : ""}`;
  const onAgain = () => {
    // The button goes away as it is pressed; the figure around it stays.
    figure.current?.focus();
    setRead(null);
  };
  return (
    <figure className="result-chart" ref={figure} tabIndex={-1} aria-label={name}>
      <figcaption className="subheading">{name}</figcaption>
      {options.length > 1 ? (
        <label className="inline-field">
          <span>Option</span>
          <select value={option} onChange={(event) => setPicked(event.target.value)}>
            {options.map((id) => (
              <option key={id}>{id}</option>
            ))}
          </select>
        </label>
      ) : null}
      {read !== null && read.kind !== "ok" ? (
        <Refused result={read} onAgain={onAgain} what={name} />
      ) : rows === null ? (
        <Waiting why="A long run records many values.">Reading the values over time…</Waiting>
      ) : data.lines.length === 0 ? (
        <p>This option has no recorded values.</p>
      ) : (
        <>
          <Chart draw={draw} label={`${title}. Show as table gives the numbers.`} light={light} />
          <p className="chart-caption">{statesCaption(data, points, all)}</p>
        </>
      )}
      <OverTimeTable title={title} data={data} light={light} isReady={rows !== null} />
    </figure>
  );
}
