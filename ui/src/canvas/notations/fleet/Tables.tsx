/**
 * The depots and the stops of a routing model as rows, and each kind of vehicle as a form. What
 * is typed waits its turn while the model is being saved (`waiting.ts`), in both.
 */
import { MapPinIcon, TruckIcon, WarehouseIcon } from "@phosphor-icons/react";
import { type ReactNode, useEffect, useMemo } from "react";
import type { Component, Edit, Issue, Model, SettingDescription } from "../../../api/types";
import { PAGE, PageButtons, placeText, usePages } from "../../../components/pages";
import { issueSetting, pointer } from "../../model";
import { MarkButtons, MarkChip } from "../../ReviewParts";
import { type Change, changeKind } from "../../review";
import type { RowKeys } from "../../rows";
import {
  CommitInput,
  type FieldContext,
  FieldIssues,
  SettingField,
  saidOf,
} from "../../SettingFields";
import { AddButton, GhostRows, MarkCell, markOf, RemoveButton, TableBox } from "../../tables";
import type { Commit } from "../../waiting";
import {
  COLUMNS,
  type Column,
  cellEdits,
  cellText,
  type Kind,
  nameEdits,
  type Part,
  partCommit,
  partsOf,
  strangersOf,
  waysOf,
} from "./fleet";

export interface FleetContext {
  model: Model;
  readOnly: boolean;
  /** The issues of each part, by its place. */
  issues: ReadonlyMap<number, Issue[]>;
  marks: readonly Change[];
  rowKeys: RowKeys;
  /** The part whose page to turn to; a new object asks again. */
  asked: { place: number } | null;
  /** What a lesson's step highlights. */
  learn: string | null;
  /** A button's change, which is not made while a write awaits its answer. */
  actions: FieldContext["actions"];
  add: (kind: Kind) => void;
  /** A field's change, which waits its turn; `false` when there is nothing to save. */
  commit: (change: Commit) => boolean;
}

const ICONS = { depot: WarehouseIcon, stop: MapPinIcon, vehicle: TruckIcon };

function Section({
  ctx,
  kind,
  title,
  about,
  none,
  children,
}: {
  ctx: FleetContext;
  kind: Kind;
  title: string;
  about: string;
  /** What is said while there is none, in place of `children`. */
  none: string;
  children: ReactNode;
}) {
  const Icon = ICONS[kind];
  const heading = `${kind}s-heading`;
  const isEmpty =
    partsOf(ctx.model, kind).length === 0 &&
    !ctx.marks.some(({ before, after }) => after === undefined && typeOf(before) === kind);
  return (
    <section className="plan-section" aria-labelledby={heading}>
      <h3 className="heading plan-heading" id={heading}>
        <Icon aria-hidden="true" size={18} />
        {title} <span className="muted small">{about}</span>
      </h3>
      {isEmpty ? <p className="muted">{none}</p> : children}
      <AddButton
        id={`add-${kind}`}
        label={`Add ${kind}`}
        readOnly={ctx.readOnly}
        onAdd={() => ctx.add(kind)}
      />
    </section>
  );
}

const typeOf = (item: unknown) => (item as Component | undefined)?.type;

const learnClass = (ctx: FleetContext, id: string) => (ctx.learn === id ? " learn-target" : "");

/** The name of a part, in which a new one is typed. */
function NameInput({ ctx, part }: { ctx: FleetContext; part: Part }) {
  const { id } = part.item;
  const change = (typed: string, edits: (component: Component) => Edit[] | null) =>
    partCommit(
      ctx.rowKeys,
      part,
      { place: "id", words: "Name", typed, label: `rename ${id} to ${typed.trim()}` },
      edits,
    );
  return (
    <CommitInput
      id={`name-${part.index}`}
      value={id}
      label={`Name of ${id}`}
      mono
      readOnly={ctx.readOnly || part.isShadowed}
      keeps={change("", () => null).field}
      onCommit={(typed) => ctx.commit(change(typed, (component) => nameEdits(component, typed)))}
    />
  );
}

/** The text box of a value, whose change waits its turn. */
function ValueBox({ ctx, part, column }: { ctx: FleetContext; part: Part; column: Column }) {
  const id = `part-${part.index}-${column.setting}`;
  const path = pointer([column.setting]);
  const issues = (ctx.issues.get(part.index) ?? []).filter((issue) => issueSetting(issue) === path);
  const words = `${column.title} of ${part.item.id}`;
  const change = (typed: string) =>
    partCommit(
      ctx.rowKeys,
      part,
      { place: column.setting, words: column.title, typed, label: `set ${words}` },
      (component) => cellEdits(column, component, typed),
    );
  return (
    <span className="plan-cell">
      <CommitInput
        id={id}
        value={cellText(column, part.item)}
        label={words}
        mono
        {...(column.blank === undefined ? {} : { placeholder: column.blank })}
        readOnly={ctx.readOnly || part.isShadowed}
        said={saidOf(id, issues, ctx.model)}
        keeps={change("").field}
        onCommit={(typed) => ctx.commit(change(typed))}
      />
      <FieldIssues issues={issues} of={id} />
    </span>
  );
}

