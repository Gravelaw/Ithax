/**
 * The model's parameters (spec 1 "Parameters"), shown in the side panel when nothing is
 * selected (`docs/design/canvas-interactions.md` "Selecting"). Each is created and changed
 * with `set_parameter` and removed with `remove_parameter` (spec 3 "Model edits"); clearing
 * `min` or `max` removes it with `remove_parameter_field` (issue 262). No scenario is made
 * here: the Experiment screen does that (AKS-120).
 *
 * A long list is read a page at a time, with a filter by id (issue 752): 9,001 parameters drawn
 * at once are 229,000 page elements, and each was compared with every issue. A parameter just
 * added, and one whose problem is chosen (`asked`), is turned to.
 */
import { useId, useMemo, useState } from "react";
import type { Issue, Model, Parameter } from "../api/types";
import { PAGE, PageButtons, placeText, usePages } from "../components/pages";
import { lock, useBusy } from "./busy";
import { issuesByParameter, parameterOf, parameters, readNumber, shown } from "./model";
import { CommitInput, type FieldActions, FieldIssues } from "./SettingFields";

const TYPES = ["integer", "number", "quantity"] as const;

type Field = "type" | "value" | "min" | "max";

/** A parameter whose page to turn to. Each new object asks once, for the same id too. */
export interface AskedParameter {
  id: string;
}

/** The element id of a parameter's field. */
function parameterField(id: string, field: Field): string {
  return `parameter-${id}-${field}`;
}

/** The element id of the field an issue of the parameter `id` is about, else of its value. */
export function issueField(issue: Issue, id: string): string {
  const inside = issue.path.split("/")[3];
  return parameterField(
    id,
    inside === "type" || inside === "min" || inside === "max" ? inside : "value",
  );
}

const NONE: Issue[] = [];

/** A typed value as the parameter's `type` writes it: a number, or a time as text. */
function typed(type: unknown, text: string): unknown {
  return type === "quantity" ? text.trim() : readNumber(text);
}

function ParameterRow({
  id,
  parameter,
  issues,
  readOnly,
  actions,
}: {
  id: string;
  parameter: Parameter;
  issues: Issue[];
  readOnly: boolean;
  actions: FieldActions;
}) {
  const busy = useBusy();
  const set = (field: "value" | "min" | "max", text: string) => {
    if (text.trim() === "") {
      // Cleared if the parameter holds it.
      if (field !== "value") {
        actions.edit(`clear ${field} of parameter ${id}`, (model) =>
          parameterOf(model, id)?.[field] === undefined
            ? null
            : [{ edit: "remove_parameter_field", id, field }],
        );
      }
      return;
    }
    // Read by the parameter's type.
    actions.edit(`set ${field} of parameter ${id}`, (model) => [
      {
        edit: "set_parameter",
        id,
        [field]: typed(parameterOf(model, id)?.type, text),
      },
    ]);
  };
  return (
    <fieldset className="parameter">
      <legend className="mono">{id}</legend>
      <FieldIssues issues={issues} />
      <div className="parameter-grid">
        <label htmlFor={parameterField(id, "type")} className="field-label">
          Type
        </label>
        <select
          id={parameterField(id, "type")}
          value={String(parameter.type)}
          {...lock(readOnly, busy)}
          onChange={(event) =>
            actions.edit(`set type of parameter ${id}`, [
              { edit: "set_parameter", id, type: event.target.value },
            ])
          }
        >
          {!TYPES.includes(parameter.type as (typeof TYPES)[number]) ? (
            <option value={String(parameter.type)}>{String(parameter.type)}</option>
          ) : null}
          {TYPES.map((type) => (
            <option key={type} value={type}>
              {type}
            </option>
          ))}
        </select>
        {(["value", "min", "max"] as const).map((field) => (
          <ParameterField
            key={field}
            id={parameterField(id, field)}
            label={
              field === "value" ? "Value" : field === "min" ? "Min (optional)" : "Max (optional)"
            }
            value={shown(parameter[field])}
            readOnly={readOnly}
            onCommit={(text) => set(field, text)}
          />
        ))}
      </div>
      <button
        type="button"
        className="secondary small-button"
        {...lock(readOnly, busy)}
        onClick={() => actions.edit(`remove parameter ${id}`, [{ edit: "remove_parameter", id }])}
      >
        Remove {id}
      </button>
    </fieldset>
  );
}

function ParameterField({
  id,
  label,
  value,
  readOnly,
  onCommit,
}: {
  id: string;
  label: string;
  value: string;
  readOnly: boolean;
  onCommit: (text: string) => void;
}) {
  return (
    <>
      <label htmlFor={id} className="field-label">
        {label}
      </label>
      <CommitInput id={id} value={value} readOnly={readOnly} onCommit={onCommit} />
    </>
  );
}

