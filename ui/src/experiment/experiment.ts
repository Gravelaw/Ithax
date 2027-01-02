/**
 * Reading a `process` model's experiments, scenarios, objectives and constraints, and
 * building the edits of the Experiment screen (spec 1 "Experiments", "Metric names"; spec 3
 * "Model edits": `set_experiment`, `remove_experiment_field`, `set_scenario`, `remove_scenario`, `set_path` and
 * `remove_path` on `/experiments/<n>/search`, `/objectives` and `/constraints`).
 *
 * Every plan is built from the model the session shows when it sends the write, so an
 * index into a list is the index in that model. Nothing here judges a value: text that is
 * not a number is sent as typed, and the service's issues say what is wrong with it.
 */
import type { ComponentType, Edit, Experiment, Model } from "../api/types";
import { identifier } from "../canvas/identifiers";
import {
  components,
  experimentEntries,
  experiments,
  parameterNames,
  parameterOf,
  pointer,
  readNumber,
  type Scenario,
  scenariosOf,
  searchedBy,
} from "../canvas/model";
import { isDeterministic, notationOf } from "../canvas/notations/registry";
import { hasOwn, own, record, setOwn } from "../canvas/own";
import { moved } from "../components/RowOrder";
import { exactQuantity } from "../results/display";

/** A plan built from the model shown: the edits, or `null` to send nothing. */
export type ModelPlan = (model: Model) => Edit[] | null;

/** The experiment fields the screen edits, and what each holds (spec 1 "Experiments"). */
export type FieldKind = "quantity" | "integer" | "number";

export interface ExperimentField {
  key:
    | "length"
    | "time_step"
    | "warmup"
    | "replications"
    | "seed"
    | "confidence"
    | "record_interval";
  kind: FieldKind;
  /** The plain words of the label (`design-system.md` "Type", Plain words). */
  label: string;
  /** The technical term, shown under the field and on hover. */
  term: string;
  required: boolean;
  /** What an empty field means. */
  empty?: string;
}

export const FIELDS: readonly ExperimentField[] = [
  {
    key: "length",
    kind: "quantity",
    label: "Run length",
    term: "Length: the time each run simulates",
    required: true,
  },
  {
    key: "warmup",
    kind: "quantity",
    label: "Settling-in time",
    term: "Warm-up; less than the run length",
    required: false,
    empty: "Empty: 0 s",
  },
  {
    key: "replications",
    kind: "integer",
    label: "Repeat runs",
    term: "Replications; at least 2",
    required: false,
    empty: "Empty: 30",
  },
  {
    key: "seed",
    kind: "integer",
    label: "Seed",
    term: "Starting point of the random numbers",
    required: false,
    empty: "Empty: chosen at random",
  },
  {
    key: "confidence",
    kind: "number",
    label: "Sure of the likely range",
    term: "Confidence level, between 0 and 1",
    required: false,
    empty: "Empty: 0.95",
  },
  {
    key: "record_interval",
    kind: "quantity",
    label: "Record interval",
    term: "Time between recorded values",
    required: false,
    empty: "Empty: run length / 200",
  },
];

const TIME_STEP: ExperimentField = {
  key: "time_step",
  kind: "quantity",
  label: "Time step",
  term: "The run moves forward by this much at a time; the run length is a whole number of steps",
  required: true,
};

/** What an empty record interval means when a run goes by steps (spec 5 "Stepped domains"). */
const STEPPED_EMPTY =
  "Empty: a whole number of steps, for at most 200 recorded values after the first";

/** What a deterministic domain has no use for: every run gives the same numbers (spec 5). */
const FOR_CHANCE: readonly string[] = ["warmup", "replications"];

/**
 * The fields of an experiment of `model`: those its domain allows. The service takes no edit of a
 * file that holds another (E186), so one is named by its issue and has no field.
 */
export function fieldsOf(model: Model): readonly ExperimentField[] {
  const all = notationOf(model.domain).stepped
    ? FIELDS.flatMap((field) =>
        field.key === "length"
          ? [field, TIME_STEP]
          : [field.key === "record_interval" ? { ...field, empty: STEPPED_EMPTY } : field],
      )
    : FIELDS;
  return isDeterministic(model.domain) ? all.filter(({ key }) => !FOR_CHANCE.includes(key)) : all;
}

