/**
 * The Table view of a plan: the decisions (variables), the goal (objective), the limits
 * (constraints) and the solver's limits, each change one batch of `set_path` and `remove_path`
 * edits (`plan.ts`) and one undo step.
 */
import {
  GaugeIcon,
  PlusIcon,
  SlidersHorizontalIcon,
  TargetIcon,
  TrashIcon,
} from "@phosphor-icons/react";
import { type CSSProperties, type ReactNode, useEffect, useRef } from "react";
import type { Edit, Issue, LinearConstraint, Model, Variable } from "../../../api/types";
import { lock, useBusy, usePicked } from "../../busy";
import { pointer } from "../../model";
import { own } from "../../own";
import { MarkButtons, MarkChip } from "../../ReviewParts";
import { type Change, changeKind } from "../../review";
import type { RowKeys } from "../../rows";
import { CommitInput, FieldIssues, saidOf, unsetId } from "../../SettingFields";
import { isToFillIn } from "../../toFillIn";
import { type FieldName, type PlanRows, planField } from "../../waiting";
import {
  addDecision,
  addLimit,
  coefficientEdits,
  constraintsOf,
  fieldEdits,
  goalSentence,
  limitText,
  linearOf,
  type Row,
  removeDecision,
  removeLimit,
  renameDecision,
  repeatsText,
  setsOf,
  solverEdits,
  tableOf,
  text,
  textEdits,
  variablesOf,
} from "./plan";

/** The id of the button that adds a decision, where an empty plan starts. */
export const ADD_DECISION = "add-decision";

/** Builds one change's edits from the model shown; `null` or `[]` sends nothing. */
export type Build = (model: Model) => Edit[] | null;

export interface PlanContext {
  model: Model;
  /** Whether the model uses sets and tables (spec 1 format 0.2; AKS-123). */
  indexed: boolean;
  /** Whether a limit is read out in words: an indexed plan's, or one with an `expression`. */
  readsAs: boolean;
  issues: Issue[];
  readOnly: boolean;
  marks: readonly Change[];
  /** A button's change: not made while a write awaits its answer. */
  edit(label: string, change: Build): void;
  /** A field's change: it waits its turn. `false` when there is nothing to save. */
  commit(
    field: FieldName,
    typed: string,
    label: string,
    rows: PlanRows,
    change: (model: Model, rows: PlanRows) => Edit[] | null,
  ): boolean;
  /** For each decision and limit, by its place, a key it keeps when it is renamed. */
  keys: RowKeys;
  /** What a Learn step highlights: a decision's or a limit's id, or `objective` (AKS-124). */
  learn: string | null;
}

/** The declared id a lesson step names: an expanded name `ship[north,city]` names `ship`. */
export function declared(name: string): string {
  const at = name.indexOf("[");
  return at < 0 ? name : name.slice(0, at);
}

function learnClass(ctx: PlanContext, id: string): string {
  return ctx.learn !== null && declared(ctx.learn) === id ? " learn-target" : "";
}

const KINDS: readonly [string, string][] = [
  ["continuous", "Continuous (any amount)"],
  ["integer", "Integer (whole numbers)"],
  ["binary", "Binary (yes or no)"],
];
const SENSES: readonly [string, string][] = [
  ["maximize", "Maximize"],
  ["minimize", "Minimize"],
];
const OPS: readonly [string, string][] = [
  ["<=", "at most (≤)"],
  [">=", "at least (≥)"],
  ["==", "exactly (=)"],
];

/** The issues whose `path` is `path`. */
function at(issues: Issue[], path: string): Issue[] {
  return issues.filter((issue) => issue.path === path);
}

/** The issues inside `path` that no field in `fields` shows. */
function besides(issues: Issue[], path: string, fields: readonly string[]): Issue[] {
  return issues.filter(
    (issue) =>
      (issue.path === path || issue.path.startsWith(`${path}/`)) && !fields.includes(issue.path),
  );
}

/** The step's name for Undo, with what was typed. */
function stepName(undo: Place["undo"], typed: string): string {
  return typeof undo === "string" ? undo : undo(typed);
}

