/**
 * The settings form of a block, built from its type's description (`GET
 * /v1/schema/components/{type}`; `docs/design/design-system.md` "Controls"). Each kind of
 * setting has its field: numbers, time quantities (a number and a unit), distributions (a
 * type and the fields it needs, spec 1 "Distributions"), choices, references to other
 * blocks, lists, and objects keyed by another setting or listed in rows. A number or time
 * can instead use a parameter (`{"$param": id}`, spec 1 "Parameters").
 *
 * A field changes the model only when it is committed (Enter, or leaving the field), with
 * one `set_setting`; text that is not a number is sent as typed, so the service, not the
 * interface, says what is wrong with it. A field shows the service's issues whose `path`
 * names it.
 */
import { WarningCircleIcon } from "@phosphor-icons/react";
import {
  type AriaAttributes,
  type FocusEvent,
  type FormEvent,
  type KeyboardEvent,
  type ReactNode,
  type Ref,
  useContext,
  useEffect,
  useId,
  useImperativeHandle,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import type { ApiResult } from "../api/client";
import type { Component, Issue, Model, SettingDescription } from "../api/types";
import { joined } from "../components/counts";
import { useClaim } from "../issues/claims";
import { IssueModel, IssueText } from "../issues/IssueText";
import { figures, inUnit, quantity } from "../results/display";
import { KeepingContext, lock, useBusy, useDraft, usePicked, useRevision } from "./busy";
import { clockAt } from "./clock";
import {
  components,
  DISTRIBUTIONS,
  farEnd,
  fieldOf,
  isRequired,
  isShown,
  offeredTimeUnit,
  parameterOf,
  parameters,
  paramOf,
  pointer,
  RATE_UNITS,
  readNumber,
  settingEdit,
  settingPlaceWords,
  settingWords,
  shown,
  singular,
  splitQuantity,
  TIME_UNITS,
  timeUnit,
  typedQuantity,
  unitLabel,
  valueAt,
  words,
} from "./model";
import { titleOf } from "./notations/fleet/titles";
import { hasOwn, own } from "./own";
import { clearPlan, componentIn, type EditPlan, settingLabel, settingPlan } from "./plans";
import { RouteOrder, routeOrder } from "./RouteOrder";
import { sameValue } from "./review";
import { insideBlock, type RowKeys } from "./rows";
import { byLook, isTried } from "./toFillIn";
import {
  alongside,
  isSearched,
  type ParameterKind,
  type Place,
  sharing,
  tryChangeEdits,
  valueIn,
} from "./tryChange";
import { UnsetMark } from "./Unset";
import {
  blockCommit,
  blockField,
  type Commit,
  type FieldName,
  GONE_WHY,
  innerKey,
  innerRow,
  SAME_WHY,
  type TypedIn,
} from "./waiting";

export type { EditPlan } from "./plans";

/** What "Try a change" needs: the experiment chosen for Run, a write and a notice. */
export interface TryChangeActions {
  /** The experiment the option is added to; `null` when the model has none. */
  experiment: string | null;
  send(label: string, edits: EditPlan): Promise<ApiResult<unknown> | null>;
  say(text: string): void;
}

/**
 * What a field does to the model: one batch of edits. Clearing is an edit too
 * (`remove_setting`, `remove_parameter_field`; issue 262): no field writes a whole model.
 */
export interface FieldActions {
  edit(label: string, edits: EditPlan): void;
  /** Saves what was typed in a field, at its turn (`CanvasSession.commit`). */
  commit(change: Commit): boolean;
  /** "Try a change" beside a number or time; absent where it is not offered. */
  tryChange?: TryChangeActions;
}

export interface FieldContext {
  model: Model;
  component: Component;
  /** The block's key, its own through a rename (`rows.ts`). */
  rowKey: string;
  /** The keys of all the rows drawn with it. */
  rowKeys: RowKeys;
  /** The block's issues whose `path` lies inside its `params`, by that path. */
  issues: Map<string, Issue[]>;
  readOnly: boolean;
  actions: FieldActions;
  /** Every setting of the block's type, for the ones that stand in each other's place. */
  settings?: readonly SettingDescription[];
}

type Segments = readonly (string | number)[];

/** The issues of a field: "To fill in" while it has no value, else what is wrong with it. `of` is
 * the id of the control that they are about. */
export function FieldIssues({
  issues = [],
  of,
}: {
  issues?: Issue[] | undefined;
  of?: string | undefined;
}) {
  useClaim(issues);
  const { unset, error, warning } = byLook(issues, useContext(IssueModel));
  const wrong = [...error, ...warning];
  return (
    <>
      {unset.length === 0 ? null : <UnsetMark {...(of ? { id: unsetId(of) } : {})} of={unset} />}
      {wrong.length === 0 ? null : (
        <ul className="field-issues">
          {wrong.map((issue) => (
            <li key={`${issue.code} ${issue.message}`} className={`field-issue ${issue.severity}`}>
              <WarningCircleIcon aria-hidden="true" size={14} weight="fill" />
              <div>
                <IssueText issue={issue} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

/** The id of the mark beside the control `id`, which describes it. */
export const unsetId = (id: string) => `${id}-unset`;

/** What a control says of its issues: that it is wrong, or needed and not yet set. */
export function saidOf(
  id: string,
  issues: Issue[] | undefined,
  model: Model,
  hint?: string,
): Pick<AriaAttributes, "aria-describedby" | "aria-invalid" | "aria-required"> {
  const { unset, error, warning } = byLook(issues ?? [], model);
  const isWrong = error.length + warning.length > 0 || unset.some(isTried);
  const described = [hint, unset.length > 0 ? unsetId(id) : undefined].filter(Boolean).join(" ");
  return {
    ...(described === "" ? {} : { "aria-describedby": described }),
    ...(isWrong ? { "aria-invalid": true } : {}),
    ...(unset.length > 0 ? { "aria-required": true } : {}),
  };
}

/** What a control beside a text box does with the draft in it. */
export interface Draft {
  /** Puts `text` in the draft at the caret and moves the focus there; nothing is sent. */
  insert(text: string): void;
  /** Commits the draft, as leaving the box does. */
  commit(): void;
}

/** A text box that commits on Enter or on leaving it, and reverts on Escape. */
export function CommitInput({
  id,
  value,
  onCommit,
  readOnly,
  mono,
  describedBy,
  invalid,
  said,
  label,
  placeholder,
  keeps,
  onTyping,
  draft,
}: {
  id: string;
  value: string;
  /** Takes the text; `false` means nothing is sent for it, and the box shows the saved value. */
  onCommit: (text: string) => unknown;
  readOnly: boolean;
  mono?: boolean;
  describedBy?: string;
  invalid?: boolean;
  /** Both of these for a setting: what describes it, and whether it is wrong or needed (`saidOf`). */
  said?: ReturnType<typeof saidOf>;
  /** Its accessible name, where no `<label>` names it (a table cell). */
  label?: string;
  /** Shown while the box is empty, such as the value used when it is left empty. */
  placeholder?: string;
  /**
   * The field a notice names. Its `onCommit` waits its turn while a write is answered
   * (`CanvasSession.commit`; issues 795 and 872), and the box keeps what is being typed in it
   * while the canvas's own writes change the model.
   */
  keeps: FieldName;
  /** Called as something is typed in it. */
  onTyping?: () => void;
  /**
   * For a control that adds to the draft. Both are inside one `[data-draft]` element, and
   * moving the focus from the box to that control does not commit.
   */
  draft?: Ref<Draft>;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [caret, setCaret] = useState<{ at: number } | null>(null);
  const busy = useBusy();
  const revision = useRevision();
  const { outside, now, lose, settle } = useContext(KeepingContext);
  const [text, setText] = useState(value);
  // Unless it is typed in, the box shows the saved value again whenever the model changes (an
  // answer, a reload); another client's change ends what is typed too (review of PR #45).
  // The text this box has just sent, so leaving the box while its write is answered is not
  // a second commit; forgotten when the answer comes.
  const sent = useRef<string | null>(null);
  // Compared while rendering, not in an effect: an effect run late (after the first
  // keystroke) would throw that keystroke away.
  const [shownFor, setShownFor] = useState({ value, revision, outside });
  const focused = useRef(false);
  /** Whether something was typed since the box was last left. */
  const edited = useRef(false);
  // What was being typed when another client changed the model, to be told.
  const [dropped, setDropped] = useState<string | null>(null);
  const theirs = shownFor.outside !== outside;
  // One that waits stays as typed until its own write has been answered.
  const waits = busy && sent.current !== null && !theirs;
  if ((shownFor.value !== value || shownFor.revision !== revision || theirs) && !waits) {
    const typing = focused.current && text !== (sent.current ?? shownFor.value);
    setShownFor({ value, revision, outside });
    if (!typing || theirs) setText(value);
    if (typing && theirs) setDropped(text);
  }
  useEffect(() => {
    if (!busy) sent.current = null;
  }, [busy]);
  useEffect(() => {
    if (dropped === null) return;
    lose(keeps, dropped);
    setDropped(null);
  }, [dropped, keeps, lose]);
  const commit = () => {
    const isTyped = edited.current;
    edited.current = false;
    if (text === (sent.current ?? value)) {
      // Typed again and held: a notice that it was not saved is answered (issue 872).
      if (isTyped && sent.current === null) settle(keeps, text);
      return;
    }
    sent.current = text;
    if (onCommit(text) === false) {
      sent.current = null;
      setText(value);
    }
  };
  // A box taken off the screen while it is typed in (its row was removed, or its page turned)
  // is not left, so no `onBlur` comes: the change is given then, for the session to save it or to
  // tell why it cannot; not after another client's change, for it was typed for the model before.
  const taken = useRef(() => {});
  useEffect(() => {
    taken.current = () => {
      if (!focused.current || text === (sent.current ?? value)) return;
      if (now() === outside) onCommit(text);
      else lose(keeps, text);
    };
  });
  useEffect(() => () => taken.current(), []);
  useImperativeHandle(draft, () => ({
    insert: (added) => {
      const start = input.current?.selectionStart ?? text.length;
      const end = input.current?.selectionEnd ?? start;
      // Tab into the box selects all of it, which nobody chose to replace: the name goes last.
      const all = start === 0 && end === text.length;
      const before = text.slice(0, all ? end : start);
      const after = text.slice(end);
      // Never joined to a name or a number beside it.
      const name = `${/\w$/.test(before) ? " " : ""}${added}`;
      setText(before + name + (/^\w/.test(after) ? " " : "") + after);
      setCaret({ at: before.length + name.length });
    },
    commit,
  }));
  // Once the box holds what was added, the caret stands after it.
  useLayoutEffect(() => {
    if (caret === null) return;
    input.current?.focus();
    input.current?.setSelectionRange(caret.at, caret.at);
  }, [caret]);
  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter") {
      event.preventDefault();
      commit();
    } else if (event.key === "Escape") {
      edited.current = false;
      setText(sent.current ?? value);
    }
  };
  return (
    <input
      ref={input}
      id={id}
      type="text"
      className={mono ? "mono" : undefined}
      value={text}
      readOnly={readOnly}
      aria-label={label}
      placeholder={placeholder}
      aria-describedby={describedBy}
      aria-invalid={invalid ? true : undefined}
      {...said}
      onChange={(event) => {
        edited.current = true;
        onTyping?.();
        setText(event.target.value);
      }}
      onFocus={() => {
        focused.current = true;
      }}
      onBlur={(event) => {
        focused.current = false;
        const beside = draft && event.currentTarget.closest("[data-draft]");
        if (!beside?.contains(event.relatedTarget)) commit();
      }}
      onKeyDown={onKeyDown}
      onPaste={(event) => {
        // A block of cells that the table around the box has taken (issue 822): what was typed
        // before must not be committed over the cell pasted here.
        if (event.defaultPrevented) setText(value);
      }}
    />
  );
}

function Field({
  label,
  htmlFor,
  hint,
  hintId,
  issues,
  children,
}: {
  label: ReactNode;
  htmlFor?: string;
  hint?: string;
  hintId?: string;
  issues?: Issue[] | undefined;
  children: ReactNode;
}) {
  return (
    <div className="panel-field">
      {htmlFor ? (
        <label htmlFor={htmlFor} className="field-label">
          {label}
        </label>
      ) : (
        <span className="field-label">{label}</span>
      )}
      {children}
      {hint ? (
        <p className="hint" id={hintId}>
          {hint}
        </p>
      ) : null}
      <FieldIssues issues={issues} of={htmlFor} />
    </div>
  );
}

/** "(optional)" where the block is valid without the setting; and where another setting may stand
 * in its place, or it in theirs, which (spec 3 "Optional means optional"). */
export function labelOf(
  ctx: Pick<FieldContext, "settings">,
  setting: SettingDescription,
  required: boolean,
): string {
  const name = nameOf(setting);
  const { required_unless: other } = setting;
  const instead =
    other === undefined
      ? (ctx.settings ?? []).filter((one) => one.required_unless === setting.name).map(nameOf)
      : [nameOf({ name: other })];
  if (instead.length > 0) return `${name} (or ${instead.join(" with ")}: one is needed)`;
  return required ? name : `${name} (optional)`;
}

/** Settings and choices whose own names say too little beside a field (issue 809). */
const NAMES: ReadonlyMap<string, string> = new Map([
  ["crew", "Crew when units fail"],
  ["stop_at_failed", "Stop when this many units have failed"],
]);
const CHOICES: ReadonlyMap<string, string> = new Map([
  ["moves", "moves to working units"],
  ["stays", "stays with its own units"],
  ["least_busy", "least busy (counts items in service)"],
  ["shortest_queue", "shortest queue (items waiting only)"],
]);

function nameOf(setting: Pick<SettingDescription, "name" | "refers_to">): string {
  // A shift has a start and an end too (issue 627).
  const title = setting.refers_to?.includes("depot") ? titleOf("vehicle", setting.name) : undefined;
  return title ?? NAMES.get(setting.name) ?? words(setting.name);
}

function choiceOf(setting: SettingDescription, option: string): string {
  return (setting.choices && CHOICES.get(option)) || option;
}

/**
 * A setting's default: a time in the unit its field is set in, else in the largest unit it
 * reaches, so 86400 s beside a period of 24 h is "24 h", and alone "1 d" (issue 424).
 */
function hintOf(setting: SettingDescription, unit?: string): string | undefined {
  if (setting.default === undefined) return undefined;
  const seconds = splitQuantity(setting.default, ["s"]);
  const value = seconds === null ? Number.NaN : Number(seconds.number);
  if (!Number.isFinite(value)) return `Default: ${shown(setting.default)}`;
  const inChosen = unit === undefined ? null : inUnit(value, unit);
  return inChosen === null
    ? `Default: ${quantity(value, "s")}`
    : `Default: ${figures(inChosen)} ${unit}`;
}

/**
 * Sets the value at `segments` (a `set_setting` whose path depends on what exists). A
 * function value is given the value there now, and `undefined` sends nothing.
 */
function write(
  ctx: FieldContext,
  segments: Segments,
  value: unknown | ((current: unknown) => unknown),
): void {
  ctx.actions.edit(
    settingLabel(ctx.component, segments),
    settingPlan(ctx.component.id, segments, value),
  );
}

/** Clears the value at `segments`, if the model holds one. */
function clear(ctx: FieldContext, segments: Segments): void {
  const id = ctx.component.id;
  ctx.actions.edit(`clear ${settingWords(ctx.component, segments)}`, clearPlan(id, segments));
}

/**
 * `segments`, of the block as drawn, with the place that each row on the way has by `now`; `null`
 * where one has gone.
 */
function segmentsNow(ctx: FieldContext, segments: Segments, now: RowKeys): Segments | null {
  const places = segments.map((at, depth) =>
    typeof at === "number" ? innerRow(ctx.rowKeys, listAt(ctx, segments, depth), at, now) : at,
  );
  return places.includes(-1) ? null : places;
}

/** The name in `rows.ts` of the list that `segments` go through at `depth`. */
const listAt = (ctx: FieldContext, segments: Segments, depth: number): string =>
  insideBlock(ctx.rowKey, pointer(segments.slice(0, depth)));

/** Why the value at `segments` of the block drawn cannot be set in the block as it is
 * now: a write before it may have removed its row, or chosen a distribution without that field. */
function refusesAt(ctx: FieldContext, segments: Segments, now: Component, keys: RowKeys) {
  const at = segmentsNow(ctx, segments, keys);
  if (at === null) {
    const isLost = segments.some(
      (row, depth) =>
        typeof row === "number" &&
        keys.lost.has(innerKey(ctx.rowKeys, listAt(ctx, segments, depth), row)),
    );
    return isLost ? SAME_WHY : GONE_WHY;
  }
  const [drawn, held] = [ctx.component.params, now.params];
  const setting = ctx.settings?.find(({ name }) => name === segments[0]);
  if (setting !== undefined && !isShown(setting, held)) return GONE_WHY;
  const [was, is] = [valueAt(drawn, segments.slice(0, -1)), valueAt(held, at.slice(0, -1))];
  if (was !== undefined && is === undefined) return GONE_WHY;
  const dist = valueAt(is, ["dist"]);
  const fields =
    typeof dist === "string" ? own<{ name: string }[]>(DISTRIBUTIONS, dist) : undefined;
  if (fields === undefined || valueAt(was, ["dist"]) === dist) return null;
  return fields.some(({ name }) => name === segments.at(-1)) ? null : GONE_WHY;
}

/**
 * The change `typed` to the block's field at `segments`, which `plan` makes of the block's id and
 * of the place that the field then has (`waiting.ts`; issue 872).
 */
function fieldCommit(
  ctx: FieldContext,
  segments: Segments,
  typed: TypedIn,
  plan: (id: string, at: Segments) => EditPlan,
): Commit {
  return blockCommit(
    { key: ctx.rowKey, id: ctx.component.id },
    typed,
    ({ id }, keys) => {
      const at = segmentsNow(ctx, segments, keys);
      return at === null ? [] : plan(id, at);
    },
    (now, _, keys) => refusesAt(ctx, segments, now, keys),
  );
}

/**
 * Saves `value`, typed in the field at `segments` as `typed`, or clears the field where that is
 * `undefined`: now, or after the write under way. A function is given the value there then.
 * `false` when nothing is saved for it.
 */
function writeTyped(
  ctx: FieldContext,
  segments: Segments,
  typed: string,
  value: unknown | ((current: unknown) => unknown),
): boolean {
  const isCleared = value === undefined;
  const label = isCleared
    ? `clear ${settingWords(ctx.component, segments)}`
    : settingLabel(ctx.component, segments);
  return ctx.actions.commit(
    fieldCommit(ctx, segments, { ...fieldPlace(ctx, segments), typed, label }, (id, at) =>
      isCleared ? clearPlan(id, at) : settingPlan(id, at, value),
    ),
  );
}

/** Where the field at `segments` is in the block, its rows by their keys, and what a notice calls
 * it. */
function fieldPlace(ctx: FieldContext, segments: Segments, part = "") {
  const keyed = segments.map((at, depth) =>
    typeof at === "number" ? innerKey(ctx.rowKeys, listAt(ctx, segments, depth), at) : at,
  );
  return {
    place: pointer(keyed) + part,
    name: settingPlaceWords(ctx.component.params, segments),
  };
}

/** What `CommitInput` keeps for the field at `segments`. */
function keptAt(ctx: FieldContext, segments: Segments): FieldName {
  const { place, name } = fieldPlace(ctx, segments);
  return blockField({ key: ctx.rowKey, id: ctx.component.id }, place, name);
}

/** Saves a setting that is text, which emptied is cleared where the block can do without it. */
function commitWords(ctx: FieldContext, segments: Segments, typed: string, required: boolean) {
  const text = typed.trim();
  if (text === "" && required) return false;
  return writeTyped(ctx, segments, typed, text === "" ? undefined : text);
}

/** "Use parameter": a tick box and a picker of the model's parameters. */
function ParameterLink({
  ctx,
  segments,
  value,
  fieldId,
  name,
  onUnlink,
}: {
  ctx: FieldContext;
  segments: Segments;
  value: unknown;
  fieldId: string;
  /** The field's name as its label shows it: a key a user named stays as written. */
  name: string;
  onUnlink: () => void;
}) {
  const busy = useBusy();
  const bound = paramOf(value);
  // The user's own choice until the model answers with a new value: whether the box is
  // ticked, and the parameter chosen (review of PR #45).
  const [draft, setDraft] = useState<{ on: boolean; id: string | null } | null>(null);
  const boundText = JSON.stringify(value);
  useEffect(() => {
    if (boundText !== undefined) setDraft(null);
  }, [boundText]);
  const on = draft?.on ?? bound !== null;
  const chosen = draft === null ? bound : draft.id;
  const ids = parameters(ctx.model).map(([id]) => id);
  return (
    <div className="param-link">
      <label className="tick">
        <input
          type="checkbox"
          aria-label={`Use parameter for ${name}`}
          checked={on}
          {...lock(ctx.readOnly, busy)}
          onChange={(event) => {
            if (event.target.checked) setDraft({ on: true, id: null });
            else {
              setDraft({ on: false, id: null });
              onUnlink();
            }
          }}
        />
        Use parameter
      </label>
      {on ? (
        <select
          id={`${fieldId}-param`}
          aria-label={`Parameter for ${name}`}
          value={chosen ?? ""}
          {...lock(ctx.readOnly, busy)}
          onChange={(event) => {
            if (event.target.value !== "") {
              setDraft({ on: true, id: event.target.value });
              write(ctx, segments, { $param: event.target.value });
            }
          }}
        >
          <option value="" disabled>
            Choose a parameter
          </option>
          {bound !== null && !ids.includes(bound) ? <option value={bound}>{bound}</option> : null}
          {ids.map((id) => (
            <option key={id} value={id}>
              {id}
            </option>
          ))}
        </select>
      ) : null}
      {on && chosen === null ? (
        <p className="hint">
          {ids.length === 0
            ? "The model has no parameters yet."
            : `Not in use yet: choose one${value === undefined ? "." : ", or the number stays."}`}
        </p>
      ) : null}
    </div>
  );
}

/** A number or a time quantity, or a parameter in its place. */
function ValueField({
  ctx,
  setting,
  segments,
  required,
  label,
}: {
  ctx: FieldContext;
  setting: SettingDescription;
  segments: Segments;
  required: boolean;
  label?: string;
}) {
  const id = fieldOf(ctx.component.id, segments);
  const hintId = `${id}-hint`;
  const value = valueAt(ctx.component.params, segments);
  const bound = paramOf(value);
  const time = setting.kind === "quantity" && setting.dimension === "time";
  // A time or a rate is typed as a number with a unit menu (issue 424 for a rate).
  const units: readonly string[] | null =
    setting.kind !== "quantity"
      ? null
      : setting.dimension === "time"
        ? TIME_UNITS
        : setting.dimension === "rate"
          ? RATE_UNITS
          : null;
  const split = units === null ? null : splitQuantity(value, units);
  const [picked, setUnit] = useState(split?.unit);
  const savedUnit = split?.unit;
  // Of a value that is set, the unit picked while its write is answered, then the saved one.
  const [unitNow, pickUnit] = usePicked(savedUnit ?? "");
  const offered = time ? offeredTimeUnit(ctx.model) : (units?.[0] ?? "s");
  const unit = savedUnit === undefined ? (picked ?? offered) : unitNow;
  useEffect(() => {
    if (savedUnit !== undefined) setUnit(savedUnit);
  }, [savedUnit]);
  const issues = ctx.issues.get(pointer(segments));
  const hint = hintOf(setting, units === TIME_UNITS && split !== null ? unit : undefined);
  const said = saidOf(id, issues, ctx.model, hint ? hintId : undefined);
  const commitText = (text: string): boolean => {
    if (text.trim() === "") return !required && writeTyped(ctx, segments, text, undefined);
    // A value whose unit could not be read is typed again as an unset one is.
    if (units !== null && (split !== null || value === undefined || typeof value === "string"))
      return writeTyped(ctx, segments, text, typedQuantity(text, unit, units));
    return writeTyped(ctx, segments, text, setting.kind === "number" ? readNumber(text) : text);
  };
  const commitUnit = (chosen: string) => {
    const { place, name } = fieldPlace(ctx, segments, "#unit");
    const label = settingLabel(ctx.component, segments);
    const named = { place, name: `Unit of ${name}`, typed: chosen, label };
    ctx.actions.commit(
      fieldCommit(ctx, segments, named, (id, at) =>
        settingPlan(id, at, (current: unknown) => {
          const saved = splitQuantity(current, units ?? []);
          return saved ? `${saved.number} ${chosen}` : undefined;
        }),
      ),
    );
  };
  const unlink = () => {
    const id = ctx.component.id;
    ctx.actions.edit(settingLabel(ctx.component, segments), (model) => {
      const component = componentIn(model, id);
      if (component === undefined) return null;
      const current = paramOf(valueAt(component.params, segments));
      const parameter = current === null ? undefined : parameterOf(model, current);
      return parameter !== undefined ? [settingEdit(component, segments, parameter.value)] : null;
    });
  };
  const title = label ?? labelOf(ctx, setting, required);
  const name = label ?? nameOf(setting);
  const kept = keptAt(ctx, segments);
  const clock =
    time && (split !== null || value === undefined) ? clockAt(ctx.component, segments) : null;
  return (
    <Field
      label={title}
      htmlFor={bound === null ? id : `${id}-param`}
      hint={hint}
      hintId={hintId}
      issues={issues}
    >
      <div className="value-row">
        {bound !== null ? (
          <span className="bound mono">= {bound}</span>
        ) : clock !== null ? (
          <CommitInput
            id={id}
            value={clock.text(shown(value))}
            placeholder={clock.example}
            keeps={kept}
            onCommit={(text) =>
              text.trim() === ""
                ? commitText(text)
                : writeTyped(ctx, segments, text, clock.value(text))
            }
            readOnly={ctx.readOnly}
            said={said}
          />
        ) : units !== null && (split !== null || value === undefined) ? (
          <span className="quantity">
            <CommitInput
              id={id}
              keeps={kept}
              value={split?.number ?? ""}
              onCommit={commitText}
              readOnly={ctx.readOnly}
              said={said}
            />
            <select
              aria-label={`Unit of ${title}`}
              value={unit}
              disabled={ctx.readOnly}
              onChange={(event) => {
                const chosen = event.target.value;
                // It waits its turn, as a number does that was typed just before. A unit for an
                // unset value is used when its number is committed.
                setUnit(chosen);
                pickUnit(chosen);
                commitUnit(chosen);
              }}
            >
              {units.map((name) => (
                <option key={name} value={name}>
                  {unitLabel(name)}
                </option>
              ))}
            </select>
          </span>
        ) : (
          <CommitInput
            id={id}
            keeps={kept}
            value={shown(value)}
            onCommit={commitText}
            readOnly={ctx.readOnly}
            said={said}
          />
        )}
      </div>
      {setting.takes_parameter === false ? null : (
        <>
          <ParameterLink
            ctx={ctx}
            segments={segments}
            value={value}
            fieldId={id}
            name={name}
            onUnlink={unlink}
          />
          <TryChange
            ctx={ctx}
            segments={segments}
            value={value}
            name={title}
            kind={time ? "quantity" : setting.integer ? "integer" : "number"}
          />
        </>
      )}
    </Field>
  );
}

/** A setting of any block in words, "capacity of shift 1 of rota". */
function settingAt(model: Model, { component, segments }: Place): string {
  const block = components(model).find((item) => item.id === component);
  return settingWords(block ?? { id: component }, segments);
}

/**
 * "Try a change" (`canvas-interactions.md` "Trying a change"): a small form asking the value
 * to try and a name for the option; adding it makes the field a parameter and adds a
 * scenario on the experiment chosen for Run, in one batch (`tryChange.ts`). The form
 * is a draft: it closes whenever the model shown changes.
 */
function TryChange({
  ctx,
  segments,
  value,
  name,
  kind,
}: {
  ctx: FieldContext;
  segments: Segments;
  value: unknown;
  name: string;
  kind: ParameterKind;
}) {
  const busy = useBusy();
  const base = useId();
  const actions = ctx.actions.tryChange;
  const bound = paramOf(value);
  const current = bound === null ? value : parameterOf(ctx.model, bound)?.value;
  const [open, setOpen] = useDraft(false);
  const [tried, setTried] = useDraft<string | null>(null);
  const [option, setOption] = useDraft("");
  if (actions === undefined || value === undefined) return null;
  if (!open) {
    return (
      <button
        type="button"
        className="link try-change"
        aria-label={`Try a change to ${name}`}
        disabled={ctx.readOnly}
        onClick={() => setOpen(true)}
      >
        Try a change
      </button>
    );
  }
  const experiment = actions.experiment;
  const place = { component: ctx.component.id, segments };
  const others = alongside(ctx.model, place, tried ?? shown(current));
  const also = joined(others.map((other) => settingAt(ctx.model, other)));
  // Settings that change as well, since they use a parameter that the option raises.
  const shared = others.flatMap((other) => {
    const users = sharing(ctx.model, other);
    return users
      .filter((user) => !others.some((one) => sameValue(one, user)))
      .map((user) => settingAt(ctx.model, user));
  });
  const users = joined([...new Set(shared)]);
  const searched = [value, ...others.map((other) => valueIn(ctx.model, other))].find((one) =>
    isSearched(ctx.model, experiment, one),
  );
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (experiment === null) {
      actions.say(
        "Add an experiment on the Study screen first: the option is one of its scenarios.",
      );
      return;
    }
    const plan = {
      component: ctx.component.id,
      segments,
      kind,
      experiment,
      option: option.trim() === "" ? "option" : option,
      tried: tried ?? shown(current),
    };
    void actions
      .send(`try a change to ${settingWords(ctx.component, segments)}`, (model) =>
        tryChangeEdits(model, plan),
      )
      .then((result) => {
        if (result?.kind === "ok") {
          actions.say(
            `Added an option to experiment ${experiment}${also === "" ? "" : `, which raises ${also} too`}. Compare it on the Study screen.`,
          );
        }
      });
  };
  return (
    <form className="try-form" aria-labelledby={`${base}-title`} onSubmit={submit}>
      <p className="subheading" id={`${base}-title`}>
        Try a change to {name}
      </p>
      <label htmlFor={`${base}-value`} className="field-label">
        What value do you want to try?
      </label>
      <input
        id={`${base}-value`}
        value={tried ?? shown(current)}
        readOnly={ctx.readOnly}
        onChange={(event) => setTried(event.target.value)}
      />
      {/* There from the start, so that it is said when a typed value brings it (WCAG 4.1.3). */}
      <p className="hint" role="status">
        {also === ""
          ? ""
          : `The option raises ${also} to ${tried ?? shown(current)} too: the units at work are the smaller of the two.${users === "" ? "" : ` That changes ${users} as well, which uses the same parameter.`}`}
      </p>
      <label htmlFor={`${base}-name`} className="field-label">
        Name for the option
      </label>
      <input
        id={`${base}-name`}
        value={option}
        placeholder="Faster coffee machine"
        readOnly={ctx.readOnly}
        onChange={(event) => setOption(event.target.value)}
      />
      <p className="hint">
        {experiment === null
          ? "The model has no experiment to add the option to."
          : `Added as a scenario of experiment ${experiment}, beside the current model.`}
        {searched !== undefined
          ? ` That experiment searches for the best ${paramOf(searched)}. Adding the option turns the search off, so that a run compares your options.`
          : ""}
      </p>
      <div className="try-actions">
        <button type="submit" className="secondary small-button" {...lock(ctx.readOnly, busy)}>
          Add the option
        </button>
        <button type="button" className="link" onClick={() => setOpen(false)}>
          Cancel
        </button>
      </div>
    </form>
  );
}

const TIME: SettingDescription = { name: "", kind: "quantity", required: true, dimension: "time" };
const PLAIN: SettingDescription = { name: "", kind: "number", required: true };

/**
 * Whether a distribution's field takes a time: a field of time (not a shape or a
 * probability) in a setting whose dimension, from the service's catalogue, is a time. An
 * attribute's distribution is dimensionless, so its fields take plain numbers (issue 358).
 */
export function fieldIsTime(setting: SettingDescription, timeField: boolean): boolean {
  return timeField && setting.dimension === "time";
}

/**
 * A distribution: its type, then the fields that type needs (spec 1 "Distributions"). A
 * `label` is a key a user named, such as an attribute's, shown as written (issue 264).
 */
function DistributionField({
  ctx,
  setting,
  segments,
  required,
  label,
}: {
  ctx: FieldContext;
  setting: SettingDescription;
  segments: Segments;
  required: boolean;
  label?: string;
}) {
  const busy = useBusy();
  const id = fieldOf(ctx.component.id, segments);
  const value = valueAt(ctx.component.params, segments);
  const object =
    typeof value === "object" && value !== null && !Array.isArray(value)
      ? (value as Record<string, unknown>)
      : null;
  const issues = ctx.issues.get(pointer(segments));
  const dist = typeof object?.dist === "string" ? object.dist : "";
  const fields = own<(typeof DISTRIBUTIONS)[string]>(DISTRIBUTIONS, dist) ?? [];
  const choose = (next: string) => {
    if (next === "") {
      if (!required) clear(ctx, segments);
      return;
    }
    // Fields both types share are kept.
    write(ctx, segments, (current: unknown) => {
      const saved =
        typeof current === "object" && current !== null && !Array.isArray(current)
          ? (current as Record<string, unknown>)
          : {};
      const kept: Record<string, unknown> = { dist: next };
      for (const field of own<(typeof DISTRIBUTIONS)[string]>(DISTRIBUTIONS, next) ?? []) {
        const was = own(saved, field.name);
        if (was !== undefined) kept[field.name] = was;
      }
      return kept;
    });
  };
  return (
    <fieldset className="distribution">
      <legend className="field-label">{label ?? labelOf(ctx, setting, required)}</legend>
      <Field label="Distribution" htmlFor={id} issues={issues}>
        <select
          id={id}
          {...saidOf(id, issues, ctx.model)}
          value={dist}
          {...lock(ctx.readOnly, busy)}
          onChange={(event) => choose(event.target.value)}
        >
          <option value="" disabled={required}>
            {required ? "Choose a distribution" : "Not set"}
          </option>
          {dist !== "" && !hasOwn(DISTRIBUTIONS, dist) ? (
            <option value={dist}>{dist}</option>
          ) : null}
          {Object.keys(DISTRIBUTIONS).map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
      </Field>
      {fields.map((field) => (
        <ValueField
          key={field.name}
          ctx={ctx}
          setting={fieldIsTime(setting, field.time) ? TIME : PLAIN}
          segments={[...segments, field.name]}
          required
          label={words(field.name)}
        />
      ))}
      {dist === "empirical" ? (
        object?.data !== undefined ? (
          <Field label="Data column">
            <span className="mono">{shown(object.data)}</span>
          </Field>
        ) : (
          <ListField ctx={ctx} segments={[...segments, "values"]} label="Values" required numbers />
        )
      ) : null}
    </fieldset>
  );
}

/** The value of the choice that stands for `null`; an id holds no "/". */
const OUTSIDE = "/outside";

function ChoiceField({
  ctx,
  setting,
  segments,
  required,
  options,
}: {
  ctx: FieldContext;
  setting: SettingDescription;
  segments: Segments;
  required: boolean;
  options: string[];
}) {
  const busy = useBusy();
  const id = fieldOf(ctx.component.id, segments);
  const value = valueAt(ctx.component.params, segments);
  const current = typeof value === "string" ? value : "";
  const empty =
    setting.default !== undefined
      ? `Default (${choiceOf(setting, shown(setting.default))})`
      : required
        ? "Choose"
        : "None";
  // A `null` is a choice of its own, unlike a setting that is not there.
  const isOutside = setting.nullable === true && value === null;
  const issues = ctx.issues.get(pointer(segments));
  return (
    <Field label={labelOf(ctx, setting, required)} htmlFor={id} issues={issues}>
      <select
        id={id}
        {...saidOf(id, issues, ctx.model)}
        value={isOutside ? OUTSIDE : current}
        {...lock(ctx.readOnly, busy)}
        onChange={(event) => {
          if (event.target.value === "") clear(ctx, segments);
          else if (event.target.value === OUTSIDE) write(ctx, segments, null);
          else write(ctx, segments, event.target.value);
        }}
      >
        <option value="" disabled={required && setting.default === undefined}>
          {empty}
        </option>
        {current !== "" && !options.includes(current) ? (
          <option value={current}>{current}</option>
        ) : null}
        {options.map((option) => (
          <option key={option} value={option}>
            {choiceOf(setting, option)}
          </option>
        ))}
        {setting.nullable ? <option value={OUTSIDE}>Outside the model</option> : null}
      </select>
    </Field>
  );
}

/** Several blocks by name, such as those that open at the same hours: a tick for each block of
 * the model that the setting may name, and for each name it holds that is no such block. */
function BlocksField({
  ctx,
  setting,
  segments,
  required,
}: {
  ctx: FieldContext;
  setting: SettingDescription;
  segments: Segments;
  required: boolean;
}) {
  const busy = useBusy();
  const value = valueAt(ctx.component.params, segments);
  const named = Array.isArray(value) ? value.map(shown) : [];
  const offered = components(ctx.model)
    .filter(({ id, type }) => setting.refers_to?.includes(type) && id !== ctx.component.id)
    .map(({ id }) => id);
  const names = [...new Set([...offered, ...named])];
  const tick = (name: string, on: boolean) =>
    write(ctx, segments, (current: unknown) => {
      const held = Array.isArray(current) ? current.filter((item) => item !== name) : [];
      return on ? [...held, name] : held;
    });
  const issues = [
    ...(ctx.issues.get(pointer(segments)) ?? []),
    ...named.flatMap((_, at) => ctx.issues.get(pointer([...segments, at])) ?? []),
  ];
  return (
    <fieldset className="group" {...groupOf(ctx, segments)}>
      <legend className="field-label">{labelOf(ctx, setting, required)}</legend>
      <FieldIssues issues={issues} of={groupOf(ctx, segments).id} />
      {names.length === 0 ? <p className="hint">The model has no block to choose yet.</p> : null}
      {names.map((name) => (
        <label key={name} className="tick">
          <input
            type="checkbox"
            checked={named.includes(name)}
            {...lock(ctx.readOnly, busy)}
            onChange={(event) => tick(name, event.currentTarget.checked)}
          />{" "}
          {name}
        </label>
      ))}
    </fieldset>
  );
}

/** A list of identifiers or values, typed with commas between them. */
function ListField({
  ctx,
  segments,
  label,
  required,
  numbers,
}: {
  ctx: FieldContext;
  segments: Segments;
  label: string;
  required: boolean;
  numbers?: boolean;
}) {
  const id = fieldOf(ctx.component.id, segments);
  const hintId = `${id}-hint`;
  const value = valueAt(ctx.component.params, segments);
  const text = Array.isArray(value) ? value.map(shown).join(", ") : shown(value);
  const issues = ctx.issues.get(pointer(segments));
  return (
    <Field
      label={required ? label : `${label} (optional)`}
      htmlFor={id}
      hint="Separate the entries with commas."
      hintId={hintId}
      issues={issues}
    >
      <CommitInput
        id={id}
        value={text}
        keeps={keptAt(ctx, segments)}
        mono={!numbers}
        readOnly={ctx.readOnly}
        said={saidOf(id, issues, ctx.model, hintId)}
        onCommit={(typed) => {
          const items = typed
            .split(",")
            .map((item) => item.trim())
            .filter((item) => item !== "");
          const value = numbers ? items.map(readNumber) : items;
          return writeTyped(
            ctx,
            segments,
            typed,
            items.length === 0 && !required ? undefined : value,
          );
        }}
      />
    </Field>
  );
}

/** What a group of fields is found by, which takes the focus while the group is to fill in. */
function groupOf(ctx: FieldContext, segments: Segments) {
  const id = fieldOf(ctx.component.id, segments);
  // A group has no "required" or "invalid" of its own (WAI-ARIA).
  const { "aria-describedby": described } = saidOf(
    id,
    ctx.issues.get(pointer(segments)),
    ctx.model,
  );
  return { id, tabIndex: -1, "aria-describedby": described };
}

/** An object keyed by the entries of another setting, such as a branch's `weights`. */
function KeyedField({
  ctx,
  setting,
  segments,
  required,
}: {
  ctx: FieldContext;
  setting: SettingDescription;
  segments: Segments;
  required: boolean;
}) {
  const keys = valueAt(ctx.component.params, [setting.keyed_by ?? ""]);
  const listed = Array.isArray(keys)
    ? keys.filter((key): key is string => typeof key === "string")
    : [];
  const values = setting.values ?? PLAIN;
  return (
    <fieldset className="group" {...groupOf(ctx, segments)}>
      <legend className="field-label">{labelOf(ctx, setting, required)}</legend>
      <FieldIssues issues={ctx.issues.get(pointer(segments))} of={groupOf(ctx, segments).id} />
      {listed.length === 0 ? (
        <p className="hint">One entry for each of {words(setting.keyed_by ?? "")}; none yet.</p>
      ) : (
        listed.map((key) => (
          <ValueField
            key={key}
            ctx={ctx}
            setting={values}
            segments={[...segments, key]}
            required
            label={key}
          />
        ))
      )}
    </fieldset>
  );
}

/** What a new entry of a named object starts as: 1 for a count such as a part's, and a
 * constant 1, a time or a plain number by its dimension, for a distribution (issue 358). */
function firstValue(values: SettingDescription, model: Model): unknown {
  if (values.kind !== "distribution") return 1;
  return { dist: "constant", value: fieldIsTime(values, true) ? `1 ${offeredTimeUnit(model)}` : 1 };
}

/** An object whose keys the user names, such as an assemble's `parts` (issue 354). */
function NamedField({
  ctx,
  setting,
  segments,
  required,
}: {
  ctx: FieldContext;
  setting: SettingDescription;
  segments: Segments;
  required: boolean;
}) {
  const busy = useBusy();
  const id = useId();
  const value = valueAt(ctx.component.params, segments);
  const keys =
    typeof value === "object" && value !== null && !Array.isArray(value) ? Object.keys(value) : [];
  const values = setting.values ?? PLAIN;
  const name = words(setting.name).toLowerCase();
  return (
    <fieldset className="group" {...groupOf(ctx, segments)}>
      <legend className="field-label">{labelOf(ctx, setting, required)}</legend>
      <FieldIssues issues={ctx.issues.get(pointer(segments))} of={groupOf(ctx, segments).id} />
      {keys.map((key) => (
        <div key={key} className="row-group">
          {values.kind === "distribution" ? (
            // A source's attributes (issue 358): one distribution per name.
            <DistributionField
              ctx={ctx}
              setting={values}
              segments={[...segments, key]}
              required
              label={key}
            />
          ) : (
            <ValueField
              ctx={ctx}
              setting={values}
              segments={[...segments, key]}
              required
              label={key}
            />
          )}
          <button
            type="button"
            className="secondary small-button"
            {...lock(ctx.readOnly, busy)}
            onClick={() => clear(ctx, [...segments, key])}
          >
            Remove {key}
          </button>
        </div>
      ))}
      <Field label={`Add to ${name}`} htmlFor={id} issues={undefined}>
        <CommitInput
          id={id}
          value=""
          keeps={blockField(
            { key: ctx.rowKey, id: ctx.component.id },
            fieldPlace(ctx, segments, "#new").place,
            `New entry of ${fieldPlace(ctx, segments).name}`,
          )}
          mono
          readOnly={ctx.readOnly}
          onCommit={(text) => {
            const key = text.trim();
            if (key === "") return false;
            // One that is there by its turn stays as it is.
            return writeTyped(ctx, [...segments, key], text, (current: unknown) =>
              current === undefined ? firstValue(values, ctx.model) : undefined,
            );
          }}
        />
      </Field>
    </fieldset>
  );
}

/** A list of objects with fixed fields, such as a schedule's `shifts`. */
function RowsField({
  ctx,
  setting,
  segments,
  required,
}: {
  ctx: FieldContext;
  setting: SettingDescription;
  segments: Segments;
  required: boolean;
}) {
  const busy = useBusy();
  const value = valueAt(ctx.component.params, segments);
  const rows = Array.isArray(value) ? value : [];
  const name = words(setting.name);
  // One row in the singular: "Piece 1", "Add a piece" (issue 424).
  const one = singular(name);
  const add = () => {
    const id = ctx.component.id;
    ctx.actions.edit(`add to ${settingWords(ctx.component, segments)}`, (model) => {
      const component = componentIn(model, id);
      if (component === undefined) return null;
      return Array.isArray(valueAt(component.params, segments))
        ? [{ edit: "set_setting", id: component.id, path: `${pointer(segments)}/-`, value: {} }]
        : [settingEdit(component, segments, [{}])];
    });
  };
  return (
    <fieldset className="group" {...groupOf(ctx, segments)}>
      <legend className="field-label">{labelOf(ctx, setting, required)}</legend>
      <FieldIssues issues={ctx.issues.get(pointer(segments))} of={groupOf(ctx, segments).id} />
      {rows.map((_, index) => (
        <fieldset
          key={innerKey(ctx.rowKeys, insideBlock(ctx.rowKey, pointer(segments)), index)}
          className="row-group"
        >
          <legend className="small">
            {one} {index + 1}
          </legend>
          {(setting.fields ?? []).map((field) => (
            <SettingField
              key={field.name}
              ctx={ctx}
              setting={field}
              segments={[...segments, index, field.name]}
            />
          ))}
          <button
            type="button"
            className="secondary small-button"
            {...lock(ctx.readOnly, busy)}
            onClick={() =>
              write(ctx, segments, (current: unknown) =>
                Array.isArray(current) ? current.filter((__, other) => other !== index) : undefined,
              )
            }
          >
            Remove {one.toLowerCase()} {index + 1}
          </button>
        </fieldset>
      ))}
      <button
        type="button"
        className="secondary small-button"
        {...lock(ctx.readOnly, busy)}
        onClick={add}
      >
        Add {/^[aeiou]/i.test(one) ? "an" : "a"} {one.toLowerCase()}
      </button>
    </fieldset>
  );
}

/** An object with fixed fields (a source's `arrival_rate`, issue 352): one field per key. */
function GroupField({
  ctx,
  setting,
  segments,
  required,
}: {
  ctx: FieldContext;
  setting: SettingDescription;
  segments: Segments;
  required: boolean;
}) {
  const busy = useBusy();
  const value = valueAt(ctx.component.params, segments);
  return (
    <fieldset className="group" {...groupOf(ctx, segments)}>
      <legend className="field-label">{labelOf(ctx, setting, required)}</legend>
      <FieldIssues issues={ctx.issues.get(pointer(segments))} of={groupOf(ctx, segments).id} />
      {(setting.fields ?? []).map((field) => (
        <SettingField
          key={field.name}
          ctx={ctx}
          setting={field}
          segments={[...segments, field.name]}
        />
      ))}
      {required || value === undefined ? null : (
        <button
          type="button"
          className="secondary small-button"
          {...lock(ctx.readOnly, busy)}
          onClick={() => clear(ctx, segments)}
        >
          Remove {words(setting.name).toLowerCase()}
        </button>
      )}
    </fieldset>
  );
}

/** True or false, such as a failure's `per_unit` (issue 357): unticking clears it. */
function BooleanField({
  ctx,
  setting,
  segments,
}: {
  ctx: FieldContext;
  setting: SettingDescription;
  segments: Segments;
}) {
  const busy = useBusy();
  const value = valueAt(ctx.component.params, segments);
  return (
    <div className="field">
      <label className="tick">
        <input
          type="checkbox"
          checked={value === true}
          {...lock(ctx.readOnly, busy)}
          onChange={(event) => {
            if (event.currentTarget.checked) write(ctx, segments, true);
            else clear(ctx, segments);
          }}
        />{" "}
        {words(setting.name)}
      </label>
      <FieldIssues issues={ctx.issues.get(pointer(segments))} />
    </div>
  );
}

/** One setting, by its kind. */
export function SettingField({
  ctx,
  setting,
  segments,
}: {
  ctx: FieldContext;
  setting: SettingDescription;
  segments: Segments;
}) {
  const required =
    segments.length > 1 ? setting.required : isRequired(setting, ctx.component.params);
  if (setting.kind === "distribution") {
    return (
      <DistributionField ctx={ctx} setting={setting} segments={segments} required={required} />
    );
  }
  if (setting.kind === "boolean") {
    return <BooleanField ctx={ctx} setting={setting} segments={segments} />;
  }
  if (setting.kind === "number" || setting.kind === "quantity") {
    return <ValueField ctx={ctx} setting={setting} segments={segments} required={required} />;
  }
  if (setting.kind === "identifier") {
    if (setting.many && setting.refers_to) {
      return <BlocksField ctx={ctx} setting={setting} segments={segments} required={required} />;
    }
    if (setting.many) {
      const order = setting.name === "routes" ? routeOrder(ctx.component) : null;
      return (
        <>
          <ListField
            ctx={ctx}
            segments={segments}
            label={words(setting.name)}
            required={required}
          />
          {order === null ? null : <RouteOrder ctx={ctx} {...order} />}
        </>
      );
    }
    if (setting.choices) {
      return (
        <ChoiceField
          ctx={ctx}
          setting={setting}
          segments={segments}
          required={required}
          options={setting.choices}
        />
      );
    }
    if (setting.refers_to) {
      const kinds = setting.refers_to;
      const far = farEnd(ctx.component, setting.name);
      const options = components(ctx.model)
        .filter(({ id, type }) => kinds.includes(type) && id !== ctx.component.id && id !== far)
        .map((item) => item.id);
      return (
        <ChoiceField
          ctx={ctx}
          setting={setting}
          segments={segments}
          required={required}
          options={options}
        />
      );
    }
  }
  if (setting.kind === "object") {
    if (setting.keyed_by) {
      return <KeyedField ctx={ctx} setting={setting} segments={segments} required={required} />;
    }
    if (setting.values) {
      return <NamedField ctx={ctx} setting={setting} segments={segments} required={required} />;
    }
    if (setting.many && setting.fields) {
      return <RowsField ctx={ctx} setting={setting} segments={segments} required={required} />;
    }
    if (setting.fields) {
      return <GroupField ctx={ctx} setting={setting} segments={segments} required={required} />;
    }
  }
  if (setting.kind === "expression") {
    return <ExpressionField ctx={ctx} setting={setting} segments={segments} required={required} />;
  }
  return <TextSetting ctx={ctx} setting={setting} segments={segments} required={required} />;
}

/** What a click on an item sends to an expression in focus: its name (`graph/naming.ts`). */
export const NAME_EVENT = "ithax-name";

/**
 * An expression of a system dynamics model (spec 5 "System dynamics"), as text, with a list of
 * the names it can use and a button that puts the chosen one in it at the caret. The list alone
 * puts in nothing, since the arrow keys choose each name they pass. The service says what is wrong
 * with the expression (E403, E404, E405).
 */
function ExpressionField({
  ctx,
  setting,
  segments,
  required,
}: {
  ctx: FieldContext;
  setting: SettingDescription;
  segments: Segments;
  required: boolean;
}) {
  const busy = useBusy();
  const id = fieldOf(ctx.component.id, segments);
  const draft = useRef<Draft>(null);
  const [picked, setPicked] = useState("");
  // The box commits when it is left; so does leaving what stands beside it.
  const leave = (event: FocusEvent<HTMLElement>) => {
    const beside = event.currentTarget.closest("[data-draft]");
    if (!beside?.contains(event.relatedTarget)) draft.current?.commit();
  };
  const issues = ctx.issues.get(pointer(segments));
  // An item clicked on the canvas (`graph/naming.ts`).
  const field = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const element = field.current;
    const take = (event: Event) => draft.current?.insert((event as CustomEvent<string>).detail);
    element?.addEventListener(NAME_EVENT, take);
    return () => element?.removeEventListener(NAME_EVENT, take);
  }, []);
  const items = components(ctx.model)
    .map((item) => item.id)
    .filter((name) => name !== ctx.component.id);
  const given = parameters(ctx.model).map(([name]) => `$${name}`);
  const builtIn = ["time"];
  // One that has gone from the model since is no longer chosen.
  const chosen = [...items, ...given, ...builtIn].includes(picked) ? picked : "";
  const unit = setting.name === "rate" ? timeUnit(ctx.model) : null;
  const hint = unit === null ? {} : { hint: `per ${unit}`, hintId: `${id}-unit` };
  return (
    <Field label={labelOf(ctx, setting, required)} htmlFor={id} issues={issues} {...hint}>
      <span className="expression" data-draft ref={field}>
        <CommitInput
          id={id}
          draft={draft}
          said={saidOf(id, issues, ctx.model, unit === null ? undefined : `${id}-unit`)}
          value={shown(valueAt(ctx.component.params, segments))}
          mono
          readOnly={ctx.readOnly}
          keeps={keptAt(ctx, segments)}
          onCommit={(text) => commitWords(ctx, segments, text, required)}
        />
        <span className="expression-names">
          <select
            aria-label={`Name to insert into ${nameOf(setting)}`}
            value={chosen}
            {...lock(ctx.readOnly, busy)}
            onChange={(event) => setPicked(event.target.value)}
            onBlur={leave}
          >
            <option value="">Choose a name</option>
            <NameOptions label="In the model" names={items} />
            <NameOptions label="Parameters" names={given} />
            <NameOptions label="Built in" names={builtIn} />
          </select>
          <button
            type="button"
            className="secondary small-button"
            {...lock(ctx.readOnly || chosen === "", busy)}
            onBlur={leave}
            onClick={() => {
              draft.current?.insert(chosen);
              setPicked("");
            }}
          >
            Insert
          </button>
        </span>
      </span>
    </Field>
  );
}

function NameOptions({ label, names }: { label: string; names: string[] }) {
  if (names.length === 0) return null;
  return (
    <optgroup label={label}>
      {names.map((name) => (
        <option key={name} value={name}>
          {name}
        </option>
      ))}
    </optgroup>
  );
}

/** Any other setting: its value as text (an identifier, or JSON the form has no field for). */
function TextSetting({
  ctx,
  setting,
  segments,
  required,
}: {
  ctx: FieldContext;
  setting: SettingDescription;
  segments: Segments;
  required: boolean;
}) {
  const id = fieldOf(ctx.component.id, segments);
  const value = valueAt(ctx.component.params, segments);
  const issues = ctx.issues.get(pointer(segments));
  return (
    <Field label={labelOf(ctx, setting, required)} htmlFor={id} issues={issues}>
      <CommitInput
        id={id}
        said={saidOf(id, issues, ctx.model)}
        value={shown(value)}
        mono
        readOnly={ctx.readOnly}
        keeps={keptAt(ctx, segments)}
        onCommit={(text) => commitWords(ctx, segments, text, required)}
      />
    </Field>
  );
}
