/**
 * An `optimization` model as the Canvas's Table and Diagram views read and change it
 * (spec 3 "Canvas behaviour", Optimization models; spec 2 "Mathematical optimization in the
 * model file"; `docs/design/canvas-interactions.md` "The model and the canvas").
 *
 * In the interface's words the variables are decisions, the objective the goal and the
 * constraints limits. Every change is one batch of `set_path` and `remove_path` edits on
 * `/variables`, `/objective` and `/constraints`, built from the model shown; `null` sends
 * nothing. The interface checks nothing itself: a number is sent as a number when it
 * follows spec 1's number grammar and as typed otherwise, so the service says what is wrong.
 *
 * An indexed model (spec 1 "Indexed optimization", format 0.2; AKS-123) is read as written,
 * not expanded: a decision with `over` repeats over sets, a limit with `for` repeats too, and
 * `terms` add a decision times a number or a table, summed over the decision's other sets.
 * The views read them in words and draw them; renaming or removing a decision carries its terms
 * with it. The terms are not edited here; the sets and the tables are (`data.ts`).
 */
import type { Edit, LinearConstraint, Model, Variable } from "../../../api/types";
import { expressionText, lagged } from "../../expression";
import { pointer, readNumber, shown } from "../../model";
import { hasOwn, own, setOwn } from "../../own";
import { sameValue } from "../../review";
import { type Fault, readFormula } from "./formula";
import { factorsOf, readAmount, tableOf } from "./numbers";
import { CARD_HEIGHT, CARD_WIDTH, gapFor } from "./planLabels";

type Plain = Record<string, unknown>;

