/**
 * What is typed on the Experiment screen while another change is saved: it waits its turn
 * (`canvas/waiting.ts`; issue 872), and finds its experiment, its scenario or its row as the model
 * is then. Pure.
 */
import type { Experiment, Model } from "../api/types";
import { nameRefusal } from "../canvas/identifiers";
import { shown } from "../canvas/model";
import { editsWrite } from "../canvas/plans";
import { type Commit, type FieldName, GONE_WHY, itemNow } from "../canvas/waiting";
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
  plan: ModelPlan,
  refuses?: (now: Experiment, model: Model) => string | null,
): Commit {
  return {
    field,
    typed,
    plan: editsWrite(label, plan),
    gone: (model) => {
      const now = experimentIn(model, id);
      return now === undefined ? GONE_WHY : (refuses?.(now, model) ?? null);
    },
  };
}

/** Why a scenario's change is not made: it would send back a value that the screen rounded. */
export const roundedWhy = (name: string) =>
  `a scenario sets ${name} to a whole number too large for this screen to keep exactly. Change that value first, or make this change in the model file or with an assistant.`;

/** The scenarios of an experiment as drawn, and the place of one of them. */
export interface ScenarioAt {
  experiment: Experiment;
  index: number;
}

const idsIn = (experiment: Experiment | undefined) => scenariosOf(experiment).map(({ id }) => id);

/** A change to one scenario, which the write before may have renamed; `plan` is given its name. */
export function scenarioCommit(
  { experiment, index }: ScenarioAt,
  given: Typed,
  plan: (scenario: string) => ModelPlan,
  {
    typedName,
    refuses,
  }: { typedName?: string; refuses?: (others: string[]) => string | null } = {},
): Commit {
  const drawn = idsIn(experiment);
  const nameNow = (model: Model): string | undefined => {
    const now = idsIn(experimentIn(model, experiment.id));
    return now[itemNow(drawn, index, now)];
  };
  const planNow: ModelPlan = (model) => {
    const name = nameNow(model);
    return name === undefined ? null : plan(name)(model);
  };
  return experimentCommit(experiment.id, given, planNow, (now, model) => {
    const name = nameNow(model);
    if (name === undefined) return GONE_WHY;
    const refused = refuses?.(idsIn(now).filter((id) => id !== name)) ?? null;
    if (refused !== null) return refused;
    const rounded = roundedIn(planNow(model), typedName);
    return rounded === null ? null : `It was not changed, as ${roundedWhy(rounded)}`;
  });
}

/** The field `key` of a scenario. */
export function scenarioField(
  experiment: string,
  key: string,
  words: string,
  scenario: string,
): FieldName {
  return experimentField(experiment, `scenario ${scenario} ${key}`, `${words} in ${scenario}`);
}

/** The field `words` of an objective or a constraint, which it names. */
export function goalField(list: "objectives" | "constraints", words: string): FieldName {
  return { place: `${list} ${words}`, words };
}

/** Why a name cannot be one's own any more: another has taken it since. */
export const takenWhy = (name: string, others: readonly string[], what: string) =>
  nameRefusal(name, others, what)?.why ?? null;

/** The name of each item of a list, "" for one without. */
const namesIn = (model: Model, key: "objectives" | "constraints") =>
  listOf<{ id?: unknown } | null>(model, key).map((item) => shown(item?.id));

/** A change to the item `index` of a list of the model, with its place then. */
export function goalCommit(
  drawn: Model,
  key: "objectives" | "constraints",
  index: number,
  { field, typed, label }: Typed,
  plan: (at: number) => ModelPlan,
  refuses?: (others: string[]) => string | null,
): Commit {
  const before = namesIn(drawn, key);
  const at = (model: Model) => itemNow(before, index, namesIn(model, key));
  return {
    field,
    typed,
    plan: (model) => (at(model) < 0 ? null : editsWrite(label, plan(at(model)))(model)),
    gone: (model) => {
      const now = at(model);
      if (now < 0) return GONE_WHY;
      return refuses?.(namesIn(model, key).filter((_, place) => place !== now)) ?? null;
    },
  };
}
