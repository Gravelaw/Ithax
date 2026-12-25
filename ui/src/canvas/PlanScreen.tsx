/**
 * The Canvas screen of an `optimization` model, a plan (spec 3 "Screens" 2 and "Canvas
 * behaviour", Optimization models; `docs/design/canvas-interactions.md` "The model and the
 * canvas"; owner review choice 4; `docs/design/wireframes/09-optimization.svg`).
 *
 * Two views of the same model, with a switch: the Table view, where the decisions
 * (variables), the goal (objective) and the limits (constraints) are added, edited and
 * removed, each change one batch of `set_path` and `remove_path` edits (`plan.ts`) and one
 * undo step; and the Diagram view, which draws each decision as a card linked to the goal
 * and the limits that use it. Saving, undo and redo, validation, Run, the review of an
 * outside change and the one-write rule are the Canvas's own (`CanvasSession`): while a
 * write awaits its answer no button changes the plan, and a field's change waits its turn.
 */
import {
  ArrowUUpLeftIcon,
  ArrowUUpRightIcon,
  GaugeIcon,
  GraphIcon,
  PlusIcon,
  SlidersHorizontalIcon,
  TableIcon,
  TargetIcon,
  TrashIcon,
} from "@phosphor-icons/react";
import {
  type CSSProperties,
  type ReactNode,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { createPortal } from "react-dom";
import type { Edit, Issue, LinearConstraint, Model, Project, Variable } from "../api/types";
import type { Route } from "../app/router";
import { Notice } from "../components/Notice";
import { Presence } from "../components/Presence";
import { LOST_CONTACT, ServiceProblem } from "../components/ServiceProblem";
import { useLessonFor } from "../learn/LearnContext";
import { StepCard } from "../learn/StepCard";
import { lock, RevisionContext, useBusy, usePicked } from "./busy";
import { hasExpression } from "./expression";
import { pointer, shown } from "./model";
import { own } from "./own";
import { ProblemsList } from "./ProblemsList";
import {
  addDecision,
  addLimit,
  type Card,
  coefficientEdits,
  constraintsOf,
  diagramLayout,
  fieldEdits,
  goalSentence,
  isIndexed,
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
  textEdits,
  variablesOf,
} from "./plan";
import { CARD_HEIGHT, CARD_WIDTH, LABEL_HEIGHT, placeLabels } from "./planLabels";
import { editsWrite } from "./plans";
import {
  MarkButtons,
  MarkChip,
  OutsideNotice,
  type ReviewActions,
  ReviewContext,
  ReviewCount,
  ReviewList,
  ReviewNotice,
  Saving,
  UnsavedNotices,
} from "./ReviewParts";
import { type Change, changeKind } from "./review";
import type { RowKeys } from "./rows";
import { CommitInput, FieldIssues } from "./SettingFields";
import { type CanvasSession, clientsOf, marksOf, type SessionState } from "./session";
import { NOTICE_MS, RunButton, SaveState, useRun, WAIT } from "./Toolbar";
import { type FieldName, type PlanRows, planCommit, planField } from "./waiting";

type View = "table" | "diagram";

/** Builds one change's edits from the model shown; `null` or `[]` sends nothing. */
type Build = (model: Model) => Edit[] | null;

interface PlanContext {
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
function declared(name: string): string {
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

function text(value: unknown): string {
  return value === undefined ? "" : shown(value);
}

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
}: Place & {
  ctx: PlanContext;
  path: string;
  label: string;
  value: unknown;
  mono?: boolean;
}) {
  const issues = at(ctx.issues, path);
  const field = planField(ctx.keys, path, label.replace(" (optional)", ""), rows);
  return (
    <span
      className="plan-cell"
      data-path={path}
      title={path.endsWith("/id") ? text(value) : undefined}
    >
      <CommitInput
        id={`plan${path.replace(/[^a-zA-Z0-9]/g, "-")}`}
        value={text(value)}
        label={label}
        mono={mono}
        readOnly={ctx.readOnly}
        invalid={issues.some((issue) => issue.severity === "error")}
        keeps={field}
        onCommit={(typed) =>
          ctx.commit(field, typed, stepName(undo, typed), rows, (model, at) =>
            edits(model, typed, at),
          )
        }
      />
      <FieldIssues issues={issues} />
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
  label,
  onAdd,
  readOnly,
}: {
  label: string;
  onAdd: () => void;
  readOnly: boolean;
}) {
  const busy = useBusy();
  return (
    <button type="button" className="secondary" {...lock(readOnly, busy)} onClick={onAdd}>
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

function Decisions({ ctx }: { ctx: PlanContext }) {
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

function Goal({ ctx }: { ctx: PlanContext }) {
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

function Limits({ ctx }: { ctx: PlanContext }) {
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
function SolverLimits({ ctx }: { ctx: PlanContext }) {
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
            <FieldIssues issues={besides(ctx.issues, base, fields)} />
          </td>
        </tr>
      ) : null}
    </>
  );
}

/**
 * The messages of the E179 issues a card warns of (#80, D2): a plan with no decisions, on
 * every card, and for a limit its own empty `linear`.
 */
function nothingToDecide(issues: Issue[], own?: string): string[] {
  return issues
    .filter((issue) => issue.code === "E179" && (issue.path === "/variables" || issue.path === own))
    .map((issue) => issue.message);
}

/** Every E179 message, for the plan's own mark: a limit with no coefficient stops the run
 *  as surely as a plan with no decisions (review of pull request 167). */
function everyNothingToDecide(issues: Issue[]): string[] {
  return issues.filter((issue) => issue.code === "E179").map((issue) => issue.message);
}

/** A warning mark, its messages as the tooltip (#80, D2). */
function WarningMark({ messages }: { messages: string[] }) {
  if (messages.length === 0) return null;
  const text = messages.join("\n");
  return (
    <span className="badge badge-warning" role="img" aria-label={`Warning: ${text}`} title={text}>
      <span className="badge-mark badge-triangle" aria-hidden="true">
        !
      </span>
    </span>
  );
}

/** A card's warning badge, drawn for the eye; the card's own title carries the words. */
function CardWarning({ messages }: { messages: string[] }) {
  if (messages.length === 0) return null;
  return (
    <span className="badge badge-warning" aria-hidden="true">
      <span className="badge-mark badge-triangle">!</span>
    </span>
  );
}

/** A length of the Diagram view, which grows with the text size. */
const rem = (length: number) => `${length / 16}rem`;

/** Scrolls `words` as `key` asks; `false` when it is no scrolling key or they are whole. */
function scrollWords(words: HTMLElement | null, key: string): boolean {
  if (words === null || words.scrollHeight <= words.clientHeight) return false;
  const line = Number.parseFloat(getComputedStyle(words).lineHeight) || 20;
  const page = words.clientHeight - line;
  const steps: Record<string, number> = {
    ArrowUp: -line,
    ArrowDown: line,
    PageUp: -page,
    PageDown: page,
    Home: -words.scrollHeight,
    End: words.scrollHeight,
  };
  const step = own<number>(steps, key);
  if (step === undefined) return false;
  words.scrollTop += step;
  // In a low window the words may lie partly under the diagram's edge, which no key would move.
  words.scrollIntoView({ block: "nearest", inline: "nearest" });
  return true;
}

/**
 * A card of the Diagram view: its name and one line of words. What the card cuts is shown whole
 * beside it, over the lines, on hover and on focus, until Escape (issue 796); words longer than
 * the room there scroll, by the wheel or, while the card has the focus, by the scrolling keys.
 */
function PlanCard({
  card,
  gap,
  height,
  icon,
  name,
  words,
  warnings = [],
  onOpen,
}: {
  card: Card;
  gap: number;
  /** The diagram's, so that a low card's words go up from it. */
  height: number;
  icon: ReactNode;
  /** `null` for the goal, which has no id. */
  name: string | null;
  words: string;
  warnings?: string[];
  onOpen: () => void;
}) {
  const [whole, setWhole] = useState(false);
  const beside = useRef<HTMLSpanElement>(null);
  const shownWords = useRef<HTMLSpanElement>(null);
  // Brought into view for the keyboard; a pointer's press must end where it began.
  useEffect(() => {
    const part = beside.current;
    if (whole && part?.parentElement?.matches(":focus-visible"))
      part.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  }, [whole]);
  const show = (button: HTMLElement) => {
    const cut = [...button.querySelectorAll(".plan-cut")];
    setWhole(cut.some((part) => part.scrollWidth > part.clientWidth));
  };
  const hide = () => setWhole(false);
  const side = card.x === 0 ? "left" : "right";
  const edge = card.y > height / 2 ? "bottom" : "top";
  return (
    <button
      type="button"
      className="plan-card"
      style={{
        left: rem(card.x),
        top: rem(card.y),
        width: rem(CARD_WIDTH),
        height: rem(CARD_HEIGHT),
      }}
      title={warnings.length > 0 ? warnings.join("\n") : undefined}
      onClick={onOpen}
      onPointerEnter={(event) => show(event.currentTarget)}
      onPointerLeave={hide}
      onFocus={(event) => show(event.currentTarget)}
      onBlur={hide}
      onKeyDown={(event) => {
        if (event.key === "Escape") hide();
        else if (scrollWords(shownWords.current, event.key)) event.preventDefault();
      }}
    >
      <CardWarning messages={warnings} />
      <span className="plan-card-title">
        {icon}
        <span className={`plan-cut${name === null ? "" : " mono"}`}>{name ?? "Goal"}</span>
      </span>{" "}
      <span className="plan-cut small muted">{words}</span>
      {whole ? (
        <span
          ref={beside}
          className="plan-card-whole small"
          aria-hidden="true"
          style={{ [side]: "100%", [edge]: 0, width: rem(gap - 16) }}
        >
          <strong className={name === null ? undefined : "mono"}>{name ?? "Goal"}</strong>
          {/* Not a stop of its own, as Chromium makes a box that scrolls: the card's keys scroll it. */}
          <span ref={shownWords} className="plan-card-words" tabIndex={-1}>
            {words}
          </span>
        </span>
      ) : null}
    </button>
  );
}

/** The Diagram view: decision cards linked to the goal and limit cards that use them. */
function Diagram({
  model,
  issues,
  onOpen,
}: {
  model: Model;
  issues: Issue[];
  onOpen: (path: string) => void;
}) {
  const layout = useMemo(() => diagramLayout(model), [model]);
  const variables = variablesOf(model);
  const limits = new Map(constraintsOf(model).map((row) => [row.index, row.item]));
  const labels = useMemo(() => placeLabels(layout), [layout]);
  const centre = new Map<string, { x: number; y: number }>();
  for (const card of layout.decisions)
    centre.set(`decision:${card.id}`, { x: card.x + CARD_WIDTH, y: card.y + CARD_HEIGHT / 2 });
  for (const card of layout.targets)
    centre.set(card.key, { x: card.x, y: card.y + CARD_HEIGHT / 2 });
  return (
    <div className="plan-diagram" style={{ width: rem(layout.width), height: rem(layout.height) }}>
      <svg
        className="plan-lines"
        viewBox={`0 0 ${layout.width} ${layout.height}`}
        aria-hidden="true"
      >
        {layout.lines.map((line) => {
          const from = centre.get(`decision:${line.from}`);
          const to = centre.get(line.to);
          if (!from || !to) return null;
          return (
            <line
              key={`${line.from}>${line.to}`}
              x1={from.x}
              y1={from.y}
              x2={to.x}
              y2={to.y}
              className="plan-line"
            />
          );
        })}
        {/* Over every line, so that none crosses a number. */}
        {layout.lines.map((line, at) => {
          const label = labels[at];
          if (!label) return null;
          return (
            <g key={`${line.from}>${line.to}`}>
              <rect
                x={label.x - label.width / 2}
                y={label.y - LABEL_HEIGHT / 2}
                width={label.width}
                height={LABEL_HEIGHT}
                rx={LABEL_HEIGHT / 2}
                className="plan-line-label"
              />
              <text x={label.x} y={label.y + 4} textAnchor="middle" className="plan-line-text">
                {label.text}
              </text>
            </g>
          );
        })}
      </svg>
      {layout.decisions.map((card) => {
        const variable = variables.find((row) => row.index === card.index)?.item;
        const bounds = [
          variable?.lower !== undefined ? `≥ ${text(variable.lower)}` : null,
          variable?.upper !== undefined ? `≤ ${text(variable.upper)}` : null,
        ].filter(Boolean);
        return (
          <PlanCard
            key={card.key}
            card={card}
            gap={layout.gap}
            height={layout.height}
            icon={<SlidersHorizontalIcon aria-hidden="true" size={16} />}
            name={card.id}
            words={`decision, ${text(variable?.type)}${bounds.length > 0 ? ` ${bounds.join(", ")}` : ""}${repeatsText(variable) ? `, ${repeatsText(variable)}` : ""}`}
            onOpen={() => onOpen(`/variables/${card.index}/id`)}
          />
        );
      })}
      {layout.targets.map((card) => {
        const limit = limits.get(card.index);
        const goal = card.kind === "goal";
        const warnings = nothingToDecide(
          issues,
          goal ? undefined : `/constraints/${card.index}/linear`,
        );
        return (
          <PlanCard
            key={card.key}
            card={card}
            gap={layout.gap}
            height={layout.height}
            icon={
              goal ? (
                <TargetIcon aria-hidden="true" size={16} />
              ) : (
                <GaugeIcon aria-hidden="true" size={16} />
              )
            }
            name={goal ? null : text(limit?.id)}
            words={goal ? goalSentence(model) : limit ? limitText(limit, model) : ""}
            warnings={warnings}
            onOpen={() => onOpen(goal ? "/objective/sense" : `/constraints/${card.index}/id`)}
          />
        );
      })}
    </div>
  );
}

export function PlanScreen({
  project,
  toolbar,
  onGo,
  state,
  model,
  session,
}: {
  project: Project;
  toolbar: HTMLElement | null;
  onGo: (route: Route) => void;
  state: SessionState;
  model: Model;
  session: CanvasSession;
}) {
  const readOnly = state.failing;
  const busy = state.busy;
  const locked = readOnly || busy;
  const [view, setView] = useState<View>("table");
  const [notice, setNotice] = useState<string | null>(null);
  const [dismissed, setDismissed] = useState(0);
  const [focusPath, setFocusPath] = useState<string | null>(null);
  const marks = useMemo(
    () => marksOf({ baseline: state.baseline, model, types: state.types }),
    [state.baseline, model, state.types],
  );
  // A Learn lesson on this project: the step card, and the row its step highlights.
  const { learning } = useLessonFor(project.id);
  const learnTarget = learning
    ? (learning.lesson.steps[learning.step] ?? learning.lesson.exercise).component
    : null;
  const stepKey = learning ? `${learning.step}:${learnTarget}` : null;

  // Each Learn step shows the Table view and scrolls its row into view.
  useEffect(() => {
    if (stepKey === null) return;
    setView("table");
    const frame = requestAnimationFrame(() =>
      document.querySelector(".learn-target")?.scrollIntoView?.({ block: "nearest" }),
    );
    return () => cancelAnimationFrame(frame);
  }, [stepKey]);

  useEffect(() => {
    if (notice === null) return;
    const timer = setTimeout(() => setNotice(null), NOTICE_MS);
    return () => clearTimeout(timer);
  }, [notice]);

  // Opens a field (from the Diagram view, the problems list or a new row) once it is drawn:
  // the field its path names, else the nearest one above it.
  useEffect(() => {
    if (focusPath === null || view !== "table") return;
    const frame = requestAnimationFrame(() => {
      const field = (path: string) =>
        document.querySelector<HTMLElement>(
          `[data-path="${CSS.escape(path)}"] input, select[data-path="${CSS.escape(path)}"]`,
        );
      // The field the path names, else the nearest above it, else that row's name.
      let path = focusPath;
      while (path !== "") {
        const found = field(path) ?? field(`${path}/id`);
        if (found) {
          found.focus();
          break;
        }
        path = path.slice(0, path.lastIndexOf("/"));
      }
      setFocusPath(null);
    });
    return () => cancelAnimationFrame(frame);
  }, [focusPath, view]);

  /** Whether a change can be made now; while a write awaits its answer, says to wait. */
  const free = useCallback(() => {
    if (session.getState().busy) setNotice(WAIT);
    return session.canWrite();
  }, [session]);

  const edit = useCallback(
    (label: string, change: Build) => {
      if (!free()) return;
      const before = session.getState().model;
      void session.write(editsWrite(label, change)).then((result) => {
        // A new row's name takes the focus.
        if (result?.kind !== "ok" || before === null) return;
        for (const key of ["variables", "constraints"]) {
          const was = Array.isArray(before[key]) ? before[key].length : 0;
          const now = Array.isArray(result.data.model[key])
            ? (result.data.model[key] as unknown[]).length
            : 0;
          // Not while another field is typed in: the focus is the user's there.
          const typing = document.activeElement?.matches("input, select, textarea");
          if (now === was + 1 && !typing) setFocusPath(`/${key}/${now - 1}/id`);
        }
      });
    },
    [free, session],
  );

  const commit = useCallback<PlanContext["commit"]>(
    (...change) => session.commit(planCommit(state.rowKeys, ...change)),
    [session, state.rowKeys],
  );

  const review: ReviewActions = useMemo(
    () => ({
      accept: (key) => {
        if (free()) session.accept(key);
      },
      reject: (key) => {
        if (free()) void session.reject(key);
      },
      acceptAll: () => {
        if (free()) session.acceptAll();
      },
      rejectAll: () => {
        if (free()) void session.rejectAll();
      },
      readOnly,
    }),
    [free, session, readOnly],
  );

  // An optimization model's run takes no experiment (spec 3 `POST .../runs`).
  const run = useRun(session, project.id, null, onGo);
  const undo = useCallback(() => {
    if (!locked) void session.undo();
  }, [session, locked]);
  const redo = useCallback(() => {
    if (!locked) void session.redo();
  }, [session, locked]);

  // Undo, redo and Run work from anywhere on the screen, except while typing in a field.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey)) return;
      const target = event.target;
      if (target instanceof HTMLElement && ["INPUT", "SELECT", "TEXTAREA"].includes(target.tagName))
        return;
      if (document.querySelector(".scrim:not(.leaving)") !== null) return;
      const key = event.key.toLowerCase();
      if (key === "z" && !event.shiftKey) {
        event.preventDefault();
        undo();
      } else if ((key === "z" && event.shiftKey) || key === "y") {
        event.preventDefault();
        redo();
      } else if (key === "enter") {
        event.preventDefault();
        run();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [undo, redo, run]);

  const open = (path: string) => {
    setView("table");
    setFocusPath(path);
  };

  const tools = (
    <div className="canvas-tools">
      <SaveState state={state} />
      <ReviewCount
        count={marks.length}
        onOpen={() => {
          requestAnimationFrame(() => document.getElementById("review-heading")?.focus());
        }}
      />
      <button
        type="button"
        className="secondary tool"
        aria-label={state.undoLabel ? `Undo: ${state.undoLabel}` : "Undo"}
        title={state.undoLabel ? `Undo: ${state.undoLabel} (Ctrl+Z)` : "Nothing to undo"}
        disabled={state.undoLabel === null || readOnly}
        aria-disabled={busy || undefined}
        onClick={undo}
      >
        <ArrowUUpLeftIcon aria-hidden="true" size={16} />
        Undo
      </button>
      <button
        type="button"
        className="secondary tool"
        aria-label={state.redoLabel ? `Redo: ${state.redoLabel}` : "Redo"}
        title={state.redoLabel ? `Redo: ${state.redoLabel} (Ctrl+Shift+Z)` : "Nothing to redo"}
        disabled={state.redoLabel === null || readOnly}
        aria-disabled={busy || undefined}
        onClick={redo}
      >
        <ArrowUUpRightIcon aria-hidden="true" size={16} />
        Redo
      </button>
      <RunButton state={state} onRun={run} />
    </div>
  );

  const indexed = isIndexed(model);
  const nonlinear = hasExpression(model);
  const ctx: PlanContext = {
    model,
    indexed,
    readsAs: indexed || nonlinear,
    issues: state.issues,
    readOnly,
    marks,
    edit,
    commit,
    keys: state.rowKeys,
    learn: learnTarget,
  };
  const present =
    learnTarget === null ||
    (declared(learnTarget) === "objective"
      ? model.objective !== undefined
      : [...variablesOf(model), ...constraintsOf(model)].some(
          (row) => row.item.id === declared(learnTarget),
        ));
  const views: ReactNode =
    view === "table" ? (
      <div className="plan-table-view">
        <Decisions ctx={ctx} />
        <Goal ctx={ctx} />
        <Limits ctx={ctx} />
        <SolverLimits ctx={ctx} />
      </div>
    ) : (
      <div className="plan-diagram-box">
        <Diagram model={model} issues={state.issues} onOpen={open} />
      </div>
    );

  return (
    <Saving state={state} session={session}>
      <RevisionContext.Provider value={state.revision}>
        <ReviewContext.Provider value={review}>
          <div className={`plan-screen${learning ? " plan-learning" : ""}`} aria-busy={busy}>
            {toolbar ? createPortal(tools, toolbar) : tools}
            <h1 className="visually-hidden">Canvas</h1>
            <div className="plan-centre">
              <div className="canvas-notices" aria-live="polite">
                {state.failing ? (
                  <Notice kind="error">Not saved: the service is not answering. Retrying.</Notice>
                ) : null}
                {state.eventsClosed !== null ? <Notice kind="error">{LOST_CONTACT}</Notice> : null}
                <Presence>
                  {state.outside !== null && state.outside.seq !== dismissed ? (
                    <OutsideNotice
                      outside={state.outside}
                      clients={clientsOf(state)}
                      onDismiss={() => setDismissed(state.outside?.seq ?? 0)}
                    />
                  ) : null}
                </Presence>
                <ReviewNotice notice={state.reviewNotice} session={session} />
                <UnsavedNotices state={state} session={session} />
                <ServiceProblem result={state.refusal} />
                <Presence>
                  {notice !== null ? (
                    <Notice onDismiss={() => setNotice(null)}>{notice}</Notice>
                  ) : null}
                </Presence>
              </div>
              <section
                className="plan-main"
                data-region="plan"
                aria-labelledby="plan-heading"
                tabIndex={-1}
              >
                <div className="plan-head">
                  <h2 className="title" id="plan-heading">
                    Plan: decisions, a goal and limits
                  </h2>
                  <WarningMark messages={everyNothingToDecide(state.issues)} />
                  <fieldset className="view-switch">
                    <legend className="visually-hidden">View</legend>
                    <button
                      type="button"
                      aria-pressed={view === "table"}
                      onClick={() => setView("table")}
                    >
                      <TableIcon aria-hidden="true" size={16} />
                      Table
                    </button>
                    <button
                      type="button"
                      aria-pressed={view === "diagram"}
                      onClick={() => setView("diagram")}
                    >
                      <GraphIcon aria-hidden="true" size={16} />
                      Diagram
                    </button>
                  </fieldset>
                </div>
                {nonlinear ? (
                  <p className="notice" data-testid="nonlinear-notice">
                    This plan is nonlinear: its goal or some limits are expressions, read out beside
                    them. Change an expression in the model file or with an assistant.
                  </p>
                ) : null}
                {indexed ? (
                  <p className="notice" data-testid="indexed-notice">
                    This plan is indexed: some decisions and limits repeat over sets, with numbers
                    from tables. The views show them as written; change their sets, tables and terms
                    in the model file or with an assistant. A run solves every repeat, and Results
                    names each one, as in ship[north,city].
                  </p>
                ) : null}
                <ReviewList
                  marks={marks}
                  model={model}
                  shows={(item) =>
                    item.after !== undefined &&
                    ((item.ref.kind === "top" && item.ref.key === "objective") ||
                      (item.ref.kind === "list" &&
                        (item.ref.key === "variables" || item.ref.key === "constraints")))
                  }
                  onShow={(item) => {
                    const ref = item.ref;
                    if (ref.kind === "top") open("/objective/sense");
                    else if (ref.kind === "list") {
                      const rows =
                        ref.key === "variables" ? variablesOf(model) : constraintsOf(model);
                      const found = rows.find((row) => row.item.id === ref.id);
                      if (found) open(`/${ref.key}/${found.index}/id`);
                    }
                  }}
                />
                {views}
              </section>
              <ProblemsList
                model={model}
                issues={state.issues}
                checking={state.checking}
                onChoose={(issue) => open(issue.path)}
              />
            </div>
            {learning ? (
              <div className="side-column">
                <StepCard
                  learning={learning}
                  model={model}
                  state={state}
                  session={session}
                  present={present}
                  what="part of the plan"
                  onGo={onGo}
                />
              </div>
            ) : null}
          </div>
        </ReviewContext.Provider>
      </RevisionContext.Provider>
    </Saving>
  );
}