function isPlain(value: unknown): value is Plain {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export interface Row<T> {
  /** The entry's place in its list, which its pointers use. */
  index: number;
  item: T;
}

function rows<T>(list: unknown): Row<T>[] {
  if (!Array.isArray(list)) return [];
  return list.flatMap((item, index) => (isPlain(item) ? [{ index, item: item as T }] : []));
}

export function variablesOf(model: Model): Row<Variable>[] {
  return rows<Variable>(model.variables);
}

export function constraintsOf(model: Model): Row<LinearConstraint>[] {
  return rows<LinearConstraint>(model.constraints);
}

/** The objective's coefficients, or `{}` when it has none that can be read. */
export function linearOf(holder: unknown): Plain {
  const linear = own(holder, "linear");
  return isPlain(holder) && isPlain(linear) ? linear : {};
}

function idText(item: { id?: unknown }): string {
  return typeof item.id === "string" ? item.id : shown(item.id);
}

const OPS: Readonly<Record<string, string>> = { "<=": "≤", ">=": "≥", "==": "=" };

/** `5 × chairs − 2 × tables`, or `0` for no coefficients. */
function terms(model: Model, linear: Plain): string {
  const parts = Object.entries(linear).map(([name, value], index) => {
    const negative = typeof value === "number" && value < 0;
    const amount = negative ? shown(-value) : amountText(model, value);
    const sign = index === 0 ? (negative ? "−" : "") : negative ? " − " : " + ";
    return `${sign}${amount} × ${name}`;
  });
  return parts.length === 0 ? "0" : parts.join("");
}

/** The set ids of an `over` or a `for`, or `[]` when there are none that can be read. */
export function setsOf(holder: unknown, key: "over" | "for"): string[] {
  const value = own(holder, key);
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
}

/** A term of the goal or a limit, as the file holds it. */
export interface PlanTerm {
  index: number;
  variable: unknown;
  coefficient?: unknown;
  /** The term's own `index` (format 0.4): the set read at each place of the variable. */
  places?: unknown;
  /** The filter that it sums over (issue 1158). */
  where?: unknown;
  /** What is read where an earlier member is not there (issue 1158). */
  outside?: unknown;
}

/** The terms of the goal or a limit that are objects. */
export function termsOf(holder: unknown): PlanTerm[] {
  const list = own(holder, "terms");
  if (!Array.isArray(list)) return [];
  return list.flatMap((item, index) =>
    isPlain(item)
      ? [
          {
            index,
            variable: own(item, "variable"),
            coefficient: own(item, "coefficient"),
            places: own(item, "index"),
            where: own(item, "where"),
            outside: own(item, "outside"),
          },
        ]
      : [],
  );
}

/** Whether the model uses the indexed layout: sets, tables, `over`, `for` or `terms`. */
export function isIndexed(model: Model): boolean {
  if (hasOwn(model, "sets") || hasOwn(model, "tables") || hasOwn(model.objective, "terms")) {
    return true;
  }
  return (
    variablesOf(model).some(({ item }) => hasOwn(item, "over")) ||
    constraintsOf(model).some(({ item }) => hasOwn(item, "for") || hasOwn(item, "terms"))
  );
}

/** Whether a limit has a planning word, which is read out beside it (issue 1158). */
export function isPlanned(model: Model): boolean {
  return constraintsOf(model).some(({ item }) => hasOwn(item, "soft") || hasOwn(item, "when"));
}

/** "one for each depots × customers", or `null` for a decision with no sets. */
export function repeatsText(holder: unknown): string | null {
  const sets = setsOf(holder, "over");
  return sets.length === 0 ? null : `one for each ${sets.join(" × ")}`;
}

/** `name[a, b]` for a value over sets `a` and `b`, then `outside`; `name` for none. */
function indexed(name: string, sets: readonly string[], outside = ""): string {
  return sets.length === 0 ? name : `${name}[${sets.join(", ")}${outside}]`;
}

/** The sets of the table `id`. */
function tableSets(model: Model, id: string): string[] {
  return setsOf(own(model.tables, id), "over");
}

/** A number of the plan, as text: `cost[depots, customers] × growth`, `2`. */
export function amountText(model: Model, value: unknown): string {
  const table = tableOf(value);
  if (table !== null) return indexed(table, tableSets(model, table));
  return (
    factorsOf(value)
      ?.map((factor) => amountText(model, factor))
      .join(" × ") ?? shown(value)
  );
}

/** "Σ over customers cost[depots, customers] × ship[depots, customers]". */
function termText(model: Model, term: PlanTerm, bound: readonly string[]): string {
  const name = typeof term.variable === "string" ? term.variable : shown(term.variable);
  const variable = variablesOf(model).find(({ item }) => item.id === term.variable)?.item;
  const over = setsOf(variable, "over");
  // A term's `index` names the set read at each place of the variable (format 0.4); the
  // loader checks it, so one that is not a name per place falls back to the variable's own.
  const places = term.places;
  const read = Array.isArray(places) ? places.map(placeText) : [];
  const isRead = read.length === over.length && read.every((place) => place !== null);
  const all = isRead
    ? (read as { set: string; text: string }[])
    : over.map((set) => ({ set, text: set }));
  const sets = all.map(({ set }) => set);
  const summed = sets.filter((set) => !bound.includes(set));
  const factor = term.coefficient === undefined ? "" : `${amountText(model, term.coefficient)} × `;
  const where = typeof term.where === "string" ? ` in ${term.where}` : "";
  const sum = summed.length === 0 ? "" : `Σ over ${summed.join(", ")}${where} `;
  const only = summed.length === 0 && where !== "" ? ` (only${where})` : "";
  const isLagged = all.some(({ set, text }) => set !== text);
  const outside =
    isLagged && term.outside !== undefined ? ` else ${amountText(model, term.outside)}` : "";
  const readAt = all.map(({ text }) => text);
  return `${sum}${factor}${indexed(name, readAt, outside)}${only}`;
}

/** A place of a term's `index`: its set, and as it reads, `months - 1` for the one before. */
function placeText(place: unknown): { set: string; text: string } | null {
  if (typeof place === "string") return { set: place, text: place };
  const [set, lag] = [own(place, "set"), own(place, "lag")];
  return typeof set === "string" && typeof lag === "number"
    ? { set, text: lagged(set, lag) }
    : null;
}

/** The left-hand side: the coefficients, then the terms, then the `expression` (format 0.5). */
function sideText(model: Model, holder: unknown, bound: readonly string[]): string {
  const linear = linearOf(holder);
  const parts = termsOf(holder).map((term) => termText(model, term, bound));
  if (Object.keys(linear).length > 0) parts.unshift(terms(model, linear));
  if (hasOwn(holder, "expression")) parts.push(expressionText(own(holder, "expression"), model));
  return parts.join(" + ");
}

const senseText = (sense: unknown) =>
  sense === "minimize" ? "Minimize" : sense === "maximize" ? "Maximize" : shown(sense);

/** A goal weighed against the first, in the same words: "Minimize 3 × carbon". */
export function otherGoalText(model: Model, holder: unknown): string {
  const sense = senseText(own(holder, "sense"));
  const side = sideText(model, holder, []);
  return side === "" ? `${sense}: no decision has a coefficient yet` : `${sense} ${side}`;
}

/** "Maximize 45 × chairs + 80 × tables". */
export function goalSentence(model: Model): string {
  const objective = isPlain(model.objective) ? model.objective : {};
  const sense = senseText(objective.sense);
  const side = sideText(model, objective, []);
  const isSoft = constraintsOf(model).some(({ item }) => hasOwn(item, "soft"));
  const sign = objective.sense === "maximize" ? "−" : "+";
  const missed = isSoft ? ` ${sign} the cost of what is missed` : "";
  if (side === "") return `${sense}: no decision has a coefficient yet`;
  return `${sense} ${side}${missed}`;
}

/**
 * "5 × chairs + 20 × tables ≤ 400"; for an indexed limit "For each depots: Σ over customers
 * ship[depots, customers] ≤ supply[depots]".
 */
export function limitText(limit: LinearConstraint, model: Model = {}): string {
  const op =
    typeof limit.op === "string" ? (own<string>(OPS, limit.op) ?? limit.op) : shown(limit.op);
  const bound = setsOf(limit, "for");
  const side = sideText(model, limit, bound) || "0";
  const filter = own(limit, "where");
  const where = typeof filter === "string" ? ` in ${filter}` : "";
  const each = bound.length === 0 ? "" : `For each ${bound.join(" × ")}${where}: `;
  const when = own(limit, "when");
  const isNo = own(when, "is") === 0;
  const only = isPlain(when)
    ? `when ${shown(own(when, "variable"))} is ${isNo ? "no" : "yes"}, `
    : "";
  const soft = own(limit, "soft");
  const missed = isPlain(soft)
    ? `, or ${amountText(model, own(soft, "penalty"))} for each unit missed`
    : "";
  return `${each}${only}${side} ${op} ${amountText(model, limit.rhs)}${missed}`;
}

/** The names a list's new rows get: `<prefix>_<n>`, `n` counting on from the highest of any id
 * of that form in the list. */
function newNames(list: unknown, prefix: string): (past: number) => string {
  let highest = 0;
  for (const { item } of rows<{ id?: unknown }>(list)) {
    const found =
      typeof item.id === "string" ? new RegExp(`^${prefix}_(\\d+)$`).exec(item.id) : null;
    if (found) highest = Math.max(highest, Number(found[1]));
  }
  return (past) => `${prefix}_${highest + 1 + past}`;
}

/** Appends to a list, or writes the list whole when the model has none. */
function append(model: Model, key: string, value: unknown): Edit[] {
  return Array.isArray(model[key])
    ? [{ edit: "set_path", path: `/${key}/-`, value }]
    : [{ edit: "set_path", path: `/${key}`, value: [value] }];
}

/** A new decision starts at 0, since most amounts cannot be negative (issue 1020). The format's
 * own default stays "no lower bound", so a saved model keeps its answer. */
export function newDecisions(model: Model): (past: number) => Variable {
  const name = newNames(model.variables, "decision");
  return (past) => ({ id: name(past), type: "continuous", lower: 0 });
}

export function newLimits(model: Model): (past: number) => LinearConstraint {
  const name = newNames(model.constraints, "limit");
  return (past) => ({ id: name(past), linear: {}, op: "<=", rhs: 0 });
}

export function addDecision(model: Model): Edit[] {
  return append(model, "variables", newDecisions(model)(0));
}

export function addLimit(model: Model): Edit[] {
  return append(model, "constraints", newLimits(model)(0));
}

function valueAtPath(model: Model, path: string): unknown {
  let here: unknown = model;
  for (const part of path.split("/").slice(1)) {
    const key = part.replace(/~1/g, "/").replace(/~0/g, "~");
    if (Array.isArray(here)) here = here[Number(key)];
    else if (isPlain(here)) here = own(here, key);
    else return undefined;
  }
  return here;
}

/**
 * A field committed with `text`: a number when it reads as one, else the text; an emptied
 * optional field is removed. `null` when nothing would change. `read` is how the text is read.
 */
export function fieldEdits(
  model: Model,
  path: string,
  text: string,
  optional: boolean,
  read: (text: string) => unknown = readNumber,
): Edit[] | null {
  const current = valueAtPath(model, path);
  if (optional && text.trim() === "") {
    return current === undefined ? null : [{ edit: "remove_path", path }];
  }
  const value = read(text);
  return sameValue(current, value) ? null : [{ edit: "set_path", path, value }];
}

/** The same for a bound or a limit, which a parameter, a table or a product may be too. */
export function amountEdits(
  model: Model,
  path: string,
  text: string,
  optional: boolean,
): Edit[] | null {
  return fieldEdits(model, path, text, optional, (typed) => readAmount(model, typed, true));
}

/**
 * A solver setting (`time_limit` or `mip_gap`, spec 1 `solver`, format 0.7; issue 416): set
 * in `solver`, which is written whole when the model has none; emptied, it is removed.
 */
export function solverEdits(model: Model, key: string, text: string): Edit[] | null {
  if (isPlain(model.solver)) return fieldEdits(model, `/solver/${key}`, text, true);
  if (text.trim() === "") return null;
  return [{ edit: "set_path", path: "/solver", value: { [key]: readNumber(text) } }];
}

/** A text field (a choice, a name) set as it is. */
export function textEdits(model: Model, path: string, value: string): Edit[] | null {
  return sameValue(valueAtPath(model, path), value) ? null : [{ edit: "set_path", path, value }];
}

/** A coefficient of `name` in the goal (`/objective`) or a limit (`/constraints/<i>`). */
export function coefficientEdits(
  model: Model,
  holder: string,
  name: string,
  text: string,
): Edit[] | null {
  const found = valueAtPath(model, holder);
  const read = (typed: string) => readAmount(model, typed, false);
  if (isPlain(found) && isPlain(found.linear)) {
    return fieldEdits(model, `${holder}/linear${pointer([name])}`, text, true, read);
  }
  if (text.trim() === "") return null;
  return [{ edit: "set_path", path: `${holder}/linear`, value: { [name]: read(text) } }];
}

/** Saves `typed` as the formula of the goal (`/objective`) or a limit (`/constraints/<i>`), or
 * takes it out when it is emptied (issue 853). `null` for one that cannot be read. */
export function formulaEdits(model: Model, holder: string, typed: string): Edit[] | null {
  const found = valueAtPath(model, holder);
  const path = `${holder}/expression`;
  if (typed.trim() === "") {
    return hasOwn(found, "expression") ? [{ edit: "remove_path", path }] : null;
  }
  const read = readFormula(model, typed, setsOf(found, "for"));
  if ("why" in read || sameValue(own(found, "expression"), read.expression)) return null;
  return [{ edit: "set_path", path, value: read.expression }];
}

/** Why `typed` is no formula for the goal or the limit at `holder`; `null` where it is one. */
export function formulaFault(model: Model, holder: string, typed: string): Fault | null {
  if (typed.trim() === "") return null;
  const read = readFormula(model, typed, setsOf(valueAtPath(model, holder), "for"));
  return "why" in read ? read : null;
}

/** Names SCIP as the solver, which takes a formula and HiGHS does not (spec 2 "Features an engine
 * supports"). */
export function solveWithScip(model: Model): Edit[] {
  return isPlain(model.run)
    ? [{ edit: "set_path", path: "/run/engine", value: "scip" }]
    : [
        {
          edit: "set_path",
          path: "/run",
          value: { target: "local", fidelity: "standard", engine: "scip" },
        },
      ];
}

/** What has coefficients: the goal, the limits, and the goals weighed against the first. */
export function holders(model: Model): { path: string; card: string; holder: unknown }[] {
  const goals = own(own(model, "trade_off"), "objectives");
  return [
    { path: "/objective", card: "goal", holder: model.objective },
    ...constraintsOf(model).map(({ index, item }) => ({
      path: `/constraints/${index}`,
      card: `limit:${index}`,
      holder: item,
    })),
    ...(Array.isArray(goals) ? goals : []).map((holder, at) => ({
      path: `/trade_off/objectives/${at}`,
      card: "",
      holder,
    })),
  ];
}

/** An expression with each decision that it names renamed. The file's depth is limited. */
export function renamedNode(node: unknown, rename: (text: string) => string): unknown {
  if (Array.isArray(node)) return node.map((item) => renamedNode(item, rename));
  if (!isPlain(node)) return node;
  const made: Plain = {};
  for (const [key, value] of Object.entries(node)) {
    const isName = key === "variable" && typeof value === "string";
    setOwn(made, key, isName ? rename(value) : renamedNode(value, rename));
  }
  return made;
}

/** The names of the decisions that the expressions of the plan hold, and those that a limit
 * depends on, as they are written. */
function namesInExpressions(model: Model): string[] {
  const names: string[] = [];
  for (const { holder } of holders(model)) {
    renamedNode(own(holder, "expression"), (text) => {
      names.push(text);
      return text;
    });
  }
  for (const { item } of constraintsOf(model)) {
    const name = own(own(item, "when"), "variable");
    if (typeof name === "string") names.push(name);
  }
  return names;
}

/**
 * One place where a goal or a limit uses a decision: a `linear` coefficient, keyed by the
 * decision's id or, for an indexed decision, by one of its expanded names
 * (`ship[north,park]`, spec 2 "Indexed problems"), or a term naming it (AKS-123).
 *
 * `references` is the one resolver that renaming, removing and the Diagram view all read,
 * so the three can never disagree about what uses a decision (review of PR #53, three
 * findings on this mapping).
 */
export interface Reference {
  /** The declared id of the decision used. */
  decision: string;
  /** The goal (`/objective`), a limit (`/constraints/<i>`) or a goal weighed against the first
   * (`/trade_off/objectives/<i>`). */
  holder: string;
  /** The Diagram card of the holder: `goal` or `limit:<i>`; `""` for a weighed goal, which has none. */
  card: string;
  kind: "linear" | "term";
  /** The `linear` key, as written (`ship`, `ship[north,park]`). */
  key: string;
  /** For an expanded key, its members with their brackets (`[north,park]`); else `""`. */
  members: string;
  /** For a term, its index in `terms`; else -1. */
  term: number;
  /** What it adds, as text: the coefficient, or the term's table id or number. */
  label: string;
}

const EXPANDED = /^(.+)(\[[^[\]]*\])$/;

/** The declared decision that `text` names, by its id or an expanded name, and the members. */
function named(
  text: string,
  ids: ReadonlySet<string>,
): { decision: string; members: string } | null {
  if (ids.has(text)) return { decision: text, members: "" };
  const decision = EXPANDED.exec(text)?.[1] ?? "";
  return ids.has(decision) ? { decision, members: text.slice(decision.length) } : null;
}

/** Every use of a declared decision in the goals and the limits, in model order: within each
 * holder its `linear` keys first, then its terms. Keys and terms naming no decision are not
 * listed (the service reports them, E175), nor are the names in an `expression`. */
export function references(model: Model): Reference[] {
  const ids = new Set(
    variablesOf(model).flatMap(({ item }) => (typeof item.id === "string" ? [item.id] : [])),
  );
  const found: Reference[] = [];
  for (const { path: holder, card, holder: item } of holders(model)) {
    for (const [key, value] of Object.entries(linearOf(item))) {
      const use = named(key, ids);
      if (use === null) continue;
      const { decision, members } = use;
      const amount = amountText(model, value);
      const label = members === "" ? amount : `${amount} ${members}`;
      found.push({ decision, holder, card, kind: "linear", key, members, term: -1, label });
    }
    for (const term of termsOf(item)) {
      if (typeof term.variable !== "string" || !ids.has(term.variable)) continue;
      const label =
        term.coefficient === undefined
          ? "1"
          : (tableOf(term.coefficient) ?? amountText(model, term.coefficient));
      found.push({
        decision: term.variable,
        holder,
        card,
        kind: "term",
        key: "",
        members: "",
        term: term.index,
        label,
      });
    }
  }
  return found;
}

/** Every name in a coefficient, a term or an expression of a goal or a limit, a decision's or not. */
function coefficientNames(model: Model): Set<string> {
  const keys = holders(model).flatMap(({ holder }) => Object.keys(linearOf(holder)));
  const inTerms = holders(model).flatMap(({ holder }) =>
    termsOf(holder).flatMap(({ variable }) => (typeof variable === "string" ? [variable] : [])),
  );
  keys.push(...inTerms, ...namesInExpressions(model));
  return new Set(keys.flatMap((key) => [key, EXPANDED.exec(key)?.[1] ?? key]));
}

/**
 * Renames decision `index` to `text`, and its uses in the goals and the limits (coefficients,
 * expanded names, terms and expressions) in the same batch, unless another decision has that name (the
 * service reports it).
 */
export function renameDecision(model: Model, index: number, text: string): Edit[] | null {
  const edits = renameDecisions(model, new Map([[index, text]]));
  return edits.length === 0 ? null : edits;
}

/**
 * The new name of each decision whose uses follow it to its name in `names`, and those of
 * `held`, whose uses cannot: the new name has coefficients that stay where they are. Nor do
 * uses follow to a name that two decisions would have, or from one that two have.
 */
export function followers(model: Model, names: ReadonlyMap<number, string>) {
  const variables = Array.isArray(model.variables) ? model.variables : [];
  const nameAt = (item: unknown, at: number) => names.get(at) ?? (isPlain(item) ? item.id : null);
  const before = tally(variables.map((item) => (isPlain(item) ? item.id : null)));
  const after = tally(variables.map(nameAt));
  const to = new Map<string, string>();
  const held = new Map<string, string>();
  for (const [index, name] of names) {
    const variable = variables[index];
    if (!isPlain(variable) || typeof variable.id !== "string" || variable.id === name) continue;
    if (before.get(variable.id) === 1 && after.get(name) === 1) to.set(variable.id, name);
  }
  // A name whose coefficients stay where they are is not written over: those that would move
  // onto it stay too, and so on along a chain of names.
  const used = coefficientNames(model);
  const uses = new Set(references(model).map((use) => use.decision));
  const moving = new Set(to.keys());
  for (const name of namesInExpressions(model)) {
    const use = named(name, moving);
    if (use !== null) uses.add(use.decision);
  }
  let kept = true;
  while (kept) {
    kept = false;
    for (const [old, name] of to) {
      if (!used.has(name) || to.has(name)) continue;
      kept = to.delete(old);
      if (uses.has(old)) held.set(old, name);
    }
  }
  return { to, held };
}

/** How many times each of `values` is there. */
function tally(values: unknown[]): Map<unknown, number> {
  const count = new Map<unknown, number>();
  for (const value of values) count.set(value, (count.get(value) ?? 0) + 1);
  return count;
}

/** The same for each decision in `names`, by its place, all at once: two may change names. */
export function renameDecisions(model: Model, names: ReadonlyMap<number, string>): Edit[] {
  const variables = Array.isArray(model.variables) ? model.variables : [];
  const { to } = followers(model, names);
  const edits: Edit[] = [];
  for (const [index, name] of names) {
    const variable = variables[index];
    if (!isPlain(variable) || variable.id === name) continue;
    edits.push({ edit: "set_path", path: `/variables/${index}/id`, value: name });
  }
  const uses = references(model).filter((use) => to.has(use.decision));
  // A holder's coefficients are written whole, with each key naming one renamed in place.
  const renamed = new Map<string, Map<string, string>>();
  for (const use of uses) {
    if (use.kind !== "linear") continue;
    const keys = renamed.get(use.holder) ?? new Map<string, string>();
    keys.set(use.key, `${to.get(use.decision)}${use.members}`);
    renamed.set(use.holder, keys);
  }
  for (const [holder, keys] of renamed) {
    const linear = linearOf(valueAtPath(model, holder));
    edits.push({
      edit: "set_path",
      path: `${holder}/linear`,
      value: Object.fromEntries(
        Object.entries(linear).map(([key, value]) => [keys.get(key) ?? key, value]),
      ),
    });
  }
  for (const use of uses) {
    if (use.kind === "term") {
      edits.push({
        edit: "set_path",
        path: `${use.holder}/terms/${use.term}/variable`,
        value: to.get(use.decision),
      });
    }
  }
  const moved = new Set(to.keys());
  for (const { path, holder } of holders(model)) {
    const before = own(holder, "expression");
    const value = renamedNode(before, (text) => {
      const use = named(text, moved);
      return use === null ? text : `${to.get(use.decision)}${use.members}`;
    });
    if (!sameValue(before, value))
      edits.push({ edit: "set_path", path: `${path}/expression`, value });
  }
  for (const { index, item } of constraintsOf(model)) {
    const name = own(own(item, "when"), "variable");
    const use = typeof name === "string" ? named(name, moved) : null;
    if (use === null) continue;
    const value = `${to.get(use.decision)}${use.members}`;
    edits.push({ edit: "set_path", path: `/constraints/${index}/when/variable`, value });
  }
  return edits;
}

/** Removes decision `index` with its coefficients and terms in the goals and the limits. An
 * expression that names it stays: what it would be without the decision is for the user to say. */
export function removeDecision(model: Model, index: number): Edit[] | null {
  const variable = Array.isArray(model.variables) ? model.variables[index] : undefined;
  if (variable === undefined) return null;
  const edits: Edit[] = [{ edit: "remove_path", path: `/variables/${index}` }];
  const name = isPlain(variable) ? variable.id : undefined;
  if (typeof name !== "string") return edits;
  const uses = references(model).filter((use) => use.decision === name);
  for (const use of uses) {
    if (use.kind === "linear") {
      edits.push({ edit: "remove_path", path: `${use.holder}/linear${pointer([use.key])}` });
    }
  }
  // Terms the last first within each holder, so each index still names the term it was
  // read from.
  const terms = uses.filter((use) => use.kind === "term");
  const holders = [...new Set(terms.map((use) => use.holder))];
  for (const holder of holders) {
    for (const use of terms.filter((item) => item.holder === holder).reverse()) {
      edits.push({ edit: "remove_path", path: `${holder}/terms/${use.term}` });
    }
  }
  return edits;
}

export function removeLimit(model: Model, index: number): Edit[] | null {
  return Array.isArray(model.constraints) && model.constraints[index] !== undefined
    ? [{ edit: "remove_path", path: `/constraints/${index}` }]
    : null;
}

const STEP_Y = 88;

export interface Card {
  key: string;
  x: number;
  y: number;
}

export interface DecisionCard extends Card {
  id: string;
  index: number;
}

export interface TargetCard extends Card {
  /** `goal`, or `limit:<index>`. */
  kind: "goal" | "limit";
  index: number;
}

export interface Line {
  /** A decision's id. */
  from: string;
  /** A target card's key. */
  to: string;
  label: string;
}

/**
 * The Diagram view's layout: decisions on the left, the goal and each limit on the right,
 * and a line from a decision to each card whose coefficients name it. Nothing is stored.
 */
export function diagramLayout(model: Model): {
  decisions: DecisionCard[];
  targets: TargetCard[];
  lines: Line[];
  /** The space between the two columns, wide enough for the coefficients. */
  gap: number;
  width: number;
  height: number;
} {
  const decisions = variablesOf(model).map(({ index, item }, at) => ({
    key: `decision:${index}`,
    id: idText(item),
    index,
    x: 0,
    y: at * STEP_Y,
  }));
  // One line per decision and card, labelled with every part the decision adds there, in
  // model order, joined with "+": a coefficient, an expanded name's coefficient with its
  // members (`1 [north,park]`), a term's table or number (review of PR #53).
  const known = new Set(decisions.map((card) => card.id));
  const parts = new Map<string, Line>();
  for (const use of references(model)) {
    if (use.card === "" || !known.has(use.decision)) continue;
    const key = `${use.decision}>${use.card}`;
    const line = parts.get(key);
    if (line) line.label = `${line.label} + ${use.label}`;
    else parts.set(key, { from: use.decision, to: use.card, label: use.label });
  }
  const gap = gapFor([...parts.values()], constraintsOf(model).length + 1);
  const right = CARD_WIDTH + gap;
  const targets: TargetCard[] = [
    { key: "goal", kind: "goal", index: -1, x: right, y: 0 },
    ...constraintsOf(model).map(({ index }, at) => ({
      key: `limit:${index}`,
      kind: "limit" as const,
      index,
      x: right,
      y: (at + 1) * STEP_Y,
    })),
  ];
  const order = new Map(targets.map((card, at) => [card.key, at]));
  const lines = [...parts.values()].sort((a, b) => (order.get(a.to) ?? 0) - (order.get(b.to) ?? 0));
  const rowsDrawn = Math.max(decisions.length, targets.length);
  return {
    decisions,
    targets,
    lines,
    gap,
    width: right + CARD_WIDTH,
    height: Math.max(rowsDrawn - 1, 0) * STEP_Y + CARD_HEIGHT,
  };
}

/** A value of the model as a field shows it; empty when it is not there. */
export function text(value: unknown): string {
  return value === undefined ? "" : shown(value);
}
