/**
 * The fields of a calculator's form, drawn from the JSON Schema of its inputs, each with the
 * service's issues beside it (issue 783). `draft.ts` holds what they show.
 */
import { createContext, type ReactNode, useContext, useEffect, useId, useRef } from "react";
import type { CalculatorSchema, Issue } from "../api/types";
import { IssueList } from "../components/ServiceProblem";
import {
  type Draft,
  type DraftRow,
  type Fields,
  fieldsOf,
  kindOf,
  newRow,
  optionsOf,
} from "./draft";

/** The service's issues by the place of the form they are shown at (`placeOf`). */
export const IssuesAt = createContext<ReadonlyMap<string, Issue[]>>(new Map());

/** The option that lets the user type a number instead. */
export const OWN_NUMBER = "Another number";

interface FieldProps {
  schema: CalculatorSchema;
  draft: Draft;
  /** Where the field's value is in the request, as an issue's path names it. */
  path: string;
  required: boolean;
  onChange: (draft: Draft) => void;
}

function useIssues(path: string): { issues: Issue[]; id: string } {
  return { issues: useContext(IssuesAt).get(path) ?? [], id: useId() };
}

function Problems({ issues, id }: { issues: Issue[]; id: string }) {
  if (issues.length === 0) return null;
  return (
    <div id={id} className="calculator-problems">
      <IssueList issues={issues.map((issue) => ({ ...issue, path: "" }))} />
    </div>
  );
}

/** What a field takes, said under its label. */
function hintOf(schema: CalculatorSchema): string {
  const said = [schema.description];
  const kind = kindOf(schema);
  if (kind === "names") said.push("One name per line.");
  if (kind === "numbers") said.push("One number per line, or with spaces between them.");
  if (schema.examples?.[0] !== undefined) said.push(`Such as ${schema.examples[0]}.`);
  if (kind === "number" && schema.default !== undefined) {
    said.push(`${schema.default} when left empty.`);
  }
  return said.filter((text) => text !== undefined).join(" ");
}

/** The control for one value: an input, a list's text area or a choice. */
function Control({
  schema,
  draft,
  path,
  required,
  onChange,
  labels,
}: FieldProps & {
  labels: { "aria-labelledby"?: string; id?: string; "aria-describedby"?: string };
}) {
  const { issues, id } = useIssues(path);
  const kind = kindOf(schema);
  if (draft.is === "part" || draft.is === "rows") return null;
  const described = [labels["aria-describedby"], issues.length > 0 ? id : undefined]
    .filter((one) => one !== undefined)
    .join(" ");
  const shared = {
    ...labels,
    "aria-describedby": described || undefined,
    "aria-invalid": issues.length > 0 || undefined,
    "data-path": path,
  };
  const typed = (text: string) => onChange({ is: draft.is, text } as Draft);
  if (kind === "names" || kind === "numbers") {
    return (
      <>
        <textarea
          {...shared}
          rows={Math.min(Math.max(draft.text.split("\n").length, 2), 10)}
          value={draft.text}
          onChange={(event) => typed(event.target.value)}
        />
        <Problems issues={issues} id={id} />
      </>
    );
  }
  if (kind === "choice" || kind === "choice_or_number") {
    const own = draft.is === "own";
    return (
      <>
        <select
          {...shared}
          value={own ? OWN_NUMBER : draft.text}
          onChange={(event) =>
            onChange(
              event.target.value === OWN_NUMBER
                ? { is: "own", text: "" }
                : { is: "text", text: event.target.value },
            )
          }
        >
          {/* Shown until one is chosen; a factor with a default counts as its nominal level. */}
          {!own && draft.text === "" ? (
            <option value="">{required ? "Choose one" : "Not given"}</option>
          ) : null}
          {optionsOf(schema).map((option) => (
            <option key={option.const} value={option.const}>
              {option.title}
            </option>
          ))}
          {kind === "choice_or_number" ? <option value={OWN_NUMBER}>{OWN_NUMBER}</option> : null}
        </select>
        {own ? (
          <input
            type="text"
            inputMode="decimal"
            aria-label={`${schema.title ?? ""}: the number`}
            aria-invalid={shared["aria-invalid"]}
            aria-describedby={shared["aria-describedby"]}
            value={draft.text}
            onChange={(event) => typed(event.target.value)}
          />
        ) : null}
        <Problems issues={issues} id={id} />
      </>
    );
  }
  return (
    <>
      <input
        type="text"
        inputMode={kind === "number" ? "decimal" : undefined}
        {...shared}
        value={draft.text}
        onChange={(event) => typed(event.target.value)}
      />
      <Problems issues={issues} id={id} />
    </>
  );
}

function Labelled(props: FieldProps) {
  const id = useId();
  const hint = hintOf(props.schema);
  return (
    <div className="field">
      <label htmlFor={id}>
        {props.schema.title}
        {props.required ? null : " (optional)"}
      </label>
      {hint === "" ? null : (
        <span id={`${id}-hint`} className="small muted">
          {hint}
        </span>
      )}
      <Control
        {...props}
        labels={{ id, ...(hint === "" ? {} : { "aria-describedby": `${id}-hint` }) }}
      />
    </div>
  );
}

