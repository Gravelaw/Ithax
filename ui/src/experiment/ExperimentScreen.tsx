/**
 * The Experiment screen (spec 3 "Screens" 4; `docs/design/flows.md` B9;
 * `docs/design/wireframes/04-experiment.svg`): an experiment's run length, settling-in time,
 * repeat runs, seed, how sure the likely range is and record interval (`set_experiment`),
 * its scenarios (`set_scenario`, `remove_scenario`) and their order, the model's objectives and constraints
 * (`set_path`, `remove_path` on `/objectives` and `/constraints`) and the experiment's
 * search (`set_path`, `remove_path` on `/experiments/<n>/search`). Run, in the top bar, starts
 * the experiment shown, by the Canvas's rule (issue 695). Model edits only, through
 * the same session and rules as the Canvas (`ModelFrame.tsx`). An `optimization` model has
 * no experiments, so the screen says so and points to the Canvas.
 *
 * Words are plain (`design-system.md` "Type"): each field's technical term is under it and
 * in its label's hover text. A value is written as typed, a time as spec 1's quantity
 * (`"200 h"`); the service's issues say what is wrong with one.
 */
import { MinusCircleIcon, PlusIcon } from "@phosphor-icons/react";
import { type RefObject, useContext, useRef, useState } from "react";
import type { ApiClient } from "../api/client";
import type { ComponentType, Experiment, Issue, Model, Project, RunTarget } from "../api/types";
import type { Route } from "../app/router";
import { lock, RowKeysContext, useBusy, usePicked } from "../canvas/busy";
import { clockSpan } from "../canvas/clock";
import { experimentShown } from "../canvas/ExperimentPicker";
import {
  ModelScreen,
  type ModelWrites,
  useDraft,
  useSchema,
  WAIT_MODEL,
} from "../canvas/ModelFrame";
import {
  experiments,
  parameterOf,
  type Scenario,
  scenariosOf,
  searchable,
  searchedBy,
  shown,
  splitQuantity,
  TIME_UNITS,
  timeUnit,
  typedQuantity,
} from "../canvas/model";
import { isDeterministic, notationOf } from "../canvas/notations/registry";
import { own } from "../canvas/own";
import { editsWrite } from "../canvas/plans";
import { RunTargetPicker, type TargetChoice, targetSent, useRunTarget } from "../canvas/RunTarget";
import { scenariosIn } from "../canvas/rows";
import { CommitInput, FieldIssues } from "../canvas/SettingFields";
import type { CanvasSession, SessionState } from "../canvas/session";
import { NOTICE_MS, RUN_WAIT, RunButton, RunReason, runBlocked, useRun } from "../canvas/Toolbar";
import { type Commit, type FieldName, GONE_WHY, innerKey } from "../canvas/waiting";
import { useRowOrder } from "../components/RowOrder";
import { Pane } from "../panes/Pane";
import { metricWords, unitWords } from "../results/display";
import { Choice, OPS, SENSES } from "./Choice";
import {
  addExperimentPlan,
  addScenarioPlan,
  addWrittenPlan,
  appendPlan,
  canOrder,
  clearFieldPlan,
  type ExperimentField,
  experimentIn,
  experimentPointer,
  fieldsOf,
  idsOf,
  isAsWritten,
  listOf,
  type MetricConstraint,
  type MetricObjective,
  type ModelPlan,
  metricNames,
  moveScenarioPlan,
  named,
  nextName,
  parameterKind,
  renameObjectivePlan,
  renameScenarioPlan,
  roundedIn,
  scenarioColumns,
  scenarioValuePlan,
  searchOptionsPlan,
  searchPlan,
  selectionNote,
  setFieldPlan,
  typedValue,
} from "./experiment";
import { AddForm, NameInput } from "./Names";
import { RunCount } from "./RunCount";
import { GoalForm, SearchForm } from "./SearchForm";
import { searchedInScenarios } from "./searchForm";
import {
  experimentCommit,
  experimentField,
  type GoalAt,
  goalCommit,
  goalField,
  goalKey,
  roundedWhy,
  scenarioCommit,
  scenarioField,
  takenWhy,
} from "./typed";

/**
 * The question where an option sets a parameter that the search changes too (issue 824): a run
 * would replace the option's value with the best it finds, so "2 doctors" and "3 doctors" would
 * both show 4. One button keeps the options as they are, the other keeps the search.
 */
function SearchedOptions({
  found: { scenarios, names },
  off,
  onChoose,
  experimentId,
}: {
  found: ReturnType<typeof searchedInScenarios>;
  off: ReturnType<typeof lock>;
  onChoose: (label: string, plan: ModelPlan) => void;
  experimentId: string;
}) {
  if (scenarios.length === 0) return null;
  const isOne = scenarios.length === 1;
  return (
    <div className="not-written">
      <p>
        {isOne ? "Scenario" : "Scenarios"} {scenarios.join(", ")} {isOne ? "sets" : "set"}{" "}
        {names.join(", ")}, which the search changes too: a run would replace{" "}
        {isOne ? "its value" : "their values"} with the best it finds. Do you want to compare your
        options, or search? Comparing turns the search off and keeps the goal and the limits.
        Searching takes {names.join(", ")} out of the scenarios.
      </p>
      <span className="button-row">
        <button
          type="button"
          className="secondary small-button"
          {...off}
          onClick={() =>
            onChoose(
              "compare the options, without the search",
              searchPlan(experimentId, [], undefined),
            )
          }
        >
          Compare my options
        </button>
        <button
          type="button"
          className="secondary small-button"
          {...off}
          onClick={() =>
            onChoose(`leave ${names.join(", ")} to the search`, searchOptionsPlan(experimentId))
          }
        >
          Search
        </button>
      </span>
    </div>
  );
}

