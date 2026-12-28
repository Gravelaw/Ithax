/**
 * The sets and the tables of an indexed plan in its Table view (spec 3 "Canvas behaviour",
 * Optimization models; issue 118): each set as a list of names, and each table as a grid with the
 * members of its last set across. A page of each is drawn, so that a table of 100,000 numbers
 * takes no more of the window than one of 250.
 */
import { GridNineIcon, ListBulletsIcon } from "@phosphor-icons/react";
import { useMemo, useState } from "react";
import { counted, joined, plural } from "../../../components/counts";
import { PAGE, PageButtons, placeText, usePages } from "../../../components/pages";
import { partsOf } from "../../../issues/place";
import { pointer } from "../../model";
import { own } from "../../own";
import { MarkButtons, MarkChip } from "../../ReviewParts";
import { changeKind } from "../../review";
import { FieldIssues } from "../../SettingFields";
import { AddButton, RemoveButton, TableBox } from "../../tables";
import { isToFillIn, TO_FILL_IN } from "../../toFillIn";
import { memberKey } from "../../waiting";
import {
  addMembers,
  cellEdits,
  cellPath,
  cellValue,
  emptyCells,
  type Layout,
  layoutOf,
  memberName,
  namesAt,
  nameTaken,
  type PlanSet,
  type PlanTable,
  placesOf,
  planSets,
  planTables,
  removeMember,
  renameMembers,
  rowAt,
  rowCount,
  rowOf,
} from "./data";
import { Cell, type PlanContext } from "./Table";

/** How many columns of a table are drawn at a time. */
const COLUMNS = 10;
/** How many cells are drawn when the screen opens; the tables past them are closed. */
const CELLS = 400;
/** How many issues inside a table are listed under it, of those that no cell drawn shows. */
const LISTED = 5;

/** The chip and the buttons of an outside change to a set or a table. */
function Mark({ ctx, list, id }: { ctx: PlanContext; list: "sets" | "tables"; id: string }) {
  const mark = ctx.marks.find(({ ref }) => ref.kind === "map" && ref.key === list && ref.id === id);
  if (mark === undefined) return null;
  return (
    <span className="plan-mark">
      <MarkChip kind={changeKind(mark)} />
      <MarkButtons item={mark} subject={`the ${list === "sets" ? "set" : "table"} ${id}`} />
    </span>
  );
}

const inside = (path: string, base: string) => path === base || path.startsWith(`${base}/`);

/** Calls `show` with the parts of a path that is asked for, once for each time it is. While
 * rendering, so that the page with the field is drawn before the field is looked for. */
function useAsked({ asked }: PlanContext, show: (parts: string[]) => void): void {
  const [seen, setSeen] = useState<PlanContext["asked"]>(null);
  if (seen === asked) return;
  setSeen(asked);
  if (asked !== null) show(partsOf(asked.path));
}

export function Sets({ ctx }: { ctx: PlanContext }) {
  const sets = useMemo(() => planSets(ctx.model), [ctx.model]);
  if (sets.length === 0) return null;
  return (
    <section className="plan-section" aria-labelledby="sets-heading">
      <h3 className="heading plan-heading" id="sets-heading">
        <ListBulletsIcon aria-hidden="true" size={18} />
        Sets <span className="muted small">what decisions and limits repeat over</span>
      </h3>
      {sets.map((set) => (
        <SetMembers key={set.id} ctx={ctx} set={set} />
      ))}
    </section>
  );
}

function SetMembers({ ctx, set }: { ctx: PlanContext; set: PlanSet }) {
  const { id, alias, members } = set;
  const base = pointer(["sets", id]);
  const at = usePages(members.length);
  useAsked(ctx, ([list, name, index]) => {
    if (list !== "sets" || name !== id) return;
    const place = members.findIndex((member) => member.index === Number(index));
    if (place >= 0) at.turn(Math.floor(place / PAGE));
  });
  const shown = members.slice(at.first, at.end);
  const drawn = shown.map(({ index }) => `${base}/${index}`);
  return (
    <div className="plan-set" data-path={base}>
      <h4 className="subheading plan-heading">
        <span className="mono">{id}</span>
        <span className="muted small">
          {alias === null ? placeText(at, members.length, "member") : `the members of ${alias}`}
        </span>
        <PageButtons at={at} noun={`${id} member`} />
        <Mark ctx={ctx} list="sets" id={id} />
      </h4>
      {shown.length === 0 ? null : (
        <ul className="plan-members">
          {shown.map(({ index, name }) => (
            <li key={memberKey(ctx.keys, { set: id, index })}>
              <Cell
                ctx={ctx}
                path={`${base}/${index}`}
                label={`Name of member ${index + 1} of ${id}`}
                value={name}
                rows={{ members: [{ set: id, index }] }}
                undo={(typed) => `rename ${name} to ${memberName(typed, id)}`}
                refuses={(model, typed, { members: [now] = [] }) =>
                  now === undefined || typed.trim() === ""
                    ? null
                    : nameTaken(model, id, now.index, memberName(typed, id))
                }
                edits={(model, typed, { members: [now] = [] }) => {
                  if (now === undefined || typed.trim() === "") return null;
                  const names = new Map([[now.index, memberName(typed, id)]]);
                  const edits = renameMembers(model, id, names);
                  return edits.length === 0 ? null : edits;
                }}
              />
              <RemoveButton
                label={`Remove ${name} from ${id}`}
                readOnly={ctx.readOnly}
                onRemove={() =>
                  ctx.edit(`remove ${name} from ${id}`, (model) => removeMember(model, id, index))
                }
              />
            </li>
          ))}
        </ul>
      )}
      <Others ctx={ctx} base={base} drawn={drawn} />
      {alias === null ? (
        <AddButton
          label={`Add to ${id}`}
          readOnly={ctx.readOnly}
          onAdd={() => ctx.edit(`add a member to ${id}`, (model) => addMembers(model, id))}
        />
      ) : null}
    </div>
  );
}

