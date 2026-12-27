/**
 * The forms that set up a goal and a search (spec 3 "Words, starting state and layout", A form
 * saves only when it is complete; issue 597). Nothing is sent until "Save", which says what is
 * still missing, and then sends the whole as one batch, one undo step.
 */
import { WarningCircleIcon } from "@phosphor-icons/react";
import { type ComponentProps, type FormEvent, type ReactNode, useId, useState } from "react";
import type { Experiment, Model } from "../api/types";
import { lock, useBusy } from "../canvas/busy";
import type { ModelWrites } from "../canvas/ModelFrame";
import { parameterOf, shown, splitQuantity, unitLabel } from "../canvas/model";
import { metricWords } from "../results/display";
import { Choice, OPS, SENSES } from "./Choice";
import { idsOf, listOf, type MetricObjective, type ModelPlan } from "./experiment";
import {
  addGoalPlan,
  addSearchPlan,
  type Goal,
  goalMissing,
  limitUnits,
  type Missing,
  NEW_SEARCH,
  objectiveOf,
  type Range,
  rangesOf,
  type SearchDraft,
  searchedInScenarios,
  searchMissing,
  tickedNames,
} from "./searchForm";

type Metrics = readonly (readonly [string, string])[];

interface FormProps {
  model: Model;
  metrics: Metrics;
  writes: ModelWrites;
  /** The form is saved, or left without saving. */
  onDone: () => void;
}

/** The frame of both forms: what is missing is said once "Save" is pressed, with the focus on
 * it, and goes as soon as it is given. */
function CompleteForm({
  id,
  name,
  label,
  missing,
  plan,
  writes,
  onDone,
  children,
}: {
  id: string;
  name: string;
  /** What the undo step is called. */
  label: string;
  missing: Missing | null;
  plan: ModelPlan;
  writes: ModelWrites;
  onDone: () => void;
  children: (invalid: (at: string) => Invalid) => ReactNode;
}) {
  const busy = useBusy();
  const [tried, setTried] = useState(false);
  const said = tried ? missing : null;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (busy) {
      writes.free(); // shows the notice that the model is being saved
      return;
    }
    setTried(true);
    if (missing !== null) {
      document.getElementById(`${id}-${missing.at}`)?.focus();
      return;
    }
    void writes.edit(label, plan).then((answer) => {
      if (answer?.kind === "ok") onDone();
    });
  };
  return (
    <form className="complete-form" aria-label={name} noValidate onSubmit={submit}>
      {children((at) => ({
        id: `${id}-${at}`,
        ...(said?.at === at
          ? { "aria-invalid": true as const, "aria-describedby": `${id}-missing` }
          : {}),
      }))}
      {said === null ? null : (
        <p id={`${id}-missing`} role="alert" className="missing">
          <WarningCircleIcon aria-hidden="true" size={14} weight="fill" />
          <span>{said.text}</span>
        </p>
      )}
      <div className="button-row">
        <button type="submit" className="primary" {...lock(false, busy)}>
          Save
        </button>
        <button
          type="button"
          className="secondary"
          {...lock(false, busy)}
          onClick={() => {
            // A save on its way is not called back, and the notice says so.
            if (busy) writes.free();
            else onDone();
          }}
        >
          Cancel
        </button>
      </div>
    </form>
  );
}

/** A picker of a form, which holds its choice while a save is on its way. */
function FormChoice({ onChoose, ...rest }: Omit<ComponentProps<typeof Choice>, "readOnly">) {
  const busy = useBusy();
  return (
    <Choice
      {...rest}
      readOnly={false}
      onChoose={(value) => {
        if (!busy) onChoose(value);
      }}
    />
  );
}

interface Invalid {
  id: string;
  "aria-invalid"?: true;
  "aria-describedby"?: string;
}

function GoalFields({
  goal,
  metrics,
  invalid,
  onChange,
}: {
  goal: Goal;
  metrics: Metrics;
  invalid: (at: string) => Invalid;
  onChange: (goal: Goal) => void;
}) {
  return (
    <>
      <FormChoice
        {...invalid("metric")}
        label="What should be best"
        empty="Choose a result"
        value={goal.metric}
        options={metrics}
        onChoose={(metric) => onChange({ ...goal, metric })}
      />
      <FormChoice
        {...invalid("sense")}
        label="Smaller or larger"
        empty="Choose smaller or larger"
        value={goal.sense}
        options={SENSES}
        onChoose={(sense) => onChange({ ...goal, sense })}
      />
    </>
  );
}

/** "Add objective". */
export function GoalForm({ metrics, writes, onDone }: Omit<FormProps, "model">) {
  const id = useId();
  const [goal, setGoal] = useState<Goal>({ metric: "", sense: "" });
  return (
    <CompleteForm
      id={id}
      name="New objective"
      label="add an objective"
      missing={goalMissing(
        goal,
        metrics.map(([name]) => name),
      )}
      plan={addGoalPlan(goal)}
      writes={writes}
      onDone={onDone}
    >
      {(invalid) => (
        <fieldset className="group">
          <legend className="field-label">What should be best</legend>
          <GoalFields goal={goal} metrics={metrics} invalid={invalid} onChange={setGoal} />
        </fieldset>
      )}
    </CompleteForm>
  );
}

