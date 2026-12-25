/**
 * The model's parameters (spec 1 "Parameters"), shown in the side panel when nothing is
 * selected (`docs/design/canvas-interactions.md` "Selecting"). Each is created and changed
 * with `set_parameter` and removed with `remove_parameter` (spec 3 "Model edits"); clearing
 * `min`, `max` or a `quantity`'s `unit` removes it with `remove_parameter_field` (issues 262 and
 * 584). No scenario is made here: the Experiment screen does that (AKS-120).
 *
 * A long list is read a page at a time, with a filter by id (issue 752): 9,001 parameters drawn
 * at once are 229,000 page elements, and each was compared with every issue. A parameter just
 * added, and one whose problem is chosen (`asked`), is turned to.
 */
import { useId, useMemo, useState } from "react";
import type { Issue, Model, Parameter } from "../api/types";
import { PAGE, PageButtons, placeText, usePages } from "../components/pages";
import { lock, useBusy, usePicked } from "./busy";
import { issuesByParameter, parameterOf, parameters, readNumber, shown } from "./model";
import { type EditPlan, editsWrite } from "./plans";
import { CommitInput, type FieldActions, FieldIssues } from "./SettingFields";
import { type Commit, type FieldName, GONE_WHY } from "./waiting";

/** What the panel does to the model: a field's change waits its turn, a button's does not. */
export interface ParameterActions extends Pick<FieldActions, "edit"> {
  commit(change: Commit): boolean;
}

const TYPES = ["integer", "number", "quantity"] as const;

type Field = "type" | "value" | "unit" | "min" | "max";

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
    inside === "type" || inside === "unit" || inside === "min" || inside === "max"
      ? inside
      : "value",
  );
}

const FIELD_NAMES: Record<Field, string> = {
  type: "Type",
  value: "Value",
  unit: "Unit",
  min: "Min",
  max: "Max",
};

/** The field in a notice; a parameter's id is its own. */
function fieldName(id: string, field: Field): FieldName {
  return { place: `parameter ${id} ${field}`, words: `${FIELD_NAMES[field]} of ${id}` };
}

/** One field's change to the parameter `id`, which goes with the parameter. */
function parameterCommit(id: string, field: Field, typed: string, edits: EditPlan): Commit {
  const verb = typed.trim() === "" ? "clear" : "set";
  return {
    field: fieldName(id, field),
    typed,
    plan: editsWrite(`${verb} ${field} of parameter ${id}`, edits),
    gone: (model) => (parameterOf(model, id) === undefined ? GONE_WHY : null),
  };
}

const NONE: Issue[] = [];

const LABELS: Record<Exclude<Field, "type">, string> = {
  value: "Value",
  unit: "Unit (optional)",
  min: "Min (optional)",
  max: "Max (optional)",
};

/** What a `quantity`'s unit is for (spec 5 "Parameters"). */
const UNIT_HINT = "Without a unit the value is a time. For a rate, write its unit, such as 1/d.";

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
  actions: ParameterActions;
}) {
  const busy = useBusy();
  const [type, pickType] = usePicked(String(parameter.type));
  const set = (field: Exclude<Field, "type">, text: string) => {
    if (text.trim() === "") {
      // Cleared if the parameter holds it.
      return (
        field !== "value" &&
        actions.commit(
          parameterCommit(id, field, text, (model) =>
            parameterOf(model, id)?.[field] === undefined
              ? null
              : [{ edit: "remove_parameter_field", id, field }],
          ),
        )
      );
    }
    // Read by the parameter's type.
    return actions.commit(
      parameterCommit(id, field, text, (model) => [
        {
          edit: "set_parameter",
          id,
          [field]: field === "unit" ? text.trim() : typed(parameterOf(model, id)?.type, text),
        },
      ]),
    );
  };
  // Only a quantity takes a unit; one on another type is shown, so that it can be cleared.
  const hasUnit = parameter.type === "quantity" || parameter.unit !== undefined;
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
          value={type}
          disabled={readOnly}
          onChange={(event) => {
            const chosen = event.target.value;
            pickType(chosen);
            actions.commit(
              parameterCommit(id, "type", chosen, [{ edit: "set_parameter", id, type: chosen }]),
            );
          }}
        >
          {!TYPES.includes(parameter.type as (typeof TYPES)[number]) ? (
            <option value={String(parameter.type)}>{String(parameter.type)}</option>
          ) : null}
          {TYPES.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
        {(["value", ...(hasUnit ? (["unit"] as const) : []), "min", "max"] as const).map(
          (field) => (
            <ParameterField
              key={field}
              id={parameterField(id, field)}
              name={fieldName(id, field)}
              label={LABELS[field]}
              value={shown(parameter[field])}
              readOnly={readOnly}
              onCommit={(text) => set(field, text)}
            />
          ),
        )}
      </div>
      {parameter.type === "quantity" ? <p className="hint">{UNIT_HINT}</p> : null}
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
  name,
  label,
  value,
  readOnly,
  onCommit,
}: {
  id: string;
  /** The field a notice names. */
  name: FieldName;
  label: string;
  value: string;
  readOnly: boolean;
  onCommit: (text: string) => boolean;
}) {
  return (
    <>
      <label htmlFor={id} className="field-label">
        {label}
      </label>
      <CommitInput id={id} keeps={name} value={value} readOnly={readOnly} onCommit={onCommit} />
    </>
  );
}

