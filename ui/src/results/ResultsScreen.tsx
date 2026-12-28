/**
 * The Results screen (spec 3 "Screens" 6 and "Run monitor, Results and Settings"; spec 4
 * "Findings in plain language"; `docs/design/wireframes/06-results.svg`; flows L9 and B12).
 *
 * It shows the run its address names, or else the project's most recent `done` run, from
 * `GET /v1/runs/{rid}`, `.../summary` and, for a simulation, `.../tables/replications` and
 * the shown part of `.../tables/timeseries`. Everything shown is worked out from those answers for that run;
 * the view of one run is keyed by its id, so nothing outlives the run it came from.
 *
 * The order: the headline card (what the run answers, and why), what to watch out for (the
 * caveats and the thresholds' W220 issues), the other findings, the charts of the run's kind each with a table, the key
 * numbers of the options side by side with their differences, the repeat runs' values, the "Tell us what you built" link and the footer. Exports: each table as CSV,
 * a PDF made here with the footer on every page, and the project zip.
 */

import { DownloadSimpleIcon } from "@phosphor-icons/react";
import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";
import type { ApiClient, ApiResult } from "../api/client";
import { withNamedRows } from "../api/optionNames";
import {
  type ChainMember,
  FINAL_STATES,
  type Project,
  type Run,
  type Summary,
  type SummaryBody,
  type TableRow,
} from "../api/types";
import type { ProjectActions } from "../app/projectActions";
import { startedRuns } from "../app/RunChip";
import type { Route } from "../app/router";
import { editsWrite } from "../canvas/plans";
import { undoSteps, useRunFeed, useSession } from "../canvas/useSession";
import { Chart } from "../charts/Chart";
import { rowsHeight } from "../charts/names";
import { useRowLight } from "../charts/RowLight";
import { LoadedWhenShown, partOf } from "../components/LoadedWhenShown";
import { Presence } from "../components/Presence";
import { IssueList, ServiceProblem } from "../components/ServiceProblem";
import { usePendingRequest } from "../components/usePendingRequest";
import { Waiting } from "../components/Waiting";
import { useLessonFor } from "../learn/LearnContext";
import { LessonResult } from "../learn/LessonResult";
import { hasResults } from "../monitor/RunMonitor";
import { ExportProjectDialog } from "../screens/ExportProjectDialog";
import { useSettings } from "../settings/SettingsContext";
import { type BarGroup, barGroups, barRows, barsOption, trialPoints, trialsOption } from "./charts";
import { metricWords, UNDEFINED } from "./display";
import { FindingList } from "./FindingList";
import { KeyNumbers } from "./KeyNumbers";
import { otherBuildText } from "./madeBy";
import { type Units, unitsOf } from "./measureUnits";
import { OverTimeValues } from "./OverTimeValues";
import { Answer, goalOf, Plans } from "./Plan";
import { RepeatRuns } from "./RepeatRuns";
import { RoutesFound } from "./RoutesFound";
import { RunAsNow, rangeEnds, SearchFurther } from "./RunAgain";
import { RunNews } from "./RunNews";
import { RunNote } from "./RunNote";
import { furtherFindings, headline, noFindings } from "./report";
import { routePlanOf } from "./routes";
import { ShowAsTable } from "./ShowAsTable";
import { SpreadTable } from "./SpreadTable";
import { StatesOverTime } from "./StatesOverTime";
import { StationTime } from "./StationTime";
import { fileName, saveFile } from "./save";
import {
  differencesOf,
  footerOf,
  isSimulation,
  kindOf,
  partialText,
  replacedText,
  type Scenario,
  type Search,
  scenariosOf,
  searchesOf,
  type Trial,
  warningsOf,
} from "./summary";
import { Front } from "./TradeOffFront";
import { TrialsTable, trialEdits, trialSettingsText } from "./TrialsTable";
import { WatchOut } from "./WatchOut";
import "./results.css";

/** Where "Tell us what you built" goes (spec 0 "Success measures"): it only opens the browser. */
export const FEEDBACK_URL = "https://github.com/Gravelaw/Ithax/issues/new";

/** Said when an export is pressed while another awaits its answer: it is not made. */
export const EXPORT_WAIT = "Not exported: an export was under way. Press it again.";
/** The search methods that sample settings, so a better one may be untried (#85; issue 401). */
const SAMPLED_METHODS = ["optuna", "pymoo"];