/** "Search for the best parameter values", until it is saved. */
export function SearchForm({
  model,
  metrics,
  writes,
  experiment,
  onDone,
}: FormProps & { experiment: Experiment }) {
  const id = useId();
  const [draft, setDraft] = useState(NEW_SEARCH);
  const change = (part: Partial<SearchDraft>) => setDraft({ ...draft, ...part });
  const setRange = (name: string, range: Partial<Range>) =>
    change({ ranges: new Map(draft.ranges).set(name, { ...draft.ranges.get(name), ...range }) });
  const objective = objectiveOf(model, draft);
  const objectives = listOf<MetricObjective>(model, "objectives");
  return (
    <CompleteForm
      id={id}
      name="Search for the best parameter values"
      label="set up the search"
      missing={searchMissing(
        model,
        draft,
        metrics.map(([name]) => name),
      )}
      plan={addSearchPlan(experiment.id, draft)}
      writes={writes}
      onDone={onDone}
    >
      {(invalid) => (
        <>
          <fieldset className="group">
            <legend className="field-label">What should be best</legend>
            {objective === null ? (
              <GoalFields
                goal={draft.goal}
                metrics={metrics}
                invalid={invalid}
                onChange={(goal) => change({ goal })}
              />
            ) : (
              <FormChoice
                {...invalid("objective")}
                label="Objective of the search"
                value={objective}
                options={idsOf(model, "objectives").map((name) => {
                  const found = objectives.find((item) => item?.id === name);
                  const least = found?.sense === "minimize" ? "smaller" : "larger";
                  return [name, `${name}: ${metricWords(shown(found?.metric))}, ${least}`] as const;
                })}
                onChoose={(chosen) => change({ objective: chosen })}
              />
            )}
          </fieldset>
          <Ranges
            model={model}
            draft={draft}
            invalid={invalid}
            onChange={setRange}
            experiment={experiment}
          />
          <LimitFields
            limit={draft.limit}
            metrics={metrics}
            invalid={invalid}
            timeUnit={splitQuantity(experiment.length)?.unit ?? "min"}
            onChange={(limit) => change({ limit })}
          />
        </>
      )}
    </CompleteForm>
  );
}

function Ranges({
  model,
  draft,
  invalid,
  onChange,
  experiment,
}: {
  model: Model;
  draft: SearchDraft;
  invalid: (at: string) => Invalid;
  onChange: (name: string, range: Partial<Range>) => void;
  experiment: Experiment;
}) {
  const { scenarios, names } = searchedInScenarios(experiment, tickedNames(model, draft));
  const ranges = rangesOf(model, draft);
  const busy = useBusy();
  const { id: rangesId, ...said } = invalid("ranges");
  return (
    <fieldset id={rangesId} tabIndex={-1} className="group" {...said}>
      <legend className="field-label">What may change</legend>
      {ranges.length === 0 ? (
        <p className="hint">
          The model has no parameters yet. Add one in the Parameters panel of the canvas, and use it
          for a setting of a block.
        </p>
      ) : null}
      {ranges.map(([name, range]) => (
        <div key={name} className="range-row">
          <label className="tick">
            <input
              type="checkbox"
              checked={range.ticked}
              {...lock(false, busy)}
              onChange={(event) => {
                if (!busy) onChange(name, { ticked: event.target.checked });
              }}
            />
            <span className="mono">{name}</span>
          </label>
          <span className="hint">now {shown(parameterOf(model, name)?.value)}</span>
          <span className="limit-row">
            {(["min", "max"] as const).map((end) => {
              const { id, ...invalidEnd } = invalid(`${end}:${name}`);
              return (
                <span key={end} className="range-end">
                  <label htmlFor={id}>{end === "min" ? "Min" : "Max"}</label>
                  <input
                    id={id}
                    aria-label={`${end === "min" ? "Min" : "Max"} of ${name}`}
                    value={range[end]}
                    readOnly={busy}
                    {...invalidEnd}
                    onChange={(event) =>
                      onChange(name, { ticked: true, [end]: event.target.value })
                    }
                  />
                </span>
              );
            })}
          </span>
        </div>
      ))}
      {scenarios.length === 0 ? null : (
        <p className="hint">
          {scenarios.length === 1 ? "Scenario" : "Scenarios"} {scenarios.join(", ")}{" "}
          {scenarios.length === 1 ? "sets" : "set"} {names.join(", ")}, which the search changes.
          Once this is saved, choose between comparing the options and searching.
        </p>
      )}
    </fieldset>
  );
}

function LimitFields({
  limit,
  metrics,
  invalid,
  timeUnit,
  onChange,
}: {
  limit: SearchDraft["limit"];
  metrics: Metrics;
  invalid: (at: string) => Invalid;
  /** The unit a limit on a time is offered in: the experiment's own. */
  timeUnit: string;
  onChange: (limit: SearchDraft["limit"]) => void;
}) {
  const busy = useBusy();
  const units = limitUnits(limit.metric);
  return (
    <fieldset className="group">
      <legend className="field-label">A limit to keep to (optional)</legend>
      <FormChoice
        {...invalid("limit-metric")}
        label="Metric of the limit"
        value={limit.metric}
        options={[["", "No limit"], ...metrics]}
        onChoose={(metric) => {
          const offered = limitUnits(metric);
          const first = offered?.includes(timeUnit) ? timeUnit : (offered?.[0] ?? "");
          onChange({ ...limit, metric, unit: offered?.includes(limit.unit) ? limit.unit : first });
        }}
      />
      {limit.metric === "" ? null : (
        <span className="limit-row">
          <FormChoice
            label="The limit must be"
            value={limit.op}
            options={OPS}
            onChoose={(op) => onChange({ ...limit, op })}
          />
          <input
            {...invalid("value")}
            aria-label="Value of the limit"
            value={limit.value}
            readOnly={busy}
            onChange={(event) => onChange({ ...limit, value: event.target.value })}
          />
          {units === null ? null : (
            <FormChoice
              label="Unit of the limit"
              value={limit.unit}
              options={units.map((unit) => [unit, unitLabel(unit)] as const)}
              onChoose={(unit) => onChange({ ...limit, unit })}
            />
          )}
        </span>
      )}
    </fieldset>
  );
}
