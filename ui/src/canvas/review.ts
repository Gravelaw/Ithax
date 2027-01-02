/**
 * The review of an outside change (spec 3 "Canvas behaviour", External edits;
 * `docs/design/canvas-interactions.md` "Reviewing an outside change"; owner review choice 2).
 *
 * The session keeps one baseline: the model shown before the first outside change not yet
 * reviewed, with the user's own writes since folded in. The marks are always the plain
 * comparison of that baseline with the model shown, item by item by stable id: components
 * by `id`, connections by `from`, parameters, sets and tables by name, experiments, `objectives`, variables,
 * constraints and a chain's `models` by `id`, and every other top-level key (an `optimization` model's
 * `objective`, `meta`, `run`, ...) as one item. A list that is not a list of objects with
 * distinct ids is one item; key order and list order are not changes. Nothing is composed:
 * a later outside change only changes the model shown, and the comparison is made again
 * (review of PR #46).
 *
 * A rename of a block is one change (`reviewChanges`; issue 263, M9-44): the block's
 * removal and addition, and every other change the rename alone explains, are its parts,
 * accepted and rejected together. What a rename explains is read from the schema's
 * component types as the service's walker (`ithax.model.references`) reads them
 * (`renamedItem`), never from any equal text, and a rename is taken back only by the
 * service's `rename_component` (`session.ts`; owner-delegated decision on issue 498). Both
 * sides must agree on `tests/fixtures/rename_cases.json`. `changesBetween` stays item by
 * item, for the baseline's bookkeeping.
 *
 * A parameter's rename is one change in the same way (issue 508). Where the service told of a
 * rename (`renames` on its `model` event; issue 506), it is one whatever else the write changed in
 * what it renamed, and those changes are shown and rejected with it (issue 507). Without that, only
 * a rename that explains the whole difference is seen.
 *
 * Every lookup by a name the model holds reads own properties only (`own.ts`).
 */

import type { Edit, Model, Rename } from "../api/types";
import { counted, plural } from "../components/counts";
import { itemTexts, parametersOf, renamedIn } from "./itemExpression";
import {
  changeParameters,
  components,
  experimentEntries,
  parameterNames,
  placeWords,
  pointer,
  settingPlaceWords,
  shown,
} from "./model";
import { notationOf, nounOf } from "./notations/registry";
import { hasOwn, own, record, setOwn } from "./own";
import { renamedExpression, usesIn } from "./sdExpression";

/** Where an item lives in the model. */
export type ItemRef =
  | { kind: "list"; key: string; id: string }
  | { kind: "map"; key: string; id: string }
  | { kind: "top"; key: string };

export interface Change {
  /** Stable for the item: what the buttons that act on it name. */
  key: string;
  ref: ItemRef;
  /** The item in the baseline; `undefined` when it was not there. */
  before: unknown;
  /** The item in the model shown; `undefined` when it is gone. */
  after: unknown;
  /** The item's place in the baseline's list, to put it back there. */
  index?: number;
  /** A rename: the old and the new id of the block or parameter (`reviewChanges`). */
  renamed?: Rename;
  /** What the same write changed in it besides: `before` is it as renamed, `after` as shown. */
  besides?: { before: unknown; after: unknown };
  /** A rename's item changes, accepted and rejected together. */
  parts?: Change[];
}

export type ChangeKind = "added" | "changed" | "removed";

/** The lists compared item by item, and the field that names an item in each. */
const LISTS: Readonly<Record<string, string>> = Object.assign(record<string>(), {
  components: "id",
  connections: "from",
  experiments: "id",
  objectives: "id",
  variables: "id",
  scenarios: "id",
  constraints: "id",
  models: "id",
});
const MAPS: readonly string[] = ["parameters", "sets", "tables"];

/** What a change calls an entry of the model's top-level `key`: its `ItemRef`'s `id`. */
export function reviewId(key: string, index: string | number, entry: unknown): string | null {
  if (typeof index === "string") return MAPS.includes(key) ? index : null;
  const field = own<string>(LISTS, key);
  const id = field === undefined ? undefined : own(entry, field);
  return typeof id === "string" ? id : null;
}

type Plain = Record<string, unknown>;

