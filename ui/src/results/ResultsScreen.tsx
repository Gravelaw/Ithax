/**
 * The Results screen (spec 3 "Screens" 6 and "Run monitor, Results and Settings"; spec 4
 * "Findings in plain language"; `docs/design/wireframes/06-results.svg`; flows L9 and B12).
 *
 * It shows the run its address names, or else the project's most recent `done` run, from
 * `GET /v1/runs/{rid}`, `.../summary` and, for a simulation, `.../tables/replications` and
 * `.../tables/timeseries`. Everything shown is worked out from those answers for that run;
 * the view of one run is keyed by its id, so nothing outlives the run it came from.
 *
 * The order: the headline card (the first finding, which says why), the findings and the
 * thresholds' W220 issues, the key numbers with their likely range, the differences
 * between scenarios, the charts of the run's kind each with a table, the replications
 * table, the "Tell us what you built" link and the footer. Exports: each table as CSV,
 * a PDF made here with the footer on every page, and the project zip.
 */
import { DownloadSimpleIcon } from "@phosphor-icons/react";
import { Fragment, type ReactNode, useEffect, useMemo, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { Finding, Project, Run, SummaryBody, TableRow } from "../api/types";
import type { Route } from "../app/router";
import { editsWrite } from "../canvas/plans";
import { undoSteps, useSession } from "../canvas/useSession";
import { Chart, useSeriesColours } from "../charts/Chart";
import { IssueList, ServiceProblem } from "../components/ServiceProblem";
import { useMounted } from "../components/useMounted";
import { usePendingRequest } from "../components/usePendingRequest";
import { useLessonFor } from "../learn/LearnContext";
import { LessonResult } from "../learn/LessonResult";
import { useSettings } from "../settings/SettingsContext";
import {
  barGroups,
  barsOption,
  convergenceOf,
  convergenceOption,
  decisionsOption,
  dotStrip,
  dotStripOption,
  frontOption,
  overTime,
  overTimeOption,
  replicationMetrics,
  timeseriesMetrics,
  trialPoints,
  trialsOption,
} from "./charts";
import { figures, meanText, metricWords, NO_DUAL, rangeText, roomText, UNDEFINED } from "./display";
import { frontCell, frontName } from "./front";
import { makePdf } from "./pdf";
import { headline, reportBlocks, ruleName } from "./report";
import { saveFile } from "./save";
import {
  differencesOf,
  footerOf,
  kindOf,
  type Scenario,
  type Search,
  type Solution,
  scenariosOf,
  searchesOf,
  solutionOf,
  type TradeOff,
  type Trial,
  tradeOffOf,
} from "./summary";
import { TrialsTable, trialEdits, trialSettingsText } from "./TrialsTable";
import "./results.css";

/** Where "Tell us what you built" goes (spec 0 "Success measures"): it only opens the browser. */
export const FEEDBACK_URL = "https://github.com/Gravelaw/Ithax/issues/new";

/** Said when an export is pressed while another awaits its answer: it is not made. */
export const EXPORT_WAIT = "Not exported: an export was under way. Press it again.";
/** The search methods that sample settings, so a better one may be untried (#85; issue 401). */
const SAMPLED_METHODS = ["optuna", "pymoo"];

interface Props {
  client: ApiClient;
  project: Project | null;
  runId: string | undefined;
  onGo: (route: Route) => void;
}

export function ResultsScreen({ client, project, runId, onGo }: Props) {
  if (project === null) {
    return (
      <p className="screen-message" role="status">
        Opening the project…
      </p>
    );
  }
  if (runId !== undefined) {
    return <RunResults key={runId} client={client} project={project} rid={runId} onGo={onGo} />;
  }
  return <LatestDone key={project.id} client={client} project={project} onGo={onGo} />;
}

/** The project's most recent `done` run, read when the screen opens. */
function LatestDone({
  client,
  project,
  onGo,
}: {
  client: ApiClient;
  project: Project;
  onGo: (route: Route) => void;
}) {
  const [listed, setListed] = useState<ApiResult<Run[]> | null>(null);
  useEffect(() => {
    let open = true;
    void client.listRuns(project.id).then((result) => {
      if (open) setListed(result);
    });
    return () => {
      open = false;
    };
  }, [client, project.id]);
  if (listed === null) {
    return (
      <p className="screen-message" role="status">
        Reading the runs…
      </p>
    );
  }
  if (listed.kind !== "ok") return <ServiceProblem result={listed} />;
  const done = listed.data.filter((run) => run.state === "done").at(-1);
  if (done === undefined) {
    return (
      <section className="results-screen" aria-labelledby="results-heading">
        <h1 id="results-heading" className="title">
          Results
        </h1>
        <p>No run of this project is done yet.</p>
        <button
          type="button"
          className="secondary"
          onClick={() => onGo({ screen: "monitor", projectId: project.id })}
        >
          Open the Run monitor
        </button>
      </section>
    );
  }
  return (
    <RunResults key={done.run_id} client={client} project={project} rid={done.run_id} onGo={onGo} />
  );
}

interface Loaded {
  run: Run;
  body: SummaryBody;
  replications: ApiResult<TableRow[]> | null;
  timeseries: ApiResult<TableRow[]> | null;
}

/** One run's results; `key` it by the run id. */
function RunResults({
  client,
  project,
  rid,
  onGo,
}: {
  client: ApiClient;
  project: Project;
  rid: string;
  onGo: (route: Route) => void;
}) {
  const [problem, setProblem] = useState<ApiResult<unknown> | null>(null);
  const [notDone, setNotDone] = useState<Run | null>(null);
  const [loaded, setLoaded] = useState<Loaded | null>(null);

  useEffect(() => {
    let open = true;
    void (async () => {
      const run = await client.getRun(rid);
      if (!open) return;
      if (run.kind !== "ok") {
        setProblem(run);
        return;
      }
      if (run.data.state !== "done") {
        setNotDone(run.data);
        return;
      }
      const summary = await client.getSummary(rid);
      if (!open) return;
      if (summary.kind !== "ok") {
        setProblem(summary);
        return;
      }
      const simulated = kindOf(summary.data.summary) !== "optimization";
      const [replications, timeseries] = simulated
        ? await Promise.all([
            client.getTable(rid, "replications"),
            client.getTable(rid, "timeseries"),
          ])
        : [null, null];
      if (open) setLoaded({ run: run.data, body: summary.data, replications, timeseries });
    })();
    return () => {
      open = false;
    };
  }, [client, rid]);

  if (problem !== null) {
    return (
      <section className="results-screen" aria-labelledby="results-heading">
        <h1 id="results-heading" className="title">
          Results
        </h1>
        <ServiceProblem result={problem} />
      </section>
    );
  }
  if (notDone !== null) {
    return (
      <section className="results-screen" aria-labelledby="results-heading">
        <h1 id="results-heading" className="title">
          Results
        </h1>
        <p>
          The run <span className="mono">{rid}</span> is {notDone.state}; its results are written
          when it is done.
        </p>
        <button
          type="button"
          className="secondary"
          onClick={() => onGo({ screen: "monitor", projectId: project.id, runId: rid })}
        >
          Open the Run monitor
        </button>
      </section>
    );
  }
  if (loaded === null) {
    return (
      <p className="screen-message" role="status">
        Reading the results…
      </p>
    );
  }
  return <Shown client={client} project={project} rid={rid} loaded={loaded} onGo={onGo} />;
}

function Shown({
  client,
  project,
  rid,
  loaded,
  onGo,
}: {
  client: ApiClient;
  project: Project;
  rid: string;
  loaded: Loaded;
  onGo: (route: Route) => void;
}) {
  // The run of a lesson's exercise shows the prediction and the explanation first (AKS-124).
  const { learning, exit } = useLessonFor(project.id);
  const { run, body } = loaded;
  const { summary, findings, issues } = body;
  const kind = kindOf(summary);
  const scenarios = scenariosOf(summary);
  const differences = differencesOf(summary);
  const searches = searchesOf(summary);
  const tradeOff = tradeOffOf(summary);
  const footer = footerOf(summary, run);
  const exports = usePendingRequest();
  const [exportProblem, setExportProblem] = useState<ApiResult<unknown> | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const replications = loaded.replications?.kind === "ok" ? loaded.replications.data : null;
  const timeseries = loaded.timeseries?.kind === "ok" ? loaded.timeseries.data : null;

  /** One export at a time; a press meanwhile is not taken, and says so. */
  const exportWith = (make: () => Promise<ApiResult<unknown> | null>) => {
    if (exports.busy) {
      setNotice(EXPORT_WAIT);
      return;
    }
    setNotice(null);
    setExportProblem(null);
    void exports.run(make, (result) => setExportProblem(result));
  };
  const table = (name: string) =>
    exportWith(async () => {
      const result = await client.tableCsv(rid, name);
      if (result.kind === "ok") saveFile(result.data.blob, `${rid}-${name}.csv`);
      return result;
    });
  const pdf = () =>
    exportWith(async () => {
      const title = typeof summary.model === "string" ? summary.model : rid;
      const bytes = makePdf(reportBlocks(summary, findings, issues), footer, `Results: ${title}`);
      saveFile(new Blob([bytes as BlobPart], { type: "application/pdf" }), `${rid}.pdf`);
      return null;
    });
  const zip = () =>
    exportWith(async () => {
      const result = await client.exportProject(project.id);
      if (result.kind === "ok") saveFile(result.data.blob, `${fileName(project)}.zip`);
      return result;
    });

  return (
    <section className="results-screen" aria-labelledby="results-heading">
      <div className="results-top">
        <h1 id="results-heading" className="title">
          Results
        </h1>
        <div className="button-row" aria-busy={exports.busy}>
          {kind !== "optimization" ? (
            <>
              <button
                type="button"
                className="secondary"
                aria-disabled={exports.busy || undefined}
                onClick={() => table("replications")}
              >
                <DownloadSimpleIcon aria-hidden="true" size={16} />
                Export repeat runs (CSV)
              </button>
              <button
                type="button"
                className="secondary"
                aria-disabled={exports.busy || undefined}
                onClick={() => table("timeseries")}
              >
                <DownloadSimpleIcon aria-hidden="true" size={16} />
                Export values over time (CSV)
              </button>
            </>
          ) : null}
          <button
            type="button"
            className="secondary"
            aria-disabled={exports.busy || undefined}
            onClick={pdf}
          >
            <DownloadSimpleIcon aria-hidden="true" size={16} />
            Export PDF
          </button>
          <button
            type="button"
            className="secondary"
            aria-disabled={exports.busy || undefined}
            onClick={zip}
          >
            <DownloadSimpleIcon aria-hidden="true" size={16} />
            Export project (zip)
          </button>
        </div>
      </div>
      <div className="screen-notices" aria-live="polite">
        {notice !== null ? <p className="notice">{notice}</p> : null}
      </div>
      <ServiceProblem result={exportProblem} />
      {learning !== null && learning.runId === rid ? (
        <LessonResult learning={learning} onGo={onGo} onExit={exit} />
      ) : null}
      <p className="headline-card">{headline(findings, summary)}</p>

      <h2 className="heading" id="findings-heading">
        Findings
      </h2>
      {findings.length === 0 ? (
        <p>No finding rule fired at the thresholds in Settings.</p>
      ) : (
        <ul className="findings" aria-labelledby="findings-heading">
          {findings.map((finding, index) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: findings are in the rules' order
            <li key={index} className={`finding finding-${finding.severity}`}>
              <span className="finding-rule">{ruleName(finding.rule)}</span>
              {scenarios.length > 1 && finding.scenario !== null ? (
                <span className="finding-option">Option {finding.scenario}</span>
              ) : null}
              <span>{finding.text}</span>
            </li>
          ))}
        </ul>
      )}
      {issues.length > 0 ? (
        <div className="problem">
          <IssueList issues={issues} />
        </div>
      ) : null}

      {kind === "optimization" ? <Plan solution={solutionOf(summary)} /> : null}
      {tradeOff !== null ? <Front tradeOff={tradeOff} /> : null}
      {searches.length > 0 ? (
        <Searches client={client} project={project} searches={searches} />
      ) : null}
      {scenarios.length > 0 ? <KeyNumbers scenarios={scenarios} /> : null}
      {differences.length > 0 ? (
        <>
          <h2 className="heading">Differences between options</h2>
          {differences.map((difference) => (
            <div key={`${difference.scenario} ${difference.against}`} className="table-wrap">
              <table className="data-table">
                <caption>
                  <span className="mono">{difference.scenario}</span> against{" "}
                  <span className="mono">{difference.against}</span>
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Metric</th>
                    <th scope="col">Difference</th>
                    <th scope="col">Likely range of the difference</th>
                    <th scope="col">Told apart?</th>
                  </tr>
                </thead>
                <tbody>
                  {difference.metrics.map(({ name, estimate, separated }) => (
                    <tr key={name}>
                      <th scope="row" title={name}>
                        {metricWords(name)}
                      </th>
                      <td>{meanText(name, estimate.mean, estimate.unit, estimate.half_width)}</td>
                      <td>{rangeText(name, estimate.half_width, estimate.unit, estimate.mean)}</td>
                      <td>{separated ? "Yes" : "Not yet"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </>
      ) : null}
      {scenarios.length > 0 ? <Bars scenarios={scenarios} /> : null}
      {timeseries !== null && timeseries.length > 0 ? <OverTimeChart rows={timeseries} /> : null}
      <ServiceProblem result={loaded.timeseries} />

      {kind !== "optimization" ? (
        <>
          <h2 className="heading">Repeat runs</h2>
          <ServiceProblem result={loaded.replications} />
          {replications !== null && scenarios.length > 0 ? (
            <DotStripChart
              rows={replications}
              scenarios={scenarios}
              readConvergence={() => client.getTable(rid, "convergence")}
              required={requiredRuns(findings)}
            />
          ) : null}
          {replications !== null ? <Replications rows={replications} /> : null}
        </>
      ) : null}

      <p className="feedback">
        <a href={FEEDBACK_URL} target="_blank" rel="noopener noreferrer">
          Tell us what you built (opens your browser)
        </a>
      </p>
      <footer className="results-footer">
        {footer.map((item) => (
          <span key={item}>{item}</span>
        ))}
      </footer>
    </section>
  );
}

/** A name for the zip from the project's name: letters, digits, space, `.`, `_` and `-`. */
export function fileName(project: Project): string {
  const name = (project.name ?? "").replace(/[^A-Za-z0-9 ._-]/g, "_").trim();
  return name === "" ? "project" : name;
}

function ShowAsTable({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className="link"
        aria-expanded={open}
        aria-label={`${open ? "Hide the table" : "Show as table"}: ${label}`}
        onClick={() => setOpen((shown) => !shown)}
      >
        {open ? "Hide the table" : "Show as table"}
      </button>
      {open ? <div className="table-wrap">{children}</div> : null}
    </>
  );
}

function KeyNumbers({ scenarios }: { scenarios: readonly Scenario[] }) {
  return (
    <>
      <h2 className="heading">Key numbers</h2>
      {scenarios.map((scenario) => (
        <div key={scenario.id} className="table-wrap">
          <table className="data-table key-numbers">
            <caption>
              {scenarios.length > 1 ? (
                <>
                  Option <span className="mono">{scenario.id}</span>
                </>
              ) : (
                <span className="visually-hidden">Key numbers</span>
              )}
            </caption>
            <thead>
              <tr>
                <th scope="col">Metric</th>
                <th scope="col">Average</th>
                <th scope="col" title="The 95% confidence interval, as a half-width">
                  Likely range of the average
                </th>
                <th scope="col" title="Replications">
                  Repeat runs
                </th>
              </tr>
            </thead>
            <tbody>
              {scenario.metrics.map(([name, estimate]) => (
                <tr key={name}>
                  <th scope="row" title={name}>
                    {metricWords(name)}
                  </th>
                  <td>{meanText(name, estimate.mean, estimate.unit, estimate.half_width)}</td>
                  <td>{rangeText(name, estimate.half_width, estimate.unit, estimate.mean)}</td>
                  <td>{estimate.n}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
      <p className="chart-caption">
        Display units are chosen here; the run's files and tables stay in SI units.
      </p>
    </>
  );
}

function Bars({ scenarios }: { scenarios: readonly Scenario[] }) {
  const colours = useSeriesColours();
  const groups = useMemo(() => barGroups(scenarios), [scenarios]);
  return (
    <>
      {groups.map((group) => (
        <figure key={group.family} className="result-chart">
          <figcaption className="subheading">{group.title}</figcaption>
          <Chart
            option={barsOption(group, colours)}
            label={`${group.title}. Show as table gives the numbers.`}
          />
          <ShowAsTable label={group.title}>
            <table className="data-table">
              <caption className="visually-hidden">{group.title}</caption>
              <thead>
                <tr>
                  <th scope="col">Component</th>
                  <th scope="col">Option</th>
                  <th scope="col">{group.unit}</th>
                  <th scope="col">Likely range</th>
                </tr>
              </thead>
              <tbody>
                {group.scenarios.flatMap((scenario, s) =>
                  group.components.map((component, c) => {
                    const value = group.values[s]?.[c] ?? null;
                    return (
                      <tr key={`${scenario} ${component}`}>
                        <th scope="row" className="mono">
                          {component}
                        </th>
                        <td className="mono">{scenario}</td>
                        <td>{value === null ? UNDEFINED : figures(value.mean)}</td>
                        <td>
                          {value === null || value.half === null
                            ? UNDEFINED
                            : `± ${figures(value.half)}`}
                        </td>
                      </tr>
                    );
                  }),
                )}
              </tbody>
            </table>
          </ShowAsTable>
        </figure>
      ))}
    </>
  );
}

/**
 * One dot per repeat run of a chosen metric, per option, with the average and its likely
 * range drawn over them (issue 269): how much runs vary, and how sure the average is.
 */
/** The repeat runs the `not_enough_runs` finding says would be needed, if it fired. */
function requiredRuns(findings: readonly Finding[]): number | null {
  const found = findings.find((finding) => finding.rule === "not_enough_runs");
  const required = found?.evidence.n_required;
  return typeof required === "number" ? required : null;
}

function DotStripChart({
  rows,
  scenarios,
  readConvergence,
  required,
}: {
  rows: readonly TableRow[];
  scenarios: readonly Scenario[];
  readConvergence: () => Promise<ApiResult<TableRow[]>>;
  required: number | null;
}) {
  const colours = useSeriesColours();
  const metrics = useMemo(() => replicationMetrics(rows), [rows]);
  const [picked, setPicked] = useState("");
  const metric = metrics.includes(picked) ? picked : (metrics[0] ?? "");
  const data = useMemo(() => dotStrip(rows, metric, scenarios), [rows, metric, scenarios]);
  if (data.rows.length === 0) return null;
  const title = `Repeat runs: ${metricWords(metric)}, one dot per run`;
  const unit = data.unit === "" ? "" : ` ${data.unit}`;
  const shown = (value: number | null) => (value === null ? UNDEFINED : `${figures(value)}${unit}`);
  return (
    <figure className="result-chart">
      <figcaption className="subheading">Every repeat run</figcaption>
      <label className="inline-field">
        <span>Value of each run</span>
        <select value={metric} onChange={(event) => setPicked(event.target.value)}>
          {metrics.map((name) => (
            <option key={name} value={name}>
              {metricWords(name)}
            </option>
          ))}
        </select>
      </label>
      <Chart
        option={dotStripOption(data, colours)}
        label={`${title}. Show as table gives the numbers.`}
      />
      <p className="chart-caption">
        Each dot is one run of the model. The bar shows where the true average probably lies (95%).
      </p>
      <ShowAsTable label={title}>
        <table className="data-table">
          <caption className="visually-hidden">{title}</caption>
          <thead>
            <tr>
              <th scope="col">Option</th>
              <th scope="col">Runs</th>
              <th scope="col">Lowest</th>
              <th scope="col">Highest</th>
              <th scope="col">Average</th>
              <th scope="col">Likely range of the average</th>
            </tr>
          </thead>
          <tbody>
            {data.rows.map((row) => (
              <tr key={row.scenario}>
                <th scope="row" className="mono">
                  {row.scenario}
                </th>
                <td>{row.values.length}</td>
                <td>{shown(Math.min(...row.values))}</td>
                <td>{shown(Math.max(...row.values))}</td>
                <td>{shown(row.mean)}</td>
                <td>
                  {row.low === null || row.high === null
                    ? UNDEFINED
                    : `${shown(row.low)} to ${shown(row.high)}`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </ShowAsTable>
      <ConvergenceChart metric={metric} read={readConvergence} required={required} />
    </figure>
  );
}

/**
 * "Are these repeat runs enough?" (issue 269): the likely range of the average the run would
 * have reported after each number of repeat runs, from the service's `convergence` table,
 * read only when it is opened (judge decision on issue 548).
 */
function ConvergenceChart({
  metric,
  read,
  required,
}: {
  metric: string;
  read: () => Promise<ApiResult<TableRow[]>>;
  required: number | null;
}) {
  const colours = useSeriesColours();
  const { settings } = useSettings();
  const [open, setOpen] = useState(false);
  const [answer, setAnswer] = useState<ApiResult<TableRow[]> | null>(null);
  const mounted = useMounted();
  const rows = answer?.kind === "ok" ? answer.data : null;
  const data = useMemo(() => (rows === null ? null : convergenceOf(rows, metric)), [rows, metric]);
  const toggle = () => {
    setOpen((shown) => !shown);
    if (answer === null) {
      void read().then((result) => {
        if (mounted.current) setAnswer(result);
      });
    }
  };
  const title = `How the likely range of ${metricWords(metric)} narrows with more repeat runs`;
  const unit = data === null || data.unit === "" ? "" : ` ${data.unit}`;
  const share = Math.round(settings.finding_thresholds.relative_half_width * 100);
  return (
    <>
      <button type="button" className="link" aria-expanded={open} onClick={toggle}>
        {open ? "Hide how the range narrows" : "Are these repeat runs enough?"}
      </button>
      {open ? (
        <div className="convergence">
          {answer === null ? <p className="muted">Reading the repeat runs…</p> : null}
          <ServiceProblem result={answer} />
          {data !== null && data.lines.length > 0 ? (
            <>
              <Chart
                option={convergenceOption(data, colours)}
                label={`${title}. Show as table gives the numbers.`}
              />
              <p className="chart-caption">
                Each point is the likely range the run would have reported had it stopped after that
                many repeat runs.
                {required === null
                  ? ""
                  : ` About ${required} repeat runs would give ±${share}% (the "Not enough runs" finding).`}
              </p>
              <ShowAsTable label={title}>
                <table className="data-table">
                  <caption className="visually-hidden">{title}</caption>
                  <thead>
                    <tr>
                      <th scope="col">Option</th>
                      <th scope="col">Repeat runs</th>
                      <th scope="col">Values</th>
                      <th scope="col">Average</th>
                      <th scope="col">Likely range</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.lines.flatMap((line) =>
                      line.points.map(([k, half, mean, n]) => (
                        <tr key={`${line.scenario} ${k}`}>
                          <th scope="row" className="mono">
                            {line.scenario}
                          </th>
                          <td>{k}</td>
                          <td>{n}</td>
                          <td>{mean === null ? UNDEFINED : `${figures(mean)}${unit}`}</td>
                          <td>{half === null ? UNDEFINED : `± ${figures(half)}${unit}`}</td>
                        </tr>
                      )),
                    )}
                  </tbody>
                </table>
              </ShowAsTable>
            </>
          ) : null}
        </div>
      ) : null}
    </>
  );
}

function OverTimeChart({ rows }: { rows: readonly TableRow[] }) {
  const colours = useSeriesColours();
  const metrics = useMemo(() => timeseriesMetrics(rows), [rows]);
  const [picked, setPicked] = useState("");
  const metric = metrics.includes(picked) ? picked : (metrics[0] ?? "");
  const data = useMemo(() => overTime(rows, metric), [rows, metric]);
  const title = `Over time: ${metricWords(metric)}, average of the repeat runs`;
  return (
    <figure className="result-chart">
      <figcaption className="subheading">Over time, average of the repeat runs</figcaption>
      <label className="inline-field">
        <span>Value</span>
        <select value={metric} onChange={(event) => setPicked(event.target.value)}>
          {metrics.map((name) => (
            <option key={name} value={name}>
              {metricWords(name)}
            </option>
          ))}
        </select>
      </label>
      <Chart
        option={overTimeOption(data, colours)}
        label={`${title}. Show as table gives the numbers.`}
      />
      <p className="chart-caption">
        The value at each recorded time, averaged over the repeat runs; the settling-in time is
        included.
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
          <tbody>
            {data.times.map((time, index) => (
              <tr key={time}>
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

/**
 * The run's searches, with the project's session for "Use" (issue 268): a trial's settings
 * go in as one batch of `set_parameter` edits, each in its parameter's own form
 * (`trialEdits`), one undo step. Its notice offers Undo while that step is the last one,
 * and says it cannot be undone here once another change came after it. A refusal shows the
 * service's issues.
 */
function Searches({
  client,
  project,
  searches,
}: {
  client: ApiClient;
  project: Project;
  searches: readonly { scenario: string | null; search: Search }[];
}) {
  const { settings } = useSettings();
  const [state, session] = useSession(client, project.id, undoSteps(settings));
  const [used, setUsed] = useState<{ text: string; label: string } | null>(null);
  const [problem, setProblem] = useState<ApiResult<unknown> | null>(null);
  const using = session === null || state.status !== "ready" || state.busy;
  const use = (trial: Trial, scenario: string | null) => {
    if (session === null) return;
    // "Option", as the screen names a scenario (issue 420).
    const where = scenario === null ? "" : ` in option ${scenario}`;
    const label = `use trial ${trial.index}${where}`;
    void session.write(editsWrite(label, (model) => trialEdits(model, trial))).then((result) => {
      if (result === null) return;
      setProblem(result.kind === "ok" ? null : result);
      const shown = trialSettingsText(state.model?.parameters, trial);
      const text = `Trial ${trial.index}'s settings are in the model: ${shown}.`;
      setUsed(result.kind === "ok" ? { text, label } : null);
    });
  };
  // Undo here only while this step is the last one: it undoes the last step, whatever it is.
  const undoable = used !== null && state.undoLabel === used.label;
  const undo = () => {
    if (!undoable) return;
    void session?.undo().then((result) => {
      if (result?.kind === "ok") setUsed(null);
      else if (result) setProblem(result);
    });
  };
  return (
    <>
      {used !== null ? (
        <p className="notice" role="status">
          <span>{used.text}</span>{" "}
          {undoable ? (
            <button type="button" onClick={undo} aria-disabled={using || undefined}>
              Undo
            </button>
          ) : (
            <span>Other changes came after it, so it cannot be undone here.</span>
          )}
        </p>
      ) : null}
      <ServiceProblem result={problem} />
      {searches.map(({ scenario, search }) => (
        <Fragment key={scenario ?? ""}>
          {search.front !== null ? <Front tradeOff={search.front} scenario={scenario} /> : null}
          <Trials
            search={search}
            scenario={scenario}
            parameters={state.model?.parameters}
            onUse={(trial) => use(trial, scenario)}
            using={using}
          />
        </Fragment>
      ))}
    </>
  );
}

function Trials({
  search,
  scenario,
  parameters,
  onUse,
  using,
}: {
  search: Search;
  scenario: string | null;
  parameters: unknown;
  onUse: (trial: Trial) => void;
  using: boolean;
}) {
  const colours = useSeriesColours();
  const points = useMemo(() => trialPoints(search), [search]);
  return (
    <>
      <h2 className="heading">
        {scenario === null ? "The search" : `The search in option ${scenario}`}
      </h2>
      <figure className="result-chart">
        <figcaption className="subheading">Every trial, and the best found</figcaption>
        <Chart
          option={trialsOption(search, points, colours)}
          label={`Every trial's ${metricWords(search.metric)} in the order tried, with the best found. The table of all trials gives the numbers.`}
        />
        <p className="chart-caption">
          One dot per trial. Filled: meets every limit. Hollow: breaks one. The dashed line is the
          best found. A trial checked with all repeat runs shows that check's average.
        </p>
      </figure>
      <TrialsTable search={search} parameters={parameters} onUse={onUse} using={using} />
      <p className="chart-caption">
        {search.status === "infeasible"
          ? "No trial checked with all repeat runs meets every limit."
          : search.separated
            ? "The best is clearly better than the next best trial."
            : "The best cannot yet be told apart from the next best trial."}
      </p>
      {search.selection !== null ? <p className="chart-caption">{search.selection}</p> : null}
      {SAMPLED_METHODS.includes(search.method) && search.tried !== null ? (
        <p className="chart-caption">
          Best of {search.tried} tried, not proven: the search samples settings, so a better one may
          be untried.
        </p>
      ) : null}
    </>
  );
}

/** How a front was found: an optimization's method (issue 351), or a search's (issue 400). */
const FRONT_METHODS: Record<string, string> = {
  weighted_sum: "weighted sums",
  epsilon_constraint: "the ε-constraint method",
  exhaustive: "trying every setting",
};

/**
 * A trade-off front: an optimization's plans (issue 351), or a search's settings with their
 * confirmed means, half-widths and how the front was decided (issue 400).
 */
function Front({ tradeOff, scenario = null }: { tradeOff: TradeOff; scenario?: string | null }) {
  const colours = useSeriesColours();
  const search = tradeOff.basis !== null;
  const method = FRONT_METHODS[tradeOff.method] ?? (search ? "NSGA-II" : "the ε-constraint method");
  const noun = search ? "settings" : "plans";
  const sentence = search
    ? `${tradeOff.points.length} settings that no other setting tried beats in every goal, found by ${method}.`
    : `${tradeOff.points.length} plans that no other plan beats in every goal, found by ${method}.`;
  return (
    <>
      <h2 className="heading">
        {scenario === null ? "The trade-off" : `The trade-off in option ${scenario}`}
      </h2>
      <p>{sentence}</p>
      {tradeOff.basis !== null ? <p className="chart-caption">{tradeOff.basis}</p> : null}
      {tradeOff.truncated ? (
        <p className="chart-caption">
          More settings were on the search's front than were confirmed; those most spread out along
          it were kept, and the others were not confirmed.
        </p>
      ) : null}
      {tradeOff.objectives.length >= 2 && tradeOff.points.length > 0 ? (
        <figure className="result-chart">
          <figcaption className="subheading">The trade-off front</figcaption>
          <Chart
            option={frontOption(tradeOff, colours)}
            label={`The ${noun} of the front by ${frontName(tradeOff, 0)} and ${frontName(tradeOff, 1)}. The table below gives every goal's value.`}
          />
        </figure>
      ) : null}
      <div className="table-wrap">
        <table className="data-table">
          <caption>The {noun} of the front, from the worst first goal to the best</caption>
          <thead>
            <tr>
              <th scope="col">{search ? "Setting" : "Plan"}</th>
              {tradeOff.objectives.map((name, column) => (
                <th scope="col" key={name} title={name}>
                  {frontName(tradeOff, column)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {tradeOff.points.map((point, index) => (
              <tr key={point.values.join(",")}>
                <th scope="row">{search ? settingText(point.variables) : index + 1}</th>
                {tradeOff.objectives.map((name, column) => (
                  <td key={name}>{frontCell(tradeOff, point, column)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

/** A setting as its variables and values: "tills 2, staff 3". */
function settingText(variables: [string, number][]): string {
  return variables.map(([name, value]) => `${name} ${figures(value, 4)}`).join(", ");
}

function Plan({ solution }: { solution: Solution }) {
  const colours = useSeriesColours();
  return (
    <>
      <h2 className="heading">The best plan</h2>
      <p>
        Status: <span className="mono">{solution.status}</span>. Goal:{" "}
        {solution.objective === null ? UNDEFINED : figures(solution.objective, 4)}.
      </p>
      {solution.variables.length > 0 ? (
        <figure className="result-chart">
          <figcaption className="subheading">Decisions</figcaption>
          <Chart
            option={decisionsOption(solution, colours)}
            label="The value of each decision. The table beside it gives the numbers."
          />
          <div className="table-wrap">
            <table className="data-table">
              <caption className="visually-hidden">Decisions</caption>
              <thead>
                <tr>
                  <th scope="col">Decision</th>
                  <th scope="col">Value</th>
                </tr>
              </thead>
              <tbody>
                {solution.variables.map(([name, value]) => (
                  <tr key={name}>
                    <th scope="row" className="mono">
                      {name}
                    </th>
                    <td>{figures(value, 4)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </figure>
      ) : null}
      {solution.limits.length > 0 ? (
        <div className="table-wrap">
          <table className="data-table">
            <caption>Limits: the fully used ones hold the result back</caption>
            <thead>
              <tr>
                <th scope="col">Limit</th>
                <th scope="col">Fully used?</th>
                <th scope="col">Room left</th>
                <th scope="col">Goal change per unit more</th>
              </tr>
            </thead>
            <tbody>
              {solution.limits.map((limit) => (
                <tr key={limit.name}>
                  <th scope="row" className="mono">
                    {limit.name}
                  </th>
                  <td>{limit.tight ? "Yes" : "No"}</td>
                  <td>{roomText(limit)}</td>
                  <td>{limit.dual === null ? NO_DUAL : figures(limit.dual, 4)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </>
  );
}

/**
 * A repeat run's cell. `value` is in display units, by its row's metric and SI unit, as the
 * key numbers show it, so the `unit` column is not shown; the CSV keeps SI units (#96).
 */
function cellText(row: TableRow, column: string): string {
  const value = row[column];
  if (value === null || value === undefined) return "";
  if (column === "value" && typeof value === "number" && typeof row.unit === "string") {
    // One repeat run's value is exact: a whole count in full (issue 418).
    return meanText(String(row.metric), value, row.unit, 0);
  }
  if (column === "metric" && typeof value === "string") return metricWords(value);
  if (typeof value === "number" && !Number.isInteger(value)) return figures(value);
  return String(value);
}

function Replications({ rows }: { rows: readonly TableRow[] }) {
  const columns = rows[0] === undefined ? [] : Object.keys(rows[0]).filter((key) => key !== "unit");
  return (
    <section
      className="table-wrap replications"
      // biome-ignore lint/a11y/noNoninteractiveTabindex: a scrolling region takes the focus, so the keyboard can scroll it (WCAG 2.1.1)
      tabIndex={0}
      aria-label="Every repeat run's values"
    >
      <table className="data-table">
        <caption className="visually-hidden">
          Every repeat run's value of every metric, in the units the key numbers use
        </caption>
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column} scope="col">
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: rows are in the table's order
            <tr key={index}>
              {columns.map((column) => (
                <td key={column} className={column === "scenario" ? "mono" : undefined}>
                  {cellText(row, column)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
