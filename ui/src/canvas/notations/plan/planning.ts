/**
 * The planning words of a plan (spec 2 "Planning words"; issue 1158), as the Table view reads and
 * changes them: a decision that is 0 or within its bounds, a limit that may be missed at a cost or
 * that depends on a yes/no decision, a filter, and a term that reads an earlier member.
 */
import type { Edit, Model } from "../../../api/types";
import { identifier } from "../../identifiers";
import { pointer, readNumber, valueAt } from "../../model";
import { hasOwn, own } from "../../own";
import { sameValue } from "../../review";
import { membersOf } from "./data";
import { holderOf, isPlain } from "./members";
import { readAmount } from "./numbers";
import { constraintsOf, setsOf, variablesOf } from "./plan";

export interface PlanFilter {
  id: string;
  over: string[];
  /** The combinations it has, each as one text (`keyOf`). */
  kept: ReadonlySet<string>;
}

/** One combination of members, as a text that tells it from the others. */
export const keyOf = (names: readonly unknown[]): string => JSON.stringify(names);

/** The filters, in the file's order. */
export function planFilters(model: Model): PlanFilter[] {
  if (!isPlain(model.sets)) return [];
  return Object.entries(model.sets).flatMap(([id, held]) => {
    const members = own(held, "members");
    if (!isPlain(held) || !Array.isArray(members)) return [];
    const kept = new Set(members.filter(Array.isArray).map(keyOf));
    return [{ id, over: setsOf(held, "over"), kept }];
  });
}

/** The sets that list their members, or have those of one that does: what a filter is over. */
export function setNames(model: Model): string[] {
  if (!isPlain(model.sets)) return [];
  return Object.keys(model.sets).filter((id) => membersOf(model, id) !== null);
}

/** Every combination of the members of `over`, the first set changing slowest. */
export function combinationsOf(model: Model, over: readonly string[]): string[][] {
  return over.reduce<string[][]>(
    (all, set) =>
      all.flatMap((names) => (membersOf(model, set) ?? []).map((one) => [...names, one])),
    [[]],
  );
}

/** Adds a filter over `over` that has every combination still, to take some out. */
export function addFilter(model: Model, over: readonly string[]): Edit[] | null {
  const members = combinationsOf(model, over);
  if (members.length === 0) return null;
  const taken = isPlain(model.sets) ? Object.keys(model.sets) : [];
  const id = identifier(`${over.join("_")}_that_count`, taken, "filter");
  return [{ edit: "set_path", path: pointer(["sets", id]), value: { over, members } }];
}

/** Puts `names` into the filter `id`, or takes them out; the file keeps the order of the sets. */
export function keepEdits(
  model: Model,
  id: string,
  names: readonly string[],
  isKept: boolean,
): Edit[] | null {
  const filter = planFilters(model).find((one) => one.id === id);
  if (filter === undefined || filter.kept.has(keyOf(names)) === isKept) return null;
  const members = combinationsOf(model, filter.over).filter((each) =>
    keyOf(each) === keyOf(names) ? isKept : filter.kept.has(keyOf(each)),
  );
  return [{ edit: "set_path", path: pointer(["sets", id, "members"]), value: members }];
}

/** Everything that can name a filter: each limit, and each term of a limit or of the goal. */
function named(model: Model): { path: string; holder: unknown }[] {
  const limits = constraintsOf(model).map(({ index, item }) => ({
    path: `/constraints/${index}`,
    holder: item as unknown,
  }));
  const withTerms = [{ path: "/objective", holder: model.objective as unknown }, ...limits];
  const terms = withTerms.flatMap(({ path, holder }) => {
    const list = own(holder, "terms");
    return (Array.isArray(list) ? list : []).map((term: unknown, at) => ({
      path: `${path}/terms/${at}`,
      holder: term,
    }));
  });
  return [...limits, ...terms];
}

/** Removes the filter `id`, and its name from the limits and terms that have it, which then count
 * everything again. A formula that names it stays, and the service says so. */
export function removeFilter(model: Model, id: string): Edit[] {
  return [
    { edit: "remove_path", path: pointer(["sets", id]) },
    ...named(model)
      .filter(({ holder }) => own(holder, "where") === id)
      .map(({ path }): Edit => ({ edit: "remove_path", path: `${path}/where` })),
  ];
}

/** The filters that something with a member of each of `sets` can name. */
export function filtersFor(model: Model, sets: readonly string[]): string[] {
  return planFilters(model)
    .filter(({ over }) => over.every((set) => sets.includes(set)))
    .map(({ id }) => id);
}