/**
 * Adds the experiment `id`. In a stepped domain it takes the `length` and `time_step` of the
 * experiment shown, `from`, so that its length is a whole number of steps; without both, the
 * service gives them (spec 3 "Model edits").
 */
export function addExperimentPlan(id: string, from: string | undefined): ModelPlan {
  return (model) => {
    if (experiments(model).some((item) => item.id === id)) return null;
    const shown = from === undefined ? undefined : experimentIn(model, from);
    const length = shown && own(shown, "length");
    const time_step = shown && own(shown, "time_step");
    const copied =
      notationOf(model.domain).stepped && length !== undefined && time_step !== undefined;
    return [{ edit: "set_experiment", id, ...(copied ? { length, time_step } : {}) }];
  };
}

export function experimentIn(model: Model, id: string): Experiment | undefined {
  return experiments(model).find((item) => item.id === id);
}

/** `/experiments/<n>`, the first experiment with that id (spec 3 "Model edits", Order), by the
 * file's own list, which counts the entries that cannot be read. */
export function experimentPointer(model: Model, id: string): string | null {
  const index = experimentEntries(model).findIndex((item) => own(item, "id") === id);
  return index < 0 ? null : `/experiments/${index}`;
}

/**
 * A typed value as the field's kind writes it: a time as typed text (`"200 h"`), a number
 * as a JSON number when it follows spec 1's number grammar. A whole number too large for
 * the interface to hold exactly (beyond 2⁵³ − 1) is sent as typed, so it is never rounded.
 */
export function typedValue(kind: FieldKind | "quantity-parameter", text: string): unknown {
  const trimmed = text.trim();
  if (kind === "quantity" || kind === "quantity-parameter") return trimmed;
  return readNumber(trimmed);
}

/** `set_experiment` of one field, when the experiment is in the model shown. */
export function setFieldPlan(id: string, key: string, value: unknown): ModelPlan {
  return (model) => {
    if (experimentIn(model, id) === undefined) return null;
    const edit = { edit: "set_experiment", id } as Edit & Record<string, unknown>;
    setOwn(edit, key, value);
    return [edit];
  };
}

/** `remove_experiment_field` of one field the experiment holds (issue 262). */
export function clearFieldPlan(id: string, key: string): ModelPlan {
  return (model) => {
    const found = experimentIn(model, id);
    if (found === undefined || !hasOwn(found, key)) return null;
    return [{ edit: "remove_experiment_field", id, field: key }];
  };
}

/** `<prefix>_<n>`, `n` one more than the highest number of an id of that form. */
export function nextName(taken: readonly string[], prefix: string): string {
  const pattern = new RegExp(`^${prefix}_(\\d+)$`);
  let highest = 0;
  for (const id of taken) {
    const found = pattern.exec(id);
    if (found) highest = Math.max(highest, Number(found[1]));
  }
  return identifier(`${prefix}_${highest + 1}`, taken, prefix);
}

/** The parameters a scenario table shows: every parameter, then any other name a set holds. */
export function scenarioColumns(model: Model, scenarios: readonly Scenario[]): string[] {
  const names = parameterNames(model);
  for (const scenario of scenarios) {
    for (const name of Object.keys(scenario.set)) if (!names.includes(name)) names.push(name);
  }
  return names;
}

/** The kind a parameter's values are written in: a time as text, else a number. */
export function parameterKind(model: Model, name: string): FieldKind | "quantity-parameter" {
  const type = parameterOf(model, name)?.type;
  return type === "quantity" ? "quantity-parameter" : type === "integer" ? "integer" : "number";
}

/**
 * `set_scenario` with one parameter's value changed, or left out when `value` is
 * `undefined` (the scenario then uses the model's value). The rest of `set` is kept.
 */
export function scenarioValuePlan(
  experimentId: string,
  scenarioId: string,
  name: string,
  value: unknown,
): ModelPlan {
  return (model) => {
    const scenario = scenariosOf(experimentIn(model, experimentId)).find(
      (item) => item.id === scenarioId,
    );
    if (scenario === undefined) return null;
    if (value === undefined && !hasOwn(scenario.set, name)) return null;
    const set = record<unknown>();
    for (const [key, held] of Object.entries(scenario.set)) {
      if (key !== name) setOwn(set, key, held);
    }
    if (value !== undefined) setOwn(set, name, value);
    return [{ edit: "set_scenario", experiment_id: experimentId, id: scenarioId, set }];
  };
}