/** The id the model gives the entry at `row` of its list. */
function idAt(model: Model, key: "variables" | "constraints", row = -1): string {
  const item = (key === "variables" ? variablesOf(model) : constraintsOf(model)).find(
    ({ index }) => index === row,
  );
  return text(item?.item.id);
}

/** Where a field is: its path as drawn, and as it is when its change is sent. */
interface Place {
  /** The decision or the limit it is in, or both for a coefficient; `{}` for neither. */
  rows?: PlanRows;
  /** The step's name for Undo. */
  undo: string | ((typed: string) => string);
  /** Its edits with `typed`, the rows being where they are at its turn. */
  edits: (model: Model, typed: string, rows: PlanRows) => Edit[] | null;
}

/** A choice from a fixed list; a value the model holds that is not in it is shown too. */
function Choice({
  ctx,
  label,
  value,
  choices,
  path,
  rows = {},
  undo,
  edits,
}: Place & {
  ctx: PlanContext;
  label: string;
  value: unknown;
  choices: readonly [string, string][];
  path: string;
}) {
  const [current, pick] = usePicked(text(value));
  const known = choices.some(([choice]) => choice === current);
  return (
    <select
      aria-label={label}
      data-path={path}
      value={current}
      disabled={ctx.readOnly}
      onChange={(event) => {
        const chosen = event.target.value;
        pick(chosen);
        ctx.commit(
          planField(ctx.keys, path, label, rows),
          chosen,
          stepName(undo, chosen),
          rows,
          (model, at) => edits(model, chosen, at),
        );
      }}
    >
      {known ? null : <option value={current}>{current === "" ? "(none)" : current}</option>}
      {choices.map(([choice, words]) => (
        <option key={choice} value={choice}>
          {words}
        </option>
      ))}
    </select>
  );
}

/** A text box for the value at `path`: committed on Enter or on leaving it. */
function Cell({
  ctx,
  path,
  label,
  value,
  rows = {},
  undo,
  edits,
  mono = true,
  blank,
  asked,
}: Place & {
  ctx: PlanContext;
  path: string;
  label: string;
  value: unknown;
  mono?: boolean;
  /** What an empty cell means, shown in it. */
  blank?: string;
  /** The id of a mark that this cell answers too: a limit that counts no decision yet. */
  asked?: string | undefined;
}) {
  const id = `plan${path.replace(/[^a-zA-Z0-9]/g, "-")}`;
  const issues = at(ctx.issues, path);
  const field = planField(ctx.keys, path, label.replace(" (optional)", ""), rows);
  return (
    <span
      className="plan-cell"
      data-path={path}
      title={path.endsWith("/id") ? text(value) : undefined}
    >
      <CommitInput
        id={id}
        value={text(value)}
        label={label}
        mono={mono}
        {...(blank === undefined ? {} : { placeholder: blank })}
        readOnly={ctx.readOnly}
        said={saidOf(id, issues, ctx.model, asked)}
        keeps={field}
        onCommit={(typed) =>
          ctx.commit(field, typed, stepName(undo, typed), rows, (model, at) =>
            edits(model, typed, at),
          )
        }
      />
      <FieldIssues issues={issues} of={id} />
    </span>
  );
}

function RemoveButton({
  label,
  onRemove,
  readOnly,
}: {
  label: string;
  onRemove: () => void;
  readOnly: boolean;
}) {
  const busy = useBusy();
  return (
    <button
      type="button"
      className="icon-button"
      aria-label={label}
      title={label}
      {...lock(readOnly, busy)}
      onClick={onRemove}
    >
      <TrashIcon aria-hidden="true" size={16} />
    </button>
  );
}

function AddButton({
  id,
  label,
  onAdd,
  readOnly,
}: {
  id?: string;
  label: string;
  onAdd: () => void;
  readOnly: boolean;
}) {
  const busy = useBusy();
  return (
    <button id={id} type="button" className="secondary" {...lock(readOnly, busy)} onClick={onAdd}>
      <PlusIcon aria-hidden="true" size={16} />
      {label}
    </button>
  );
}

