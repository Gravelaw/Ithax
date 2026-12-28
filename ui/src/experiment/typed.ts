/**
 * What is typed on the Experiment screen while another change is saved: it waits its turn
 * (`canvas/waiting.ts`; issue 872), and finds its experiment, its scenario or its row as the model
 * is then. Pure.
 */
import type { Experiment, Model } from "../api/types";
import { nameRefusal } from "../canvas/identifiers";
import { shown } from "../canvas/model";
import { editsWrite } from "../canvas/plans";
import { OBJECTIVES, type RowKeys, scenariosIn } from "../canvas/rows";
import { type Commit, type FieldName, GONE_WHY, innerKey, innerRow } from "../canvas/waiting";
import { experimentIn, listOf, type ModelPlan, roundedIn, scenariosOf } from "./experiment";

/** A field of the screen, and what was typed in it. */
export interface Typed {
  field: FieldName;
  typed: string;
  label: string;
}

/** The field `key` of an experiment, called `words` in a notice. */
export function experimentField(id: string, key: string, words: string): FieldName {
  return { place: `experiment ${id} ${key}`, words: `${words} of ${id}` };
}

/** A change to the experiment `id`; `refuses` says why it cannot be made of it as it then is. */
export function experimentCommit(
  id: string,
  { field, typed, label }: Typed,
  plan: (model: Model, keys: RowKeys) => ReturnType<ModelPlan>,
  refuses?: (now: Experiment, model: Model, keys: RowKeys) => string | null,
): Commit {
  return {
    field,
    typed,
    plan: (model, keys) => editsWrite(label, (shown) => plan(shown, keys))(model),
    gone: (model, keys) => {
      const now = experimentIn(model, id);
      return now === undefined ? GONE_WHY : (refuses?.(now, model, keys) ?? null);
    },
  };
}

/** Why a scenario's change is not made: it would send back a value that the screen rounded. */
export const roundedWhy = (name: string) =>
  `a scenario sets ${name} to a whole number too large for this screen to keep exactly. Change that value first, or make this change in the model file or with an assistant.`;

/** A scenario of an experiment as drawn: its name, its place and the keys of the rows. */
export interface ScenarioAt {
  experiment: Experiment;
  id: string;
  index: number;
  keys: RowKeys;
}

const idsIn = (experiment: Experiment | undefined) => scenariosOf(experiment).map(({ id }) => id);

/** A change to one scenario, which the write before may have renamed; `plan` is given its name. */
export function scenarioCommit(
  { experiment, index, keys: drawn }: ScenarioAt,
  given: Typed,
  plan: (scenario: string) => ModelPlan,
  {
    typedName,
    refuses,
  }: { typedName?: string; refuses?: (others: string[]) => string | null } = {},
): Commit {
  const nameNow = (model: Model, keys: RowKeys): string | undefined =>
    idsIn(experimentIn(model, experiment.id))[
      innerRow(drawn, scenariosIn(experiment.id), index, keys)
    ];
  const planNow = (model: Model, keys: RowKeys) => {
    const name = nameNow(model, keys);
    return name === undefined ? null : plan(name)(model);
  };
  return experimentCommit(experiment.id, given, planNow, (now, model, keys) => {
    const name = nameNow(model, keys);
    if (name === undefined) return GONE_WHY;
    const refused = refuses?.(idsIn(now).filter((id) => id !== name)) ?? null;
    if (refused !== null) return refused;
    const rounded = roundedIn(planNow(model, keys), typedName);
    return rounded === null ? null : `It was not changed, as ${roundedWhy(rounded)}`;
  });
}

/** The field `key` of a scenario, called `words` in a notice. */
export function scenarioField(at: ScenarioAt, key: string, words: string): FieldName {
  const { experiment, id, index, keys } = at;
  return experimentField(
    experiment.id,
    `scenario ${innerKey(keys, scenariosIn(experiment.id), index)} ${key}`,
    `${words} in ${id}`,
  );
}

type Goals = "objectives" | "constraints";
/** An objective or a constraint as drawn: its list, its place in it and the keys of the rows. */
export interface GoalAt {
  list: Goals;
  index: number;
  keys: RowKeys;
}

/** The key of each row of `list`: the limits are rows of the model's own. */
const goalKeys = (keys: RowKeys, list: Goals): RowKeys =>
  list === "objectives" ? keys : { ...keys, inside: { [list]: keys.constraints } };

export const goalKey = ({ list, index, keys }: GoalAt): string =>
  innerKey(goalKeys(keys, list), list === "objectives" ? OBJECTIVES : list, index);

/** The field `key` of an objective or a constraint, called `words` in a notice. */
export function goalField(at: GoalAt, key: string, words: string): FieldName {
  return { place: `${at.list} ${goalKey(at)} ${key}`, words };
}

/** Why a name cannot be one's own any more: another has taken it since. */
export const takenWhy = (name: string, others: readonly string[], what: string) =>
  nameRefusal(name, others, what)?.why ?? null;

/** The name of each item of a list, "" for one without. */
const namesIn = (model: Model, key: Goals) =>
  listOf<{ id?: unknown } | null>(model, key).map((item) => shown(item?.id));

/** A change to an objective or a constraint, with its place then. */
export function goalCommit(
  { list, index, keys: drawn }: GoalAt,
  { field, typed, label }: Typed,
  plan: (at: number) => ModelPlan,
  refuses?: (others: string[]) => string | null,
): Commit {
  const at = (keys: RowKeys) => innerRow(goalKeys(drawn, list), list, index, goalKeys(keys, list));
  return {
    field,
    typed,
    plan: (model, keys) => (at(keys) < 0 ? null : editsWrite(label, plan(at(keys)))(model)),
    gone: (model, keys) => {
      const now = at(keys);
      if (now < 0) return GONE_WHY;
      return refuses?.(namesIn(model, list).filter((_, place) => place !== now)) ?? null;
    },
  };
}