function AddParameter({
  readOnly,
  actions,
  onAdd,
}: {
  readOnly: boolean;
  actions: ParameterActions;
  onAdd: (id: string) => void;
}) {
  const base = useId();
  const [id, setId] = useState("");
  const [type, setType] = useState<string>("integer");
  const [value, setValue] = useState("");
  const [unit, setUnit] = useState("");
  const [min, setMin] = useState("");
  const [max, setMax] = useState("");
  const add = () => {
    const edit: { edit: "set_parameter"; id: string; [field: string]: unknown } = {
      edit: "set_parameter",
      id: id.trim(),
      type,
      value: typed(type, value),
    };
    if (type === "quantity" && unit.trim() !== "") edit.unit = unit.trim();
    if (min.trim() !== "") edit.min = typed(type, min);
    if (max.trim() !== "") edit.max = typed(type, max);
    actions.commit({
      field: { place: `new parameter ${id.trim()}`, words: `New parameter ${id.trim()}` },
      typed: value,
      plan: editsWrite(`add parameter ${id.trim()}`, [edit]),
      gone: () => null,
    });
    onAdd(id.trim());
    setId("");
    setValue("");
    setUnit("");
    setMin("");
    setMax("");
  };
  return (
    <details className="add-parameter">
      <summary>Add a parameter</summary>
      <form
        aria-label="Add parameter"
        onSubmit={(event) => {
          event.preventDefault();
          add();
        }}
      >
        <div className="parameter-grid">
          <label htmlFor={`${base}-id`} className="field-label">
            Id
          </label>
          <input
            id={`${base}-id`}
            className="mono"
            value={id}
            disabled={readOnly}
            onChange={(event) => setId(event.target.value)}
          />
          <label htmlFor={`${base}-type`} className="field-label">
            Type
          </label>
          <select
            id={`${base}-type`}
            value={type}
            disabled={readOnly}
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
            disabled={readOnly}
            onChange={(event) => setValue(event.target.value)}
          />
          {type === "quantity" ? (
            <>
              <label htmlFor={`${base}-unit`} className="field-label">
                {LABELS.unit}
              </label>
              <input
                id={`${base}-unit`}
                value={unit}
                disabled={readOnly}
                onChange={(event) => setUnit(event.target.value)}
              />
            </>
          ) : null}
          <label htmlFor={`${base}-min`} className="field-label">
            Min (optional)
          </label>
          <input
            id={`${base}-min`}
            value={min}
            disabled={readOnly}
            onChange={(event) => setMin(event.target.value)}
          />
          <label htmlFor={`${base}-max`} className="field-label">
            Max (optional)
          </label>
          <input
            id={`${base}-max`}
            value={max}
            disabled={readOnly}
            onChange={(event) => setMax(event.target.value)}
          />
        </div>
        {type === "quantity" ? <p className="hint">{UNIT_HINT}</p> : null}
        <button type="submit" className="secondary" disabled={readOnly}>
          Add parameter
        </button>
      </form>
    </details>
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
  actions: ParameterActions;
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
