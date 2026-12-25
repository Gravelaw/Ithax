/**
 * "Fill from a file" (issue 951): the lists of a calculator taken from the columns of a CSV,
 * Excel or Parquet file, which the service reads and does not keep. The form shows what was
 * taken, so it can be read and changed before it is sent.
 */
import { useId, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { Calculator, FileColumn, FileColumns, ReadAs } from "../api/types";
import { lock } from "../canvas/busy";
import { counted, plural } from "../components/counts";
import { ServiceProblem } from "../components/ServiceProblem";
import { usePendingRequest } from "../components/usePendingRequest";
import { FILE_TYPES } from "../data/dropped";
import { isCsv, ReadAsChoice, readsAnotherWay, SheetChoice } from "../data/ReadChoices";
import type { Fields } from "./draft";
import {
  type Choice,
  type Choices,
  type Filled,
  filled,
  names,
  type Target,
  targetsOf,
} from "./fill";

const NONE: Choice = { columns: [], by: null };
const AGAIN = "Reading it another way reads the file again; choose its columns after.";

interface Picked {
  file: File;
  readAs: ReadAs;
  result: ApiResult<FileColumns>;
}

export function FillFromFile({
  client,
  calculator,
  fields,
  onFill,
}: {
  client: ApiClient;
  calculator: Calculator;
  fields: Fields;
  onFill: (fields: Fields) => void;
}) {
  const { busy, run } = usePendingRequest();
  const [picked, setPicked] = useState<Picked | null>(null);
  const [choices, setChoices] = useState<Choices>({});
  const [told, setTold] = useState<{ problem: boolean; text: string; of: Fields } | null>(null);
  const id = useId();
  const targets = targetsOf(calculator.inputs);
  if (targets.length === 0) return null;

  const read = (file: File, readAs: ReadAs) =>
    void run(
      () => client.readColumns(file, readAs),
      (result) => {
        setPicked({ file, readAs, result });
        setChoices({});
        setTold(null);
      },
    );

  const fill = (found: FileColumns) => {
    const result = filled(calculator, fields, found, choices);
    if (result.is === "problem") {
      setTold({ problem: true, text: result.message, of: fields });
      return;
    }
    onFill(result.fields);
    setTold({
      problem: false,
      text: saidOf(result, found.name, calculator.rows === "together"),
      of: result.fields,
    });
  };

  // What was said of a form that has changed since is no longer so.
  const shown = told?.of === fields ? told : null;
  const found = picked?.result.kind === "ok" ? picked.result.data : null;
  return (
    <fieldset className="calculator-part calculator-file">
      <legend>Fill from a file</legend>
      <label htmlFor={id}>CSV, Excel or Parquet file</label>
      <input
        id={id}
        type="file"
        accept={FILE_TYPES.join(",")}
        {...lock(false, busy)}
        onClick={(event) => {
          if (busy) event.preventDefault();
          // The same file, changed on the disk, can be chosen again.
          event.currentTarget.value = "";
        }}
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file !== undefined && !busy) read(file, {});
        }}
      />
      {picked === null ? null : <ServiceProblem result={picked.result} />}
      {picked === null ? null : <Again picked={picked} busy={busy} onRead={read} />}
      {found === null ? null : (
        <>
          {targets.map((target) => (
            <Columns
              key={target.field}
              target={target}
              apart={calculator.rows === "apart"}
              found={found}
              choice={choices[target.field] ?? NONE}
              onChange={(choice) => {
                setChoices((now) => ({ ...now, [target.field]: choice }));
                setTold(null);
              }}
            />
          ))}
          <NotNumbers
            columns={found.columns}
            naming={calculator.rows === "apart" && targets.some(({ is }) => is === "several")}
          />
          <button
            type="button"
            className="secondary"
            {...lock(false, busy)}
            onClick={() => {
              if (!busy) fill(found);
            }}
          >
            Fill the form
          </button>
        </>
      )}
      <p className={shown?.problem ? "calculator-problems" : "hint"} role="status">
        {busy ? "Reading the file…" : (shown?.text ?? (found === null ? "" : readOf(found)))}
      </p>
    </fieldset>
  );
}

/** What was read, before any of it is taken. */
const readOf = ({ name, records, columns }: FileColumns) =>
  `${name}: ${plural(records, "row")} in ${plural(columns.length, "column")}. Nothing of it is kept by the service.`;

/** What was taken into the form, and what was not. */
function saidOf(
  { rows, left, unnamed, missing, moved, emptied, cleared }: Extract<Filled, { is: "filled" }>,
  name: string,
  together: boolean,
): string {
  const said = [`Filled in from ${plural(rows, "row")} of ${name}.`];
  const out: string[] = [];
  if (left > 0) {
    out.push(together ? `${plural(left, "row")} with an empty cell` : plural(left, "empty cell"));
  }
  if (unnamed > 0)
    out.push(`${plural(unnamed, "number")} with no name beside ${unnamed === 1 ? "it" : "them"}`);
  if (out.length > 0) {
    const after = moved ? ", and what came after moved up" : "";
    said.push(`${out.join(" and ")} ${left + unnamed === 1 ? "was" : "were"} left out${after}.`);
  }
  if (missing.length > 0)
    said.push(`No number, so no list: ${listed(missing.map((one) => `‘${one}’`))}.`);
  if (emptied.length > 0) {
    said.push(`Emptied, with no column chosen: ${emptied.join(", ")}.`);
  }
  if (cleared.length > 0) {
    said.push(`Emptied, as still the worked example's: ${cleared.join(", ")}.`);
  }
  return said.join(" ");
}

