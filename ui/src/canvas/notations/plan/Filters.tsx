/**
 * The filters of an indexed plan (issue 1158): which combinations of its sets' members count, as a
 * grid with the last set across, a box for each. A limit or a term then names the filter.
 */
import { FunnelIcon } from "@phosphor-icons/react";
import { useMemo, useState } from "react";
import { joined, plural } from "../../../components/counts";
import { PAGE, PageButtons, placeText, usePages } from "../../../components/pages";
import { useBusy } from "../../busy";
import { FieldIssues } from "../../CommitInput";
import { pointer } from "../../model";
import { MarkButtons, MarkChip } from "../../ReviewParts";
import { changeKind } from "../../review";
import { AddButton, RemoveButton } from "../../tables";
import { layoutOf, membersOf, planTables, rowAt, rowCount } from "./data";
import {
  addFilter,
  keepEdits,
  keyOf,
  type PlanFilter,
  planFilters,
  removeFilter,
  setNames,
} from "./planning";
import type { PlanContext } from "./Table";

/** How many columns of boxes are drawn at a time. */
const COLUMNS = 10;

export function Filters({ ctx }: { ctx: PlanContext }) {
  const filters = useMemo(() => planFilters(ctx.model), [ctx.model]);
  const names = setNames(ctx.model);
  const [first, setFirst] = useState("");
  const [second, setSecond] = useState("");
  if (names.length === 0) return null;
  // The sets of the first table over two: what most filters are about.
  const pair = planTables(ctx.model).find(({ over }) => over.length === 2)?.over ?? names;
  const one = names.includes(first) ? first : (pair[0] ?? "");
  const others = names.filter((name) => name !== one);
  const other = others.includes(second)
    ? second
    : (others.find((name) => pair.includes(name)) ?? "");
  const over = second === NONE || other === "" ? [one] : [one, other];
  return (
    <section className="plan-section" aria-labelledby="filters-heading">
      <h3 className="heading plan-heading" id="filters-heading">
        <FunnelIcon aria-hidden="true" size={18} />
        Filters{" "}
        <span className="muted small">which combinations count, such as the routes that exist</span>
      </h3>
      {filters.map((filter) => (
        <OneFilter key={filter.id} ctx={ctx} filter={filter} />
      ))}
      {ctx.readOnly ? null : (
        <div className="plan-goal">
          <label className="plan-word">
            A filter of
            <select value={one} onChange={(event) => setFirst(event.target.value)}>
              {names.map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          </label>
          {others.length === 0 ? null : (
            <label className="plan-word">
              and
              <select
                value={second === NONE ? NONE : other}
                onChange={(event) => setSecond(event.target.value)}
              >
                <option value={NONE}>no other set</option>
                {others.map((name) => (
                  <option key={name}>{name}</option>
                ))}
              </select>
            </label>
          )}
          <AddButton
            label="Add filter"
            readOnly={ctx.readOnly}
            onAdd={() => ctx.edit("add a filter", (model) => addFilter(model, over))}
          />
        </div>
      )}
    </section>
  );
}

const NONE = "-";

function OneFilter({ ctx, filter }: { ctx: PlanContext; filter: PlanFilter }) {
  const { id, over, kept } = filter;
  const base = pointer(["sets", id]);
  const busy = useBusy();
  const axes = useMemo(() => over.map((set) => membersOf(ctx.model, set)), [ctx.model, over]);
  const isWhole = axes.length > 0 && axes.every((names) => names !== null);
  const layout = layoutOf(isWhole ? (axes as string[][]) : [[]]);
  const down = usePages(rowCount(layout));
  const along = usePages(layout.across?.length ?? 1, COLUMNS);
  const mark = ctx.marks.find(
    ({ ref }) => ref.kind === "map" && ref.key === "sets" && ref.id === id,
  );
  const rows = Array.from({ length: down.end - down.first }, (_, at) =>
    rowAt(layout, down.first + at),
  );
  const columns = layout.across?.slice(along.first, along.end) ?? [null];
  const issues = ctx.issues.filter(({ path }) => path === base || path.startsWith(`${base}/`));
  const called = (noun: string) => `${id} ${noun}`;
  return (
    <div className="plan-set" data-path={base}>
      <h4 className="subheading plan-heading">
        <span className="mono">{id}</span>
        <span className="muted small">
          {plural(kept.size, "combination")} of {joined(over)}
        </span>
        {rowCount(layout) > PAGE ? (
          <span className="small">{placeText(down, rowCount(layout), "row")}</span>
        ) : null}
        <PageButtons at={down} noun={called("row")} />
        <PageButtons at={along} noun={called("column")} />
        <RemoveButton
          label={`Remove filter ${id}`}
          readOnly={ctx.readOnly}
          onRemove={() => ctx.edit(`remove filter ${id}`, (model) => removeFilter(model, id))}
        />
        {mark === undefined ? null : (
          <span className="plan-mark">
            <MarkChip kind={changeKind(mark)} />
            <MarkButtons item={mark} subject={`the filter ${id}`} />
          </span>
        )}
      </h4>
      <FieldIssues issues={issues.slice(0, 5)} />
      {!isWhole ? (
        <p className="muted">This filter cannot be drawn until its sets can be read.</p>
      ) : (
        <div className="table-box">
          <table className="plan-table plan-filter" aria-label={`What ${id} has`}>
            <thead>
              <tr>
                <th scope="col">{joined(layout.across === null ? over : over.slice(0, -1))}</th>
                {columns.map((name) => (
                  <th scope="col" key={name ?? ""} className={name === null ? "" : "mono"}>
                    {name ?? "counts"}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={keyOf(row)}>
                  <th scope="row" className="mono">
                    {row.join(", ")}
                  </th>
                  {columns.map((name) => {
                    const names = name === null ? row : [...row, name];
                    return (
                      <td key={name ?? ""}>
                        <input
                          type="checkbox"
                          aria-label={`${names.join(", ")} in ${id}`}
                          checked={kept.has(keyOf(names))}
                          disabled={ctx.readOnly}
                          aria-disabled={busy}
                          onChange={(event) => {
                            const { checked } = event.target;
                            ctx.edit(
                              `${checked ? "add" : "take"} ${names.join(", ")} ${checked ? "to" : "out of"} ${id}`,
                              (model) => keepEdits(model, id, names, checked),
                            );
                          }}
                        />
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