function markOf(marks: readonly Change[], key: string, id: string): Change | undefined {
  return marks.find(
    (item) => item.ref.kind === "list" && item.ref.key === key && item.ref.id === id,
  );
}

/** The mark cell of a row: its chip and Accept and Reject, or nothing. */
function MarkCell({ item, subject }: { item: Change | undefined; subject: string }) {
  if (item === undefined) return <td />;
  return (
    <td className="plan-mark">
      <MarkChip kind={changeKind(item)} />
      <MarkButtons item={item} subject={subject} />
    </td>
  );
}

/** Rows removed by another client, drawn as ghosts until reviewed. */
function GhostRows({
  ctx,
  list,
  noun,
  columns,
}: {
  ctx: PlanContext;
  list: string;
  noun: string;
  columns: number;
}) {
  const removed = ctx.marks.filter(
    (item) => item.ref.kind === "list" && item.ref.key === list && item.after === undefined,
  );
  return (
    <>
      {removed.map((item) => {
        const id = item.ref.kind === "list" ? item.ref.id : "";
        return (
          <tr key={item.key} className="plan-row plan-ghost">
            <td colSpan={columns} className="mono">
              {id}
            </td>
            <MarkCell item={item} subject={`${noun} ${id}`} />
          </tr>
        );
      })}
    </>
  );
}

/** A table that scrolls in its own box, its header and names staying; as wide a Name column
 * as the longest name, up to a limit (issue 796). */
function TableBox({
  rows,
  children,
}: {
  rows: readonly Row<{ id?: unknown }>[];
  children: ReactNode;
}) {
  const longest = rows.reduce((most, { item }) => Math.max(most, text(item.id).length), 0);
  const frame = useRef<HTMLDivElement>(null);
  // The browser scrolls the page no further than the field that takes the focus, which can
  // leave the header out of it, and does not move a field that is half under the names. Not on
  // a press, which must end where it began.
  useEffect(() => {
    const box = frame.current;
    if (box === null) return;
    let pressed = false;
    const onPress = () => {
      pressed = true;
    };
    const onFocus = ({ target }: FocusEvent) => {
      if (!pressed)
        requestAnimationFrame(() => {
          box.scrollIntoView?.({ block: "nearest" });
          if (target instanceof HTMLElement)
            target.scrollIntoView?.({ block: "nearest", inline: "nearest" });
        });
      pressed = false;
    };
    box.addEventListener("pointerdown", onPress);
    // A press in the field that has the focus gives no focus to end it.
    const onKey = () => {
      pressed = false;
    };
    box.addEventListener("focusin", onFocus);
    document.addEventListener("keydown", onKey, true);
    return () => {
      document.removeEventListener("keydown", onKey, true);
      box.removeEventListener("pointerdown", onPress);
      box.removeEventListener("focusin", onFocus);
    };
  }, []);
  return (
    <div ref={frame} className="plan-box" style={{ "--name-letters": longest } as CSSProperties}>
      {children}
    </div>
  );
}

export function Decisions({ ctx }: { ctx: PlanContext }) {
  const decisions = variablesOf(ctx.model);
  return (
    <section className="plan-section" aria-labelledby="decisions-heading">
      <h3 className="heading plan-heading" id="decisions-heading">
        <SlidersHorizontalIcon aria-hidden="true" size={18} />
        Decisions <span className="muted small">what you can choose</span>
      </h3>
      <FieldIssues issues={at(ctx.issues, "/variables")} />
      {decisions.length === 0 ? <p className="muted">No decisions yet.</p> : null}
      <TableBox rows={decisions}>
        <table className="plan-table">
          <thead>
            <tr>
              <th scope="col">Name</th>
              <th scope="col">Kind</th>
              <th scope="col">Lower bound</th>
              <th scope="col">Upper bound</th>
              <th scope="col">
                <span className="visually-hidden">Remove</span>
              </th>
              <th scope="col">
                <span className="visually-hidden">Review</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {decisions.map((row) => (
              <DecisionRow key={ctx.keys.variables[row.index]} ctx={ctx} row={row} />
            ))}
            <GhostRows ctx={ctx} list="variables" noun="decision" columns={5} />
          </tbody>
        </table>
      </TableBox>
      <AddButton
        id={ADD_DECISION}
        label="Add decision"
        readOnly={ctx.readOnly}
        onAdd={() => ctx.edit("add a decision", addDecision)}
      />
    </section>
  );
}