/** A new scenario with an empty `set`, unless the experiment already has one of that id. */
export function addScenarioPlan(experimentId: string, scenarioId: string): ModelPlan {
  return (model) => {
    const experiment = experimentIn(model, experimentId);
    if (experiment === undefined) return null;
    if (scenariosOf(experiment).some((item) => item.id === scenarioId)) return null;
    return [{ edit: "set_scenario", experiment_id: experimentId, id: scenarioId, set: {} }];
  };
}

/**
 * The parameter of the first value a batch's `set_scenario` edits would send back rounded: a
 * whole number beyond 2⁵³ − 1, which reading the model's JSON may already have changed.
 * `set_scenario` replaces a whole `set`, and no edit renames or moves a scenario, so a change of
 * one sends values nobody typed. `typed` is the parameter whose value was typed just now, which
 * is sent as meant.
 */
export function roundedIn(edits: readonly Edit[] | null, typed?: string): string | null {
  for (const edit of edits ?? []) {
    if (edit.edit !== "set_scenario") continue;
    for (const [name, value] of Object.entries(edit.set)) {
      if (name !== typed && Number.isInteger(value) && !Number.isSafeInteger(value)) {
        return name;
      }
    }
  }
  return null;
}

/** Whether every scenario held can be read and has an id of its own, so edits can name each. */
export function named(experiment: Experiment): boolean {
  const ids = new Set(scenariosOf(experiment).map((item) => item.id));
  const { scenarios: held } = experiment;
  return Array.isArray(held) && ids.size === held.length;
}

/** Whether the scenarios' order can be changed: two or more, each with an id of its own. */
export function canOrder(experiment: Experiment): boolean {
  return scenariosOf(experiment).length > 1 && named(experiment);
}

/** The edits that put `ordered`, scenarios the experiment holds, last and in that order. */
function setAgain(experimentId: string, ordered: readonly Scenario[]): Edit[] {
  const at = { experiment_id: experimentId };
  return ordered.map(({ id, set }) => ({ edit: "set_scenario", ...at, id, set }));
}

function removal(experimentId: string, scenarios: readonly Scenario[]): Edit[] {
  return scenarios.map(({ id }) => ({ edit: "remove_scenario", experiment_id: experimentId, id }));
}

/** Whether a value a scenario sets is the parameter's own, a time or a rate in any unit. */
function sameSetting(one: unknown, other: unknown): boolean {
  const written = exactQuantity(one);
  return one === other || (written !== null && written === exactQuantity(other));
}

/** Whether a scenario runs the model as written: it sets nothing, or only what is there. */
export function isAsWritten(model: Model, scenario: Scenario): boolean {
  return Object.entries(scenario.set).every(([name, value]) =>
    sameSetting(value, parameterOf(model, name)?.value),
  );
}

/**
 * Adds the model as written to the options: a scenario `baseline` (or `baseline_2`, ...) with
 * an empty `set`, as "Try a change" does. It goes first, so that each difference is a change
 * from today; the others are removed and set again after it, in one batch (issue 695).
 */
export function addWrittenPlan(experimentId: string): ModelPlan {
  return (model) => {
    const experiment = experimentIn(model, experimentId);
    if (experiment === undefined) return null;
    const others = scenariosOf(experiment);
    const taken = ["default", ...others.map((item) => item.id)];
    const written = { id: identifier("baseline", taken, "baseline"), set: {} };
    if (!named(experiment)) return setAgain(experimentId, [written]);
    return [...removal(experimentId, others), ...setAgain(experimentId, [written, ...others])];
  };
}

/**
 * Moves scenario `from` to be scenario `to`. `set_scenario` puts a new scenario last, so those
 * from the first place that changes are removed and set again in their new order, as one batch.
 */