/** Sets or, for an empty text, takes out one key of what is at `path`. */
export function wordEdits(model: Model, path: string, key: string, value: unknown): Edit[] | null {
  const holder = valueAt(model, path.split("/").slice(1).map(unescaped));
  if (!isPlain(holder)) return null;
  const isGone = value === undefined || value === "";
  if (isGone ? !hasOwn(holder, key) : sameValue(own(holder, key), value)) return null;
  const at = `${path}/${key}`;
  return [isGone ? { edit: "remove_path", path: at } : { edit: "set_path", path: at, value }];
}

const unescaped = (part: string) => {
  const name = part.replace(/~1/g, "/").replace(/~0/g, "~");
  return /^\d+$/.test(name) ? Number(name) : name;
};

/** What each unit missed costs, as typed; emptied, the limit must hold again. */
export function penaltyEdits(model: Model, path: string, typed: string): Edit[] | null {
  const soft = typed.trim() === "" ? undefined : { penalty: readAmount(model, typed, true) };
  return wordEdits(model, path, "soft", soft);
}

/** How many members' decisions a limit offers to depend on, one by one. */
const OFFERED = 50;

/** The yes/no decisions that a limit for the sets `bound` can depend on, as its `when` names
 * them: one over sets of the limit by its id, and any other by each of its members. */
export function yesNoNames(model: Model, bound: readonly string[]): string[] {
  return variablesOf(model).flatMap(({ item }) => {
    if (item.type !== "binary" || typeof item.id !== "string") return [];
    const over = setsOf(item, "over");
    if (over.every((set) => bound.includes(set))) return [item.id];
    return combinationsOf(model, over)
      .slice(0, OFFERED)
      .map((names) => `${item.id}[${names.join(",")}]`);
  });
}

/** `open is 1`, as the choice of a limit holds it; "" for a limit that always holds. */
export function whenText(holder: unknown): string {
  const when = own(holder, "when");
  return isPlain(when) ? `${String(own(when, "variable"))} is ${String(own(when, "is"))}` : "";
}

/** Makes the limit at `path` depend on the decision that `chosen` (`whenText`) names. */
export function whenEdits(model: Model, path: string, chosen: string): Edit[] | null {
  const found = /^(.+) is ([01])$/.exec(chosen);
  const when = found === null ? undefined : { variable: found[1], is: Number(found[2]) };
  return wordEdits(model, path, "when", when);
}

/** One place of a term's `index`: the set read there, and how many members before. */
export interface Place {
  set: string;
  lag: number;
}

/** The places of a term over the decision's sets `over`; `null` when they cannot be read. */
export function placesOfTerm(term: unknown, over: readonly string[]): Place[] | null {
  const index = own(term, "index");
  if (index === undefined) return over.map((set) => ({ set, lag: 0 }));
  if (!Array.isArray(index) || index.length !== over.length) return null;
  const places = index.map((item: unknown): Place | null => {
    if (typeof item === "string") return { set: item, lag: 0 };
    const [set, lag] = [own(item, "set"), own(item, "lag")];
    return typeof set === "string" && typeof lag === "number" ? { set, lag } : null;
  });
  return places.every((place) => place !== null) ? places : null;
}

/** Makes the term at `path` read `lag` members before at the place `at`. A term that reads no
 * other member has neither an `index` of its own sets nor a number from outside. */
export function lagEdits(
  model: Model,
  path: string,
  over: readonly string[],
  at: number,
  lag: number,
): Edit[] | null {
  const term = valueAt(model, path.split("/").slice(1).map(unescaped));
  const places = placesOfTerm(term, over);
  if (places === null || places[at] === undefined || places[at]?.lag === lag) return null;
  const next = places.map((place, one) => (one === at ? { ...place, lag } : place));
  const isLagged = next.some((place) => place.lag !== 0);
  const isOwn = !isLagged && next.every(({ set }, one) => set === over[one]);
  const index = next.map(({ set, lag: by }) => (by === 0 ? set : { set, lag: by }));
  return [
    ...(wordEdits(model, path, "index", isOwn ? undefined : index) ?? []),
    ...(isLagged ? [] : (wordEdits(model, path, "outside", undefined) ?? [])),
  ];
}

/** The number a term reads before the first member, as typed; emptied, it is 0. */
export function outsideEdits(model: Model, path: string, typed: string): Edit[] | null {
  return wordEdits(
    model,
    path,
    "outside",
    typed.trim() === "" || readNumber(typed) === 0 ? undefined : readAmount(model, typed, true),
  );
}

/** Whether a term can read the member before in `set`: it lists more than one. */
export function hasOrder(model: Model, set: string): boolean {
  return (membersOf(model, holderOf(model, set))?.length ?? 0) > 1;
}

/** "the one before", "2 after": which member a term reads. */
export function lagText(lag: number): string {
  if (lag === 0) return "the same one";
  const side = lag > 0 ? "before" : "after";
  return Math.abs(lag) === 1 ? `the one ${side}` : `the one ${Math.abs(lag)} ${side}`;
}
