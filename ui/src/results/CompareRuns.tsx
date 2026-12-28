/**
 * Another run beside the one shown (spec 3 "Results", Compare with another run; issue 800): the
 * other run is picked from this project's or another's, two plans or two simulations.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { Project, Run, Summary, SummaryBody } from "../api/types";
import type { Route } from "../app/router";
import { counted, plural } from "../components/counts";
import { IssueList, ServiceProblem } from "../components/ServiceProblem";
import { TableBox } from "../components/TableBox";
import { Waiting } from "../components/Waiting";
import { hasResults } from "../monitor/RunMonitor";
import { runNames, sizeText } from "../monitor/runNames";
import { confidenceText, planNumber, quantity, UNDEFINED } from "./display";
import { Value } from "./KeyNumbers";
import { unlikeBuildsText } from "./madeBy";
import { type PagedColumn, PagedTable } from "./PagedTable";
import { findingText, KEY_MEASURES } from "./report";
import {
  type ChangedDecision,
  changeOf,
  isRounding,
  measurePairs,
  type PlanPair,
  planPair,
  type Results,
} from "./runPair";
import {
  answerOf,
  isPlan,
  isSimulation,
  kindOf,
  noiseOf,
  partialText,
  type Scenario,
  scenariosOf,
  solutionOf,
  warningsOf,
} from "./summary";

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
  onGo,
  onClose,
}: {
  client: ApiClient;
  project: Project;
  run: Run;
  body: SummaryBody;
  onGo: (route: Route) => void;
  onClose: () => void;
}) {
  const [read, setRead] = useState<ApiResult<Project[]> | null>(null);
  const [pid, setPid] = useState(project.id);
  const [listed, setListed] = useState<{ pid: string; result: ApiResult<Run[]> } | null>(null);
  const [rid, setRid] = useState("");
  const [other, setOther] = useState<{ rid: string; result: ApiResult<SummaryBody> } | null>(null);
  const plan = !isSimulation(body.summary);
  const title = useRef<HTMLHeadingElement>(null);
  const projects = useMemo(
    () => (read?.kind === "ok" ? read.data.filter((each) => each.available) : [project]),
    [read, project],
  );

  // The button that opened it is gone, so the keyboard goes on from here.
  useEffect(() => title.current?.focus(), []);
  useEffect(() => {
    let open = true;
    void client.listProjects().then((result) => {
      if (open) setRead(result);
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
        <h2 className="heading" id="compare-heading" tabIndex={-1} ref={title}>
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
                {[nameOf(each), each.experiment_id, sizeText(each), each.partial && "stopped early"]
                  .filter(Boolean)
                  .join(" · ")}
              </option>
            ))}
          </select>
        </label>
      </div>
      {read !== null ? <ServiceProblem result={read} /> : null}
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
          onOther={() => onGo({ screen: "results", projectId: pid, runId: rid })}
        />
      )}
    </section>
  );
}

function Pair({
  shown,
  other,
  names,
  onOther,
}: {
  shown: SummaryBody;
  other: SummaryBody;
  names: Names;
  onOther: () => void;
}) {
  const plan = isPlan(shown.summary);
  const isAnswer = [shown, other].map(({ summary }) => kindOf(summary) === "answer");
  if (isAnswer[0] !== isAnswer[1]) {
    return <p>The runs are of different kinds of model, so they share no measure.</p>;
  }
  if (!isAnswer[0] && plan !== isPlan(other.summary)) {
    return <p>One of the runs is a plan and the other a simulation, so they share no measure.</p>;
  }
  const warnings = warningsOf(other.summary);
  const stopped = partialText(other.summary);
  const builds = unlikeBuildsText(shown, other);
  // What Results says as a finding, and not as a warning.
  const growing = other.findings.filter(({ rule }) => rule === "unstable");
  const hasOptions = scenariosOf(other.summary).length > 1;
  return (
    <>
      {builds === null ? null : (
        <div className="notice">
          <p>{builds}</p>
          {other.made_by?.this_build === false ? (
            <button type="button" className="link" onClick={onOther}>
              Open {names[1]} to run it again
            </button>
          ) : null}
        </div>
      )}
      {stopped === null ? null : (
        <p className="notice">
          Of {names[1]}: {stopped}
        </p>
      )}
      {warnings.length > 0 ? (
        <section className="problem caution" aria-label="Warnings of the other run">
          <p>Of {names[1]}:</p>
          <IssueList issues={warnings} />
        </section>
      ) : null}
      {growing.length > 0 ? (
        <section className="problem caution" aria-label="What grows in the other run">
          <p>Of {names[1]}:</p>
          <ul>
            {growing.map((finding) => (
              <li key={`${finding.scenario} ${finding.component}`}>
                {hasOptions && finding.scenario !== null ? `Option ${finding.scenario}: ` : ""}
                {findingText(finding)}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {isAnswer[0] ? (
        <Answers summaries={[shown.summary, other.summary]} names={names} />
      ) : plan ? (
        <Plans pair={planPair(shown, other)} names={names} />
      ) : (
        <Measures shown={shown} other={other} names={names} />
      )}
    </>
  );
}

const DIFFERENCE = "Difference: the other from this run";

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
    { heading: DIFFERENCE, value: change, text: (row) => changeText(change(row), noise) },
  ];
}

/** The answers of two models solved once that are no plans (issue 604), key by key. */
function Answers({ summaries, names }: { summaries: [Summary, Summary]; names: Names }) {
  const read = (most?: number) =>
    summaries.map(
      (summary) => new Map([...answerOf(summary, most), ["Status", solutionOf(summary).status]]),
    );
  const answers = read();
  // Two long values can differ after what is shown of them.
  const [first, second] = read(Number.POSITIVE_INFINITY);
  const keys = [...new Set(answers.flatMap((answer) => [...answer.keys()]))];
  return (
    <TableBox label="The answers">
      <table className="data-table key-numbers">
        <caption className="visually-hidden">The answers of the two runs</caption>
        <thead>
          <tr>
            <td />
            {names.map((name) => (
              <th key={name} scope="col">
                {name}
              </th>
            ))}
            <th scope="col">Difference</th>
          </tr>
        </thead>
        <tbody>
          {keys.map((key) => (
            <tr key={key}>
              <th scope="row">{key}</th>
              {answers.map((answer, side) => (
                <td key={names[side]}>{answer.get(key) ?? "–"}</td>
              ))}
              <td>{first?.get(key) === second?.get(key) ? "the same" : "differs"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableBox>
  );
}

/** How many decisions differ, or which run has none to compare. */
function decisionsText({ found, changed, same }: PlanPair, names: Names): string {
  const without = names.filter((_, side) => !found[side]);
  if (without.length === 2)
    return "Neither run found a plan, so there are no decisions to compare.";
  if (without.length === 1) {
    return `${without[0]} found no plan, so there are no decisions to compare.`;
  }
  if (changed.length === 0) return "No decision differs.";
  const differ = `${plural(changed.length, "decision")} ${changed.length === 1 ? "differs" : "differ"}`;
  return same === 0
    ? `${differ}.`
    : `${differ}, and ${counted(same)} ${same === 1 ? "is" : "are"} the same.`;
}

function Plans({ pair, names }: { pair: PlanPair; names: Names }) {
  const { first, second, goals, changed, noise } = pair;
  const columns = useMemo(() => decisionColumns(names, noise), [names, noise]);
  const goalText = ({ objective }: typeof first, floor: number) =>
    objective === null ? UNDEFINED : planNumber(objective, floor);
  const floors = [noiseOf(first).goal, noiseOf(second).goal] as const;
  const canSubtract =
    pair.sameGoal !== false && first.objective !== null && second.objective !== null;
  const change = canSubtract ? (second.objective ?? 0) - (first.objective ?? 0) : null;
  const reached = [goalText(first, floors[0]), goalText(second, floors[1])] as const;
  // Two that read otherwise are not called the same, however close they are for their size.
  const readAlike = reached[0] === reached[1] || isRounding(first.objective, second.objective);
  const goalNoise = readAlike ? Math.max(pair.goalNoise, ...floors) : 0;
  return (
    <>
      <TableBox label="The goal of the two plans">
        <table className="data-table key-numbers">
          <caption className="visually-hidden">The goal of the two plans</caption>
          <Heads first="Goal" names={names} />
          <tbody>
            <tr>
              <th scope="row">{(pair.sameGoal && goals[0]) || "What the plan reaches"}</th>
              <td>{reached[0]}</td>
              <td>{reached[1]}</td>
              <td>{changeText(change, goalNoise)}</td>
            </tr>
            <tr>
              <th scope="row">Status</th>
              <td>{first.status}</td>
              <td>{second.status}</td>
              <td />
            </tr>
          </tbody>
        </table>
      </TableBox>
      {pair.sameGoal === false ? (
        <p>
          The two plans have different goals, so their values cannot be set against each other. This
          run: {goals[0]}. The other: {goals[1]}.
        </p>
      ) : null}
      {pair.sameGoal === null && change !== null ? (
        <p>
          The runs do not tell their goals in full, so the difference counts only if both models
          have the same goal.
        </p>
      ) : null}
      <p>
        {decisionsText(pair, names)}
        {pair.isOneOfMany && changed.length > 0
          ? " Other plans reach the same goal as well, so a decision can differ though nothing is gained by it."
          : ""}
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
        <th scope="col">{DIFFERENCE}</th>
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
  const word = (value: unknown) => (typeof value === "string" ? value : UNDEFINED);
  const level = (value: unknown) => (typeof value === "number" ? confidenceText(value) : UNDEFINED);
  const parts = [
    ["length", "run length", time],
    ["warmup", "settling-in time", time],
    ["confidence", "confidence level", level],
    ["fidelity", "detail", word],
  ] as const;
  const unlike = parts.flatMap(([key, words, text]) => {
    if (one[key] === two[key]) return [];
    const [first, second] = [text(one[key]), text(two[key])];
    // Two that read alike, such as 100,000 s and 100,100 s, differ by less than is shown.
    return [`${words} (${first}${first === second ? ", by a little" : ` and ${second}`})`];
  });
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
      <TableBox label="The chosen measures of the two runs">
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
      </TableBox>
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