export function moveScenarioPlan(experimentId: string, from: number, to: number): ModelPlan {
  return (model) => {
    const experiment = experimentIn(model, experimentId);
    if (experiment === undefined || from === to || !canOrder(experiment)) return null;
    const ordered = moved(scenariosOf(experiment), from, to).slice(Math.min(from, to));
    return [...removal(experimentId, ordered), ...setAgain(experimentId, ordered)];
  };
}

/**
 * Renames a scenario in place, its `set` kept: no edit renames one, so it and those below it
 * are removed and set again, as one batch (issue 798). Nothing else in a model names a scenario
 * (spec 1), and a finished run keeps the name it ran with.
 */
export function renameScenarioPlan(experimentId: string, from: string, to: string): ModelPlan {
  return (model) => {
    const experiment = experimentIn(model, experimentId);
    if (experiment === undefined || !named(experiment)) return null;
    const scenarios = scenariosOf(experiment);
    const at = scenarios.findIndex((item) => item.id === from);
    if (at < 0 || scenarios.some((item) => item.id === to)) return null;
    const [renamed, ...below] = scenarios.slice(at) as [Scenario, ...Scenario[]];
    const again = [{ ...renamed, id: to }, ...below];
    return [...removal(experimentId, [renamed, ...below]), ...setAgain(experimentId, again)];
  };
}

/** The item types that a server or a sink tells apart (issue 1164). */
function itemTypes(params: unknown): string[] {
  return Object.keys(own<object>(own(params, "types"), "each") ?? {});
}

/** The metric names objectives and constraints may use (spec 1 "Metric names"). */
export function metricNames(model: Model, types: Record<string, ComponentType>): string[] {
  const names: string[] = [];
  for (const component of components(model)) {
    const type = own<ComponentType>(types, component.type);
    const measures = [...(type?.metrics ?? [])];
    for (const [setting, metric] of Object.entries(type?.metrics_if ?? {})) {
      const isGiven = (component.params?.[setting] ?? null) !== null;
      if (isGiven) measures.push(metric);
    }
    for (const [setting, metrics] of Object.entries(type?.metrics_with ?? {})) {
      if ((component.params?.[setting] ?? null) !== null) measures.push(...metrics);
    }
    const ofTypes = (type?.metrics_by_type ?? []).filter((metric) => measures.includes(metric));
    for (const name of itemTypes(component.params)) {
      measures.push(...ofTypes.map((metric) => `${name}.${metric}`));
    }
    names.push(...measures.map((measure) => `${component.id}.${measure}`));
  }
  names.push("model.wip.mean", "model.wip.start", "model.wip.end");
  return names;
}

export interface MetricObjective {
  id: unknown;
  metric: unknown;
  sense: unknown;
}

export interface MetricConstraint {
  id: unknown;
  metric: unknown;
  op: unknown;
  value: unknown;
}

export function listOf<T>(model: Model, key: "objectives" | "constraints"): T[] {
  const listed = own(model, key);
  return Array.isArray(listed) ? (listed as T[]) : [];
}

/** Appends an item to `/objectives` or `/constraints`, creating the list when absent. */
export function appendPlan(key: "objectives" | "constraints", item: unknown): ModelPlan {
  return (model) =>
    Array.isArray(own(model, key))
      ? [{ edit: "set_path", path: `/${key}/-`, value: item }]
      : [{ edit: "set_path", path: `/${key}`, value: [item] }];
}

/** Ids of the items of `/objectives` or `/constraints`, for a new one's name. */
export function idsOf(model: Model, key: "objectives" | "constraints"): string[] {
  return listOf<{ id?: unknown }>(model, key)
    .map((item) => item?.id)
    .filter((id): id is string => typeof id === "string");
}

/** `set_path` or `remove_path` at `rest` inside an experiment's `search`. */
export function searchPlan(
  experimentId: string,
  rest: readonly string[],
  value: unknown | undefined,
): ModelPlan {
  return (model) => {
    const at = experimentPointer(model, experimentId);
    const search = experimentIn(model, experimentId)?.search;
    if (at === null) return null;
    const path = `${at}/search${pointer(rest)}`;
    if (value !== undefined) return [{ edit: "set_path", path, value }];
    // Removing what is not there would be refused; nothing is sent.
    let here: unknown = search;
    for (const segment of rest) here = own(here, segment);
    return here === undefined ? null : [{ edit: "remove_path", path }];
  };
}