/** Some of `names` in one line, and how many more there are. */
const listed = (names: readonly string[]) =>
  names.slice(0, 5).join(", ") + (names.length > 5 ? ` and ${counted(names.length - 5)} more` : "");

/** The columns that no list can take, each with the first of its cells that is no number. */
function NotNumbers({ columns, naming }: { columns: readonly FileColumn[]; naming: boolean }) {
  const empty = columns.flatMap(({ name, type }) => (type === "empty" ? [`‘${name}’`] : []));
  const texts = columns.flatMap(({ name, type, values }) => {
    const first = type === "text" ? values.find((cell) => typeof cell === "string") : undefined;
    return first === undefined ? [] : [`‘${name}’ (‘${first}’)`];
  });
  const words = columns
    .filter((column) => column.type === "text" && names(column))
    .map(({ name }) => `‘${name}’`);
  return (
    <>
      {texts.length === 0 ? null : (
        <p className="small muted">
          No list can take a column that holds text: {listed(texts)}. A number has a point for its
          decimals, and no comma.{" "}
          {naming && words.length > 0 ? `Still able to name groups: ${listed(words)}.` : null}
        </p>
      )}
      {empty.length === 0 ? null : (
        <p className="small muted">Empty in every row, so not offered: {listed(empty)}.</p>
      )}
    </>
  );
}

/**
 * Another worksheet, or a CSV's encoding and delimiter: always, since a file split at the wrong
 * sign can still give numbers ("width, mm" above "10,5").
 */
function Again({
  picked,
  busy,
  onRead,
}: {
  picked: Picked;
  busy: boolean;
  onRead: (file: File, readAs: ReadAs) => void;
}) {
  const { file, readAs, result } = picked;
  const sheets =
    result.kind === "ok" ? result.data.sheets : result.kind === "refused" ? result.sheets : null;
  const onChange = (change: ReadAs) => onRead(file, { ...readAs, ...change });
  const same = { hint: AGAIN, busy, onChange, legend: `Read ${file.name} as` };
  if (sheets != null && sheets.length > 1) {
    const value = result.kind === "ok" ? (result.data.sheet ?? undefined) : readAs.sheet;
    return (
      <SheetChoice {...same} legend={`Read ${file.name} from`} sheets={sheets} value={value} />
    );
  }
  return (result.kind === "ok" && isCsv(file.name)) || readsAnotherWay(result, file) ? (
    <ReadAsChoice {...same} value={readAs} />
  ) : null;
}

/** The columns for one target. */
function Columns({
  target,
  apart,
  found,
  choice,
  onChange,
}: {
  target: Target;
  apart: boolean;
  found: FileColumns;
  choice: Choice;
  onChange: (choice: Choice) => void;
}) {
  const id = useId();
  const all = found.columns.map((column, at) => ({ ...column, at }));
  const usable = all.filter((column) => column.type === "number");
  const only = choice.columns[0];
  const words = all.filter((column) => names(column) && column.at !== only);
  if (usable.length === 0) return <p>{target.title}: the file has no column of numbers.</p>;
  if (target.is !== "several") {
    return (
      <div className="field">
        <label htmlFor={id}>{target.title}: the column</label>
        <select
          id={id}
          value={only ?? ""}
          onChange={(event) => {
            const { value } = event.target;
            onChange({ columns: value === "" ? [] : [Number(value)], by: null });
          }}
        >
          <option value="">None: leave it empty</option>
          {usable.map((column) => (
            <option key={column.at} value={column.at}>
              {column.name}
            </option>
          ))}
        </select>
      </div>
    );
  }
  return (
    <fieldset className="calculator-part">
      <legend>{target.title}: the columns</legend>
      <p className="small muted">
        Each column ticked is one of them, up to {counted(target.most)}.
        {apart ? " Or tick one column, and choose the column that names its rows." : null}
      </p>
      <ul className="calculator-columns">
        {usable.map((column) => (
          <li key={column.at}>
            <label className="calculator-include">
              <input
                type="checkbox"
                checked={choice.columns.includes(column.at)}
                onChange={(event) => {
                  const others = choice.columns.filter((at) => at !== column.at);
                  const columns = event.target.checked ? [...others, column.at] : others;
                  const by = columns.length === 1 && columns[0] !== choice.by ? choice.by : null;
                  onChange({ columns: columns.sort((a, b) => a - b), by });
                }}
              />
              {column.name}
            </label>
          </li>
        ))}
      </ul>
      {!apart || choice.columns.length !== 1 ? null : (
        <div className="field">
          <label htmlFor={id}>Divide it by the column</label>
          <select
            id={id}
            aria-describedby={`${id}-names`}
            value={choice.by ?? ""}
            onChange={(event) => {
              const { value } = event.target;
              onChange({ ...choice, by: value === "" ? null : Number(value) });
            }}
          >
            <option value="">None: it is one of the {target.title.toLowerCase()}</option>
            {words.map((column) => (
              <option key={column.at} value={column.at}>
                {column.name}
              </option>
            ))}
          </select>
          <span id={`${id}-names`} className="small muted">
            A column of words or whole numbers; one with decimal numbers or long texts names none. A
            code such as 1E3 is read as the number 1000.
          </span>
        </div>
      )}
    </fieldset>
  );
}