/** The issues inside `base` that nothing drawn shows; what is to fill in is counted instead. */
function Others({
  ctx,
  base,
  drawn,
}: {
  ctx: PlanContext;
  base: string;
  drawn: readonly string[];
}) {
  const cells = new Set(drawn);
  const others = ctx.issues.filter(
    (issue) =>
      inside(issue.path, base) &&
      !cells.has(issue.path) &&
      (issue.path === base || !isToFillIn(issue, ctx.model)),
  );
  return (
    <>
      <FieldIssues issues={others.slice(0, LISTED)} />
      {others.length > LISTED ? (
        <p className="hint">
          {plural(others.length - LISTED, "more problem")} under Problems below.
        </p>
      ) : null}
    </>
  );
}

/** How many cells a page of a table draws. */
function drawnCells({ axes }: PlanTable): number {
  if (axes === null) return 0;
  const layout = layoutOf(axes);
  return Math.min(rowCount(layout), PAGE) * Math.min(layout.across?.length ?? 1, COLUMNS);
}

export function Tables({ ctx }: { ctx: PlanContext }) {
  const tables = useMemo(() => planTables(ctx.model), [ctx.model]);
  // The first tables open, as many as a screen draws quickly.
  const [first] = useState(() => {
    let left = CELLS;
    return new Set(
      tables.flatMap((table) => {
        left -= drawnCells(table);
        return left >= 0 ? [table.id] : [];
      }),
    );
  });
  if (tables.length === 0) return null;
  return (
    <section className="plan-section" aria-labelledby="tables-heading">
      <h3 className="heading plan-heading" id="tables-heading">
        <GridNineIcon aria-hidden="true" size={18} />
        Tables <span className="muted small">the numbers for each member</span>
      </h3>
      {tables.map((table) => (
        <TableOf key={table.id} ctx={ctx} table={table} isFirst={first.has(table.id)} />
      ))}
    </section>
  );
}

function TableOf({
  ctx,
  table,
  isFirst,
}: {
  ctx: PlanContext;
  table: PlanTable;
  isFirst: boolean;
}) {
  const { id, over, axes } = table;
  const base = pointer(["tables", id]);
  const [open, setOpen] = useState(isFirst);
  useAsked(ctx, ([list, name]) => {
    if (list === "tables" && name === id) setOpen(true);
  });
  const layout = useMemo(() => (axes === null ? null : layoutOf(axes)), [axes]);
  const empty = useMemo(() => emptyCells(ctx.model, table), [ctx.model, table]);
  return (
    <details
      className="plan-data"
      data-path={base}
      open={open}
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary>
        <span className="mono">{id}</span>{" "}
        <span className="muted small">
          {over.length === 0 ? "one number" : `for each of ${joined(over)}`}
        </span>
        {empty === 0 ? null : (
          <span className="unset">
            {" "}
            {counted(empty)} {TO_FILL_IN.toLowerCase()}
          </span>
        )}
      </summary>
      <Mark ctx={ctx} list="tables" id={id} />
      {!open ? null : layout === null ? (
        <>
          <p className="muted">This table cannot be drawn until its sets can be read.</p>
          <Others ctx={ctx} base={base} drawn={[]} />
        </>
      ) : (
        <Grid ctx={ctx} table={table} layout={layout} />
      )}
    </details>
  );
}

/** The rows and the columns that have `wanted` in a name; all of either where none of its own
 * has it and the other's have. */
function found(layout: Layout, wanted: string): { rows: number[]; columns: number[] } {
  const all = Array.from({ length: rowCount(layout) }, (_, at) => at);
  const names = layout.across ?? [""];
  const rows = all.filter((at) => rowAt(layout, at).some((name) => name.includes(wanted)));
  const columns = names.flatMap((name, at) => (name.includes(wanted) ? [at] : []));
  if (rows.length === 0 && columns.length > 0) return { rows: all, columns };
  return { rows, columns: columns.length > 0 ? columns : names.map((_, at) => at) };
}