/** The issues at `path` or inside it. */
export function issuesAt(issues: readonly Issue[], path: string): Issue[] {
  return issues.filter((issue) => issue.path === path || issue.path.startsWith(`${path}/`));
}

interface ScreenProps {
  client: ApiClient;
  project: Project | null;
  toolbar: HTMLElement | null;
  onGo: (route: Route) => void;
}

/** One screen for each project, so an experiment chosen in one is not chosen in another. */
export function ExperimentScreen(props: ScreenProps) {
  return <ProjectExperiments key={props.project?.id} {...props} />;
}

/** The changes not made as the model was saving, and when the notice that says so goes. */
type Unsaved = Map<string, number>;

/** `writes`, which also keeps in `unsaved` each change it did not take, until it is made. */
function keeping(
  writes: ModelWrites,
  session: CanvasSession,
  unsaved: RefObject<Unsaved>,
): ModelWrites {
  return {
    ...writes,
    edit: (label, edits) => {
      if (session.getState().busy) unsaved.current.set(label, Date.now() + NOTICE_MS);
      else unsaved.current.delete(label);
      return writes.edit(label, edits);
    },
  };
}

function ProjectExperiments({ client, project, toolbar, onGo }: ScreenProps) {
  const schema = useSchema(client);
  const types = schema?.kind === "ok" ? (schema.data["x-component-types"] ?? {}) : {};
  const [chosen, setChosen] = useState<string | null>(null);
  const unsaved = useRef<Unsaved>(new Map());
  const where = useRunTarget(client);
  const onCanvas = () => project && onGo({ screen: "canvas", projectId: project.id });
  return (
    <ModelScreen
      client={client}
      project={project}
      toolbar={toolbar}
      heading="Study"
      byDomain
      reason={(state, session) =>
        project === null ||
        state.model === null ||
        shownExperiment(state.model, chosen) === undefined ? null : (
          <RunReason
            state={state}
            onErrors={onCanvas}
            onUnset={() => {
              session.wantFirst();
              onCanvas();
            }}
          />
        )
      }
      tools={({ state, session, writes }) => {
        const shown = state.model === null ? undefined : shownExperiment(state.model, chosen);
        return project === null || shown === undefined ? null : (
          <RunExperiment
            state={state}
            session={session}
            writes={writes}
            unsaved={unsaved}
            projectId={project.id}
            experiment={shown.id}
            where={where}
            onGo={onGo}
          />
        );
      }}
    >
      {({ state, model, session, writes }) => {
        const { noExperiments } = notationOf(model.domain);
        return noExperiments !== null ? (
          <section className="screen-body plan-experiment" aria-labelledby="experiment-heading">
            <h2 className="title" id="experiment-heading">
              Study
            </h2>
            <p>{noExperiments}</p>
            <button type="button" className="secondary" onClick={onCanvas}>
              Go to the model
            </button>
          </section>
        ) : (
          <Experiments
            model={model}
            issues={state.issues}
            readOnly={state.failing}
            writes={keeping(writes, session, unsaved)}
            types={types}
            reader={{ client, projectId: project?.id ?? null, target: where.picked }}
            chosen={chosen}
            onChoose={setChosen}
            onCanvas={onCanvas}
          />
        );
      }}
    </ModelScreen>
  );
}

/** The experiment shown: the one chosen, else `base`, else the first; a plan has none. */
function shownExperiment(model: Model, chosen: string | null): Experiment | undefined {
  if (notationOf(model.domain).noExperiments !== null) return undefined;
  return experimentShown(experiments(model), chosen);
}

/** Run, for the experiment shown; its errors are listed on the Canvas. Pressed just after a
 * value is typed, it finds the model saving, and says so, after the notice of a value that was
 * not saved, which it would replace. */
function RunExperiment({
  state,
  session,
  writes,
  unsaved,
  projectId,
  experiment,
  where,
  onGo,
}: {
  state: SessionState;
  session: CanvasSession;
  writes: ModelWrites;
  unsaved: RefObject<Unsaved>;
  projectId: string;
  experiment: string;
  where: TargetChoice;
  onGo: (route: Route) => void;
}) {
  const { model } = state;
  const target = model === null ? null : targetSent(where, model);
  const run = useRun(session, projectId, experiment, onGo, target, () => {
    session.wantFirst();
    onGo({ screen: "canvas", projectId });
  });
  const wait = () => {
    const lost = [...unsaved.current.values()].some((until) => until > Date.now());
    writes.say(lost ? `${WAIT_MODEL} ${RUN_WAIT}` : RUN_WAIT);
  };
  return (
    <>
      {model === null ? null : <RunTargetPicker choice={where} model={model} />}
      <RunButton
        state={state}
        what={`Run experiment ${experiment}`}
        onRun={() => {
          if (runBlocked(session.getState())?.pointer === "busy") wait();
          else run();
        }}
      />
    </>
  );
}

interface Parts {
  model: Model;
  issues: Issue[];
  readOnly: boolean;
  writes: ModelWrites;
}

/** What the run count reads besides the model: the service and the project shown. */
interface Reader {
  client: ApiClient;
  projectId: string | null;
  /** The target picked beside Run; `null` for the model's own. */
  target: RunTarget | null;
}