function DecisionRow({ ctx, row }: { ctx: PlanContext; row: Row<Variable> }) {
  const { index, item } = row;
  const id = text(item.id);
  const base = `/variables/${index}`;
  const fields = ["id", "type", "lower", "upper"].map((key) => `${base}/${key}`);
  const mark = markOf(ctx.marks, "variables", id);
  const kind = mark ? changeKind(mark) : null;
  return (
    <>
      <tr className={`plan-row${kind ? ` mark-${kind}` : ""}${learnClass(ctx, id)}`}>
        <td>
          <Cell
            ctx={ctx}
            path={`${base}/id`}
            label={`Name of decision ${index + 1}`}
            value={item.id}
            rows={{ variables: index }}
            undo={(name) => `rename ${id} to ${name}`}
            edits={(model, name, at) => renameDecision(model, at.variables ?? -1, name)}
          />
          {repeatsText(item) ? <span className="small muted">{repeatsText(item)}</span> : null}
        </td>
        <td>
          <Choice
            label={`Kind of ${id}`}
            path={`${base}/type`}
            value={item.type}
            choices={KINDS}
            ctx={ctx}
            rows={{ variables: index }}
            undo={`set the kind of ${id}`}
            edits={(model, kind, at) => textEdits(model, `/variables/${at.variables}/type`, kind)}
          />
          <FieldIssues issues={at(ctx.issues, `${base}/type`)} />
        </td>
        {(["lower", "upper"] as const).map((bound) => (
          <td key={bound}>
            <Cell
              ctx={ctx}
              path={`${base}/${bound}`}
              label={`${bound === "lower" ? "Lower" : "Upper"} bound of ${id}`}
              value={item[bound]}
              {...(item.type === "binary" ? {} : { blank: "no limit" })}
              rows={{ variables: index }}
              undo={`set the ${bound} bound of ${id}`}
              edits={(model, value, at) =>
                fieldEdits(model, `/variables/${at.variables}/${bound}`, value, true)
              }
            />
          </td>
        ))}
        <td>
          <RemoveButton
            label={`Remove decision ${id}`}
            readOnly={ctx.readOnly}
            onRemove={() => ctx.edit(`remove ${id}`, (model) => removeDecision(model, index))}
          />
        </td>
        <MarkCell item={mark} subject={`decision ${id}`} />
      </tr>
      {besides(ctx.issues, base, fields).length > 0 ? (
        <tr>
          <td colSpan={6}>
            <FieldIssues issues={besides(ctx.issues, base, fields)} />
          </td>
        </tr>
      ) : null}
    </>
  );
}

export function Goal({ ctx }: { ctx: PlanContext }) {
  const objective = (ctx.model.objective ?? {}) as { sense?: unknown };
  const linear = linearOf(ctx.model.objective);
  // A decision over sets gets its coefficients from terms, which these views do not edit.
  const decisions = variablesOf(ctx.model).filter(({ item }) => setsOf(item, "over").length === 0);
  const mark = ctx.marks.find((item) => item.ref.kind === "top" && item.ref.key === "objective");
  const shownPaths = [
    "/objective/sense",
    ...decisions.map(({ item }) => `/objective/linear${pointer([text(item.id)])}`),
  ];
  return (
    <section
      className={`plan-section${mark ? ` mark-${changeKind(mark)}` : ""}${learnClass(ctx, "objective")}`}
      aria-labelledby="goal-heading"
    >
      <h3 className="heading plan-heading" id="goal-heading">
        <TargetIcon aria-hidden="true" size={18} />
        Goal <span className="muted small">what counts as best</span>
        {mark ? (
          <span className="plan-mark">
            <MarkChip kind={changeKind(mark)} />
            <MarkButtons item={mark} subject="the goal" />
          </span>
        ) : null}
      </h3>
      <div className="plan-goal">
        <Choice
          label="Maximize or minimize"
          path="/objective/sense"
          value={objective.sense}
          choices={SENSES}
          ctx={ctx}
          undo="set the goal"
          edits={(model, sense) => textEdits(model, "/objective/sense", sense)}
        />
        {decisions.map(({ index, item }) => {
          const name = text(item.id);
          return (
            <div key={ctx.keys.variables[index]} className="plan-coefficient">
              <span className="field-label mono" aria-hidden="true">
                {name}
              </span>
              <Cell
                ctx={ctx}
                path={`/objective/linear${pointer([name])}`}
                label={`Coefficient of ${name} in the goal`}
                value={own(linear, name)}
                rows={{ variables: index }}
                undo={`set ${name} in the goal`}
                edits={(model, value, at) =>
                  coefficientEdits(
                    model,
                    "/objective",
                    idAt(model, "variables", at.variables),
                    value,
                  )
                }
              />
            </div>
          );
        })}
      </div>
      <p className="muted">{goalSentence(ctx.model)}</p>
      <FieldIssues issues={besides(ctx.issues, "/objective", shownPaths)} />
    </section>
  );
}