interface Props {
  client: ApiClient;
  /** Starts the lesson that follows the one shown. */
  projects: ProjectActions;
  project: Project | null;
  runId: string | undefined;
  onGo: (route: Route) => void;
}

export function ResultsScreen({ client, projects, project, runId, onGo }: Props) {
  if (project === null) {
    return (
      <p className="screen-message" role="status">
        Opening the project…
      </p>
    );
  }
  if (runId !== undefined) {
    return (
      <RunResults
        key={runId}
        client={client}
        projects={projects}
        project={project}
        rid={runId}
        onGo={onGo}
      />
    );
  }
  return (
    <LatestDone
      key={project.id}
      client={client}
      projects={projects}
      project={project}
      onGo={onGo}
    />
  );
}

/** The project's most recent `done` run, read when the screen opens. */
function LatestDone({
  client,
  projects,
  project,
  onGo,
}: {
  client: ApiClient;
  projects: ProjectActions;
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
  const isDone = ({ state }: Run) => state === "done";
  // What the user started comes first: a chain, and not one of its models while it goes on.
  const done = startedRuns(listed.data).filter(isDone).at(-1) ?? listed.data.filter(isDone).at(-1);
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
    <RunResults
      key={done.run_id}
      client={client}
      projects={projects}
      project={project}
      rid={done.run_id}
      onGo={onGo}
    />
  );
}

/** Most looks at a run's results compare it with no other, so the start does without it. */
const COMPARISON = partOf(() => import("./CompareRuns").then((module) => module.CompareRuns));

interface Loaded {
  run: Run;
  /** The note of the run opened, which may be a chain; absent from an older service. */
  note: string | null | undefined;
  body: SummaryBody;
  /** The model's revision when the summary was asked for, `null` if it was not known. */
  readAt: number | null;
  /** The chain whose last model's results these are, when a chain was opened (issue 1027). */
  models: ChainMember[] | null;
}

/** The run whose results are shown for `run`: itself, or the last model of a chain. */
async function shownRun(client: ApiClient, run: Run): Promise<ApiResult<Run>> {
  const last = run.chain?.members.at(-1)?.run_id;
  return last ? client.getRun(last) : { kind: "ok", status: 200, data: run };
}

/** One run's results; `key` it by the run id. */
function RunResults({
  client,
  projects,
  project,
  rid,
  onGo,
}: {
  client: ApiClient;
  projects: ProjectActions;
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
      const shown = await shownRun(client, run.data);
      if (!open) return;
      if (shown.kind !== "ok") {
        setProblem(shown);
        return;
      }
      const readAt = revision.current;
      const summary = await client.getSummary(shown.data.run_id);
      if (!open) return;
      if (summary.kind !== "ok") {
        setProblem(summary);
        return;
      }
      setLoaded({
        run: shown.data,
        note: run.data.note,
        body: summary.data,
        models: run.data.chain?.members ?? null,
        readAt,
      });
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
    <Shown
      client={client}
      project={project}
      projects={projects}
      opened={rid}
      loaded={loaded}
      feed={feed}
      onGo={onGo}
    />
  );
}