function RemovePart({ ctx, part }: { ctx: FleetContext; part: Part }) {
  const { id } = part.item;
  return (
    <RemoveButton
      label={`Remove ${id}`}
      readOnly={ctx.readOnly || part.isShadowed}
      onRemove={() => ctx.actions.edit(`remove ${id}`, [{ edit: "remove_component", id }])}
    />
  );
}

/** Why a part cannot be changed yet: an edit would find the first of its name. */
function Shadowed({ part }: { part: Part }) {
  if (!part.isShadowed) return null;
  return (
    <p className="hint">
      An earlier part is named {part.item.id} too. Rename that one, and this one can be changed.
    </p>
  );
}

function PlaceRow({
  ctx,
  part,
  columns,
  hasWays,
}: {
  ctx: FleetContext;
  part: Part;
  columns: readonly Column[];
  hasWays: boolean;
}) {
  const { id, type } = part.item;
  const mark = markOf(ctx.marks, "components", id);
  const others = othersOf(
    ctx,
    part,
    columns.map(({ setting }) => setting),
  );
  return (
    <>
      <tr
        className={`plan-row${mark ? ` mark-${changeKind(mark)}` : ""}${learnClass(ctx, id)}`}
        data-part={id}
        data-place={part.index}
      >
        <td data-setting="id">
          <NameInput ctx={ctx} part={part} />
        </td>
        {columns.map((column) => (
          <td
            key={column.setting}
            data-setting={column.setting}
            className={column.isShort ? "fleet-short" : "fleet-time"}
          >
            <ValueBox {...{ ctx, part, column }} />
          </td>
        ))}
        {hasWays ? (
          <td className="small fleet-ways">{Math.max(...Object.values(waysOf(part.item)))}</td>
        ) : null}
        <td>
          <RemovePart ctx={ctx} part={part} />
        </td>
        <MarkCell item={mark} subject={`${type} ${id}`} />
      </tr>
      {others.length > 0 || part.isShadowed ? (
        <tr>
          <td colSpan={columns.length + (hasWays ? 4 : 3)}>
            <FieldIssues issues={others} />
            <Shadowed part={part} />
          </td>
        </tr>
      ) : null}
    </>
  );
}

/** The issues of a part that none of its fields shows. */
function othersOf(ctx: FleetContext, part: Part, drawn: readonly string[]): Issue[] {
  return (ctx.issues.get(part.index) ?? []).filter((issue) => {
    const setting = issueSetting(issue)?.split("/")[1];
    return setting === undefined || !drawn.includes(setting);
  });
}

export function Places({
  ctx,
  kind,
  ...said
}: {
  ctx: FleetContext;
  kind: "depot" | "stop";
  title: string;
  about: string;
  none: string;
}) {
  const parts = useMemo(() => partsOf(ctx.model, kind), [ctx.model, kind]);
  const at = usePages(parts.length);
  const { turn, end, first } = at;
  // A part asked for is on its page once; the pages may then be turned.
  const { asked } = ctx;
  const place = useMemo(
    () => (asked === null ? -1 : parts.findIndex(({ index }) => index === asked.place)),
    [asked, parts],
  );
  // biome-ignore lint/correctness/useExhaustiveDependencies: only a new `asked` turns the page
  useEffect(() => {
    if (place >= 0) turn(Math.floor(place / PAGE));
  }, [asked]);
  const columns = COLUMNS[kind];
  const hasWays = parts.some(({ item }) => Math.max(...Object.values(waysOf(item))) > 0);
  const removed = ctx.marks.filter(
    ({ after, before }) => after === undefined && typeOf(before) === kind,
  );
  return (
    <Section ctx={ctx} kind={kind} {...said}>
      <TableBox rows={parts.slice(first, end)}>
        <table className="plan-table">
          <thead>
            <tr>
              <th scope="col">Name</th>
              {columns.map(({ setting, title }) => (
                <th scope="col" key={setting}>
                  {title}
                </th>
              ))}
              {hasWays ? <th scope="col">Ways given</th> : null}
              <th scope="col">
                <span className="visually-hidden">Remove</span>
              </th>
              <th scope="col">
                <span className="visually-hidden">Review</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {parts.slice(first, end).map((part) => (
              <PlaceRow
                key={ctx.rowKeys.components[part.index]}
                {...{ ctx, part, columns, hasWays }}
              />
            ))}
            <GhostRows
              marks={removed}
              list="components"
              noun={kind}
              columns={columns.length + (hasWays ? 3 : 2)}
            />
          </tbody>
        </table>
      </TableBox>
      {at.pages > 1 ? (
        <p className="muted small">
          {placeText(at, parts.length, kind)} <PageButtons at={at} noun={kind} />
        </p>
      ) : null}
    </Section>
  );
}

