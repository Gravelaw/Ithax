/**
 * Another run beside the one shown (spec 3 "Results", Compare with another run; issue 800): the
 * other run is picked from this project's or another's, two plans or two simulations.
 */
import { useEffect, useMemo, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { Project, Run, SummaryBody } from "../api/types";
import { counted, plural } from "../components/counts";
import { IssueList, ServiceProblem } from "../components/ServiceProblem";
import { Waiting } from "../components/Waiting";
import { hasResults } from "../monitor/RunMonitor";
import { runNames, sizeText } from "../monitor/runNames";
import { planNumber, quantity, UNDEFINED } from "./display";
import { Value } from "./KeyNumbers";
import { type PagedColumn, PagedTable } from "./PagedTable";
import { KEY_MEASURES } from "./report";
import {
  type ChangedDecision,
  changeOf,
  measurePairs,
  type PlanPair,
  planPair,
  type Results,
} from "./runPair";
import { isPlan, noiseOf, type Scenario, scenariosOf, warningsOf } from "./summary";

/** How many measures are shown before the user chooses. */
const FIRST_MEASURES = 8;

/** The names of the two runs over the columns. */
type Names = readonly [string, string];

/** Whether a run of the list can stand beside one that is a plan, or one that is not. */
export function comparable(run: Run, plan: boolean): boolean {
  return hasResults(run) && !run.chain && (run.experiment_id === null) === plan;
}

export function CompareRuns({
  client,
  project,
  run,
  body,
  onClose,
}: {
  client: ApiClient;
  project: Project;
  run: Run;
  body: SummaryBody;
  onClose: () => void;
}) {
  const [projects, setProjects] = useState<Project[]>([project]);
  const [pid, setPid] = useState(project.id);
  const [listed, setListed] = useState<{ pid: string; result: ApiResult<Run[]> } | null>(null);
  const [rid, setRid] = useState("");
  const [other, setOther] = useState<{ rid: string; result: ApiResult<SummaryBody> } | null>(null);
  const plan = isPlan(body.summary);

  useEffect(() => {
    let open = true;
    void client.listProjects().then((result) => {
      if (open && result.kind === "ok") setProjects(result.data.filter((each) => each.available));
    });
    return () => {
      open = false;
    };
  }, [client]);
  useEffect(() => {
    let open = true;
    void client.listRuns(pid).then((result) => {
      if (open) setListed({ pid, result });
    });
    return () => {
      open = false;
    };
  }, [client, pid]);
  useEffect(() => {
    if (rid === "") return;
    let open = true;
    void client.getSummary(rid).then((result) => {
      if (open) setOther({ rid, result });
    });
    return () => {
      open = false;
    };
  }, [client, rid]);

  const runs = listed?.pid === pid && listed.result.kind === "ok" ? listed.result.data : null;
  const names = useMemo(() => runNames(runs ?? []), [runs]);
  const offered = useMemo(
    () =>
      (runs ?? []).filter((each) => each.run_id !== run.run_id && comparable(each, plan)).reverse(),
    [runs, run.run_id, plan],
  );
  const picked = offered.find(({ run_id }) => run_id === rid);
  const isRead = picked !== undefined && other?.rid === rid;
  const nameOf = (each: Run) => names.get(each.run_id) ?? each.run_id;
  const where = projects.find(({ id }) => id === pid);
  return (
    <section className="compare-runs" aria-labelledby="compare-heading">
      <div className="results-top">
        <h2 className="heading" id="compare-heading">
          Compare with another run
        </h2>
        <button type="button" className="link" onClick={onClose}>
          Close the comparison
        </button>
      </div>
      <div className="button-row">
        <label className="inline-field">
          <span>Project</span>
          <select
            value={pid}
            onChange={(event) => {
              setPid(event.target.value);
              setRid("");
            }}
          >
            {projects.map(({ id, name }) => (
              <option key={id} value={id}>
                {name ?? id}
              </option>
            ))}
          </select>
        </label>
        <label className="inline-field">
          <span>Other run</span>
          <select
            value={picked === undefined ? "" : rid}
            onChange={(event) => setRid(event.target.value)}
          >
            <option value="">Pick a run</option>
            {offered.map((each) => (
              <option key={each.run_id} value={each.run_id}>
                {[nameOf(each), each.experiment_id, sizeText(each)].filter(Boolean).join(" · ")}
              </option>
            ))}
          </select>
        </label>
      </div>
      {listed?.pid === pid ? <ServiceProblem result={listed.result} /> : null}
      {runs !== null && offered.length === 0 ? (
        <p>
          This project has no other finished run of {plan ? "a plan" : "a simulation"}. Change the
          model or its settings and run it again, or pick another project.
        </p>
      ) : null}
      {picked === undefined ? null : !isRead ? (
        <Waiting why="A plan with many decisions takes a few seconds.">Reading the run…</Waiting>
      ) : other.result.kind !== "ok" ? (
        <ServiceProblem result={other.result} />
      ) : (
        <Pair
          key={rid}
          shown={body}
          other={other.result.data}
          names={[
            "This run",
            pid === project.id ? nameOf(picked) : `${where?.name ?? pid}, ${nameOf(picked)}`,
          ]}
        />
      )}
    </section>
  );
}

function Pair({ shown, other, names }: { shown: Results; other: Results; names: Names }) {
  const plan = isPlan(shown.summary);
  if (plan !== isPlan(other.summary)) {
    return <p>One of the runs is a plan and the other a simulation, so they share no measure.</p>;
  }
  const warnings = warningsOf(other.summary);
  return (
    <>
      {warnings.length > 0 ? (
        <section className="problem caution" aria-label="Warnings of the other run">
          <p>Of {names[1]}:</p>
          <IssueList issues={warnings} />
        </section>
      ) : null}
      {plan ? (
        <Plans pair={planPair(shown, other)} names={names} />
      ) : (
        <Measures shown={shown} other={other} names={names} />
      )}
    </>
  );
}

/** "+968.571", or "the same". */
function changeText(change: number | null, noise: number): string {
  if (change === null) return UNDEFINED;
  if (Math.abs(change) <= noise) return "the same";
  return `${change > 0 ? "+" : ""}${planNumber(change)}`;
}

const decisionText = (value: number | null, noise: number) =>
  value === null ? "not in this plan" : planNumber(value, noise);

function decisionColumns(names: Names, noise: number): PagedColumn<ChangedDecision>[] {
  const change = (row: ChangedDecision) => changeOf(row);
  return [
    {
      heading: names[0],
      value: (row) => row.before,
      text: (row) => decisionText(row.before, noise),
    },
    { heading: names[1], value: (row) => row.after, text: (row) => decisionText(row.after, noise) },
    { heading: "Difference", value: change, text: (row) => changeText(change(row), noise) },
  ];
}

function Plans({ pair, names }: { pair: PlanPair; names: Names }) {
  const { first, second, goals, changed, same, noise } = pair;
  const columns = useMemo(() => decisionColumns(names, noise), [names, noise]);
  const goalText = ({ objective }: typeof first, floor: number) =>
    objective === null ? UNDEFINED : planNumber(objective, floor);
  const floors = [noiseOf(first).goal, noiseOf(second).goal] as const;
  const canSubtract =
    pair.sameGoal !== false && first.objective !== null && second.objective !== null;
  const change = canSubtract ? (second.objective ?? 0) - (first.objective ?? 0) : null;
  return (
    <>
      <div className="table-wrap">
        <table className="data-table key-numbers">
          <caption className="visually-hidden">The goal of the two plans</caption>
          <Heads first="Goal" names={names} />
          <tbody>
            <tr>
              <th scope="row">{(pair.sameGoal && goals[0]) || "What the plan reaches"}</th>
              <td>{goalText(first, floors[0])}</td>
              <td>{goalText(second, floors[1])}</td>
              <td>{changeText(change, Math.max(...floors))}</td>
            </tr>
            <tr>
              <th scope="row">Status</th>
              <td>{first.status}</td>
              <td>{second.status}</td>
              <td />
            </tr>
          </tbody>
        </table>
      </div>
      {pair.sameGoal === false ? (
        <p>
          The two plans have different goals, so their values cannot be set against each other. This
          run: {goals[0]}. The other: {goals[1]}.
        </p>
      ) : null}
      <p>
        {changed.length === 0
          ? "No decision differs."
          : `${plural(changed.length, "decision")} ${changed.length === 1 ? "differs" : "differ"}${same === 0 ? "" : `, and ${counted(same)} ${same === 1 ? "is" : "are"} the same`}.`}
      </p>
      {changed.length > 0 ? (
        <PagedTable
          caption="The decisions that differ, the largest change first"
          noun="decision"
          rows={changed}
          columns={columns}
        />
      ) : null}
    </>
  );
}

function Heads({ first, names }: { first: string; names: Names }) {
  return (
    <thead>
      <tr>
        <th scope="col">{first}</th>
        {names.map((name) => (
          <th scope="col" key={name}>
            {name}
          </th>
        ))}
        <th scope="col">Difference: the other from this run</th>
      </tr>
    </thead>
  );
}

/** The measures shown until the user chooses: every wait, then the times in the system and the
 * others a headline can be about, then the rest, up to `FIRST_MEASURES`. */
export function firstMeasures(metrics: readonly string[]): string[] {
  const place = (metric: string) => {
    const at = KEY_MEASURES.findIndex((end) => metric.endsWith(end));
    return at < 0 ? KEY_MEASURES.length : at;
  };
  return [...metrics].sort((a, b) => place(a) - place(b)).slice(0, FIRST_MEASURES);
}

/** How the runs were set up, where they are not alike. */
export function setupText({ summary: one }: Results, { summary: two }: Results): string | null {
  const time = (value: unknown) => (typeof value === "number" ? quantity(value, "s") : UNDEFINED);
  const parts = [
    ["length", "run length", time],
    ["warmup", "settling-in time", time],
    ["confidence", "confidence level", String],
  ] as const;
  const unlike = parts.flatMap(([key, words, text]) =>
    one[key] === two[key] ? [] : [`${words} (${text(one[key])} and ${text(two[key])})`],
  );
  return unlike.length === 0 ? null : `The runs differ in their ${unlike.join(", ")}.`;
}

function Measures({ shown, other, names }: { shown: Results; other: Results; names: Names }) {
  const sides = [shown, other].map(({ summary }) => scenariosOf(summary));
  const [first = [], second = []] = sides;
  const [one, setOne] = useState(first[0]?.id ?? "");
  const [two, setTwo] = useState(second[0]?.id ?? "");
  const [before, after] = [first.find(({ id }) => id === one), second.find(({ id }) => id === two)];
  const rows = useMemo(
    () =>
      before === undefined || after === undefined
        ? []
        : measurePairs([shown.summary, before], [other.summary, after]),
    [shown, other, before, after],
  );
  const [chosen, setChosen] = useState<ReadonlySet<string>>(
    () => new Set(firstMeasures(rows.map(({ metric }) => metric))),
  );
  const setup = setupText(shown, other);
  const listed = rows.filter(({ metric }) => chosen.has(metric));
  const choose = (metric: string, isOn: boolean) => {
    const next = new Set(chosen);
    if (isOn) next.add(metric);
    else next.delete(metric);
    setChosen(next);
  };
  return (
    <>
      <div className="button-row">
        <OptionOf options={first} label="Option of this run" value={one} onChange={setOne} />
        <OptionOf options={second} label="Option of the other" value={two} onChange={setTwo} />
      </div>
      {setup === null ? null : <p className="notice">{setup}</p>}
      <details>
        <summary>
          Choose the measures ({counted(listed.length)} of {counted(rows.length)} shown)
        </summary>
        <fieldset className="measure-choice">
          <legend className="visually-hidden">Measures to compare</legend>
          {rows.map(({ metric, words }) => (
            <label key={metric}>
              <input
                type="checkbox"
                checked={chosen.has(metric)}
                onChange={(event) => choose(metric, event.target.checked)}
              />
              {words}
            </label>
          ))}
        </fieldset>
      </details>
      <div className="table-wrap">
        <table className="data-table key-numbers">
          <caption className="visually-hidden">The chosen measures of the two runs</caption>
          <Heads first="Measure" names={names} />
          <tbody>
            {listed.map((row) => (
              <tr key={row.metric}>
                <th scope="row" title={row.metric}>
                  {row.words}
                </th>
                <Value cell={row.first} />
                <Value cell={row.second} />
                <Value cell={row.difference} />
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="chart-caption">
        These are two runs, not two options of one. Likely ranges that are apart tell a difference
        that chance alone would hardly give; where they overlap it cannot be told. Two options of
        one experiment share their chance events, so they tell smaller differences apart.
      </p>
    </>
  );
}

function OptionOf({
  options,
  label,
  value,
  onChange,
}: {
  options: readonly Scenario[];
  label: string;
  value: string;
  onChange: (option: string) => void;
}) {
  if (options.length < 2) return null;
  return (
    <label className="inline-field">
      <span>{label}</span>
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        {options.map(({ id }) => (
          <option key={id}>{id}</option>
        ))}
      </select>
    </label>
  );
}