function AddParameter({
  readOnly,
  actions,
  onAdd,
}: {
  readOnly: boolean;
  actions: FieldActions;
  onAdd: (id: string) => void;
}) {
  const busy = useBusy();
  const base = useId();
  const [id, setId] = useState("");
  const [type, setType] = useState<string>("integer");
  const [value, setValue] = useState("");
  const [min, setMin] = useState("");
  const [max, setMax] = useState("");
  const add = () => {
    const edit: { edit: "set_parameter"; id: string; [field: string]: unknown } = {
      edit: "set_parameter",
      id: id.trim(),
      type,
      value: typed(type, value),
    };
    if (min.trim() !== "") edit.min = typed(type, min);
    if (max.trim() !== "") edit.max = typed(type, max);
    actions.edit(`add parameter ${id.trim()}`, [edit as { edit: "set_parameter"; id: string }]);
    onAdd(id.trim());
    setId("");
    setValue("");
    setMin("");
    setMax("");
  };
  return (
    <form
      className="add-parameter"
      aria-labelledby={`${base}-title`}
      onSubmit={(event) => {
        event.preventDefault();
        add();
      }}
    >
      <h3 className="subheading" id={`${base}-title`}>
        Add parameter
      </h3>
      <div className="parameter-grid">
        <label htmlFor={`${base}-id`} className="field-label">
          Id
        </label>
        <input
          id={`${base}-id`}
          className="mono"
          value={id}
          {...lock(readOnly, busy)}
          onChange={(event) => setId(event.target.value)}
        />
        <label htmlFor={`${base}-type`} className="field-label">
          Type
        </label>
        <select
          id={`${base}-type`}
          value={type}
          {...lock(readOnly, busy)}
          onChange={(event) => setType(event.target.value)}
        >
          {TYPES.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
        <label htmlFor={`${base}-value`} className="field-label">
          Value
        </label>
        <input
          id={`${base}-value`}
          value={value}
          {...lock(readOnly, busy)}
          onChange={(event) => setValue(event.target.value)}
        />
        <label htmlFor={`${base}-min`} className="field-label">
          Min (optional)
        </label>
        <input
          id={`${base}-min`}
          value={min}
          {...lock(readOnly, busy)}
          onChange={(event) => setMin(event.target.value)}
        />
        <label htmlFor={`${base}-max`} className="field-label">
          Max (optional)
        </label>
        <input
          id={`${base}-max`}
          value={max}
          {...lock(readOnly, busy)}
          onChange={(event) => setMax(event.target.value)}
        />
      </div>
      <button type="submit" className="secondary" {...lock(readOnly, busy)}>
        Add parameter
      </button>
    </form>
  );
}

export function Parameters({
  model,
  issues,
  readOnly,
  actions,
  asked = null,
}: {
  model: Model;
  /** The model's issues; each parameter shows those at `/parameters/<id>`. */
  issues: Issue[];
  readOnly: boolean;
  actions: FieldActions;
  asked?: AskedParameter | null;
}) {
  const rows = useMemo(() => parameters(model), [model]);
  const mine = useMemo(() => issuesByParameter(issues), [issues]);
  const filterId = useId();
  const [filter, setFilter] = useState("");
  // A list of one page has no filter box, so what was typed in it must not hide a row.
  const paged = rows.length > PAGE;
  const wanted = paged ? filter.trim().toLowerCase() : "";
  const matching = useMemo(
    () => (wanted === "" ? rows : rows.filter(([id]) => id.toLowerCase().includes(wanted))),
    [rows, wanted],
  );
  const at = usePages(matching.length);
  // Turned to while rendering, so that the row is drawn before the focus is moved to it.
  const [turned, setTurned] = useState<AskedParameter | null>(null);
  const [added, setAdded] = useState<string | null>(null);
  const turnTo = (id: string) => {
    const row = rows.findIndex(([each]) => each === id);
    if (row < 0) return false;
    setFilter("");
    at.turn(Math.floor(row / PAGE));
    return true;
  };
  if (asked !== null && asked !== turned) {
    setTurned(asked);
    turnTo(asked.id);
  }
  // One just added is in the model once the service has answered.
  if (added !== null && turnTo(added)) setAdded(null);
  return (
    <section className="panel-section" aria-labelledby="parameters-heading">
      <h2 className="heading" id="parameters-heading">
        Parameters
      </h2>
      {rows.length === 0 ? <p className="muted">No parameters yet.</p> : null}
      {paged ? (
        <div className="table-tools">
          <label htmlFor={filterId}>Filter parameters</label>
          <input
            id={filterId}
            type="search"
            value={filter}
            onChange={(event) => {
              setFilter(event.target.value);
              at.turn(0);
            }}
          />
          <span role="status">
            {matching.length === 0
              ? "No parameter matches"
              : `${placeText(at, matching.length, "parameter")}${wanted === "" ? "" : matching.length === 1 ? " matches" : " match"}`}
          </span>
          <PageButtons at={at} noun="parameter" />
        </div>
      ) : null}
      {matching.slice(at.first, at.end).map(([id, parameter]) => (
        <ParameterRow
          key={id}
          id={id}
          parameter={parameter}
          issues={mine.get(id) ?? NONE}
          readOnly={readOnly}
          actions={actions}
        />
      ))}
      <AddParameter readOnly={readOnly} actions={actions} onAdd={setAdded} />
    </section>
  );
}