export function Vehicles({ ctx }: { ctx: FleetContext }) {
  const removed = ctx.marks.filter(
    ({ after, before }) => after === undefined && typeOf(before) === "vehicle",
  );
  return (
    <Section
      ctx={ctx}
      kind="vehicle"
      title="Vehicles"
      about="each kind, with how many there are"
      none="No vehicles yet."
    >
      {partsOf(ctx.model, "vehicle").map((part) => (
        <Vehicle key={ctx.rowKeys.components[part.index]} ctx={ctx} part={part} />
      ))}
      {removed.length > 0 ? (
        <table className="plan-table">
          <tbody>
            <GhostRows marks={removed} list="components" noun="vehicle" columns={1} />
          </tbody>
        </table>
      ) : null}
    </Section>
  );
}

/** Where a vehicle's routes begin and end: a choice among the depots. */
const ENDS: readonly SettingDescription[] = [
  { name: "start", kind: "identifier", required: true, refers_to: ["depot"] },
  { name: "end", kind: "identifier", required: false, refers_to: ["depot"] },
];

function Vehicle({ ctx, part }: { ctx: FleetContext; part: Part }) {
  const component = part.item;
  const { id } = component;
  const mark = markOf(ctx.marks, "components", id);
  const issues = new Map<string, Issue[]>();
  for (const issue of ctx.issues.get(part.index) ?? []) {
    const setting = issueSetting(issue);
    if (setting !== null) issues.set(setting, [...(issues.get(setting) ?? []), issue]);
  }
  const { model, actions } = ctx;
  const readOnly = ctx.readOnly || part.isShadowed;
  const drawn = [...ENDS.map(({ name }) => name), ...COLUMNS.vehicle.map((one) => one.setting)];
  return (
    <fieldset
      className={`fleet-vehicle${mark ? ` mark-${changeKind(mark)}` : ""}${learnClass(ctx, id)}`}
      data-part={id}
      data-place={part.index}
    >
      <legend className="visually-hidden">Vehicle {id}</legend>
      <div className="fleet-name" data-setting="id">
        <NameInput ctx={ctx} part={part} />
        <RemovePart ctx={ctx} part={part} />
        {mark ? (
          <span className="plan-mark">
            <MarkChip kind={changeKind(mark)} />
            <MarkButtons item={mark} subject={`vehicle ${id}`} />
          </span>
        ) : null}
      </div>
      <FieldIssues issues={othersOf(ctx, part, drawn)} />
      <Shadowed part={part} />
      <div className="fleet-fields">
        {ENDS.map((setting) => (
          <div key={setting.name} data-setting={setting.name}>
            <SettingField
              ctx={{ model, component, issues, readOnly, actions }}
              setting={setting}
              segments={[setting.name]}
            />
          </div>
        ))}
        {COLUMNS.vehicle.map((column) => (
          <div key={column.setting} data-setting={column.setting} className="panel-field">
            <span className="field-label" aria-hidden="true">
              {column.title}
            </span>
            <ValueBox ctx={ctx} part={part} column={column} />
          </div>
        ))}
      </div>
    </fieldset>
  );
}

/** The parts of no kind that a routing model has, such as one whose type is mistyped: each with
 * its problem, to be named again or removed. */
export function Strangers({ ctx }: { ctx: FleetContext }) {
  const parts = strangersOf(ctx.model);
  if (parts.length === 0) return null;
  return (
    <section className="plan-section" aria-labelledby="others-heading">
      <h3 className="heading plan-heading" id="others-heading">
        Other parts <span className="muted small">neither stops, vehicles nor depots</span>
      </h3>
      {parts.map((part) => (
        <div key={ctx.rowKeys.components[part.index]} data-place={part.index}>
          <div className="fleet-name" data-setting="id">
            <NameInput ctx={ctx} part={part} />
            <RemovePart ctx={ctx} part={part} />
          </div>
          <FieldIssues issues={othersOf(ctx, part, [])} />
          <Shadowed part={part} />
        </div>
      ))}
    </section>
  );
}