export function Limits({ ctx }: { ctx: PlanContext }) {
  const limits = constraintsOf(ctx.model);
  const decisions = variablesOf(ctx.model)
    .filter(({ item }) => setsOf(item, "over").length === 0)
    .map(({ index, item }) => ({ index, name: text(item.id) }));
  const reads = ctx.readsAs ? 1 : 0;
  return (
    <section className="plan-section" aria-labelledby="limits-heading">
      <h3 className="heading plan-heading" id="limits-heading">
        <GaugeIcon aria-hidden="true" size={18} />
        Limits <span className="muted small">what holds you back</span>
      </h3>
      <FieldIssues issues={at(ctx.issues, "/constraints")} />
      {limits.length === 0 ? <p className="muted">No limits yet.</p> : null}
      <TableBox rows={limits}>
        <table className="plan-table">
          <thead>
            <tr>
              <th scope="col">Name</th>
              {decisions.map(({ index, name }) => (
                <th scope="col" key={ctx.keys.variables[index]} className="mono">
                  {name}
                </th>
              ))}
              {ctx.readsAs ? <th scope="col">Reads as</th> : null}
              <th scope="col">Must be</th>
              <th scope="col">Limit</th>
              <th scope="col">
                <span className="visually-hidden">Remove</span>
              </th>
              <th scope="col">
                <span className="visually-hidden">Review</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {limits.map((row) => (
              <LimitRow
                key={ctx.keys.constraints[row.index]}
                ctx={ctx}
                row={row}
                decisions={decisions}
              />
            ))}
            <GhostRows
              ctx={ctx}
              list="constraints"
              noun="limit"
              columns={decisions.length + reads + 4}
            />
          </tbody>
        </table>
      </TableBox>
      <AddButton
        label="Add limit"
        readOnly={ctx.readOnly}
        onAdd={() => ctx.edit("add a limit", addLimit)}
      />
    </section>
  );
}

/** The solver's limits (spec 1 `solver`, format 0.7; spec 2 "Status"; issue 416). */
export function SolverLimits({ ctx }: { ctx: PlanContext }) {
  const solver = own(ctx.model, "solver");
  const field = (key: string, label: string, hint: string) => (
    <div className="panel-field">
      <span className="field-label">{label}</span>
      <Cell
        ctx={ctx}
        path={`/solver/${key}`}
        label={label}
        value={own(solver, key)}
        mono={false}
        undo={`set the solver's ${key.replace("_", " ")}`}
        edits={(model, typed) => solverEdits(model, key, typed)}
      />
      <p className="hint">{hint}</p>
    </div>
  );
  return (
    <section className="plan-section" aria-labelledby="solver-heading">
      <h3 className="heading plan-heading" id="solver-heading">
        Solver limits <span className="muted small">when to stop early</span>
      </h3>
      <FieldIssues issues={at(ctx.issues, "/solver")} />
      <div className="plan-goal">
        {field("time_limit", "Time limit (optional)", "A time, as in 10 min. Empty: no limit.")}
        {field(
          "mip_gap",
          "Gap limit (optional)",
          "Stop once the plan is within this share of the best possible, as in 0.01 for 1%. Empty: the solver's own.",
        )}
      </div>
      <p className="hint">
        A solve stopped at a limit with a plan reports it as feasible, with how far it may be from
        the best possible.
      </p>
    </section>
  );
}

