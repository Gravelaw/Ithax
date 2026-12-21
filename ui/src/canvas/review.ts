/**
 * The review of an outside change (spec 3 "Canvas behaviour", External edits;
 * `docs/design/canvas-interactions.md` "Reviewing an outside change"; owner review choice 2).
 *
 * The session keeps one baseline: the model shown before the first outside change not yet
 * reviewed, with the user's own writes since folded in. The marks are always the plain
 * comparison of that baseline with the model shown, item by item by stable id: components
 * by `id`, connections by `from`, parameters by name, experiments, `objectives`, variables
 * and constraints by `id`, and every other top-level key (an `optimization` model's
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
 * Every lookup by a name the model holds reads own properties only (`own.ts`).
 */

import type { Model } from "../api/types";
import { placeWords, pointer, settingPlaceWords, shown } from "./model";
import { hasOwn, own, record, setOwn } from "./own";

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
  /** A rename: the block's old and new id (`reviewChanges`). */
  renamed?: { from: string; to: string };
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
  constraints: "id",
});
const MAPS: readonly string[] = ["parameters"];

type Plain = Record<string, unknown>;

function isPlain(value: unknown): value is Plain {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Deep equality of JSON values; key order does not count, list order does. */
export function sameValue(a: unknown, b: unknown): boolean {
  if (a === b) return true;
  if (Array.isArray(a) || Array.isArray(b)) {
    if (!Array.isArray(a) || !Array.isArray(b) || a.length !== b.length) return false;
    return a.every((item, index) => sameValue(item, b[index]));
  }
  if (isPlain(a) && isPlain(b)) {
    const keys = Object.keys(a);
    if (keys.length !== Object.keys(b).length) return false;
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
 * them: by type, each setting's `kind` and `refers_to`. A type it does not describe names
 * nothing, so its changes stay their own (owner-delegated decision on issue 498).
 */
export type RenameTypes = Readonly<
  Record<
    string,
    { readonly settings: readonly { name: string; kind: string; refers_to?: readonly string[] }[] }
  >
>;

/** An identifier in an expression: not part of a number, a `$parameter` or a longer name. */
const IDENTIFIER = /(?<![A-Za-z0-9_.$])[A-Za-z_][A-Za-z0-9_]*/g;

/** `text`, an expression, with each whole name `from` written `to` (`$from` is a parameter). */
function renamedExpression(text: string, from: string, to: string): string {
  return text.replace(IDENTIFIER, (name) => (name === from ? to : name));
}

/** `value`, a connection's end or a metric, renamed when it names `from`'s port or measure. */
function renamedPrefix(value: unknown, from: string, to: string): unknown {
  return typeof value === "string" && value.startsWith(`${from}.`)
    ? to + value.slice(from.length)
    : value;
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
    }
  }
  return copy;
}

/**
 * The item `ref` holds, `value`, as the service's `rename_component` from `from` to `to`
 * leaves it (`ithax.model.references`): a component's own id and the settings its type
 * marks as naming a component (as text, a list item or inside an expression), a
 * connection's ends and an objective's or constraint's metric (`<id>.`). Nothing else: a
 * label, a name or another text equal to the id stays as it is. The cases both sides must
 * agree on are `tests/fixtures/rename_cases.json`.
 */
export function renamedItem(
  ref: ItemRef,
  value: unknown,
  from: string,
  to: string,
  types: RenameTypes,
): unknown {
  if (!isPlain(value) || ref.kind !== "list") return value;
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
 * Whether `before`, the item `ref` holds, becomes `after` by the rename alone. An
 * expression setting may also stay exactly as written: the service leaves an expression it
 * cannot parse as it is (`sd_expressions.renamed`), and the interface does not parse. Taking
 * that as explained is safe, since the service's rename back leaves it as it is too.
 */
function renameExplains(
  ref: ItemRef,
  before: unknown,
  after: unknown,
  from: string,
  to: string,
  types: RenameTypes,
): boolean {
  const renamed = renamedItem(ref, before, from, to, types);
  if (sameValue(renamed, after)) return true;
  if (ref.kind !== "list" || ref.key !== "components") return false;
  if (!isPlain(renamed) || !isPlain(before) || !isPlain(after)) return false;
  const type = own(before, "type");
  const described = typeof type === "string" ? own<RenameTypes[string]>(types, type) : undefined;
  const was = own(before, "params");
  const now = own(after, "params");
  const params = own(renamed, "params");
  if (described === undefined || !isPlain(was) || !isPlain(now) || !isPlain(params)) return false;
  const kept: Plain = { ...params };
  for (const spec of described.settings) {
    if (
      spec.kind === "expression" &&
      hasOwn(was, spec.name) &&
      sameValue(own(was, spec.name), own(now, spec.name))
    ) {
      setOwn(kept, spec.name, own(was, spec.name));
    }
  }
  const copy: Plain = { ...renamed };
  setOwn(copy, "params", kept);
  return sameValue(copy, after);
}

/** Whether `item`, as it was, becomes as it is by the rename alone. */
function explainedBy(item: Change, from: string, to: string, types: RenameTypes): boolean {
  return renameExplains(item.ref, item.before, item.after, from, to, types);
}

/**
 * The blocks renamed from `before` to `after`: each removed block that, renamed, is one
 * and only one added block, and that no other removed block matches. A block read through
 * the renames already found matches too, so a chain of renames (a server renamed, then the
 * pool it names) is found before any is taken in (review r641b); each pass finds at least
 * one more rename, or the search ends.
 */
function renames(changes: readonly Change[], types: RenameTypes): [Change, Change][] {
  const blocks = changes.filter(
    (item) => item.ref.kind === "list" && item.ref.key === "components",
  );
  const removed = blocks.filter((item) => item.after === undefined);
  const added = blocks.filter((item) => item.before === undefined);
  const id = (item: Change) => (item.ref as { id: string }).id;
  const pairs: [Change, Change][] = [];
  // bound: each pass pairs at least one more removed block, or returns.
  for (;;) {
    const known = pairs.map(([gone, made]) => [id(gone), id(made)] as const);
    const through = (gone: Change) =>
      known.reduce(
        (value, [from, to]) => renamedItem(gone.ref, value, from, to, types),
        gone.before,
      );
    const becomes = (gone: Change, made: Change) =>
      renameExplains(gone.ref, through(gone), made.after, id(gone), id(made), types);
    const open = removed.filter((gone) => !pairs.some(([paired]) => paired === gone));
    const free = added.filter((made) => !pairs.some(([, paired]) => paired === made));
    const more: [Change, Change][] = [];
    for (const gone of open) {
      const matches = free.filter((made) => becomes(gone, made));
      const [made] = matches;
      if (matches.length !== 1 || made === undefined) continue;
      if (open.every((other) => other === gone || !becomes(other, made))) more.push([gone, made]);
    }
    if (more.length === 0) return pairs;
    pairs.push(...more);
  }
}

/**
 * The review's changes from `before` to `after`: `changesBetween`, with each block rename
 * one change whose parts are its removal and addition and every other change the rename
 * alone explains (issue 263). A connection whose `from` names the block is a removal and an
 * addition too; renamed, the one is the other, so both are parts.
 */
export function reviewChanges(
  before: Model,
  after: Model,
  types: RenameTypes | null = null,
): Change[] {
  const changes = changesBetween(before, after);
  if (types === null) return changes;
  const taken = new Set<Change>();
  const grouped = new Map<Change, Change>();
  for (const [gone, made] of renames(changes, types)) {
    const from = (gone.ref as { id: string }).id;
    const to = (made.ref as { id: string }).id;
    const references = changes.filter((item) => {
      if (item === gone || item === made || taken.has(item)) return false;
      if (item.before !== undefined && item.after !== undefined) {
        return explainedBy(item, from, to, types);
      }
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
            from,
            to,
            types,
          ),
      );
    });
    const parts = [made, gone, ...references].sort((a, b) => a.key.localeCompare(b.key));
    for (const part of parts) taken.add(part);
    grouped.set(made, {
      key: `rename:components:${from}`,
      ref: made.ref,
      before: gone.before,
      after: made.after,
      renamed: { from, to },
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
export function adoptRename(
  baseline: Model,
  mark: Change,
  types: RenameTypes | null,
  shown: Model,
): Model {
  const adopted = adopt(baseline, mark);
  const renamed = mark.renamed;
  if (renamed === undefined || types === null) return adopted;
  return renamedModel(adopted, renamed.from, renamed.to, types, shown);
}

/**
 * `model` with every item that names the block `from` naming `to`, as the service's
 * `rename_component` renames it (`renamedItem`), each expression kept as written where the
 * model shown keeps it so (`keptExpressions`). Its limit (review r641b): where the model
 * shown has no such item, or its expression changed since, the rename is applied by text,
 * which for an expression that does not parse differs from the service's.
 */
export function renamedModel(
  model: Model,
  from: string,
  to: string,
  types: RenameTypes,
  shown: Model,
): Model {
  const copy = structuredClone(model);
  for (const key of Object.keys(LISTS)) {
    const items = own(copy, key);
    if (!Array.isArray(items)) continue;
    const ref: ItemRef = { kind: "list", key, id: "" };
    setOwn(
      copy,
      key,
      items.map((item) =>
        keptExpressions(renamedItem(ref, item, from, to, types), item, shown, types),
      ),
    );
  }
  return copy;
}

/**
 * `renamed`, a component the interface renamed from `item`, with each expression setting
 * kept as `item` wrote it where the model shown keeps it so: the service leaves an
 * expression it cannot parse as it is (`sd_expressions.renamed`), and the interface does
 * not parse, so the model shown, which the service renamed, says which it did (review r641a).
 */
function keptExpressions(
  renamed: unknown,
  item: unknown,
  shown: Model,
  types: RenameTypes,
): unknown {
  if (!isPlain(renamed) || !isPlain(item)) return renamed;
  const type = own(item, "type");
  const described = typeof type === "string" ? own<RenameTypes[string]>(types, type) : undefined;
  const params = own(item, "params");
  const after = own(renamed, "params");
  if (described === undefined || !isPlain(params) || !isPlain(after)) return renamed;
  const shownItem = (shown.components ?? []).find((other) => other.id === own(renamed, "id"));
  const shownParams = isPlain(shownItem) ? own(shownItem, "params") : undefined;
  if (!isPlain(shownParams)) return renamed;
  const kept: Plain = { ...after };
  for (const spec of described.settings) {
    if (spec.kind !== "expression" || !hasOwn(params, spec.name)) continue;
    if (sameValue(own(shownParams, spec.name), own(params, spec.name)))
      setOwn(kept, spec.name, own(params, spec.name));
  }
  return { ...renamed, params: kept };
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
  shown: Model,
): Model {
  return marks.reduce((model, mark) => adoptRename(model, mark, types, shown), baseline);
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

/** The key `ref`, with the block name `from` written `to` where the key holds it: a
 * component's id, or a connection's `from` end (`<id>.<port>`). */
function keyRenamed(ref: ItemRef, from: string, to: string): ItemRef {
  if (ref.kind !== "list") return ref;
  if (ref.key === "components" && ref.id === from) return { ...ref, id: to };
  if (ref.key === "connections" && ref.id.startsWith(`${from}.`)) {
    return { ...ref, id: to + ref.id.slice(from.length) };
  }
  return ref;
}

/** What a write was, for the baseline: the user's own, a Reject, or a rename's Reject (the
 * service's `rename_component` from `from` back to `to`). */
export type Rejecting = false | true | { readonly from: string; readonly to: string };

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
        ? keyRenamed(item.ref, rejecting.to, rejecting.from)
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
 * Each name of a block `model` lacks, with its item: ends, metrics and `refers_to` settings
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
          .filter((block) => block !== "model" || own(model, "domain") !== "process")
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
        .filter((spec) => (spec.refers_to?.length ?? 0) > 0 && hasOwn(params, spec.name))
        .flatMap((spec) => {
          const value = own(params, spec.name);
          return (Array.isArray(value) ? value : [value])
            .filter((entry) => typeof entry === "string")
            .map((block) => ({ block, by: `block ${own(item, "id")}` }));
        });
    }),
  ];
  return named.filter(({ block }) => !ids.has(block));
}

/** The notice of a Reject all whose baseline names missing blocks (judge's fourth ruling). */
export function brokenBaselineText(missing: readonly { block: string; by: string }[]): string {
  const each = [...new Set(missing.map(({ block, by }) => `${by} names ${block}`))];
  return `Reject all restored the model as it was, and it names blocks it does not have: ${each.join("; ")}.`;
}

/** The notice for the renames taken in with the user's own write (judge's decision B). */
export function takenInText(
  renames: readonly { from: string; to: string }[],
  added: readonly string[] = [],
): string {
  const blocks = added.length === 1 ? "block" : "blocks";
  const addedText =
    added.length === 0
      ? ""
      : `Your change builds on the added ${blocks} ${listed(added)}, so ${added.length === 1 ? "its addition was" : "their additions were"} accepted. To take ${added.length === 1 ? "it" : "them"} back, remove the ${blocks}.`;
  if (renames.length === 0) return addedText;
  const renamed = renamesTakenText(renames);
  return addedText === "" ? renamed : `${renamed} ${addedText}`;
}

/** "a", "a and b", "a, b and c". */
function listed(names: readonly string[]): string {
  return names.length === 1
    ? (names[0] ?? "")
    : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
}

function renamesTakenText(renames: readonly { from: string; to: string }[]): string {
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

/** A name no block can have, to tell whether renaming a block changes an item. */
const NO_BLOCK = "\u0000";

/** Whether `item`, as it was or as it is, is the block `id` or names it (`renamedItem`). */
function namesBlock(item: Change, id: string, types: RenameTypes): boolean {
  if (keyRenamed(item.ref, id, NO_BLOCK) !== item.ref) return true;
  return [item.before, item.after].some(
    (value) =>
      value !== undefined && !sameValue(renamedItem(item.ref, value, id, NO_BLOCK, types), value),
  );
}

/** Whether `item`, as the write left it, is the block `id` or names it; a removal names none. */
function namesNow(item: Change, id: string, types: RenameTypes): boolean {
  const { after } = item;
  if (after === undefined) return false;
  if (keyRenamed(item.ref, id, NO_BLOCK) !== item.ref) return true;
  return !sameValue(renamedItem(item.ref, after, id, NO_BLOCK, types), after);
}

/**
 * The block a marked item supplies when taken in: a rename's new name, or the id of a block
 * an outside write added that `after` still has (one the write removes needs no take-in).
 */
function supplied(mark: Change, after: Model): string | null {
  if (mark.renamed !== undefined) return mark.renamed.to;
  const id = addedBlock(mark);
  const kept = (after.components ?? []).some((item) => item.id === id);
  return id !== null && kept ? id : null;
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
): Model {
  if (types === null) return baseline;
  let current = baseline;
  // bound: each pass takes in at least one mark, and a mark taken in is no longer one.
  for (;;) {
    const missing = new Set(missingBlocks(current, types).map(({ block }) => block));
    const marks = reviewChanges(current, shown, types).filter((mark) => {
      const block = supplied(mark, shown);
      return block !== null && missing.has(block) && !already.has(block);
    });
    if (marks.length === 0) return current;
    current = adoptAll(
      current,
      [
        ...marks.filter((mark) => mark.renamed !== undefined),
        ...marks.filter((mark) => mark.renamed === undefined),
      ],
      types,
      shown,
    );
  }
}

/** The id of the block `mark` adds, or `null` for any other mark (a rename included). */
export function addedBlock(mark: Change): string | null {
  const { ref } = mark;
  return ref.kind === "list" &&
    ref.key === "components" &&
    mark.before === undefined &&
    mark.renamed === undefined
    ? ref.id
    : null;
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
): Change[] {
  if (types === null) return [];
  const written = changesBetween(before, after);
  const already = new Set(missingBlocks(baseline, types).map(({ block }) => block));
  const taken: Change[] = [];
  let current = baseline;
  // Each pass compares the baseline adopted so far with the model shown again, so a mark
  // that shows only once another is taken in (a rename seen through another, review r641a)
  // is judged too. bound: each pass takes in at least one mark, and a mark taken in is no
  // longer a mark, or the loop ends.
  for (;;) {
    const marks = reviewChanges(current, before, types).filter(
      (mark) => supplied(mark, after) !== null,
    );
    // A rename is built on by an item naming its block as it was or is (decision B); an
    // added block only by an item the write leaves naming it, so a disconnect from it takes
    // nothing in (review r640c).
    const builds = marks.filter((mark) => {
      const block = supplied(mark, after) ?? "";
      const naming = mark.renamed === undefined ? namesNow : namesBlock;
      return written.some((item) => naming(item, block, types));
    });
    const kept = absorb(current, before, after);
    const missing = new Set(missingBlocks(kept, types).map(({ block }) => block));
    const more = marks.filter((mark) => {
      const block = supplied(mark, after) ?? "";
      return !builds.includes(mark) && missing.has(block) && !already.has(block);
    });
    const next = [...builds, ...more];
    if (next.length === 0) return taken;
    const ordered = [
      ...next.filter((mark) => mark.renamed !== undefined),
      ...next.filter((mark) => mark.renamed === undefined),
    ];
    current = adoptAll(current, ordered, types, before);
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
    return keys.flatMap((key) => fieldChanges(own(before, key), own(after, key), [...at, key]));
  }
  return sameValue(before, after) ? [] : [{ path: pointer(at), before, after }];
}

const NOUNS: Readonly<Record<string, Readonly<Record<string, string>>>> = Object.assign(
  record<Readonly<Record<string, string>>>(),
  {
    process: Object.assign(record<string>(), {
      components: "block",
      connections: "connection",
      parameters: "parameter",
      experiments: "experiment",
      objectives: "objective",
      constraints: "constraint",
    }),
    optimization: Object.assign(record<string>(), {
      variables: "decision",
      constraints: "limit",
      objective: "the goal",
    }),
  },
);

/** What a change is about, in the model's words: "block till", "the goal", "meta". */
export function changeSubject(item: Change, domain: unknown): string {
  const { ref } = item;
  const nouns = own<Record<string, string>>(NOUNS, String(domain)) ?? own(NOUNS, "process");
  const noun = own<string>(nouns, ref.key) ?? ref.key;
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

/** One line for a change: "Changed: block till (capacity: 1 → 2)". */
export function describeChange(item: Change, domain: unknown): string {
  if (item.renamed !== undefined) {
    // Each reference once: a connection keyed by the renamed end counts by its removal.
    const halves = [`list:components:${item.renamed.from}`, `list:components:${item.renamed.to}`];
    const others = (item.parts ?? []).filter(
      (part) => !halves.includes(part.key) && part.before !== undefined,
    ).length;
    const tail = others === 0 ? "" : ` (${others} reference${others === 1 ? "" : "s"})`;
    return `Renamed: ${changeSubject(item, domain)}${tail}`;
  }
  const kind = changeKind(item);
  const subject = changeSubject(item, domain);
  if (kind !== "changed") return `${WORDS[kind]}: ${subject}`;
  const fields = fieldChanges(item.before, item.after);
  const parts = fields
    .slice(0, 3)
    .map(
      (field) =>
        `${fieldName(field.path, item.after ?? item.before)}: ${valueText(field.before)} → ${valueText(field.after)}`,
    );
  if (fields.length > 3) parts.push(`${fields.length - 3} more`);
  return `${WORDS[kind]}: ${subject} (${parts.join("; ")})`;
}
