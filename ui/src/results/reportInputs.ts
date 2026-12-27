/**
 * What a run was asked to do, for the PDF report (issue 270): the box "What was modelled" of its
 * first page, and its inputs, from the model as the run read it (`GET /v1/runs/{rid}/model`).
 */
import { asWritten, replacedIn } from "../api/optionNames";
import type { Model, Summary } from "../api/types";
import { expressionText } from "../canvas/expression";
import { components, experiments, parameters, paramOf, typeName, words } from "../canvas/model";
import { counted, plural } from "../components/counts";
import { confidenceText, quantity } from "./display";
import type { Block, Table } from "./pdf";
import { isPlan, scenariosOf, solutionOf } from "./summary";

const isPlain = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const isNumber = (value: unknown): value is number =>
  typeof value === "number" && Number.isFinite(value);

/** The most rows of a table of inputs, and the most characters of a value. */
const MOST_ROWS = 300;
const MOST_TEXT = 240;
/** The most options that the first page describes. */
export const FIRST_PAGE_OPTIONS = 8;

/** The parts of a model that have a table of their own or say nothing of its inputs, as where it
 * ran. */
const APART = new Set([
  ...["format_version", "meta", "domain", "ui", "run", "experiments"],
  ...["parameters", "components", "connections"],
]);

/** A value of the model file in words: `{"dist": "exponential", "mean": "2 min"}` is
 * "exponential, mean 2 min". */
export function inputText(value: unknown): string {
  const text = plainText(value, false);
  return text.length <= MOST_TEXT ? text : `${text.slice(0, MOST_TEXT)}… (the model has the rest)`;
}

function plainText(value: unknown, isInside: boolean): string {
  const parameter = paramOf(value);
  if (parameter !== null) return parameter;
  if (Array.isArray(value)) {
    // No more than can be shown is read of a long list.
    const items = value.slice(0, MOST_TEXT).map((item) => plainText(item, true));
    return items.length === 0 ? "none" : items.join(", ");
  }
  if (!isPlain(value)) return String(value ?? "none");
  const { dist, file, column, expression, ...rest } = value;
  const parts = [
    ...(dist === undefined ? [] : [String(dist)]),
    ...(file === undefined ? [] : [`file ${String(file)}`]),
    ...(column === undefined ? [] : [`column ${String(column)}`]),
    ...(expression === undefined ? [] : [expressionText(expression)]),
    // "$table" is how the file writes a table's name.
    ...Object.entries(rest).map(
      ([key, item]) => `${key.replace(/^\$/, "")} ${plainText(item, true)}`,
    ),
  ];
  const text = parts.length === 0 ? "none" : parts.join(", ");
  return isInside && parts.length > 1 ? `(${text})` : text;
}

/** A run's summary with the model it read, `null` where that cannot be had, and the experiment. */
export interface Ran {
  summary: Summary;
  model: Model | null;
  experiment: string | null;
}

/** The rows of the box: how the run was set up, and what each option changes. */
export function modelledRows({ summary, model, experiment }: Ran): string[][] {
  const rows: string[][] = [];
  const { length, warmup, replications, confidence } = summary;
  if (isNumber(length)) {
    const settling =
      isNumber(warmup) && warmup > 0
        ? `, of which the first ${quantity(warmup, "s")} settle in and are not counted`
        : "";
    rows.push(["Run length", `${quantity(length, "s")}${settling}`]);
  }
  if (isNumber(replications)) {
    const level =
      isNumber(confidence) && replications > 1
        ? `, likely ranges at ${confidenceText(confidence)}`
        : "";
    rows.push(["Repeat runs", `${counted(replications)}${level}`]);
  }
  if (isPlan(summary)) {
    const { variables, limits } = solutionOf(summary);
    const size = `${plural(variables.length, "decision")} and ${plural(limits.length, "limit")}`;
    rows.push(["Plan", size]);
  }
  const blocks = components(model).length;
  if (blocks > 0) rows.push(["Model", plural(blocks, "block")]);
  const options = scenariosOf(summary).map(({ id }) => id);
  if (options.length > 1) {
    for (const id of options.slice(0, FIRST_PAGE_OPTIONS)) {
      rows.push([`Option ${id}`, changesText({ summary, model, experiment }, id)]);
    }
    const left = options.length - FIRST_PAGE_OPTIONS;
    if (left > 0) rows.push(["Other options", `${counted(left)} more, under Inputs`]);
  }
  return rows;
}

/** What option `id` changes of the model: "tills 2 (the model has 1)". */
function changesText(ran: Ran, id: string): string {
  const before = new Map(parameters(ran.model));
  const changes = setOf(ran, id).map(([name, value, isTyped]) => {
    const { value: held, type } = before.get(name) ?? {};
    const was = held === undefined ? "" : ` (the model has ${inputText(held)})`;
    const unit = isTyped || !isNumber(value) || type !== "quantity" ? "" : " in SI units";
    return `${name} ${inputText(value)}${unit}${was}`;
  });
  return changes.length === 0 ? "the model as it is" : changes.join(", ");
}

/** What option `id` sets, as it was typed in the experiment, with what its search put in the place
 * of a value (issue 824); else all of the summary's. The last of each says if it was typed: the
 * summary's are in SI units. */