function LimitRow({
  ctx,
  row,
  decisions,
}: {
  ctx: PlanContext;
  row: Row<LinearConstraint>;
  decisions: { index: number; name: string }[];
}) {
  const { index, item } = row;
  const id = text(item.id);
  const base = `/constraints/${index}`;
  const linear = linearOf(item);
  const isAsked = at(ctx.issues, `${base}/linear`).some((issue) => isToFillIn(issue, ctx.model));
  const fields = [
    `${base}/id`,
    `${base}/op`,
    `${base}/rhs`,
    ...decisions.map(({ name }) => `${base}/linear${pointer([name])}`),
  ];
  const mark = markOf(ctx.marks, "constraints", id);
  const kind = mark ? changeKind(mark) : null;
  return (
    <>
      <tr className={`plan-row${kind ? ` mark-${kind}` : ""}${learnClass(ctx, id)}`}>
        <td>
          <Cell
            ctx={ctx}
            path={`${base}/id`}
            label={`Name of limit ${index + 1}`}
            value={item.id}
            rows={{ constraints: index }}
            undo={(name) => `rename ${id} to ${name}`}
            edits={(model, name, at) => textEdits(model, `/constraints/${at.constraints}/id`, name)}
          />
        </td>
        {decisions.map(({ index: decision, name }) => (
          <td key={ctx.keys.variables[decision]}>
            <Cell
              ctx={ctx}
              path={`${base}/linear${pointer([name])}`}
              label={`Coefficient of ${name} in ${id}`}
              value={own(linear, name)}
              asked={isAsked ? unsetId(base) : undefined}
              rows={{ constraints: index, variables: decision }}
              undo={`set ${name} in ${id}`}
              edits={(model, value, at) =>
                coefficientEdits(
                  model,
                  `/constraints/${at.constraints}`,
                  idAt(model, "variables", at.variables),
                  value,
                )
              }
            />
          </td>
        ))}
        {ctx.readsAs ? <td className="small">{limitText(item, ctx.model)}</td> : null}
        <td>
          <Choice
            label={`How ${id} must hold`}
            path={`${base}/op`}
            value={item.op}
            choices={OPS}
            ctx={ctx}
            rows={{ constraints: index }}
            undo={`set how ${id} must hold`}
            edits={(model, op, at) => textEdits(model, `/constraints/${at.constraints}/op`, op)}
          />
          <FieldIssues issues={at(ctx.issues, `${base}/op`)} />
        </td>
        <td>
          {tableOf(item.rhs) !== null ? (
            <span className="mono" data-path={`${base}/rhs`}>
              {`table ${tableOf(item.rhs)}`}
              <FieldIssues issues={at(ctx.issues, `${base}/rhs`)} />
            </span>
          ) : (
            <Cell
              ctx={ctx}
              path={`${base}/rhs`}
              label={`Limit of ${id}`}
              value={item.rhs}
              rows={{ constraints: index }}
              undo={`set the limit of ${id}`}
              edits={(model, value, at) =>
                fieldEdits(model, `/constraints/${at.constraints}/rhs`, value, false)
              }
            />
          )}
        </td>
        <td>
          <RemoveButton
            label={`Remove limit ${id}`}
            readOnly={ctx.readOnly}
            onRemove={() => ctx.edit(`remove ${id}`, (model) => removeLimit(model, index))}
          />
        </td>
        <MarkCell item={mark} subject={`limit ${id}`} />
      </tr>
      {besides(ctx.issues, base, fields).length > 0 ? (
        <tr>
          <td colSpan={decisions.length + (ctx.readsAs ? 6 : 5)}>
            <FieldIssues issues={besides(ctx.issues, base, fields)} of={base} />
          </td>
        </tr>
      ) : null}
    </>
  );
}
