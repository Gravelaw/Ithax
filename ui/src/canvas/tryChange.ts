/**
 * "Try a change" (`docs/design/canvas-interactions.md` "Trying a change"; AKS-136 reading 17,
 * built at AKS-120): beside a number or time field in the side panel, one action makes the
 * field a parameter and adds a scenario that sets the parameter to the value tried, on the
 * experiment chosen for Run. It is one batch of edits, so one write and one undo
 * step under the one-write rule, built from the model shown:
 *
 * 1. `set_parameter` creating a parameter named from the block and the field
 *    (`till_service_mean`, then `_2`, `_3` when taken; `identifiers.ts` keeps every
 *    generated id within spec 1's identifier rule) with the field's value and the type
 *    the field takes (`quantity` for a time, `integer` for a whole number, else `number`);
 * 2. `set_setting` linking the field to it (`{"$param": ...}`) at the field itself;
 * 3. when the experiment has no scenarios of its own, `set_scenario` adding `baseline` (or
 *    `baseline_2`, ...) with an empty `set`, so the current model stays one side of the
 *    comparison;
 * 4. `set_scenario` adding the option, its id made from the name typed (an identifier:
 *    lower case, other characters as `_`), never one already taken or `default`.
 *
 * A block and the shifts of its schedule each have a `capacity`, and the units at work are the
 * smaller of the two (spec 2 "Schedule"), so raising one alone can change nothing. The option
 * then raises the other too (`alongside`; issue 1035), each with its own parameter.
 *
 * A field already linked to a parameter adds only the scenarios. Where the experiment's search
 * changes that parameter, the batch turns the search off too, which the form says before it is
 * sent (issue 824): the option's value would otherwise be replaced by the best one found.
 */
import type { Component, Edit, Model } from "../api/types";
import { identifier } from "./identifiers";
import {
  components,
  experimentEntries,
  experiments,
  parameterNames,
  parameterOf,
  paramOf,
  pointer,
  readNumber,
  searchedBy,
  settingEdit,
  valueAt,
} from "./model";

export type ParameterKind = "quantity" | "integer" | "number";

/** The value tried, as the parameter's type writes it. */
export function triedValue(type: unknown, text: string): unknown {
  return type === "quantity" ? text.trim() : readNumber(text);
}

export interface TryPlan {
  component: string;
  segments: readonly (string | number)[];
  kind: ParameterKind;
  experiment: string;
  option: string;
  tried: string;
}

/** A setting that an option sets. */
export interface Place {
  component: string;
  segments: readonly (string | number)[];
}

/** The number a capacity counts as, its parameter's where it has one; `null` for any other. */
function unitsAt(model: Model, component: Component, segments: Place["segments"]): number | null {
  const value = valueAt(component.params, segments);
  const parameter = paramOf(value);
  const units = parameter === null ? value : parameterOf(model, parameter)?.value;
  return typeof units === "number" ? units : null;
}

/** The places of the shifts' capacities in a schedule. */
function shiftsOf(schedule: Component): Place["segments"][] {
  const shifts: unknown = valueAt(schedule.params, ["shifts"]);
  return Array.isArray(shifts) ? shifts.map((_, at) => ["shifts", at, "capacity"]) : [];
}

/**
 * The capacities that hold back the one at `place` once it is raised to `tried`, which the
 * option raises to the same number: the block's own for a shift that asks for more than it has;
 * for a block, those of its fullest shifts. The shifts with fewer units stay as they are, and so
 * do all where some units are spare now: off every shift, for a failure's crew to move to (issue 809).
 */
export function alongside(model: Model, place: Place, tried: string): Place[] {
  const all = components(model);
  const component = all.find((item) => item.id === place.component);
  const wanted = readNumber(tried);
  if (component === undefined || typeof wanted !== "number") return [];
  if (place.segments.at(-1) !== "capacity") return [];
  const now = unitsAt(model, component, place.segments);
  if (now === null || wanted <= now) return [];
  const parameter = paramOf(valueAt(component.params, place.segments));
  const own = (other: Component, segments: Place["segments"]) =>
    parameter === null || paramOf(valueAt(other.params, segments)) !== parameter;
  const targets = (type: string, target: unknown) =>
    all.filter((item) => item.type === type && valueAt(item.params, ["target"]) === target);
  if (component.type === "schedule") {
    const target = all.find((item) => item.id === valueAt(component.params, ["target"]));
    if (target === undefined || !own(target, ["capacity"])) return [];
    const units = unitsAt(model, target, ["capacity"]);
    return units !== null && units < wanted
      ? [{ component: target.id, segments: ["capacity"] }]
      : [];
  }
  if (place.segments.length !== 1) return [];
  const crews = targets("failure", component.id).map((item) => valueAt(item.params, ["crew"]));
  const moves = crews.some((crew) => crew === undefined || crew === "moves");
  return targets("schedule", component.id).flatMap((schedule) => {
    const shifts = shiftsOf(schedule).map((segments) => ({
      segments,
      units: unitsAt(model, schedule, segments) ?? 0,
    }));
    const full = Math.min(now, Math.max(0, ...shifts.map(({ units }) => units)));
    if (moves && full < now) return [];
    return shifts
      .filter(({ units, segments }) => {
        return units > 0 && units >= full && units < wanted && own(schedule, segments);
      })
      .map(({ segments }) => ({ component: schedule.id, segments }));
  });
}