function Experiments({
  types,
  reader,
  chosen,
  onChoose,
  onCanvas,
  ...parts
}: Parts & {
  types: Record<string, ComponentType>;
  reader: Reader;
  chosen: string | null;
  onChoose: (id: string) => void;
  onCanvas: () => void;
}) {
  const { model, writes, readOnly } = parts;
  const busy = useBusy();
  const listed = experiments(model);
  const experiment = shownExperiment(model, chosen);

  return (
    <div className="screen-body experiment-screen">
      <nav className="experiment-list" aria-labelledby="experiments-heading" data-region="list">
        <h2 className="heading" id="experiments-heading">
          Experiments
        </h2>
        <ul>
          {listed.map((item, index) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: two experiments may share an id until the service reports it
            <li key={`${item.id}-${index}`}>
              <button
                type="button"
                className="list-item mono"
                aria-current={item === experiment ? "true" : undefined}
                onClick={() => onChoose(item.id)}
              >
                {item.id}
              </button>
            </li>
          ))}
        </ul>
        <AddForm
          what="experiment"
          taken={listed.map((item) => item.id)}
          readOnly={readOnly}
          onAdd={(id) => {
            const label = `add experiment ${id}`;
            writes.commit({
              field: { place: label, words: `New experiment ${id}` },
              typed: id,
              plan: editsWrite(label, addExperimentPlan(id, experiment?.id)),
              gone: () => null,
              saved: () => onChoose(id),
            });
          }}
        />
        {experiment !== undefined ? (
          <button
            type="button"
            className="secondary small-button"
            {...lock(readOnly, busy)}
            onClick={() =>
              void writes.edit(`remove experiment ${experiment.id}`, [
                { edit: "remove_experiment", id: experiment.id },
              ])
            }
          >
            <MinusCircleIcon aria-hidden="true" size={14} />
            Remove experiment {experiment.id}
          </button>
        ) : null}
      </nav>
      {experiment === undefined ? (
        <section className="experiment-main">
          <p className="muted">No experiments yet. Add one to set how the model is run.</p>
        </section>
      ) : (
        <ExperimentForm {...parts} experiment={experiment} reader={reader} onCanvas={onCanvas} />
      )}
      {offersOptimization(model) ? (
        <Optimization {...parts} experiment={experiment} types={types} />
      ) : null}
    </div>
  );
}

/** Whether the model may hold a goal, a limit on a measure, or a search. */
function offersOptimization(model: Model): boolean {
  const { goals, searches } = notationOf(model.domain);
  return searches || goals.length > 0;
}

function ExperimentForm({
  model,
  issues,
  readOnly,
  writes,
  experiment,
  reader,
  onCanvas,
}: Parts & {
  experiment: Experiment;
  reader: Reader;
  onCanvas: () => void;
}) {
  const at = experimentPointer(model, experiment.id) ?? "";
  const scenarios = scenariosOf(experiment);
  const fields = fieldsOf(model);
  const shownHere = [
    ...fields.map((field) => `${at}/${field.key}`),
    `${at}/scenarios`,
    ...(notationOf(model.domain).searches ? [`${at}/search`] : []),
  ];
  const other = issuesAt(issues, at).filter(
    (issue) => !shownHere.some((path) => issue.path === path || issue.path.startsWith(`${path}/`)),
  );
  return (
    <section className="experiment-main" aria-labelledby="experiment-id-heading">
      <h2 className="title mono" id="experiment-id-heading">
        {experiment.id}
      </h2>
      <FieldIssues issues={other} />
      <h3 className="heading">Run</h3>
      {isDeterministic(model.domain) ? (
        <p className="muted">
          This model gives the same answer each time, so it needs no repeat runs.
        </p>
      ) : null}
      <div className="experiment-fields">
        <TimeUnit model={model} issues={issues} readOnly={readOnly} writes={writes} />
        {fields.map((field) => (
          <ExperimentFieldInput
            key={field.key}
            field={field}
            experiment={experiment}
            clock={field.key === "length" ? clockSpan(model, experiment) : null}
            issues={issuesAt(issues, `${at}/${field.key}`)}
            readOnly={readOnly}
            writes={writes}
          />
        ))}
      </div>
      <Scenarios
        key={experiment.id}
        model={model}
        issues={issuesAt(issues, `${at}/scenarios`)}
        readOnly={readOnly}
        writes={writes}
        experiment={experiment}
        scenarios={scenarios}
        onCanvas={onCanvas}
      />
      <RunCount {...reader} model={model} experiment={experiment} />
    </section>
  );
}

/** A model's `time_unit`, in a domain that has one: what its rates are read in (spec 5). */
function TimeUnit({ model, issues, readOnly, writes }: Parts) {
  const busy = useBusy();
  const unit = notationOf(model.domain).hasTimeUnit ? timeUnit(model) : null;
  if (unit === null) return null;
  const known = TIME_UNITS.includes(unit as (typeof TIME_UNITS)[number]);
  return (
    <div className="panel-field">
      <label htmlFor="model-time-unit" className="field-label">
        Time unit of the model
      </label>
      <select
        id="model-time-unit"
        value={unit}
        aria-describedby="model-time-unit-hint"
        {...lock(readOnly, busy)}
        onChange={(event) =>
          void writes.edit("set the model's time unit", [
            { edit: "set_path", path: "/time_unit", value: event.target.value },
          ])
        }
      >
        {known ? null : <option value={unit}>{unit}</option>}
        {TIME_UNITS.map((name) => (
          <option key={name} value={name}>
            {unitWords(name)}
          </option>
        ))}
      </select>
      <p className="hint" id="model-time-unit-hint">
        Every rate in the model is per this unit, in every experiment
      </p>
      <FieldIssues issues={issuesAt(issues, "/time_unit")} />
    </div>
  );
}