function Shown({
  client,
  project,
  opened,
  loaded,
  feed,
  projects,
  onGo,
}: {
  client: ApiClient;
  project: Project;
  projects: ProjectActions;
  /** The run the address names: the one shown, or the chain it is the last model of. */
  opened: string;
  loaded: Loaded;
  feed: ReturnType<typeof useRunFeed>;
  onGo: (route: Route) => void;
}) {
  // The run of a lesson's exercise shows the prediction and the explanation first (AKS-124).
  const { learning, exit } = useLessonFor(project.id);
  const { run, body, models } = loaded;
  const rid = run.run_id;
  const [isComparing, setIsComparing] = useState(false);
  const compare = useRef<HTMLButtonElement>(null);
  const { summary, findings, issues } = body;
  // For the tables alone: the project's session is shared by the client that the app gave.
  const tables = useMemo(() => withNamedRows(client, summary), [client, summary]);
  const replaced = replacedText(summary);
  const stopped = partialText(summary);
  const otherBuild = otherBuildText(body);
  const [note, setNote] = useState(loaded.note);
  const warnings = warningsOf(summary);
  const further = useMemo(() => furtherFindings(summary, findings), [summary, findings]);
  const ends = useMemo(() => rangeEnds(findings), [findings]);
  const kind = kindOf(summary);
  const plan = useMemo(() => routePlanOf(summary), [summary]);
  const scenarios = useMemo(() => scenariosOf(summary), [summary]);
  const differences = useMemo(() => differencesOf(summary), [summary]);
  const units = useMemo(() => unitsOf(summary), [summary]);
  const searches = searchesOf(summary);
  const footer = footerOf(summary, run);
  const { settings } = useSettings();
  const exports = usePendingRequest();
  const [exportProblem, setExportProblem] = useState<ApiResult<unknown> | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  // Read after the rest is shown: the answer does not wait for a long table (issue 679).
  const [repeats, setRepeats] = useState<ApiResult<TableRow[]> | null>(null);
  const reading = useRef<Promise<ApiResult<TableRow[]>> | null>(null);
  const isSimulated = isSimulation(summary);
  useEffect(() => {
    if (!isSimulated) return;
    let open = true;
    reading.current = tables.getTable(rid, "replications");
    void reading.current.then((result) => {
      if (open) setRepeats(result);
    });
    return () => {
      open = false;
    };
  }, [tables, rid, isSimulated]);
  const replications = repeats?.kind === "ok" ? repeats.data : null;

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
      if (result.kind === "ok")
        saveFile(result.data.blob, `${fileName(project)} ${rid}-${name}.csv`);
      return result;
    });
  const pdf = () =>
    exportWith(async () => {
      const { resultsPdf } = await import("./exportPdf");
      const isColourBlindSafe = settings.interface.colour_blind_charts;
      const result = await resultsPdf({
        ...{ client: tables, run, note, body, isColourBlindSafe },
        repeats: reading.current,
      });
      if (result.kind === "ok") {
        const file = new Blob([result.data as BlobPart], { type: "application/pdf" });
        saveFile(file, `${fileName(project)} ${rid}.pdf`);
      }
      return result;
    });
  /** Whether the project's zip is being asked about (issue 825). */
  const [isZipping, setIsZipping] = useState(false);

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
            onClick={() => onGo({ screen: "monitor", projectId: project.id, runId: opened })}
          >
            See the runs
          </button>
          {isComparing ? null : (
            <button
              type="button"
              className="secondary"
              ref={compare}
              onClick={() => setIsComparing(true)}
            >
              Compare with another run
            </button>
          )}
          {isSimulated ? (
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
          <button type="button" className="secondary" onClick={() => setIsZipping(true)}>
            <DownloadSimpleIcon aria-hidden="true" size={16} />
            Export project (zip)
          </button>
        </div>
      </div>
      <div className="screen-notices" aria-live="polite">
        {notice !== null ? <p className="notice">{notice}</p> : null}
      </div>
      <ServiceProblem result={exportProblem} />
      <Presence>
        {isZipping ? (
          <ExportProjectDialog
            client={client}
            project={project}
            onClose={() => setIsZipping(false)}
          />
        ) : null}
      </Presence>
      {learning !== null && learning.runId === rid ? (
        <LessonResult
          client={client}
          projects={projects}
          after={body}
          learning={learning}
          onGo={onGo}
          onExit={exit}
        />
      ) : null}
      <RunNews
        client={client}
        pid={project.id}
        rid={opened}
        feed={feed}
        readAt={loaded.readAt}
        isModelChanged={body.model_changed === true}
        onGo={onGo}
      />
      {otherBuild !== null ? (
        <section className="problem caution" aria-label="Made by another build">
          <p>{otherBuild}</p>
          <RunAsNow
            {...{ client, project, onGo }}
            experiment={models === null ? run.experiment_id : null}
          />
        </section>
      ) : null}
      {models !== null ? <ChainNote models={models} summary={summary} /> : null}
      {stopped !== null ? <p className="notice">{stopped}</p> : null}
      {warnings.length > 0 ? (
        <section className="problem caution" aria-label="Warnings of this run">
          <IssueList issues={warnings} />
        </section>
      ) : null}
      <p className="headline-card">{headline(findings, summary)}</p>
      {note === undefined ? null : (
        <RunNote client={client} rid={opened} note={note} onKept={setNote} />
      )}
      {ends.length > 0 && run.experiment_id !== null && models === null ? (
        <SearchFurther {...{ client, project, ends, onGo }} experiment={run.experiment_id} />
      ) : null}

      {isComparing ? (
        <LoadedWhenShown
          part={COMPARISON}
          props={{
            ...{ client, project, run, body, onGo },
            onClose: () => {
              // The button is there again before the focus goes to it.
              flushSync(() => setIsComparing(false));
              compare.current?.focus();
            },
          }}
        >
          <p role="status">Opening the comparison…</p>
        </LoadedWhenShown>
      ) : null}

      <WatchOut
        {...{ client, project, run, summary, findings, issues, onGo }}
        isOfChain={models !== null}
      />
      <h2 className="heading" id="findings-heading">
        Findings
      </h2>
      {further.length === 0 ? <p>{noFindings(summary, findings)}</p> : null}
      <FindingList labelledBy="findings-heading" shown={further} {...{ summary, findings }} />

      {plan !== null ? <RoutesFound plan={plan} /> : null}
      {kind === "answer" && plan === null ? <Answer summary={summary} /> : null}
      {isSimulated ? (
        <StatesOverTime
          client={tables}
          {...{ rid, summary, replications }}
          isReady={repeats !== null}
        />
      ) : null}
      {kind === "optimization" ? (
        <Plans
          summary={summary}
          goal={goalOf(findings)}
          onModel={() => onGo({ screen: "canvas", projectId: project.id })}
        />
      ) : null}
      {searches.length > 0 ? (
        <Searches client={client} project={project} searches={searches} />
      ) : null}
      <Bars scenarios={scenarios} units={units} />
      {replaced !== null ? <p className="chart-caption">{replaced}</p> : null}
      {scenarios.length > 0 ? (
        <KeyNumbers scenarios={scenarios} differences={differences} units={units} />
      ) : null}
      <SpreadTable scenarios={scenarios} units={units} />
      <StationTime scenarios={scenarios} />
      {isSimulated ? (
        <>
          <OverTimeValues
            client={tables}
            rid={rid}
            summary={summary}
            replications={replications}
            isReady={repeats !== null}
          />
          <h2 className="heading">Repeat runs</h2>
          {repeats === null ? (
            <Waiting why="A run with many repeats takes a few seconds.">
              Reading the repeat runs…
            </Waiting>
          ) : (
            <ServiceProblem result={repeats} />
          )}
          {replications !== null ? (
            <RepeatRuns
              client={tables}
              rid={rid}
              rows={replications}
              summary={summary}
              findings={findings}
            />
          ) : null}
        </>
      ) : null}

      <p className="feedback">
        <a href={FEEDBACK_URL} target="_blank" rel="noopener noreferrer">
          Tell us what you built (opens your browser)
        </a>
      </p>
      <footer className="results-footer">
        {footer.map((item) => (isDetail(item) ? null : <span key={item}>{item}</span>))}
        <details>
          <summary>Details</summary>
          {footer.filter(isDetail).map((item) => (
            <p key={item}>{item}</p>
          ))}
        </details>
      </footer>
    </section>
  );
}

/** Which model of a chain the results are of, and where the others' are (issue 1027). */
function ChainNote({ models, summary }: { models: ChainMember[]; summary: Summary }) {
  const last = models.at(-1);
  const name = typeof summary.model === "string" ? summary.model : last?.id;
  return (
    <p className="notice">
      These are the results of {name} (<span className="mono">{last?.id}</span>), the last model of
      the chain <span className="mono">{models.map(({ id }) => id).join(" → ")}</span>. "See the
      runs" lists the run of each of its models, with its own results.
    </p>
  );
}

/** What of the footer only a report of a problem needs (issue 595); a PDF gives it all. */
const isDetail = (item: string) => /^(Run|Engine): /.test(item);

function Bars({ scenarios, units }: { scenarios: readonly Scenario[]; units: Units }) {
  const groups = useMemo(() => barGroups(scenarios, units), [scenarios, units]);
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
              <th scope="col">{group.heading}</th>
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
                <td>{value === null ? UNDEFINED : value.text}</td>
                <td>{value === null ? UNDEFINED : value.range}</td>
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