function setOf(
  { summary, model, experiment }: Ran,
  id: string,
): (readonly [name: string, value: unknown, isTyped: boolean])[] {
  const held = experiments(model).find((each) => each.id === experiment)?.scenarios;
  const listed: unknown[] = Array.isArray(held) ? held : [];
  const typed = listed.find((item) => isPlain(item) && item.id === asWritten(id));
  const told = isPlain(summary.scenarios) ? summary.scenarios[id] : null;
  if (!isPlain(typed) || !isPlain(typed.set)) {
    const set = isPlain(told) && isPlain(told.set) ? told.set : {};
    return Object.entries(set).map(([name, value]) => [name, value, false]);
  }
  const found = replacedIn(summary).find(({ option }) => option === asWritten(id))?.values ?? [];
  const kept = Object.entries(typed.set).filter(
    ([name]) => !found.some((each) => each.name === name),
  );
  return [
    ...kept.map(([name, value]) => [name, value, true] as const),
    ...found.map(({ name, to }) => [name, to, false] as const),
  ];
}

/** The report's inputs, on a page of their own. */
export function inputBlocks(ran: Ran, isChangedSince: boolean): Block[] {
  const { summary, model } = ran;
  const heading = (text: string, size = 12): Block => ({
    ...{ text, size, bold: true, before: 12, keep: true },
  });
  const line = (text: string): Block => ({ text, size: 11, before: 4 });
  const blocks: Block[] = [{ text: "Inputs", size: 14, bold: true, keep: true, page: true }];
  if (model === null) {
    return [
      ...blocks,
      line("The model of this run could not be read, so its inputs are not here."),
    ];
  }
  blocks.push(line("These are the inputs as the run read them."));
  if (isChangedSince) blocks.push(line("The model of the project has changed since."));
  const { description } = isPlain(model.meta) ? model.meta : {};
  if (typeof description === "string" && description.trim() !== "") {
    blocks.push(heading("About the model, as its author wrote it"), line(description));
  }
  const options = scenariosOf(summary).slice(FIRST_PAGE_OPTIONS);
  if (options.length > 0) {
    const rows = options.map(({ id }) => [id, changesText(ran, id)]);
    blocks.push(heading("Options after the first page's"), ...cut(["Option", "Changes"], rows));
  }
  const inputs = parameters(model).map(([name, { value, min, max, unit, description }]) => [
    name,
    inputText(value) + (unit === undefined ? "" : ` (in ${inputText(unit)})`),
    min === undefined && max === undefined ? "any" : limitsText(min, max),
    description?.trim() || "not given",
  ]);
  if (inputs.length > 0) {
    const head = ["Input", "Value", "Allowed", "Where it comes from"];
    blocks.push(heading("Named inputs"), ...cut(head, inputs));
  }
  const settings = components(model).flatMap(({ id, type, params }) => {
    const held = Object.entries(params);
    if (held.length === 0) return [[id, typeName(type), "", ""]];
    return held.map(([formatKey, value], at) => [
      ...(at === 0 ? [id, typeName(type)] : ["", ""]),
      words(formatKey),
      inputText(value),
    ]);
  });
  if (settings.length > 0) {
    const head = ["Block", "Kind", "Setting", "Value"];
    blocks.push(heading("Settings of the blocks"), ...cut(head, settings));
  }
  const { connections } = model;
  const joined = (Array.isArray(connections) ? connections : []).flatMap((item) => {
    if (!isPlain(item)) return [];
    const { from, to, ...rest } = item;
    return [[inputText(from), inputText(to), inputText(rest).replace(/^none$/, "")]];
  });
  if (joined.length > 0) {
    const width = joined.some(([, , more]) => more !== "") ? 3 : 2;
    const head = ["From", "To", "With"].slice(0, width);
    const rows = joined.map((row) => row.slice(0, width));
    blocks.push(heading("How the blocks are joined"), ...cut(head, rows));
  }
  const asked = experiments(model).find((each) => each.id === ran.experiment);
  if (asked !== undefined) {
    // Its options are told on the first page, and in full above where they are many.
    const { id: _id, scenarios: _scenarios, ...rest } = asked;
    const rows = rowsOf(rest).map(([formatKey = "", value = ""]) => [words(formatKey), value]);
    if (rows.length > 0)
      blocks.push(heading("What the run was asked"), ...cut(["Setting", "Value"], rows));
  }
  const others: string[][] = [];
  for (const [formatKey, value] of Object.entries(model)) {
    if (APART.has(formatKey)) continue;
    if (typeof value !== "object") others.push([words(formatKey), inputText(value)]);
    const rows = rowsOf(value);
    if (rows.length > 0) blocks.push(heading(words(formatKey)), ...cut(["Name", "Value"], rows));
  }
  if (others.length > 0) blocks.push(heading("Other settings"), { rows: others, before: 4 });
  return blocks;
}

function limitsText(min: unknown, max: unknown): string {
  if (max === undefined) return `${inputText(min)} or more`;
  if (min === undefined) return `${inputText(max)} or less`;
  return `${inputText(min)} to ${inputText(max)}`;
}

/** A part of the model as names and values: a list's items by their ids, an object's by key. */
function rowsOf(value: unknown): string[][] {
  if (Array.isArray(value)) {
    return value.map((item, at) => {
      if (!isPlain(item) || typeof item.id !== "string") return [counted(at + 1), inputText(item)];
      const { id, ...rest } = item;
      return [id, inputText(rest)];
    });
  }
  if (isPlain(value)) return Object.entries(value).map(([key, item]) => [key, inputText(item)]);
  return [];
}

/** A table of at most `MOST_ROWS` rows, and how many are left out. */
function cut(head: readonly string[], rows: readonly string[][]): Block[] {
  const table: Table = { head, rows: rows.slice(0, MOST_ROWS), before: 4 };
  const left = rows.length - MOST_ROWS;
  if (left <= 0) return [table];
  const text = `${plural(left, "row")} more: the model file has them all.`;
  return [table, { text, size: 11, before: 4 }];
}