function ExperimentFieldInput({
  field,
  experiment,
  clock,
  issues,
  readOnly,
  writes,
}: {
  field: ExperimentField;
  experiment: Experiment;
  /** What the results cover on the clock, for the run length. */
  clock: string | null;
  issues: Issue[];
  readOnly: boolean;
  writes: ModelWrites;
}) {
  const id = `experiment-${field.key}`;
  const hintId = `${id}-hint`;
  const value = own(experiment, field.key);
  const label = `set ${field.key} of experiment ${experiment.id}`;
  const keeps = experimentField(experiment.id, field.key, field.label);
  const set = (typed: string, value: unknown) =>
    writes.commit(
      experimentCommit(
        experiment.id,
        { field: keeps, typed, label },
        setFieldPlan(experiment.id, field.key, value),
      ),
    );
  /** The unit alone, of the number that is there at its turn. */
  const setUnit = (unit: string) =>
    writes.commit(
      experimentCommit(
        experiment.id,
        {
          field: experimentField(experiment.id, `${field.key} unit`, `Unit of ${field.label}`),
          typed: unit,
          label,
        },
        (now) => {
          const held = splitQuantity(own(experimentIn(now, experiment.id), field.key));
          if (held === null) return null;
          return setFieldPlan(experiment.id, field.key, `${held.number} ${unit}`)(now);
        },
      ),
    );
  /** Clears an optional field; a required one is not cleared, and shows its value again. */
  const clear = (): boolean =>
    !field.required &&
    writes.commit(
      experimentCommit(
        experiment.id,
        { field: keeps, typed: "", label: `clear ${field.key} of experiment ${experiment.id}` },
        clearFieldPlan(experiment.id, field.key),
      ),
    );
  return (
    <div className="panel-field">
      <label htmlFor={id} className="field-label" title={field.term}>
        {field.label}
      </label>
      {field.kind === "quantity" ? (
        <QuantityInput
          id={id}
          label={field.label}
          value={value}
          describedBy={hintId}
          invalid={issues.length > 0}
          readOnly={readOnly}
          keeps={keeps}
          onSet={(text) => set(text, text)}
          onUnit={setUnit}
          onClear={clear}
          offered={splitQuantity(experiment.length)?.unit ?? "min"}
        />
      ) : (
        <CommitInput
          id={id}
          value={shown(value)}
          readOnly={readOnly}
          describedBy={hintId}
          invalid={issues.length > 0}
          keeps={keeps}
          onCommit={(text) =>
            text.trim() === "" ? clear() : set(text, typedValue(field.kind, text))
          }
        />
      )}
      <p className="hint" id={hintId}>
        {field.term}
        {field.empty ? `. ${field.empty}` : ""}
        {clock === null ? "" : `. ${clock}`}
      </p>
      <FieldIssues issues={issues} />
    </div>
  );
}

/**
 * A time: the number and a unit picker, written together as spec 1's quantity (`"200 h"`).
 * Choosing a unit rewrites a saved value in it; for an empty field the unit is kept until
 * the number is committed or the model changes. A saved value of another form is shown and
 * written as text.
 */
function QuantityInput({
  id,
  label,
  value,
  describedBy,
  invalid,
  readOnly,
  keeps,
  onSet,
  onUnit,
  onClear,
  offered,
}: {
  id: string;
  label: string;
  value: unknown;
  describedBy: string;
  invalid: boolean;
  readOnly: boolean;
  keeps: FieldName;
  onSet: (value: string) => boolean;
  onUnit: (unit: string) => boolean;
  onClear: () => boolean;
  /** The unit an empty field offers. */
  offered: string;
}) {
  const split = splitQuantity(value);
  const [draftUnit, setDraftUnit] = useDraft(offered);
  const [unitNow, pickUnit] = usePicked(split?.unit ?? "");
  const unit = split === null ? draftUnit : unitNow;
  if (value !== undefined && split === null) {
    return (
      <CommitInput
        id={id}
        keeps={keeps}
        value={shown(value)}
        readOnly={readOnly}
        describedBy={describedBy}
        invalid={invalid}
        onCommit={(text) =>
          text.trim() === "" ? onClear() : onSet(typedQuantity(text, unit, TIME_UNITS))
        }
      />
    );
  }
  return (
    <span className="quantity">
      <CommitInput
        id={id}
        keeps={keeps}
        value={split?.number ?? ""}
        readOnly={readOnly}
        describedBy={describedBy}
        invalid={invalid}
        onCommit={(text) =>
          text.trim() === "" ? onClear() : onSet(typedQuantity(text, unit, TIME_UNITS))
        }
      />
      <select
        aria-label={`Unit of ${label}`}
        value={unit}
        disabled={readOnly}
        onChange={(event) => {
          // It waits its turn, as a number does that was typed just before.
          const chosen = event.target.value;
          setDraftUnit(chosen);
          pickUnit(chosen);
          onUnit(chosen);
        }}
      >
        {TIME_UNITS.includes(unit as (typeof TIME_UNITS)[number]) ? null : (
          <option value={unit}>{unitWords(unit)}</option>
        )}
        {TIME_UNITS.map((name) => (
          <option key={name} value={name}>
            {unitWords(name)}
          </option>
        ))}
      </select>
    </span>
  );
}

