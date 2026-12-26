/**
 * The Results screen (spec 3 "Screens" 6 and "Run monitor, Results and Settings"; spec 4
 * "Findings in plain language"; `docs/design/wireframes/06-results.svg`; flows L9 and B12).
 *
 * It shows the run its address names, or else the project's most recent `done` run, from
 * `GET /v1/runs/{rid}`, `.../summary` and, for a simulation, `.../tables/replications` and
 * the shown part of `.../tables/timeseries`. Everything shown is worked out from those answers for that run;
 * the view of one run is keyed by its id, so nothing outlives the run it came from.
 *
 * The order: the headline card (the first finding, which says why), the findings and the
 * thresholds' W220 issues, the key numbers with their likely range, the differences
 * between scenarios, the charts of the run's kind each with a table, the replications
 * table, the "Tell us what you built" link and the footer. Exports: each table as CSV,
 * a PDF made here with the footer on every page, and the project zip.
 */

import { DownloadSimpleIcon } from "@phosphor-icons/react";
import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import {
  FINAL_STATES,
  type Project,
  type Run,
  type SummaryBody,
  type TableRow,
} from "../api/types";
import type { Route } from "../app/router";
import { editsWrite } from "../canvas/plans";
import { undoSteps, useRunFeed, useSession } from "../canvas/useSession";
import { Chart } from "../charts/Chart";
import { rowsHeight } from "../charts/names";
import { useRowLight } from "../charts/RowLight";
import { counted } from "../components/counts";
import { IssueList, ServiceProblem } from "../components/ServiceProblem";
import { usePendingRequest } from "../components/usePendingRequest";
import { Waiting } from "../components/Waiting";
import { useLessonFor } from "../learn/LearnContext";
import { LessonResult } from "../learn/LessonResult";
import { hasResults } from "../monitor/RunMonitor";
import { useSettings } from "../settings/SettingsContext";
import {
  type BarGroup,
  barGroups,
  barRows,
  barsOption,
  frontOption,
  trialPoints,
  trialsOption,
} from "./charts";
import { figures, isDetail, meanText, metricWords, rangeText, UNDEFINED } from "./display";
import { frontCell, frontName, pointName, unprovenText } from "./front";
import { OverTimeValues } from "./OverTimeValues";
import { Plan } from "./Plan";
import { makePdf } from "./pdf";
import { RunNews } from "./RunNews";
import { findingText, headline, NO_FINDINGS_YET, reportBlocks, ruleName } from "./report";
import { ShowAsTable } from "./ShowAsTable";
import { SpreadTable } from "./SpreadTable";
import { StationTime } from "./StationTime";
import { saveFile } from "./save";
import {
  dependsOnStep,
  differencesOf,
  footerOf,
  keyNumbersOf,
  kindOf,
  partialText,
  type Scenario,
  type Search,
  scenariosOf,
  searchesOf,
  type TradeOff,
  type Trial,
  tradeOffOf,
  warningsOf,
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
          See the runs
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
  /** The model's revision when the summary was asked for, `null` if it was not known. */
  readAt: number | null;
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
  const feed = useRunFeed(client, project.id);
  const revision = useRef(feed.revision);
  revision.current = feed.revision;

  useEffect(() => {
    let open = true;
    void (async () => {
      const run = await client.getRun(rid);
      if (!open) return;
      if (run.kind !== "ok") {
        setProblem(run);
        return;
      }
      if (!hasResults(run.data)) {
        setNotDone(run.data);
        return;
      }
      const readAt = revision.current;
      const summary = await client.getSummary(rid);
      if (!open) return;
      if (summary.kind !== "ok") {
        setProblem(summary);
        return;
      }
      const simulated = kindOf(summary.data.summary) !== "optimization";
      const replications = simulated ? await client.getTable(rid, "replications") : null;
      if (open) setLoaded({ run: run.data, body: summary.data, replications, readAt });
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
          The run <span className="mono">{rid}</span> is {notDone.state}
          {FINAL_STATES.includes(notDone.state)
            ? " and has no results."
            : "; its results are written when it is done."}
        </p>
        <button
          type="button"
          className="secondary"
          onClick={() => onGo({ screen: "monitor", projectId: project.id, runId: rid })}
        >
          See the runs
        </button>
      </section>
    );
  }
  if (loaded === null) {
    return (
      <Waiting why="A plan with many decisions, or a run with many repeats, takes a few seconds.">
        Reading the results…
      </Waiting>
    );
  }
  return (
    <Shown client={client} project={project} rid={rid} loaded={loaded} feed={feed} onGo={onGo} />
  );
}

function Shown({
  client,
  project,
  rid,
  loaded,
  feed,
  onGo,
}: {
  client: ApiClient;
  project: Project;
  rid: string;
  loaded: Loaded;
  feed: ReturnType<typeof useRunFeed>;
  onGo: (route: Route) => void;
}) {
  // The run of a lesson's exercise shows the prediction and the explanation first (AKS-124).
  const { learning, exit } = useLessonFor(project.id);
  const { run, body } = loaded;
  const { summary, findings, issues } = body;
  const stopped = partialText(summary);
  const warnings = warningsOf(summary);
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
          <button
            type="button"
            className="link"
            onClick={() => onGo({ screen: "monitor", projectId: project.id, runId: rid })}
          >
            See the runs
          </button>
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
      <RunNews
        client={client}
        pid={project.id}
        rid={rid}
        feed={feed}
        readAt={loaded.readAt}
        isModelChanged={body.model_changed === true}
        onGo={onGo}
      />
      {stopped !== null ? <p className="notice">{stopped}</p> : null}
      {warnings.length > 0 ? (
        <section className="problem caution" aria-label="Warnings of this run">
          <IssueList issues={warnings} />
        </section>
      ) : null}
      <p className="headline-card">{headline(findings, summary)}</p>

      <h2 className="heading" id="findings-heading">
        Findings
      </h2>
      {dependsOnStep(summary) ? (
        <p>{NO_FINDINGS_YET}</p>
      ) : findings.length === 0 ? (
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
              <span>{findingText(finding)}</span>
            </li>
          ))}
        </ul>
      )}
      {issues.length > 0 ? (
        <div className="problem">
          <IssueList issues={issues} />
        </div>
      ) : null}

      {kind === "optimization" ? <Plan summary={summary} /> : null}
      {tradeOff !== null ? <Front tradeOff={tradeOff} /> : null}
      {searches.length > 0 ? (
        <Searches client={client} project={project} searches={searches} />
      ) : null}
      {scenarios.length > 0 ? <KeyNumbers scenarios={scenarios} /> : null}
      <SpreadTable scenarios={scenarios} />
      <StationTime scenarios={scenarios} />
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
                  {difference.metrics
                    .filter(({ name }) => !isDetail(name))
                    .map(({ name, estimate, separated }) => (
                      <tr key={name}>
                        <th scope="row" title={name}>
                          {metricWords(name)}
                        </th>
                        <td>{meanText(name, estimate.mean, estimate.unit, estimate.half_width)}</td>
                        <td>
                          {rangeText(name, estimate.half_width, estimate.unit, estimate.mean)}
                        </td>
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
      {kind !== "optimization" ? (
        <OverTimeValues client={client} rid={rid} replications={replications} />
      ) : null}

      {kind !== "optimization" ? (
        <>
          <h2 className="heading">Repeat runs</h2>
          <ServiceProblem result={loaded.replications} />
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
              {keyNumbersOf(scenario).map(([name, words, estimate]) => (
                <tr key={name}>
                  <th scope="row" title={name}>
                    {words}
                  </th>
                  <td>{meanText(name, estimate.mean, estimate.unit, estimate.half_width)}</td>
                  <td>{rangeText(name, estimate.half_width, estimate.unit, estimate.mean)}</td>
                  <td>{counted(estimate.n)}</td>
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
  const groups = useMemo(() => barGroups(scenarios), [scenarios]);
  return groups.map((group) => <BarFigure key={group.family} group={group} />);
}

function BarFigure({ group }: { group: BarGroup }) {
  const light = useRowLight();
  const rows = useMemo(() => barRows(group), [group]);
  const draw = useMemo(() => barsOption(group), [group]);
  return (
    <figure className="result-chart">
      <figcaption className="subheading">{group.title}</figcaption>
      <Chart
        draw={draw}
        label={`${group.title}. Show as table gives the numbers.`}
        light={light}
        height={rowsHeight(group.components, group.scenarios.length)}
      />
      <p className="chart-caption">
        Dot: the average of the repeat runs. Bar: its likely range, where the true average probably
        lies; one narrower than the dot is hidden by it.
      </p>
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
          <tbody {...light.body}>
            {rows.map(({ component, scenario, value }, row) => (
              <tr key={`${scenario} ${component}`} data-row={row}>
                <th scope="row" className="mono">
                  {component}
                </th>
                <td className="mono">{scenario}</td>
                <td>{value === null ? UNDEFINED : figures(value.mean)}</td>
                <td>
                  {value === null || value.half === null ? UNDEFINED : `± ${figures(value.half)}`}
                </td>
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
            <button
              type="button"
              className="secondary small-button"
              onClick={undo}
              aria-disabled={using || undefined}
            >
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
  const light = useRowLight();
  const draw = useMemo(() => trialsOption(search, trialPoints(search)), [search]);
  return (
    <>
      <h2 className="heading">
        {scenario === null ? "The search" : `The search in option ${scenario}`}
      </h2>
      <figure className="result-chart">
        <figcaption className="subheading">Every trial, and the best found</figcaption>
        <Chart
          draw={draw}
          label={`Every trial's ${metricWords(search.metric)} in the order tried, with the best found. The table of all trials gives the numbers.`}
          light={light}
        />
        <p className="chart-caption">
          One dot per trial. Filled: meets every limit. Hollow: breaks one. The dashed line is the
          best found. A trial checked with all repeat runs shows that check's average.
        </p>
      </figure>
      <TrialsTable
        search={search}
        parameters={parameters}
        onUse={onUse}
        using={using}
        light={light}
      />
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
  const light = useRowLight();
  const draw = useMemo(() => frontOption(tradeOff), [tradeOff]);
  const search = tradeOff.basis !== null;
  const method = FRONT_METHODS[tradeOff.method] ?? (search ? "NSGA-II" : "the ε-constraint method");
  const noun = search ? "settings" : "plans";
  const unproven = unprovenText(tradeOff);
  const marked = tradeOff.points.some((point) => !point.proven);
  const sentence = search
    ? `${counted(tradeOff.points.length)} settings that no other setting tried beats in every goal, found by ${method}.`
    : `${counted(tradeOff.points.length)} plans that no other plan beats in every goal, found by ${method}.`;
  return (
    <>
      <h2 className="heading">
        {scenario === null ? "The trade-off" : `The trade-off in option ${scenario}`}
      </h2>
      <p>{sentence}</p>
      {unproven !== null ? <p className="chart-caption">{unproven}</p> : null}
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
            draw={draw}
            label={`The ${noun} of the front by ${frontName(tradeOff, 0)} and ${frontName(tradeOff, 1)}. The table below gives every goal's value.`}
            light={light}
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
              {marked ? <th scope="col">Proven the best?</th> : null}
            </tr>
          </thead>
          <tbody {...light.body}>
            {tradeOff.points.map((point, index) => (
              <tr key={point.values.join(",")} data-row={index}>
                <th scope="row">{search ? pointName(tradeOff, index) : index + 1}</th>
                {tradeOff.objectives.map((name, column) => (
                  <td key={name}>{frontCell(tradeOff, point, column)}</td>
                ))}
                {marked ? <td>{point.proven ? "Yes" : "No"}</td> : null}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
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
