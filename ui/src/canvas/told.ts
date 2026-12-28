/**
 * What the service told the canvas of renames (issue 506), over the writes since the review's
 * baseline. The events come one for each write and can come late or not at all, so a list is
 * used only while every write up to the model shown was announced: with one missing, a name may
 * have been given to another block, and the review goes by the comparison alone.
 */
import type { Model, Rename } from "../api/types";
import { components, parameterNames } from "./model";
import { own } from "./own";

export interface Told {
  /** The last revision up to which every write was announced. */
  revision: number;
  /** The renames up to it, from the baseline's names. */
  renames: readonly Rename[];
  /** What each later write that was announced renamed, by its revision. */
  heard: Readonly<Record<number, readonly Rename[]>>;
}

export const NOTHING_TOLD: Told = { revision: 0, renames: [], heard: {} };
const NONE: readonly Rename[] = [];

/** `told` with the renames of a later write: a to b, then b to c, is a to c. */
export function composedRenames(told: readonly Rename[], later: readonly Rename[]): Rename[] {
  let all = [...told];
  for (const next of later) {
    const at = all.findIndex((one) => one.kind === next.kind && one.to === next.from);
    const made = at < 0 ? next : { ...next, from: all[at]?.from ?? next.from };
    // What had the new name before was removed since: a name is given only when it is free.
    all = all.filter((one, n) => n !== at && (one.kind !== next.kind || one.to !== next.to));
    all.push(made);
  }
  return all.filter(({ from, to }) => from !== to);
}

/** `told` with `later`, the renames of the writes after it, all at once: a name that `later`
 * gives to another block or parameter is no longer what `told` says. */
function joined(told: readonly Rename[], later: readonly Rename[]): Rename[] {
  const next = (one: Rename) => later.find((is) => is.kind === one.kind && is.from === one.to);
  const isGiven = (one: Rename) => later.some((is) => is.kind === one.kind && is.to === one.to);
  const went = new Set(told.map(next));
  const kept = told.flatMap((one) => {
    const to = next(one)?.to;
    if (to === undefined) return isGiven(one) ? [] : [one];
    return to === one.from ? [] : [{ ...one, to }];
  });
  return [...kept, ...later.filter((one) => !went.has(one))];
}

/** `told` with the write `revision` announced, and read as far as the model shown, `shown`. */
export function heard(
  told: Told,
  revision: number,
  renames: readonly Rename[],
  shown: number,
): Told {
  if (revision <= told.revision) return told;
  return upTo({ ...told, heard: { ...told.heard, [revision]: renames } }, shown);
}

/** `told` read through every write announced, one after the other, as far as `shown`. `model` is
 * that of `told`'s revision where it is known: what it lacks was made since, and is no rename. */
export function upTo(told: Told, shown: number, model: Model | null = null): Told {
  let { revision } = told;
  let since: Rename[] = [];
  // bound: the writes since the last one read.
  while (revision < shown) {
    const next = own<readonly Rename[]>(told.heard, String(revision + 1));
    if (next === undefined) break;
    since = composedRenames(since, next);
    revision += 1;
  }
  const renames = joined(told.renames, model === null ? since : since.filter(isIn(model, "from")));
  return { revision, renames, heard: after(told, revision) };
}

/** Nothing told up to `revision`, where the review has a new baseline. */
export function toldFrom(told: Told, revision: number): Told {
  return { revision, renames: [], heard: after(told, revision) };
}

function after(told: Told, revision: number): Told["heard"] {
  return Object.fromEntries(Object.entries(told.heard).filter(([at]) => Number(at) > revision));
}

/** Whether `model` has what a rename names, by its old or its new name. */
function isIn(model: Model, end: "from" | "to"): (rename: Rename) => boolean {
  const names = {
    component: new Set(components(model).map(({ id }) => id)),
    parameter: new Set(parameterNames(model)),
  };
  return (rename) => names[rename.kind].has(rename[end]);
}

/** Whether `model` is as `rename` leaves it: with the new name, and without the old one. */
export function isOver(model: Model, rename: Rename): boolean {
  return isIn(model, "to")(rename) && !isIn(model, "from")(rename);
}

/** Without the renames taken into the baseline since, or whose block or parameter is gone: a
 * later rename must not be joined to one of them. */
export function stillTold(told: Told, baseline: Model, shown: Model): Told {
  const [was, is] = [isIn(baseline, "from"), isIn(shown, "to")];
  return { ...told, renames: told.renames.filter((one) => was(one) && is(one)) };
}

/** The renames to show with the model of revision `shown`: none while a write is unannounced. */
export function toldAt(told: Told, shown: number): readonly Rename[] {
  return told.revision === shown ? told.renames : NONE;
}