function Scenarios({
  model,
  issues,
  readOnly,
  writes,
  experiment,
  scenarios,
  onCanvas,
}: Parts & { experiment: Experiment; scenarios: Scenario[]; onCanvas: () => void }) {
  const busy = useBusy();
  const columns = scenarioColumns(model, scenarios);
  const names = scenarios.map((item) => item.id);
  const keys = useContext(RowKeysContext);
  const ordered = canOrder(experiment);
  const renamed = named(experiment);
  const heading = useRef<HTMLHeadingElement>(null);
  /** Sends a change of the scenarios; `false`, and a notice, if it would round a value kept. */
  const change = (label: string, plan: ModelPlan, typed?: string) => {
    let rounded: string | null = null;
    const answer = writes.edit(label, (current) => {
      const edits = plan(current);
      rounded = roundedIn(edits, typed);
      return rounded === null ? edits : null;
    });
    if (rounded === null) return answer;
    writes.say(`Not changed: ${roundedWhy(rounded)}`);
    return false;
  };
  /** The same for what is typed, which waits its turn. */
  const commit = (typed: Commit, plan: ModelPlan, typedName?: string): boolean => {
    const rounded = roundedIn(plan(model), typedName);
    if (rounded === null) return writes.commit(typed);
    writes.say(`Not changed: ${roundedWhy(rounded)}`);
    return false;
  };
  const written = scenarios.filter((scenario) => isAsWritten(model, scenario));
  const rows = scenarios.map((scenario, index) => ({
    ...{ scenario, index },
    at: { experiment, id: scenario.id, index, keys },
  }));
  const { row, controls, said } = useRowOrder({
    names,
    off: readOnly || busy,
    onMove: (from, to) =>
      void change(
        `move scenario ${scenarios[from]?.id}`,
        moveScenarioPlan(experiment.id, from, to),
      ),
  });
  return (
    <section className="experiment-section" aria-labelledby="scenarios-heading">
      <h3 className="heading" id="scenarios-heading" ref={heading} tabIndex={-1}>
        Scenarios
      </h3>
      {scenarios.length === 0 ? (
        <p className="muted">
          No scenarios: the experiment runs the model as written (the scenario{" "}
          <span className="mono">default</span>).
        </p>
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                {ordered ? <th scope="col">Order</th> : null}
                <th scope="col">Scenario</th>
                {columns.map((name) => (
                  <th key={name} scope="col" className="mono">
                    {name}
                  </th>
                ))}
                <th scope="col">
                  <span className="visually-hidden">Remove</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map(({ scenario, index, at }) => (
                <tr
                  key={innerKey(keys, scenariosIn(experiment.id), index)}
                  {...(ordered ? row(index) : {})}
                >
                  {ordered ? <td>{controls(index)}</td> : null}
                  <th scope="row">
                    {renamed ? (
                      <NameInput
                        id={`scenario-${index}-name`}
                        what="scenario"
                        label={`Name of scenario ${scenario.id}`}
                        value={scenario.id}
                        taken={names.filter((name) => name !== scenario.id)}
                        readOnly={readOnly}
                        keeps={scenarioField(at, "name", "Name")}
                        onRename={(name) =>
                          commit(
                            scenarioCommit(
                              at,
                              {
                                field: scenarioField(at, "name", "Name"),
                                typed: name,
                                label: `rename scenario ${scenario.id} to ${name}`,
                              },
                              (now) => renameScenarioPlan(experiment.id, now, name),
                              { refuses: (others) => takenWhy(name, others, "scenario") },
                            ),
                            renameScenarioPlan(experiment.id, scenario.id, name),
                          )
                        }
                      />
                    ) : (
                      <span className="mono">{scenario.id}</span>
                    )}{" "}
                    {written.includes(scenario) ? (
                      <span className="as-written">as written</span>
                    ) : null}
                  </th>
                  {columns.map((name) => (
                    <td key={name}>
                      <CommitInput
                        id={`scenario-${index}-${name}`}
                        label={`${name} in ${scenario.id}`}
                        value={shown(own(scenario.set, name))}
                        placeholder={shown(parameterOf(model, name)?.value)}
                        readOnly={readOnly}
                        keeps={scenarioField(at, name, name)}
                        onCommit={(text) => {
                          const value =
                            text.trim() === ""
                              ? undefined
                              : typedValue(parameterKind(model, name), text);
                          return commit(
                            scenarioCommit(
                              at,
                              {
                                field: scenarioField(at, name, name),
                                typed: text,
                                label: `set ${name} in scenario ${scenario.id}`,
                              },
                              (now) => scenarioValuePlan(experiment.id, now, name, value),
                              { typedName: name },
                            ),
                            scenarioValuePlan(experiment.id, scenario.id, name, value),
                            name,
                          );
                        }}
                      />
                    </td>
                  ))}
                  <td>
                    <button
                      type="button"
                      className="icon-button"
                      aria-label={`Remove scenario ${scenario.id}`}
                      title={`Remove scenario ${scenario.id}`}
                      {...lock(readOnly, busy)}
                      onClick={() =>
                        void writes.edit(`remove scenario ${scenario.id}`, [
                          {
                            edit: "remove_scenario",
                            experiment_id: experiment.id,
                            id: scenario.id,
                          },
                        ])
                      }
                    >
                      <MinusCircleIcon aria-hidden="true" size={16} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {columns.length > 0 ? (
            <p className="hint">One column per parameter; an empty cell uses its value.</p>
          ) : null}
          {ordered ? (
            <p className="hint">
              Results compare each scenario with those above it, as the lower one minus the upper
              one, so the order sets the sign of a difference.
            </p>
          ) : null}
          {said}
        </div>
      )}
      {columns.length === 0 ? (
        <div className="no-parameters">
          <p>
            Scenarios differ in the values of the model's parameters, and this model has none yet.
            Add one in the Parameters panel of the canvas, and use it for a setting of a block.
          </p>
          <button type="button" className="secondary small-button" onClick={onCanvas}>
            Go to the model
          </button>
        </div>
      ) : null}
      <SearchedOptions
        found={searchedInScenarios(experiment, renamed ? searchedBy(model, experiment) : [])}
        off={{ ...lock(readOnly, busy) }}
        onChoose={(label, plan) => {
          const answer = change(label, plan);
          if (answer === false) return;
          void answer.then((result) => {
            // The question goes once it is answered (WCAG 2.4.3).
            if (result?.kind === "ok") heading.current?.focus();
          });
        }}
        experimentId={experiment.id}
      />
      {scenarios.length > 0 && written.length === 0 ? (
        <div className="not-written">
          <p>
            The model as written is not among these scenarios, so a run leaves out how it works
            today.
          </p>
          <button
            type="button"
            className="secondary small-button"
            {...lock(readOnly, busy)}
            onClick={() => {
              const answer = change("add the model as written", addWrittenPlan(experiment.id));
              if (answer === false) return;
              void answer.then((result) => {
                // The button goes with what it said (WCAG 2.4.3).
                if (result?.kind === "ok") heading.current?.focus();
              });
            }}
          >
            <PlusIcon aria-hidden="true" size={14} />
            Add the model as written
          </button>
        </div>
      ) : null}
      <FieldIssues issues={issues} />
      <AddForm
        what="scenario"
        taken={names}
        readOnly={readOnly}
        onAdd={(id) =>
          writes.commit(
            experimentCommit(
              experiment.id,
              {
                field: experimentField(experiment.id, `add ${id}`, `New scenario ${id}`),
                typed: id,
                label: `add scenario ${id}`,
              },
              addScenarioPlan(experiment.id, id),
            ),
          )
        }
      />
    </section>
  );
}

/** A form that opens under the control named, which has the focus again once it is done. */
function useForm<Control extends HTMLElement>() {
  const button = useRef<Control>(null);
  const [open, set] = useState(false);
  const done = () => {
    set(false);
    button.current?.focus();
  };
  return { button, open, set, done };
}

function Optimization({
  model,
  issues,
  readOnly,
  writes,
  experiment,
  types,
}: Parts & { experiment: Experiment | undefined; types: Record<string, ComponentType> }) {
  const busy = useBusy();
  const metrics = metricNames(model, types).map((name) => [name, metricWords(name)] as const);
  const { goals } = notationOf(model.domain);
  const adding = useForm<HTMLButtonElement>();
  const keys = useContext(RowKeysContext);
  const objectives = listOf<MetricObjective>(model, "objectives");
  const constraints = listOf<MetricConstraint>(model, "constraints");
  const path = (key: string, index: number, field: string) => `/${key}/${index}/${field}`;
  const setAt = (label: string, at: string, value: unknown) =>
    void writes.edit(label, [{ edit: "set_path", path: at, value }]);
  return (
    <Pane
      name="experiment-search"
      side="right"
      called="the search pane"
      as="section"
      className="experiment-optimization"
      aria-labelledby="optimization-heading"
      title={
        <h2 className="heading" id="optimization-heading">
          Optimization
        </h2>
      }
    >
      {goals.includes("objectives") ? (
        <>
          <h3 className="subheading" id="objectives-heading">
            Objectives
          </h3>
          <FieldIssues issues={issues.filter((issue) => issue.path === "/objectives")} />
          {objectives.length === 0 ? <p className="muted">No objectives.</p> : null}
          <ul className="rows" aria-labelledby="objectives-heading">
            {objectives.map((item, index) => {
              const name = shown(item?.id);
              const at: GoalAt = { list: "objectives", index, keys };
              return (
                <li key={goalKey(at)} className="row">
                  <NameInput
                    id={`objective-${index}-id`}
                    what="objective"
                    label={`Name of objective ${index + 1}`}
                    value={name}
                    taken={idsOf(model, "objectives").filter((id) => id !== name)}
                    readOnly={readOnly}
                    keeps={goalField(at, "name", `Name of objective ${name}`)}
                    onRename={(text) =>
                      writes.commit(
                        goalCommit(
                          at,
                          {
                            field: goalField(at, "name", `Name of objective ${name}`),
                            typed: text,
                            label: `rename objective ${name}`,
                          },
                          (place) => renameObjectivePlan(place, text),
                          (others) => takenWhy(text, others, "objective"),
                        ),
                      )
                    }
                  />
                  <Choice
                    label={`Metric of objective ${name}`}
                    value={item?.metric}
                    options={metrics}
                    readOnly={readOnly}
                    onChoose={(value) =>
                      setAt(`set metric of ${name}`, path("objectives", index, "metric"), value)
                    }
                  />
                  <Choice
                    label={`Goal of objective ${name}`}
                    value={item?.sense}
                    options={SENSES}
                    readOnly={readOnly}
                    onChoose={(value) =>
                      setAt(`set goal of ${name}`, path("objectives", index, "sense"), value)
                    }
                  />
                  <button
                    type="button"
                    className="icon-button"
                    aria-label={`Remove objective ${name}`}
                    title={`Remove objective ${name}`}
                    {...lock(readOnly, busy)}
                    onClick={() =>
                      void writes.edit(`remove objective ${name}`, [
                        { edit: "remove_path", path: `/objectives/${index}` },
                      ])
                    }
                  >
                    <MinusCircleIcon aria-hidden="true" size={16} />
                  </button>
                  <FieldIssues issues={issuesAt(issues, `/objectives/${index}`)} />
                </li>
              );
            })}
          </ul>
          <button
            ref={adding.button}
            type="button"
            className="secondary small-button"
            aria-expanded={adding.open}
            {...lock(readOnly, busy)}
            onClick={() => {
              if (busy) writes.free();
              else adding.set(!adding.open);
            }}
          >
            <PlusIcon aria-hidden="true" size={14} />
            Add objective
          </button>
          {adding.open && !readOnly ? (
            <GoalForm metrics={metrics} writes={writes} onDone={adding.done} />
          ) : null}
        </>
      ) : null}
      {goals.includes("constraints") ? (
        <>
          <h3 className="subheading" id="constraints-heading">
            Constraints
          </h3>
          <FieldIssues issues={issues.filter((issue) => issue.path === "/constraints")} />
          {constraints.length === 0 ? <p className="muted">No constraints.</p> : null}
          <ul className="rows" aria-labelledby="constraints-heading">
            {constraints.map((item, index) => {
              const name = shown(item?.id);
              const at: GoalAt = { list: "constraints", index, keys };
              return (
                <li key={goalKey(at)} className="row">
                  <NameInput
                    id={`constraint-${index}-id`}
                    what="constraint"
                    label={`Name of constraint ${index + 1}`}
                    value={name}
                    taken={idsOf(model, "constraints").filter((id) => id !== name)}
                    readOnly={readOnly}
                    keeps={goalField(at, "name", `Name of constraint ${name}`)}
                    onRename={(text) =>
                      writes.commit(
                        goalCommit(
                          at,
                          {
                            field: goalField(at, "name", `Name of constraint ${name}`),
                            typed: text,
                            label: `rename constraint ${name}`,
                          },
                          (place) => () => [
                            {
                              edit: "set_path",
                              path: path("constraints", place, "id"),
                              value: text,
                            },
                          ],
                          (others) => takenWhy(text, others, "constraint"),
                        ),
                      )
                    }
                  />
                  <Choice
                    label={`Metric of constraint ${name}`}
                    value={item?.metric}
                    options={metrics}
                    readOnly={readOnly}
                    onChoose={(value) =>
                      setAt(`set metric of ${name}`, path("constraints", index, "metric"), value)
                    }
                  />
                  <Choice
                    label={`Must be, for constraint ${name}`}
                    value={item?.op}
                    options={OPS}
                    readOnly={readOnly}
                    onChoose={(value) =>
                      setAt(`set the limit of ${name}`, path("constraints", index, "op"), value)
                    }
                  />
                  <CommitInput
                    id={`constraint-${index}-value`}
                    label={`Value of constraint ${name}`}
                    value={shown(item?.value)}
                    readOnly={readOnly}
                    keeps={goalField(at, "value", `Value of constraint ${name}`)}
                    onCommit={(text) => {
                      const value = /^\S+ (s|min|h|d)$/.test(text.trim())
                        ? text.trim()
                        : typedValue("number", text);
                      return writes.commit(
                        goalCommit(
                          at,
                          {
                            field: goalField(at, "value", `Value of constraint ${name}`),
                            typed: text,
                            label: `set the value of ${name}`,
                          },
                          (place) => () => [
                            { edit: "set_path", path: path("constraints", place, "value"), value },
                          ],
                        ),
                      );
                    }}
                  />
                  <button
                    type="button"
                    className="icon-button"
                    aria-label={`Remove constraint ${name}`}
                    title={`Remove constraint ${name}`}
                    {...lock(readOnly, busy)}
                    onClick={() =>
                      void writes.edit(`remove constraint ${name}`, [
                        { edit: "remove_path", path: `/constraints/${index}` },
                      ])
                    }
                  >
                    <MinusCircleIcon aria-hidden="true" size={16} />
                  </button>
                  <FieldIssues issues={issuesAt(issues, `/constraints/${index}`)} />
                </li>
              );
            })}
          </ul>
          <button
            type="button"
            className="secondary small-button"
            {...lock(readOnly, busy)}
            onClick={() =>
              void writes.edit("add a constraint", (current) =>
                appendPlan("constraints", {
                  id: nextName(idsOf(current, "constraints"), "constraint"),
                  metric: metrics[0]?.[0] ?? "",
                  op: "<=",
                  value: 0,
                })(current),
              )
            }
          >
            <PlusIcon aria-hidden="true" size={14} />
            Add constraint
          </button>
        </>
      ) : null}
      {goals.length > 0 ? (
        <p className="hint">The metrics to choose from are those the model's blocks report.</p>
      ) : null}
      {experiment === undefined ? null : !notationOf(model.domain).searches ? (
        <p className="muted">
          An experiment of this kind of model cannot search. Compare scenarios instead.
        </p>
      ) : (
        <Search
          key={experiment.id}
          metrics={metrics}
          model={model}
          issues={issues}
          readOnly={readOnly}
          writes={writes}
          experiment={experiment}
        />
      )}
    </Pane>
  );
}

function Search({
  model,
  issues,
  readOnly,
  writes,
  experiment,
  metrics,
}: Parts & {
  experiment: Experiment;
  metrics: readonly (readonly [string, string])[];
}) {
  const busy = useBusy();
  const form = useForm<HTMLInputElement>();
  const at = experimentPointer(model, experiment.id) ?? "";
  const search = own<Record<string, unknown>>(experiment, "search");
  const on = search !== undefined;
  const objectives = idsOf(model, "objectives");
  const variables = Array.isArray(search?.variables)
    ? (search.variables as unknown[]).filter((item): item is string => typeof item === "string")
    : [];
  const candidates = [...searchable(model)];
  for (const name of variables) if (!candidates.includes(name)) candidates.push(name);
  const set = (label: string, rest: string[], value: unknown) =>
    void writes.edit(label, searchPlan(experiment.id, rest, value));
  /** What is typed in a field of the search, which goes with the search. */
  const typedIn = (key: string, words: string, kind: "integer" | "number", label: string) => {
    const field = experimentField(experiment.id, `search ${key}`, `${words} of the search`);
    return {
      keeps: field,
      onCommit: (text: string) =>
        writes.commit(
          experimentCommit(
            experiment.id,
            { field, typed: text, label },
            searchPlan(
              experiment.id,
              [key],
              text.trim() === "" ? undefined : typedValue(kind, text),
            ),
            (now) => (own(now, "search") === undefined ? GONE_WHY : null),
          ),
        ),
    };
  };
  const number = (key: "budget" | "replications", label: string, term: string) => {
    const id = `search-${key}`;
    return (
      <div className="panel-field">
        <label htmlFor={id} className="field-label" title={term}>
          {label}
        </label>
        <CommitInput
          id={id}
          value={shown(search?.[key])}
          readOnly={readOnly}
          describedBy={`${id}-hint`}
          {...typedIn(key, label, "integer", `set the search's ${key}`)}
        />
        <p className="hint" id={`${id}-hint`}>
          {term}
        </p>
        <FieldIssues issues={issuesAt(issues, `${at}/search/${key}`)} />
      </div>
    );
  };
  return (
    <section className="experiment-section" aria-labelledby="search-heading">
      <h3 className="subheading" id="search-heading">
        Search (simulation-based optimization)
      </h3>
      <label className="tick">
        <input
          type="checkbox"
          ref={form.button}
          checked={on || form.open}
          {...lock(readOnly, busy)}
          onChange={() => {
            if (on) set("turn the search off", [], undefined);
            else if (busy) writes.free();
            else form.set(!form.open);
          }}
        />
        Search for the best parameter values
      </label>
      {form.open && !on && !readOnly ? (
        <SearchForm
          model={model}
          metrics={metrics}
          writes={writes}
          experiment={experiment}
          onDone={form.done}
        />
      ) : null}
      {on ? (
        <>
          <FieldIssues
            issues={issues.filter(
              (issue) =>
                issue.path === `${at}/search` ||
                issue.path === `${at}/search/objective` ||
                issue.path.startsWith(`${at}/search/variables`),
            )}
          />
          <div className="experiment-fields">
            <div className="panel-field">
              <span className="field-label">Objective</span>
              <Choice
                label="Objective of the search"
                value={search?.objective}
                options={objectives.map((id) => [id, id] as const)}
                mono
                readOnly={readOnly}
                onChoose={(value) => set("set the search's objective", ["objective"], value)}
              />
            </div>
            {number("budget", "Budget", "Candidates tried. Empty: 50")}
            {number("replications", "Repeat runs each", "Replications per candidate. Empty: 10")}
            {Array.isArray(search?.objectives) ? null : (
              <div className="panel-field">
                <label htmlFor="search-zone" className="field-label" title="indifference_zone">
                  Indifference zone (optional)
                </label>
                <CommitInput
                  id="search-zone"
                  value={shown(search?.indifference_zone)}
                  readOnly={readOnly}
                  describedBy="search-zone-hint"
                  {...typedIn(
                    "indifference_zone",
                    "Indifference zone",
                    "number",
                    "set the search's indifference zone",
                  )}
                />
                <p className="hint" id="search-zone-hint">
                  The smallest difference in the objective worth telling apart, in its units, as in
                  30 s. Empty: no correct-selection guarantee.
                </p>
                <FieldIssues issues={issuesAt(issues, `${at}/search/indifference_zone`)} />
              </div>
            )}
          </div>
          <fieldset className="group">
            <legend className="field-label">Parameters searched</legend>
            {candidates.length === 0 ? (
              <p className="hint">No parameter has both a min and a max.</p>
            ) : null}
            {candidates.map((name) => {
              const parameter = parameterOf(model, name);
              return (
                <label key={name} className="tick">
                  <input
                    type="checkbox"
                    checked={variables.includes(name)}
                    {...lock(readOnly, busy)}
                    onChange={(event) => {
                      const ticked = event.target.checked;
                      void writes.edit(`choose the parameters searched`, (current) => {
                        const now = own<{ variables?: unknown }>(
                          experimentIn(current, experiment.id),
                          "search",
                        )?.variables;
                        const listed = Array.isArray(now)
                          ? now.filter((item): item is string => typeof item === "string")
                          : [];
                        const next = ticked
                          ? [...listed.filter((item) => item !== name), name]
                          : listed.filter((item) => item !== name);
                        return searchPlan(
                          experiment.id,
                          ["variables"],
                          next.length === 0 ? undefined : next,
                        )(current);
                      });
                    }}
                  />
                  <span className="mono">{name}</span>
                  {parameter
                    ? ` from ${shown(parameter.min)} to ${shown(parameter.max)}`
                    : " (not a parameter with a min and a max)"}
                </label>
              );
            })}
            <p className="hint">None ticked: every parameter with both a min and a max.</p>
          </fieldset>
          <p className="hint">
            {selectionNote(
              search?.indifference_zone === undefined ? null : shown(search.indifference_zone),
              listOf<MetricConstraint>(model, "constraints").length > 0,
              shown(experiment.replications ?? 30),
              own(model.run, "fidelity") === "sketch",
            )}
          </p>
        </>
      ) : null}
    </section>
  );
}