function Grid({ ctx, table, layout }: { ctx: PlanContext; table: PlanTable; layout: Layout }) {
  const { id, over } = table;
  const base = pointer(["tables", id]);
  const [find, setFind] = useState("");
  const wanted = find.trim().toLowerCase();
  const filtered = useMemo(() => (wanted === "" ? null : found(layout, wanted)), [layout, wanted]);
  const counts = {
    rows: filtered?.rows.length ?? rowCount(layout),
    columns: filtered?.columns.length ?? layout.across?.length ?? 1,
  };
  const down = usePages(counts.rows);
  const along = usePages(counts.columns, COLUMNS);
  useAsked(ctx, ([list, name, , ...names]) => {
    if (list !== "tables" || name !== id || names.length !== over.length) return;
    const row = rowOf(layout, names);
    const column = layout.across?.indexOf(names.at(-1) ?? "") ?? 0;
    if (row < 0 || column < 0) return;
    setFind("");
    down.turn(Math.floor(row / PAGE));
    along.turn(Math.floor(column / COLUMNS));
  });
  const pick = (from: { first: number; end: number }, kept: number[] | undefined) =>
    Array.from({ length: from.end - from.first }, (_, at) => {
      const place = from.first + at;
      return kept === undefined ? place : (kept[place] ?? 0);
    });
  const rows = pick(down, filtered?.rows).map((at) => rowAt(layout, at));
  const columns = pick(along, filtered?.columns).map((at) => layout.across?.[at] ?? null);
  const isLarge = rowCount(layout) > PAGE || (layout.across?.length ?? 1) > COLUMNS;
  const named = (noun: string) => `${id} ${noun}`;
  const heads = layout.across === null ? over : over.slice(0, -1);
  const keyOf = (names: readonly string[]) =>
    placesOf(ctx.model, table, names)
      .map((member) => memberKey(ctx.keys, member))
      .join(" ");
  const across = table.holders.at(-1) ?? "";
  const names = own(ctx.model.sets, across);
  const columnKeys = columns.map((name) =>
    name === null || !Array.isArray(names)
      ? ""
      : memberKey(ctx.keys, { set: across, index: names.indexOf(name) }),
  );
  const drawn = rows.flatMap((row) => columns.map((name) => cellPath(id, cellNames(row, name))));
  return (
    <>
      {isLarge ? (
        <div className="table-tools">
          <input
            type="search"
            aria-label={`Find a member in ${id}`}
            placeholder="Find a member"
            value={find}
            onChange={(event) => setFind(event.target.value)}
          />
          <span role="status">{placeText(down, counts.rows, "row")}</span>
          <PageButtons at={down} noun={named("row")} />
          {layout.across === null ? null : (
            <span role="status">{placeText(along, counts.columns, "column")}</span>
          )}
          <PageButtons at={along} noun={named("column")} />
        </div>
      ) : null}
      {rows.length === 0 || columns.length === 0 ? (
        <p className="muted">
          {filtered === null
            ? "No numbers yet: a set of this table has no members."
            : `No member has "${find.trim()}" in its name.`}
        </p>
      ) : (
        <div data-filtered={filtered === null ? undefined : id}>
          <TableBox rows={rows.map((names) => ({ item: { id: names.join(", ") } }))}>
            <table className="plan-table plan-numbers">
              <thead>
                <tr>
                  <th scope="col">{joined(heads)}</th>
                  {columns.map((name, at) => (
                    <th scope="col" key={columnKeys[at]} className={name === null ? "" : "mono"}>
                      {name ?? "number"}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={keyOf(row)} className="plan-row">
                    <td className="mono">{row.join(", ")}</td>
                    {columns.map((name, at) => (
                      <td key={columnKeys[at]}>
                        <NumberCell ctx={ctx} table={table} names={cellNames(row, name)} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </TableBox>
        </div>
      )}
      <Others ctx={ctx} base={base} drawn={drawn} />
    </>
  );
}

const cellNames = (row: readonly string[], column: string | null) =>
  column === null ? [...row] : [...row, column];

function NumberCell({
  ctx,
  table,
  names,
}: {
  ctx: PlanContext;
  table: PlanTable;
  names: readonly string[];
}) {
  const { id } = table;
  const words = names.length === 0 ? id : `${id} for ${names.join(", ")}`;
  return (
    <Cell
      ctx={ctx}
      path={cellPath(id, names)}
      label={words}
      value={cellValue(ctx.model, id, names)}
      blank={TO_FILL_IN.toLowerCase()}
      rows={{ members: placesOf(ctx.model, table, names) }}
      undo={`set ${words}`}
      edits={(model, typed, { members = [] }) => {
        const now = namesAt(model, members);
        return now === null ? null : cellEdits(model, id, now, typed);
      }}
    />
  );
}