/** The other settings of the blocks that use the parameter of the setting at `place`. */
export function sharing(model: Model, place: Place): Place[] {
  const parameter = paramOf(valueIn(model, place));
  if (parameter === null) return [];
  const found: Place[] = [];
  const look = (component: string, value: unknown, segments: Place["segments"]) => {
    if (paramOf(value) === parameter) found.push({ component, segments });
    else if (Array.isArray(value)) {
      value.forEach((item, at) => void look(component, item, [...segments, at]));
    } else if (typeof value === "object" && value !== null) {
      for (const [key, item] of Object.entries(value)) look(component, item, [...segments, key]);
    }
  };
  for (const { id, params } of components(model)) look(id, params, []);
  const own = pointer(place.segments);
  return found.filter(
    (other) => other.component !== place.component || pointer(other.segments) !== own,
  );
}

/** Whether the search of `experiment` would replace the value tried of `value`, a field's. */
export function isSearched(model: Model, experiment: string | null, value: unknown): boolean {
  const held = experiments(model).find((item) => item.id === experiment);
  return searchedBy(model, held).includes(paramOf(value) ?? "");
}

/** The batch of "Try a change", from the model shown; `null` sends nothing. */
export function tryChangeEdits(model: Model, plan: TryPlan): Edit[] | null {
  const component = components(model).find((item) => item.id === plan.component);
  const experiment = experiments(model).find((item) => item.id === plan.experiment);
  if (component === undefined || experiment === undefined) return null;
  const current = valueAt(component.params, plan.segments);
  if (current === undefined) return null;
  const edits: Edit[] = [];
  const names = parameterNames(model);
  const set: Record<string, unknown> = Object.create(null);
  const places = [plan, ...alongside(model, plan, plan.tried)];
  for (const place of places) {
    const parameter = linked(model, place, plan.kind, names, edits);
    const type = parameterOf(model, parameter)?.type ?? plan.kind;
    Object.defineProperty(set, parameter, {
      value: triedValue(type, plan.tried),
      enumerable: true,
      writable: true,
      configurable: true,
    });
  }
  if (places.some((place) => isSearched(model, plan.experiment, valueIn(model, place)))) {
    const at = experimentEntries(model).indexOf(experiment);
    edits.push({ edit: "remove_path", path: `/experiments/${at}/search` });
  }
  const listed = Array.isArray(experiment.scenarios) ? experiment.scenarios : [];
  const taken = [
    "default",
    ...listed
      .map((item) => (item as { id?: unknown })?.id)
      .filter((id): id is string => typeof id === "string"),
  ];
  if (listed.length === 0) {
    const baseline = identifier("baseline", taken, "baseline");
    taken.push(baseline);
    edits.push({ edit: "set_scenario", experiment_id: plan.experiment, id: baseline, set: {} });
  }
  edits.push({
    edit: "set_scenario",
    experiment_id: plan.experiment,
    id: identifier(plan.option, taken, "option"),
    set,
  });
  return edits;
}

/** The value at `place` in the model shown. */
export function valueIn(model: Model, place: Place): unknown {
  const component = components(model).find((item) => item.id === place.component);
  return valueAt(component?.params, place.segments);
}

/** The parameter of the setting at `place`; one made for it, with its two edits, joins `names`. */
function linked(
  model: Model,
  place: Place,
  kind: ParameterKind,
  names: string[],
  edits: Edit[],
): string {
  const component = components(model).find((item) => item.id === place.component);
  const value = valueIn(model, place);
  const parameter = paramOf(value);
  if (parameter !== null || component === undefined) return parameter ?? "";
  const made = identifier(
    [place.component, ...place.segments.map(String)].join("_"),
    names,
    "parameter",
  );
  names.push(made);
  edits.push({ edit: "set_parameter", id: made, value, type: kind });
  edits.push(settingEdit(component, place.segments, { $param: made }));
  return made;
}