/**
 * Keeps the search and takes the parameters it changes out of the options (issue 824): what is
 * left of each is what the search finds the best setting for. Options that are then the same are
 * one, and one alone that sets nothing is the model as written, which needs none.
 */
export function searchOptionsPlan(experimentId: string): ModelPlan {
  return (model) => {
    const experiment = experimentIn(model, experimentId);
    const searched = searchedBy(model, experiment);
    const scenarios = scenariosOf(experiment);
    if (!scenarios.some(({ set }) => searched.some((name) => hasOwn(set, name)))) return null;
    const left = scenarios.map(({ id, set }) => {
      const rest = record<unknown>();
      for (const [name, value] of Object.entries(set)) {
        if (!searched.includes(name)) setOwn(rest, name, value);
      }
      return { id, set: rest };
    });
    const isSame = (one: Scenario, other: Scenario) => {
      const names = Object.keys(one.set);
      return (
        names.length === Object.keys(other.set).length &&
        names.every(
          (name) => hasOwn(other.set, name) && sameSetting(one.set[name], other.set[name]),
        )
      );
    };
    const first = left.filter((one, at) => left.findIndex((other) => isSame(one, other)) === at);
    const [only] = first;
    const isOne = first.length === 1 && only !== undefined && Object.keys(only.set).length === 0;
    const kept = isOne ? [] : first;
    const changed = kept.filter((one) =>
      scenarios.some(
        ({ id, set }) => id === one.id && Object.keys(set).length !== Object.keys(one.set).length,
      ),
    );
    return [
      ...setAgain(experimentId, changed),
      ...removal(
        experimentId,
        left.filter((one) => !kept.includes(one)),
      ),
    ];
  };
}

/**
 * Renames objective `index`: its `id`, and in the same batch every search that names it,
 * unless another objective already has the new name (the service then reports the
 * duplicate, and no search is moved to the other objective).
 */
export function renameObjectivePlan(index: number, name: string): ModelPlan {
  return (model) => {
    const objectives = listOf<{ id?: unknown }>(model, "objectives");
    const old = objectives[index]?.id;
    if (objectives[index] === undefined || old === name) return null;
    const edits: Edit[] = [{ edit: "set_path", path: `/objectives/${index}/id`, value: name }];
    if (typeof old !== "string" || objectives.some((item) => item?.id === name)) return edits;
    experimentEntries(model).forEach((experiment, at) => {
      if (own<{ objective?: unknown }>(experiment, "search")?.objective === old) {
        edits.push({ edit: "set_path", path: `/experiments/${at}/search/objective`, value: name });
      }
    });
    return edits;
  };
}

/**
 * The search note: which selection the search will use after its search stage, and why
 * (spec 2 "Selection"; `ithax.runs.ranking`; issue 417). With an indifference zone and no
 * constraints, Kim and Nelson's procedure selects the best of the settings compared (it
 * needs 2 to 500 of them); otherwise the best candidates are confirmed, with no guarantee.
 * `zone` is the zone as written, `null` without one. A sketch preview never runs KN (spec 2
 * "Fidelity for process models"; review of pull request 470): it confirms with at most 5.
 */
export function selectionNote(
  zone: string | null,
  constrained: boolean,
  repeats: string,
  sketch = false,
): string {
  if (sketch) {
    return "The best candidates are run again with at most 5 repeat runs, as this is a sketch preview, before the result is reported. A sketch preview gives no correct-selection guarantee; run at Standard fidelity for one.";
  }
  const confirmed = `The best candidates are run again with the experiment's ${repeats} repeat runs before the result is reported.`;
  if (zone === null) {
    return `${confirmed} With no indifference zone, the choice carries no guarantee of being the best.`;
  }
  if (constrained) {
    return `${confirmed} The model has constraints, so the indifference zone of ${zone} is not used and the choice carries no guarantee of being the best.`;
  }
  return (
    `With an indifference zone of ${zone} and no constraints, Kim and Nelson's procedure picks ` +
    `the best of the settings compared (when there are 2 to 500 of them); it and the starting ` +
    `values are then run again with the experiment's ${repeats} repeat runs before the result is reported.`
  );
}