/** Fields that belong together; an optional part is there only when its box is ticked. */
function Part({ schema, draft, path, required, onChange }: FieldProps) {
  const { issues, id } = useIssues(path);
  if (draft.is !== "part") return null;
  const { fields } = draft;
  return (
    <fieldset className="calculator-part" aria-describedby={issues.length > 0 ? id : undefined}>
      <legend>
        {required ? (
          schema.title
        ) : (
          <label className="calculator-include">
            <input
              type="checkbox"
              checked={fields !== null}
              onChange={(event) =>
                onChange({ is: "part", fields: event.target.checked ? fieldsOf(schema, {}) : null })
              }
            />
            {schema.title}
          </label>
        )}
      </legend>
      {schema.description ? <p className="small muted">{schema.description}</p> : null}
      <Problems issues={issues} id={id} />
      {fields === null ? null : (
        <FieldList
          schema={schema}
          fields={fields}
          path={path}
          onChange={(next) => onChange({ is: "part", fields: next })}
        />
      )}
    </fieldset>
  );
}

/** A list of things with the same fields: a table with a row for each. */
function Rows({ schema, draft, path, onChange }: FieldProps) {
  const { issues, id } = useIssues(path);
  const add = useRef<HTMLButtonElement>(null);
  const removed = useRef(false);
  const heads = useId();
  // The button pressed goes with its row; the focus stays in the list, on a button that a list
  // full until then has only now enabled.
  useEffect(() => {
    if (!removed.current) return;
    removed.current = false;
    add.current?.focus();
  });
  if (draft.is !== "rows") return null;
  const { rows } = draft;
  const change = (next: DraftRow[]) => onChange({ is: "rows", rows: next });
  const item = schema.items ?? {};
  const columns = Object.entries(item.properties ?? {});
  const hint = (field: CalculatorSchema) => hintOf(field);
  return (
    <fieldset className="calculator-part" aria-describedby={issues.length > 0 ? id : undefined}>
      <legend>{schema.title}</legend>
      {schema.description ? <p className="small muted">{schema.description}</p> : null}
      <Problems issues={issues} id={id} />
      {rows.length === 0 ? null : (
        <div className="table-wrap">
          <table className="data-table calculator-rows">
            <caption className="visually-hidden">{schema.title}</caption>
            <thead>
              <tr>
                <th scope="col">Row</th>
                {columns.map(([name, field]) => (
                  <th key={name} scope="col">
                    <span id={`${heads}-${name}`}>{field.title}</span>
                    {hint(field) === "" ? null : (
                      <span id={`${heads}-${name}-hint`} className="small muted">
                        {hint(field)}
                      </span>
                    )}
                  </th>
                ))}
                <td />
              </tr>
            </thead>
            <tbody>
              {rows.map((row, at) => (
                <Row
                  key={row.key}
                  schema={item}
                  row={row}
                  number={at + 1}
                  path={`${path}/${at}`}
                  heads={heads}
                  onChange={(fields) =>
                    change(rows.map((one) => (one === row ? { ...row, fields } : one)))
                  }
                  onRemove={() => {
                    change(rows.filter((one) => one !== row));
                    removed.current = true;
                  }}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
      <button
        type="button"
        className="secondary"
        ref={add}
        disabled={rows.length >= (schema.maxItems ?? Number.POSITIVE_INFINITY)}
        onClick={() => change([...rows, newRow(schema)])}
      >
        Add a row to {schema.title}
      </button>
    </fieldset>
  );
}

function Row({
  schema,
  row,
  number,
  path,
  heads,
  onChange,
  onRemove,
}: {
  schema: CalculatorSchema;
  row: DraftRow;
  number: number;
  path: string;
  heads: string;
  onChange: (fields: Fields) => void;
  onRemove: () => void;
}) {
  const { issues, id } = useIssues(path);
  const head = useId();
  return (
    <tr>
      <th scope="row">
        <span id={head}>{number}</span>
        <Problems issues={issues} id={id} />
      </th>
      {Object.entries(schema.properties ?? {}).map(([name, field]) => {
        const draft = row.fields[name];
        if (draft === undefined) return null;
        return (
          <td key={name}>
            <Control
              schema={field}
              draft={draft}
              path={`${path}/${name}`}
              required={(schema.required ?? []).includes(name)}
              onChange={(next) => onChange({ ...row.fields, [name]: next })}
              labels={{
                "aria-labelledby": `${heads}-${name} ${head}`,
                ...(hintOf(field) === "" ? {} : { "aria-describedby": `${heads}-${name}-hint` }),
              }}
            />
          </td>
        );
      })}
      <td>
        <button type="button" className="link" onClick={onRemove}>
          Remove row {number}
        </button>
      </td>
    </tr>
  );
}

/** Every field of an object, in the order of its schema. */
export function FieldList({
  schema,
  fields,
  path,
  onChange,
}: {
  schema: CalculatorSchema;
  fields: Fields;
  path: string;
  onChange: (fields: Fields) => void;
}): ReactNode {
  return Object.entries(schema.properties ?? {}).map(([name, field]) => {
    const draft = fields[name];
    if (draft === undefined) return null;
    const props: FieldProps = {
      schema: field,
      draft,
      path: `${path}/${name}`,
      required: (schema.required ?? []).includes(name),
      onChange: (next) => onChange({ ...fields, [name]: next }),
    };
    if (draft.is === "part") return <Part key={name} {...props} />;
    if (draft.is === "rows") return <Rows key={name} {...props} />;
    return <Labelled key={name} {...props} />;
  });
}