function isPlain(value: unknown): value is Plain {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** The attributes that an `assign` block calculates, in order: each may use those before it, so
 * there the order counts (spec 2 "Item expressions"; issue 1168). */
function calculated(item: Plain): string[] {
  return own(item, "type") === "assign" ? Object.keys(own(own(item, "params"), "set") ?? {}) : [];
}

/** Whether an `assign` block no longer calculates what it did, in the same order, before what was
 * added to it. */
function isReordered(before: Plain, after: Plain): boolean {
  if (own(before, "type") !== "assign" || own(after, "type") !== "assign") return false;
  // Without one on either side the whole of it is a change already.
  if (![before, after].every((item) => isPlain(own(own(item, "params"), "set")))) return false;
  const was = calculated(before);
  return !sameValue(calculated(after).slice(0, was.length), was);
}

/** Deep equality of JSON values; key order does not count, save in `calculated`, list order does. */
export function sameValue(a: unknown, b: unknown): boolean {
  if (a === b) return true;
  if (Array.isArray(a) || Array.isArray(b)) {
    if (!Array.isArray(a) || !Array.isArray(b) || a.length !== b.length) return false;
    return a.every((item, index) => sameValue(item, b[index]));
  }
  if (isPlain(a) && isPlain(b)) {
    const keys = Object.keys(a);
    if (keys.length !== Object.keys(b).length) return false;
    if (!sameValue(calculated(a), calculated(b))) return false;
    return keys.every((key) => hasOwn(b, key) && sameValue(own(a, key), own(b, key)));
  }
  return false;
}

/** A list whose entries are objects with distinct text ids in `field`, else `null`. */
function keyed(value: unknown, field: string): Map<string, { item: Plain; index: number }> | null {
  if (value === undefined) return new Map();
  if (!Array.isArray(value)) return null;
  const found = new Map<string, { item: Plain; index: number }>();
  for (const [index, entry] of value.entries()) {
    const id = isPlain(entry) ? own(entry, field) : undefined;
    if (typeof id !== "string" || found.has(id)) return null;
    found.set(id, { item: entry as Plain, index });
  }
  return found;
}

function mapOf(value: unknown): Plain | null {
  if (value === undefined) return record();
  return isPlain(value) ? value : null;
}

function keyOf(ref: ItemRef): string {
  return ref.kind === "top" ? `top:${ref.key}` : `${ref.kind}:${ref.key}:${ref.id}`;
}

function change(ref: ItemRef, before: unknown, after: unknown, index?: number): Change {
  return { key: keyOf(ref), ref, before, after, ...(index !== undefined ? { index } : {}) };
}

/** The changes from `before` to `after`, in the order of `after`'s keys and items. */
export function changesBetween(before: Model, after: Model): Change[] {
  const keys = [...Object.keys(after), ...Object.keys(before).filter((key) => !hasOwn(after, key))];
  const changes: Change[] = [];
  for (const key of keys) {
    const was = own(before, key);
    const now = own(after, key);
    const field = own<string>(LISTS, key);
    if (field !== undefined) {
      const old = keyed(was, field);
      const fresh = keyed(now, field);
      if (old !== null && fresh !== null) {
        for (const [id, { item }] of fresh) {
          const earlier = old.get(id);
          if (!sameValue(earlier?.item, item)) {
            changes.push(change({ kind: "list", key, id }, earlier?.item, item, earlier?.index));
          }
        }
        for (const [id, { item, index }] of old) {
          if (!fresh.has(id))
            changes.push(change({ kind: "list", key, id }, item, undefined, index));
        }
        continue;
      }
    }
    if (MAPS.includes(key)) {
      const old = mapOf(was);
      const fresh = mapOf(now);
      if (old !== null && fresh !== null) {
        const names = [
          ...Object.keys(fresh),
          ...Object.keys(old).filter((name) => !hasOwn(fresh, name)),
        ];
        for (const id of names) {
          if (!sameValue(own(old, id), own(fresh, id))) {
            changes.push(change({ kind: "map", key, id }, own(old, id), own(fresh, id)));
          }
        }
        continue;
      }
    }
    if (!sameValue(was, now)) changes.push(change({ kind: "top", key }, was, now));
  }
  return changes;
}

/**
 * The component types a rename's references are read from, as `GET /v1/schema` describes
 * them: by type, each setting's `kind`, `refers_to` and `keys_refer_to`. A type it does not describe names
 * nothing, so its changes stay their own (owner-delegated decision on issue 498).
 */
export type RenameTypes = Readonly<
  Record<
    string,
    {
      readonly settings: readonly {
        name: string;
        kind: string;
        refers_to?: readonly string[];
        keys_refer_to?: readonly string[];
      }[];
    }
  >
>;

/** `value`, a connection's end or a metric, renamed when it names `from`'s port or measure. */
function renamedPrefix(value: unknown, from: string, to: string): unknown {
  return typeof value === "string" && value.startsWith(`${from}.`)
    ? to + value.slice(from.length)
    : value;
}

/** `value` with its key `from` called `to`, in its place; a key `to`, which named nothing, goes. */
function renamedKeys(value: Plain, from: string, to: string): Plain {
  const copy: Plain = {};
  for (const [key, item] of Object.entries(value)) {
    if (key !== to) setOwn(copy, key === from ? to : key, item);
  }
  return copy;
}

/** `value` with each `{"$param": from}` in it naming `to`. */
function renamedValues(value: unknown, from: string, to: string): unknown {
  if (Array.isArray(value)) return value.map((item) => renamedValues(item, from, to));
  if (!isPlain(value)) return value;
  const keys = Object.keys(value);
  if (keys.length === 1 && own(value, "$param") === from) return { $param: to };
  const copy: Plain = {};
  for (const key of keys) setOwn(copy, key, renamedValues(own(value, key), from, to));
  return copy;
}

/** A component's settings with each use of the parameter `from` naming `to`. */
function renamedUses(
  params: Plain,
  settings: RenameTypes[string]["settings"],
  from: string,
  to: string,
): Plain {
  const copy: Plain = {};
  for (const [name, value] of Object.entries(params)) {
    const spec = settings.find((one) => one.name === name);
    const isExpression = typeof value === "string" && spec?.kind === "expression";
    setOwn(
      copy,
      name,
      isExpression
        ? renamedExpression(value, from, to, true)
        : (renamedIn(spec, value, [from, to], (held) => renamedValues(held, from, to)) ??
            renamedValues(value, from, to)),
    );
  }
  return copy;
}

/** An experiment whose scenarios and search name the parameter `from`, naming `to`. */
function renamedExperiment(experiment: Plain, from: string, to: string): Plain {
  const copy: Plain = { ...experiment };
  const [scenarios, search] = [own(copy, "scenarios"), own(copy, "search")];
  if (Array.isArray(scenarios)) {
    copy.scenarios = scenarios.map((scenario) => {
      const set = own(scenario, "set");
      return isPlain(scenario) && isPlain(set) && hasOwn(set, from)
        ? { ...scenario, set: renamedKeys(set, from, to) }
        : scenario;
    });
  }
  const variables = own(search, "variables");
  if (isPlain(search) && Array.isArray(variables)) {
    const named = variables.map((name) => (name === from ? to : name));
    copy.search = { ...search, variables: named };
  }
  return copy;
}

/** A component's settings with each that names `from` naming `to`, by its type's settings. */
function renamedParams(
  params: Plain,
  settings: RenameTypes[string]["settings"],
  from: string,
  to: string,
): Plain {
  const copy: Plain = { ...params };
  for (const spec of settings) {
    if (!hasOwn(params, spec.name)) continue;
    const value = own(params, spec.name);
    if (spec.kind === "expression" && typeof value === "string") {
      setOwn(copy, spec.name, renamedExpression(value, from, to));
    } else if (spec.refers_to !== undefined && spec.refers_to.length > 0) {
      if (value === from) setOwn(copy, spec.name, to);
      else if (Array.isArray(value)) {
        setOwn(
          copy,
          spec.name,
          value.map((entry) => (entry === from ? to : entry)),
        );
      }
    } else if ((spec.keys_refer_to?.length ?? 0) > 0 && isPlain(value) && hasOwn(value, from)) {
      setOwn(copy, spec.name, renamedKeys(value, from, to));
    }
  }
  return copy;
}

/**
 * The item `ref` holds, `value`, as the service's `rename_component` or `rename_parameter`
 * leaves it (`ithax.model.references`): a component's own id and the settings its type
 * marks as naming a component (as text, a list item, a key or inside an expression), a
 * connection's ends and an objective's or constraint's metric (`<id>.`). Nothing else: a
 * label, a name or another text equal to the id stays as it is. A parameter is named by a
 * setting's `{"$param": id}`, an expression's `$id`, a scenario's `set` and a search. The cases both sides must
 * agree on are `tests/fixtures/rename_cases.json`.
 */
export function renamedItem(
  ref: ItemRef,
  value: unknown,
  { kind, from, to }: Rename,
  types: RenameTypes,
): unknown {
  if (!isPlain(value) || ref.kind !== "list") return value;
  if (kind === "parameter") {
    if (ref.key === "experiments") return renamedExperiment(value, from, to);
    const params = own(value, "params");
    if (ref.key !== "components" || !isPlain(params)) return value;
    const type = own(value, "type");
    const described = typeof type === "string" ? own<RenameTypes[string]>(types, type) : undefined;
    return { ...value, params: renamedUses(params, described?.settings ?? [], from, to) };
  }
  if (ref.key === "components") {
    const copy: Plain = { ...value };
    if (own(value, "id") === from) setOwn(copy, "id", to);
    const type = own(value, "type");
    const described = typeof type === "string" ? own<RenameTypes[string]>(types, type) : undefined;
    const params = own(value, "params");
    if (described !== undefined && isPlain(params)) {
      setOwn(copy, "params", renamedParams(params, described.settings, from, to));
    }
    return copy;
  }
  if (ref.key === "connections") {
    const copy: Plain = { ...value };
    for (const end of ["from", "to"]) {
      if (hasOwn(value, end)) setOwn(copy, end, renamedPrefix(own(value, end), from, to));
    }
    return copy;
  }
  if (ref.key === "objectives" || ref.key === "constraints") {
    if (!hasOwn(value, "metric")) return value;
    const copy: Plain = { ...value };
    setOwn(copy, "metric", renamedPrefix(own(value, "metric"), from, to));
    return copy;
  }
  return value;
}

/**
 * Whether `before`, the item `ref` holds, becomes `after` by the rename alone: exactly what
 * the service's `rename_component` writes (`renamedItem`), an expression through the
 * service's own parse (review r643a). An expression the rename would rewrite but the
 * model shows unrenamed was changed by the outside write too, so the rename does not
 * explain it.
 */
function renameExplains(
  ref: ItemRef,
  before: unknown,
  after: unknown,
  rename: Rename,
  types: RenameTypes,
): boolean {
  return sameValue(renamedItem(ref, before, rename, types), after);
}

/** Whether `item`, as it was, becomes as it is by the rename alone. */
function explainedBy(item: Change, rename: Rename, types: RenameTypes): boolean {
  return renameExplains(item.ref, item.before, item.after, rename, types);
}

/** What a rename can rename that `ref` holds; `null` for any other item. */
function renamedKind(ref: ItemRef): Rename["kind"] | null {
  if (ref.kind === "list" && ref.key === "components") return "component";
  return ref.kind === "map" && ref.key === "parameters" ? "parameter" : null;
}

/** A rename seen: what is gone, what was made of it, and its two names. */
interface Seen {
  gone: Change;
  made: Change;
  rename: Rename;
}

/** `value`, which `ref` holds, as the renames `seen` leave it. */
function through(ref: ItemRef, value: unknown, seen: readonly Seen[], types: RenameTypes) {
  return seen.reduce((held, { rename }) => renamedItem(ref, held, rename, types), value);
}

/**
 * The blocks and parameters renamed: first those that the service `told` of, then each removed one
 * that, renamed, is one and only one added one, and that no other removed one matches. One read
 * through the renames already found matches too, so a chain of renames (a server renamed, then the
 * pool it names) is found before any is taken in (review r641b); each pass finds at least
 * one more rename, or the search ends.
 */
function renames(changes: readonly Change[], types: RenameTypes, told: readonly Rename[]): Seen[] {
  const items = changes.filter((item) => renamedKind(item.ref) !== null);
  const removed = items.filter((item) => item.after === undefined);
  const added = items.filter((item) => item.before === undefined);
  const id = (item: Change) => (item.ref as { id: string }).id;
  const pairs: Seen[] = [];
  const isOpen = (item: Change) => !pairs.some(({ gone, made }) => gone === item || made === item);
  for (const rename of told) {
    const named = (name: string) => (item: Change) =>
      renamedKind(item.ref) === rename.kind && id(item) === name && isOpen(item);
    const [gone, made] = [removed.find(named(rename.from)), added.find(named(rename.to))];
    if (gone !== undefined && made !== undefined) pairs.push({ gone, made, rename });
  }
  const pairOf = (gone: Change, made: Change): Seen | null => {
    const kind = renamedKind(gone.ref);
    if (kind === null || kind !== renamedKind(made.ref)) return null;
    return { gone, made, rename: { kind, from: id(gone), to: id(made) } };
  };
  // bound: each pass pairs at least one more removed item, or returns.
  for (;;) {
    const known = [...pairs];
    const becomes = (gone: Change, made: Change) => {
      const pair = pairOf(gone, made);
      if (pair === null) return false;
      const before = through(gone.ref, gone.before, known, types);
      return renameExplains(gone.ref, before, made.after, pair.rename, types);
    };
    const open = removed.filter(isOpen);
    const free = added.filter(isOpen);
    const more: Seen[] = [];
    for (const gone of open) {
      const matches = free.filter((made) => becomes(gone, made));
      const [made] = matches;
      if (matches.length !== 1 || made === undefined) continue;
      const pair = pairOf(gone, made);
      if (pair !== null && open.every((other) => other === gone || !becomes(other, made)))
        more.push(pair);
    }
    if (more.length === 0) return pairs;
    pairs.push(...more);
  }
}

/**
 * The review's changes from `before` to `after`: `changesBetween`, with each block rename
 * one change whose parts are its removal and addition and every other change the rename
 * alone explains (issue 263). A connection whose `from` names the block is a removal and an
 * addition too; renamed, the one is the other, so both are parts. `told` are the renames that
 * the service told of, from `before`'s names to `after`'s.
 */
export function reviewChanges(
  before: Model,
  after: Model,
  types: RenameTypes | null = null,
  told: readonly Rename[] = [],
): Change[] {
  const changes = changesBetween(before, after);
  if (types === null) return changes;
  const taken = new Set<Change>();
  const grouped = new Map<Change, Change>();
  const seen = renames(changes, types, told);
  for (const { gone, made, rename } of seen) {
    const references = changes.filter((item) => {
      if (item === gone || item === made || taken.has(item)) return false;
      if (item.before !== undefined && item.after !== undefined) {
        return explainedBy(item, rename, types);
      }
      // An entry of a map holds no name of its own, and two alike are no rename (review).
      if (item.ref.kind !== "list") return false;
      // A connection keyed by a renamed end: its removal matches an addition.
      const other = item.before === undefined ? "after" : "before";
      return changes.some(
        (twin) =>
          twin !== item &&
          twin.ref.key === item.ref.key &&
          (other === "before" ? twin.before === undefined : twin.after === undefined) &&
          renameExplains(
            item.ref,
            other === "before" ? item.before : twin.before,
            other === "before" ? twin.after : item.after,
            rename,
            types,
          ),
      );
    });
    const parts = [made, gone, ...references].sort((a, b) => a.key.localeCompare(b.key));
    for (const part of parts) taken.add(part);
    const renamed = through(gone.ref, gone.before, seen, types);
    grouped.set(made, {
      key: `rename:${made.ref.key}:${rename.from}`,
      ref: made.ref,
      before: gone.before,
      after: made.after,
      renamed: rename,
      ...(sameValue(renamed, made.after)
        ? {}
        : { besides: { before: renamed, after: made.after } }),
      parts,
    });
  }
  return changes.flatMap((item) => {
    const group = grouped.get(item);
    if (group !== undefined) return [group];
    return taken.has(item) ? [] : [item];
  });
}

export function changeKind(item: Change): ChangeKind {
  if (item.before === undefined) return "added";
  if (item.after === undefined) return "removed";
  return "changed";
}

function listFind(list: unknown, field: string, id: string): number {
  if (!Array.isArray(list)) return -1;
  return list.findIndex((entry) => isPlain(entry) && own(entry, field) === id);
}

/** A copy of `model` with the item `ref` names set to `value` (`undefined` removes it). */
export function putItem(model: Model, ref: ItemRef, value: unknown, index?: number): Model {
  const copy = structuredClone(model);
  const item = structuredClone(value);
  if (ref.kind === "top") {
    if (item === undefined) delete copy[ref.key];
    else setOwn(copy, ref.key, item);
    return copy;
  }
  if (ref.kind === "map") {
    const map: Plain = isPlain(own(copy, ref.key)) ? (own(copy, ref.key) as Plain) : {};
    if (item === undefined) delete map[ref.id];
    else setOwn(map, ref.id, item);
    setOwn(copy, ref.key, map);
    return copy;
  }
  const found = own(copy, ref.key);
  const list = Array.isArray(found) ? found : [];
  const at = listFind(list, own<string>(LISTS, ref.key) ?? "id", ref.id);
  if (item === undefined) {
    if (at >= 0) list.splice(at, 1);
  } else if (at >= 0) list[at] = item;
  else list.splice(Math.min(index ?? list.length, list.length), 0, item);
  setOwn(copy, ref.key, list);
  return copy;
}

/** `model` with the item of `item` as it is in the baseline (Reject); a rename's parts all. */
export function restore(model: Model, item: Change): Model {
  if (item.parts !== undefined) return item.parts.reduce(restore, model);
  return putItem(model, item.ref, item.before, item.index);
}

/** The baseline with the item of `item` as it is in the model shown (Accept). */
export function adopt(baseline: Model, item: Change): Model {
  if (item.parts !== undefined) return item.parts.reduce(adopt, baseline);
  return putItem(baseline, item.ref, item.after);
}

/**
 * Takes a rename the user's own write builds on into the baseline (judge's decision B): its
 * group's items as shown, then the rename applied to every other item of the baseline that
 * names the old block, so the baseline never names a block it no longer has (issue 515).
 * Those items keep what the baseline held otherwise: an outside change to them, beyond the
 * rename, stays marked, and only Accept takes it in (ruling 1).
 */
export function adoptRename(baseline: Model, mark: Change, types: RenameTypes | null): Model {
  const adopted = adopt(baseline, mark);
  const renamed = mark.renamed;
  if (renamed === undefined || types === null) return adopted;
  return renamedModel(adopted, renamed, types);
}

/** The rename `mark` without what the same write changed besides: what an own change that builds
 * on it takes in, so that the rest stays marked (ruling 1). */
function renameAlone(mark: Change): Change {
  const { besides, parts, ref } = mark;
  if (besides === undefined || parts === undefined) return mark;
  const isMade = (part: Change) => part.before === undefined && keyOf(part.ref) === keyOf(ref);
  return {
    ...mark,
    parts: parts.map((part) => (isMade(part) ? { ...part, after: besides.before } : part)),
  };
}

/** `model`, which shows the rename `mark`, with it taken back, and what the same write changed
 * in the block or parameter besides: what `renameBackEdits` has the service do. */
export function withoutRename(model: Model, mark: Change, types: RenameTypes): Model {
  const { besides, ref, renamed } = mark;
  if (renamed === undefined) return restore(model, mark);
  const held = besides === undefined ? model : putItem(model, ref, besides.before);
  const { kind, from, to } = renamed;
  return renamedModel(held, { kind, from: to, to: from }, types);
}

/**
 * `model` with every item that names the block or the parameter renamed, and itself, as the
 * service renames it (`renamedItem`): an expression through the service's own
 * parse (`sdExpression.ts`), so one that does not parse stays as written (issue 642).
 */
export function renamedModel(model: Model, rename: Rename, types: RenameTypes): Model {
  const copy = structuredClone(model);
  const { kind, from, to } = rename;
  if (kind === "parameter")
    changeParameters(copy, (held) => (hasOwn(held, from) ? renamedKeys(held, from, to) : held));
  for (const key of Object.keys(LISTS)) {
    const items = own(copy, key);
    if (!Array.isArray(items)) continue;
    const ref: ItemRef = { kind: "list", key, id: "" };
    setOwn(
      copy,
      key,
      items.map((item) => renamedItem(ref, item, rename, types)),
    );
  }
  return copy;
}

/**
 * The baseline with `marks` taken in, in order: the one way both the take-in's closure
 * (`builtOn`) and the session adopt what a write takes in, so the closure checks the
 * baseline the session will hold.
 */
export function adoptAll(
  baseline: Model,
  marks: readonly Change[],
  types: RenameTypes | null,
): Model {
  return marks.reduce((model, mark) => adoptRename(model, mark, types), baseline);
}

/** The item `ref` names in `model`, or `undefined` when it is not there. */
function itemAt(model: Model, ref: ItemRef): unknown {
  const value = own(model, ref.key);
  if (ref.kind === "top") return value;
  if (ref.kind === "map") return isPlain(value) ? own(value, ref.id) : undefined;
  const at = listFind(value, own<string>(LISTS, ref.key) ?? "id", ref.id);
  return at < 0 ? undefined : (value as unknown[])[at];
}

/** The place of the item `ref` names in its list in `model`, for `putItem`. */
function indexIn(model: Model, ref: ItemRef): number | undefined {
  if (ref.kind !== "list") return undefined;
  const at = listFind(own(model, ref.key), own<string>(LISTS, ref.key) ?? "id", ref.id);
  return at < 0 ? undefined : at;
}

/** The items that differ between the two models of any pair, once each. */
export function touchedBy(...pairs: readonly (readonly [Model, Model])[]): ItemRef[] {
  const found = new Map<string, ItemRef>();
  for (const [before, after] of pairs) {
    for (const item of changesBetween(before, after)) found.set(item.key, item.ref);
  }
  return [...found.values()];
}

/** An undo or redo of one step: the baseline it lands on, and the step's baselines at the
 * end it leaves (`from`) and the end it reaches (`to`), as the step records them from then. */
export interface Replay {
  baseline: Model;
  from: Model;
  to: Model;
}

/**
 * The baseline after an undo or a redo of one step (reviews of pull request 639): it is
 * restored, never inferred. Each item the step touched, in its model or its baseline, goes
 * to what the baseline held at the end of the step the undo or redo returns to, when the
 * baseline still holds what it held at the end it leaves. An item the user decided again
 * since (an Accept, which is no step) makes the replay a new write for that item: the
 * baseline takes it in where the replay lands (`landing`), as `absorb` would, and the step
 * records that item's baselines afresh at both ends. So undo then redo of any step returns
 * the baseline and the marks exactly, and no undo or redo moves an outside change into the
 * baseline or marks the user's own value.
 */
export function replayedBaseline(
  current: Model,
  from: Model,
  to: Model,
  touched: readonly ItemRef[],
  landing: Model,
): Replay {
  let replay: Replay = { baseline: current, from, to };
  for (const ref of touched) {
    if (sameValue(itemAt(current, ref), itemAt(from, ref))) {
      replay = {
        ...replay,
        baseline: putItem(replay.baseline, ref, itemAt(to, ref), indexIn(to, ref)),
      };
      continue;
    }
    const landed = itemAt(landing, ref);
    replay = {
      baseline: putItem(replay.baseline, ref, landed, indexIn(landing, ref)),
      from: putItem(replay.from, ref, itemAt(current, ref), indexIn(current, ref)),
      to: putItem(replay.to, ref, landed, indexIn(landing, ref)),
    };
  }
  return replay;
}

/** The key `ref`, with the name `from` written `to` where the key holds it: a component's or a
 * parameter's id, or a connection's `from` end (`<id>.<port>`). */
function keyRenamed(ref: ItemRef, { kind, from, to }: Rename): ItemRef {
  if (kind === "parameter")
    return renamedKind(ref) === kind && (ref as { id: string }).id === from
      ? ({ ...ref, id: to } as ItemRef)
      : ref;
  if (ref.kind !== "list") return ref;
  if (ref.key === "components" && ref.id === from) return { ...ref, id: to };
  if (ref.key === "connections" && ref.id.startsWith(`${from}.`)) {
    return { ...ref, id: to + ref.id.slice(from.length) };
  }
  return ref;
}

/** What a write was, for the baseline: the user's own, a Reject, or a rename's Reject (the
 * service's own rename from `from` back to `to`). */
export type Rejecting = false | true | Rename;

/**
 * The baseline after a write from `before` to `after`, the one rule every write follows
 * (reviews of pull request 505). An item the write changed that was not marked (the
 * baseline holds it as `before` did: the user's own, or accepted) is taken in as the write
 * left it, so it is never marked. A marked item the user's own write changed is the user's
 * from then on, and is taken in too. A Reject takes in no marked item: what it puts back
 * equals the baseline already, and another outside change it rewrites as it goes (a rename
 * back renames every reference) stays marked, so only Accept takes it in.
 *
 * A rename back also moves keys: a connection leaving the block, keyed by its `from` end,
 * goes from `counter.out` to `till.out`, and the block from `counter` to `till`. An item at
 * a key the rename back made is judged by the item it came from (third review of pull
 * request 505), never by what the baseline holds at its new key.
 */
export function absorb(
  baseline: Model,
  before: Model,
  after: Model,
  rejecting: Rejecting = false,
): Model {
  return changesBetween(before, after).reduce((model, item) => {
    const origin =
      item.before === undefined && typeof rejecting === "object"
        ? keyRenamed(item.ref, { ...rejecting, from: rejecting.to, to: rejecting.from })
        : item.ref;
    const was = origin === item.ref ? item.before : itemAt(before, origin);
    const marked = !sameValue(itemAt(baseline, origin), was);
    return marked && rejecting !== false ? model : putItem(model, item.ref, item.after);
  }, baseline);
}

/** The block an end or a metric names, `<id>.<rest>`; text with no dot names none. */
function blockOf(value: unknown): string[] {
  return typeof value === "string" && value.includes(".")
    ? [value.slice(0, value.indexOf("."))]
    : [];
}

/**
 * Each name of a block `model` lacks, with its item: ends, metrics and settings that name one
 * (as `ithax.model.references` walks them, but expressions), for the refusals (PR 505).
 */
export function missingBlocks(
  model: Model,
  types: RenameTypes | null,
): { block: string; by: string }[] {
  const items = (key: string): Plain[] => {
    const found = own(model, key);
    return Array.isArray(found) ? found.filter(isPlain) : [];
  };
  const ids = new Set(items("components").map((item) => own(item, "id")));
  const { wholeModelMeasures } = notationOf(own(model, "domain"));
  const named = [
    ...items("connections").flatMap((item) =>
      ["from", "to"].flatMap((end) =>
        blockOf(own(item, end)).map((block) => ({ block, by: `connection ${own(item, "from")}` })),
      ),
    ),
    ...["objective", "constraint"].flatMap((noun) =>
      items(`${noun}s`).flatMap((item) =>
        blockOf(own(item, "metric"))
          // `model.<measure>` is the whole process model's (`_metric_problem`), no block's.
          .filter((block) => block !== "model" || !wholeModelMeasures)
          .map((block) => ({ block, by: `${noun} ${own(item, "id")}` })),
      ),
    ),
    ...items("components").flatMap((item) => {
      const type = own(item, "type");
      const described =
        typeof type === "string" && types !== null
          ? own<RenameTypes[string]>(types, type)
          : undefined;
      const params = own(item, "params");
      if (described === undefined || !isPlain(params)) return [];
      return described.settings
        .filter((spec) => hasOwn(params, spec.name))
        .flatMap((spec) => {
          const isKeyed = (spec.keys_refer_to?.length ?? 0) > 0;
          if (!isKeyed && (spec.refers_to?.length ?? 0) === 0) return [];
          const held = own(params, spec.name);
          const value = isKeyed && isPlain(held) ? Object.keys(held) : held;
          return (Array.isArray(value) ? value : [value])
            .filter((entry) => typeof entry === "string")
            .map((block) => ({ block, by: `block ${own(item, "id")}` }));
        });
    }),
  ];
  return named.filter(({ block }) => !ids.has(block));
}

/** The names of the parameters that `value` holds, each as `{"$param": id}`. */
function namedParameters(value: unknown): string[] {
  if (Array.isArray(value)) return value.flatMap(namedParameters);
  if (!isPlain(value)) return [];
  const name = own(value, "$param");
  if (typeof name === "string" && Object.keys(value).length === 1) return [name];
  return Object.values(value).flatMap(namedParameters);
}

/** Each use of a parameter, with its item: in a setting, an expression, a scenario or a search. */
function parameterUses(model: Model, types: RenameTypes): Missing[] {
  const uses: Missing[] = [];
  const add = (names: readonly unknown[], by: string) => {
    for (const id of names) if (typeof id === "string") uses.push({ kind: "parameter", id, by });
  };
  for (const { id, type, params } of components(model)) {
    if (!isPlain(params)) continue;
    const settings = own<RenameTypes[string]>(types, type)?.settings ?? [];
    const expressions = settings.filter(({ kind }) => kind === "expression");
    const texts = expressions.flatMap(({ name }) => own(params, name) ?? []);
    add(namedParameters(params), `block ${id}`);
    for (const { text, kind } of itemTexts(settings, params))
      add(parametersOf(text, kind), `block ${id}`);
    const uses = texts.flatMap((text) => (typeof text === "string" ? usesIn(text) : []));
    add(
      uses.flatMap((use) => (use.parameter ? [use.id] : [])),
      `block ${id}`,
    );
  }
  for (const experiment of experimentEntries(model)) {
    const by = `experiment ${own(experiment, "id")}`;
    const [scenarios, search] = [own(experiment, "scenarios"), own(experiment, "search")];
    for (const scenario of Array.isArray(scenarios) ? scenarios : []) {
      const set = own(scenario, "set");
      if (isPlain(set)) add(Object.keys(set), by);
    }
    const variables = own(search, "variables");
    if (Array.isArray(variables)) add(variables, by);
  }
  return uses;
}

/** Each block and each parameter that `model` names but lacks, with the item naming it. */
export function missingNames(model: Model, types: RenameTypes | null): Missing[] {
  const blocks = missingBlocks(model, types).map(
    ({ block, by }): Missing => ({ kind: "component", id: block, by }),
  );
  if (types === null) return blocks;
  const held = new Set(parameterNames(model));
  return [...blocks, ...parameterUses(model, types).filter(({ id }) => !held.has(id))];
}

/** `named` as text, to look it up. */
export function nameKey({ kind, id }: Named): string {
  return `${kind}:${id}`;
}

/** The notice of a Reject all whose baseline names something missing (judge's fourth ruling). */
export function brokenBaselineText(missing: readonly Missing[]): string {
  const each = [...new Set(missing.map(({ id, by }) => `${by} names ${id}`))];
  const kinds = new Set(missing.map(({ kind }) => kind));
  const nouns = (["component", "parameter"] as const)
    .filter((kind) => kinds.has(kind))
    .map((kind) => `${NOUNS[kind]}s`);
  return `Reject all restored the model as it was, and it names ${nouns.join(" and ")} it does not have: ${each.join("; ")}.`;
}

const NOUNS: Readonly<Record<Rename["kind"], string>> = {
  component: "block",
  parameter: "parameter",
};

/** The notice for the renames taken in with the user's own write (judge's decision B). */
export function takenInText(renames: readonly Rename[], added: readonly Named[] = []): string {
  const of = <T extends { kind: Rename["kind"] }>(list: readonly T[], kind: Rename["kind"]) =>
    list.filter((one) => one.kind === kind);
  return [
    renamesTakenText(of(renames, "component")),
    parametersTakenText(of(renames, "parameter")),
    addedTakenText(of(added, "component"), "builds on"),
    addedTakenText(of(added, "parameter"), "uses"),
  ]
    .filter((text) => text !== "")
    .join(" ");
}

function addedTakenText(added: readonly Named[], verb: string): string {
  const [first] = added;
  if (first === undefined) return "";
  const names = listed(added.map(({ id }) => id));
  const noun = NOUNS[first.kind];
  return added.length === 1
    ? `Your change ${verb} the added ${noun} ${names}, so its addition was accepted. To take it back, remove the ${noun}.`
    : `Your change ${verb} the added ${noun}s ${names}, so their additions were accepted. To take them back, remove the ${noun}s.`;
}

/** "a", "a and b", "a, b and c". */
function listed(names: readonly string[]): string {
  return names.length === 1
    ? (names[0] ?? "")
    : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
}

/** The same for parameters: no field of the interface renames one, so Undo takes it back. */
function parametersTakenText(renames: readonly Rename[]): string {
  if (renames.length === 0) return "";
  const each = listed(renames.map(({ from, to }) => `${from} → ${to}`));
  return renames.length === 1
    ? `Your change uses the renamed parameter, so the rename ${each} was accepted. To review it again, undo your change.`
    : `Your change uses the renamed parameters, so the renames ${each} were accepted. To review them again, undo your change.`;
}

function renamesTakenText(renames: readonly Rename[]): string {
  if (renames.length === 0) return "";
  const each = renames.map(({ from, to }) => `${from} → ${to}`);
  if (each.length === 1)
    return `Your change builds on the renamed block, so the rename ${each[0]} was accepted. To take it back, rename the block.`;
  const listed = `${each.slice(0, -1).join(", ")} and ${each.at(-1)}`;
  return `Your change builds on the renamed blocks, so the renames ${listed} were accepted. To take them back, rename the blocks.`;
}

/** Why an Accept or item Reject naming the missing block `name` is refused, and what first. */
export function refusedText(
  name: string,
  renames: readonly { from: string; to: string }[],
  accepting: boolean,
): string {
  const from = renames.find((renamed) => renamed.from === name);
  if (from !== undefined)
    return `This change names ${name}, which is now ${from.to}. Reject the rename of ${name} → ${from.to} first, or reject all.`;
  const to = renames.find((renamed) => renamed.to === name);
  if (to !== undefined)
    return `This change names ${name}, the new name of ${to.from}. Accept the rename of ${to.from} → ${name} first, or accept all.`;
  return accepting
    ? `This change names ${name}, which is not in the model. Accept all, or reject all.`
    : `This change names ${name}, which is not in the model. Reject all to restore it.`;
}

/** A name nothing can have, to tell whether a rename changes an item. */
const NO_NAME = "\u0000";

/** A block or a parameter, by its id. */
export type Named = Pick<Rename, "kind"> & { id: string };

/** One that a model names but lacks, and the item that names it: "connection arrivals.out". */
export type Missing = Named & { by: string };

/** Whether `item`, as it was or as it is, is what `named` says or names it (`renamedItem`). */
function namesIt(item: Change, named: Named, types: RenameTypes): boolean {
  const rename = { kind: named.kind, from: named.id, to: NO_NAME };
  if (keyRenamed(item.ref, rename) !== item.ref) return true;
  return [item.before, item.after].some(
    (value) =>
      value !== undefined && !sameValue(renamedItem(item.ref, value, rename, types), value),
  );
}

/** The same for `item` as the write left it; a removal names none. */
function namesNow(item: Change, named: Named, types: RenameTypes): boolean {
  return item.after !== undefined && namesIt({ ...item, before: undefined }, named, types);
}

/**
 * What a marked item supplies when taken in: a rename's new name, or the id of a block
 * an outside write added that `after` still has (one the write removes needs no take-in).
 */
function supplied(mark: Change, after: Model): Named | null {
  if (mark.renamed !== undefined) return { kind: mark.renamed.kind, id: mark.renamed.to };
  const named = addedName(mark);
  if (named === null) return null;
  const held =
    named.kind === "parameter" ? parameterNames(after) : components(after).map((item) => item.id);
  return held.includes(named.id) ? named : null;
}

/**
 * `baseline` with each marked rename or addition taken in that supplies a block it names but
 * lacks, and did not lack before (`already`), until none is left. An undo or a redo restores
 * the baseline item by item (issue 511), so it can take back a block that an item accepted
 * since still names (review r641b, chains seed 507).
 */
export function suppliedIn(
  baseline: Model,
  shown: Model,
  types: RenameTypes | null,
  already: ReadonlySet<string>,
  told: readonly Rename[] = [],
): Model {
  if (types === null) return baseline;
  let current = baseline;
  // bound: each pass takes in at least one mark, and a mark taken in is no longer one.
  for (;;) {
    const missing = new Set(missingNames(current, types).map(nameKey));
    const marks = reviewChanges(current, shown, types, told).filter((mark) => {
      const block = supplied(mark, shown);
      return isMissing(block, missing) && !isMissing(block, already);
    });
    if (marks.length === 0) return current;
    current = adoptAll(
      current,
      [
        ...marks.flatMap((mark) => (mark.renamed === undefined ? [] : [renameAlone(mark)])),
        ...marks.filter((mark) => mark.renamed === undefined),
      ],
      types,
    );
  }
}

/** Whether `named` is among the `missing`, by their keys. */
function isMissing(named: Named | null, missing: ReadonlySet<string>): boolean {
  return named !== null && missing.has(nameKey(named));
}

/** The block or parameter that `mark` adds, or `null` for any other mark (a rename included). */
export function addedName(mark: Change): Named | null {
  const kind = renamedKind(mark.ref);
  const isAdded = mark.before === undefined && mark.renamed === undefined;
  return kind !== null && isAdded ? { kind, id: (mark.ref as { id: string }).id } : null;
}

/**
 * The renames `told` that still hold after a step of the user's own, from `before` to `after`: one
 * that is no longer seen as a rename, and whose block or parameter the step changed, by either
 * name, may now pair two others, so it is left out (review).
 */
export function toldAfter(
  told: readonly Rename[],
  before: { baseline: Model; model: Model },
  after: { baseline: Model; model: Model },
  types: RenameTypes | null,
): readonly Rename[] {
  if (told.length === 0) return told;
  const seen = reviewChanges(after.baseline, after.model, types, told).flatMap(
    ({ renamed }) => renamed ?? [],
  );
  const isTouched = ({ kind, from, to }: Rename) =>
    [from, to].some((id) => {
      const ref: ItemRef =
        kind === "component"
          ? { kind: "list", key: "components", id }
          : { kind: "map", key: "parameters", id };
      return (["baseline", "model"] as const).some(
        (which) => !sameValue(itemAt(before[which], ref), itemAt(after[which], ref)),
      );
    });
  return told.filter((one) => seen.some((rename) => sameValue(rename, one)) || !isTouched(one));
}

/**
 * What the user's own write takes in before itself: the marked renames and block additions
 * it builds on, renames first. It builds on a mark when it changes the block the mark
 * supplies or an item naming it (judge's decision B, limited to the rename; issue 512 for an
 * added block). The take-in is then closed by the general check (review r640b): while the
 * baseline, with the marks taken in and the write absorbed, names a block that it did not
 * name missing before and that a marked rename or addition supplies, that mark is taken in
 * too: a server's pool, a failure's server, a block's new name. Only Accept takes the rest.
 */
export function builtOn(
  baseline: Model,
  before: Model,
  after: Model,
  types: RenameTypes | null,
  told: readonly Rename[] = [],
): Change[] {
  if (types === null) return [];
  const written = changesBetween(before, after);
  const already = new Set(missingNames(baseline, types).map(nameKey));
  const taken: Change[] = [];
  let current = baseline;
  // Each pass compares the baseline adopted so far with the model shown again, so a mark
  // that shows only once another is taken in (a rename seen through another, review r641a)
  // is judged too. bound: each pass takes in at least one mark, and a mark taken in is no
  // longer a mark, or the loop ends.
  for (;;) {
    const marks = reviewChanges(current, before, types, told).flatMap((mark) => {
      const named = supplied(mark, after);
      return named === null ? [] : [{ mark, named }];
    });
    // A rename is built on by an item naming its block as it was or is (decision B); an
    // added block only by an item the write leaves naming it, so a disconnect from it takes
    // nothing in (review r640c).
    const isBuiltOn = ({ mark, named }: (typeof marks)[number]) =>
      written.some((item) => (mark.renamed === undefined ? namesNow : namesIt)(item, named, types));
    const kept = absorb(current, before, after);
    const missing = new Set(missingNames(kept, types).map(nameKey));
    const next = marks
      .filter(
        (one) =>
          isBuiltOn(one) || (isMissing(one.named, missing) && !isMissing(one.named, already)),
      )
      .map(({ mark }) => mark);
    if (next.length === 0) return taken;
    const ordered = [
      ...next.flatMap((mark) => (mark.renamed === undefined ? [] : [renameAlone(mark)])),
      ...next.filter((mark) => mark.renamed === undefined),
    ];
    current = adoptAll(current, ordered, types);
    taken.push(...ordered);
  }
}

export interface FieldChange {
  path: string;
  before: unknown;
  after: unknown;
}

/** The leaves that differ between two items, as JSON Pointers into the item. */
export function fieldChanges(before: unknown, after: unknown, at: string[] = []): FieldChange[] {
  if (isPlain(before) && isPlain(after)) {
    const keys = [
      ...Object.keys(before),
      ...Object.keys(after).filter((key) => !hasOwn(before, key)),
    ];
    const found = keys.flatMap((key) =>
      fieldChanges(own(before, key), own(after, key), [...at, key]),
    );
    if (!isReordered(before, after)) return found;
    // Given whole: an entry set or removed on its own would not put the order back.
    const place = pointer([...at, "params", "set"]);
    const set = (item: Plain) => own(own(item, "params"), "set");
    return [
      ...found.filter((one) => !one.path.startsWith(`${place}/`)),
      { path: place, before: set(before), after: set(after) },
    ];
  }
  return sameValue(before, after) ? [] : [{ path: pointer(at), before, after }];
}

/** What a change is about, in the model's words: "block till", "the goal", "meta". */
export function changeSubject(item: Change, domain: unknown): string {
  const { ref } = item;
  const noun = nounOf(domain, ref.key);
  if (item.renamed !== undefined) return `${noun} ${item.renamed.from} → ${item.renamed.to}`;
  return ref.kind === "top" ? noun : `${noun} ${ref.id}`;
}

function valueText(value: unknown): string {
  return value === undefined ? "(none)" : shown(value);
}

/**
 * A field's name for people, in words (`placeWords`; issue 264): a block's setting without
 * `params`, "mean of service", else the field's place in the item, `root`.
 */
export function fieldName(path: string, root: unknown): string {
  const at = path
    .split("/")
    .slice(1)
    .map((part) => part.replace(/~1/g, "/").replace(/~0/g, "~"));
  if (at.length === 0) return "value";
  return at[0] === "params" && at.length > 1
    ? settingPlaceWords(own(root, "params"), at.slice(1))
    : placeWords(root, at);
}

const WORDS: Readonly<Record<ChangeKind, string>> = {
  added: "Added",
  changed: "Changed",
  removed: "Removed",
};

/** The fields that differ, the first three in full: "capacity: 1 → 2; 2 more". */
function fieldsText({ before, after }: { before: unknown; after: unknown }): string {
  const fields = fieldChanges(before, after);
  const parts = fields
    .slice(0, 3)
    .map(
      (field) =>
        `${fieldName(field.path, after ?? before)}: ${valueText(field.before)} → ${valueText(field.after)}`,
    );
  if (fields.length > 3) parts.push(`${counted(fields.length - 3)} more`);
  return parts.join("; ");
}

/** One line for a change: "Changed: block till (capacity: 1 → 2)". */
export function describeChange(item: Change, domain: unknown): string {
  const { ref } = item;
  if (item.renamed !== undefined && ref.kind !== "top") {
    // Each reference once: a connection keyed by the renamed end counts by its removal.
    const halves = [item.renamed.from, item.renamed.to].map((id) => keyOf({ ...ref, id }));
    const others = (item.parts ?? []).filter(
      (part) => !halves.includes(part.key) && part.before !== undefined,
    ).length;
    const besides = item.besides === undefined ? [] : [fieldsText(item.besides)];
    const said = [...besides, ...(others === 0 ? [] : [plural(others, "reference")])].join("; ");
    return `Renamed: ${changeSubject(item, domain)}${said === "" ? "" : ` (${said})`}`;
  }
  const kind = changeKind(item);
  const subject = changeSubject(item, domain);
  if (kind !== "changed") return `${WORDS[kind]}: ${subject}`;
  return `${WORDS[kind]}: ${subject} (${fieldsText(item)})`;
}

/**
 * The edits that take the rename `mark` back (issues 498, 507 and 508): the service's own rename,
 * after what the same write changed in the block or parameter is set back as it was. `null` where
 * no edit sets one of those back.
 */
export function renameBackEdits({ renamed, besides }: Change): Edit[] | null {
  if (renamed === undefined) return null;
  const { kind, from, to } = renamed;
  const back: Edit =
    kind === "component"
      ? { edit: "rename_component", id: to, new_id: from }
      : { edit: "rename_parameter", id: to, new_id: from };
  if (besides === undefined) return [back];
  const { before } = besides;
  const edits: Edit[] = [];
  for (const { path, before: was } of fieldChanges(before, besides.after)) {
    const [, field = "", ...inner] = path.split("/");
    if (kind === "parameter") {
      if (inner.length > 0) return null;
      if (was !== undefined) edits.push({ edit: "set_parameter", id: to, [field]: was } as Edit);
      else if (field === "min" || field === "max" || field === "unit")
        edits.push({ edit: "remove_parameter_field", id: to, field });
      else return null;
    } else if (field === "params" && inner.length > 0) {
      const at = `/${inner.join("/")}`;
      edits.push(
        was === undefined
          ? { edit: "remove_setting", id: to, path: at }
          : { edit: "set_setting", id: to, path: at, value: was },
      );
    } else if (field === "label" && (was === undefined || typeof was === "string")) {
      edits.push({ edit: "set_label", id: to, label: was ?? null });
    } else if (field === "ui" && isPlain(own(before, "ui"))) {
      if (!edits.some((edit) => edit.edit === "set_ui"))
        edits.push({ edit: "set_ui", id: to, ui: own<Plain>(before, "ui") ?? {} });
    } else return null;
  }
  return [...edits, back];
}
