/**
 * The planning words of a limit and of the terms, under their rows in the Table view (issue 1158):
 * what a unit missed costs, which yes/no decision the limit depends on, and for an indexed plan
 * the filter it is for and, term by term, what it sums over and which member it reads.
 */

import { FieldIssues } from "../../CommitInput";
import { own } from "../../own";
import { amountText, type PlanTerm, setsOf, termsOf, variablesOf } from "./plan";
import {
  filtersFor,
  hasOrder,
  lagEdits,
  lagText,
  outsideEdits,
  penaltyEdits,
  placesOfTerm,
  whenEdits,
  whenText,
  wordEdits,
  yesNoNames,
} from "./planning";
import { Cell, Choice, type PlanContext } from "./Table";

/** Whether `holder` or a term of it has a planning word, so that its fields are shown in any
 * case. */
export function hasWords(holder: unknown): boolean {
  return (
    ["soft", "when", "where"].some((key) => own(holder, key) !== undefined) ||
    termsOf(holder).some(
      ({ where, places }) =>
        where !== undefined || (Array.isArray(places) && places.some((place) => own(place, "lag"))),
    )
  );
}

export function LimitWords({
  ctx,
  holder,
  index,
}: {
  ctx: PlanContext;
  holder: unknown;
  index: number;
}) {
  const { model } = ctx;
  const id = String(own(holder, "id"));
  const base = `/constraints/${index}`;
  const rows = { constraints: index };
  const bound = setsOf(holder, "for");
  const names = yesNoNames(model, bound);
  const filters = filtersFor(model, bound);
  const at = (path: string) => ctx.issues.filter((issue) => issue.path.startsWith(path));
  return (
    <div className="plan-words">
      <span className="plan-word">
        <span aria-hidden="true">Each unit missed costs</span>
        <Cell
          ctx={ctx}
          path={`${base}/soft/penalty`}
          label={`Cost of each unit that ${id} is missed by`}
          value={own(own(holder, "soft"), "penalty")}
          blank="must hold"
          rows={rows}
          undo={`set the cost of missing ${id}`}
          edits={(now, typed, to) => penaltyEdits(now, `/constraints/${to.constraints}`, typed)}
        />
      </span>
      {names.length === 0 && own(holder, "when") === undefined ? null : (
        <span className="plan-word">
          <span aria-hidden="true">Holds</span>
          <Choice
            ctx={ctx}
            label={`When ${id} holds`}
            path={`${base}/when`}
            value={whenText(holder)}
            choices={[
              ["", "always"],
              ...names.flatMap((name): [string, string][] => [
                [`${name} is 1`, `only when ${name} is yes`],
                [`${name} is 0`, `only when ${name} is no`],
              ]),
            ]}
            rows={rows}
            undo={`set when ${id} holds`}
            edits={(now, chosen, to) => whenEdits(now, `/constraints/${to.constraints}`, chosen)}
          />
          <FieldIssues issues={at(`${base}/when`)} />
        </span>
      )}
      {filters.length === 0 && own(holder, "where") === undefined ? null : (
        <span className="plan-word">
          <span aria-hidden="true">For</span>
          <WhereChoice
            {...{ ctx, holder, filters, rows }}
            label={`What ${id} is for`}
            path={`${base}/where`}
            of={(to) => `/constraints/${to.constraints}`}
          />
        </span>
      )}
      <TermWords
        ctx={ctx}
        holder={holder}
        base={base}
        of={(to) => `/constraints/${to.constraints}`}
        rows={rows}
        owner={id}
      />
    </div>
  );
}

type Rows = { constraints?: number };

/** The choice of a filter, or none. */
function WhereChoice({
  ctx,
  holder,
  filters,
  rows,
  label,
  path,
  of,
}: {
  ctx: PlanContext;
  holder: unknown;
  filters: readonly string[];
  rows: Rows;
  label: string;
  path: string;
  /** The path of `holder` as it is when the change is sent. */
  of: (rows: Rows) => string;
}) {
  return (
    <>
      <Choice
        ctx={ctx}
        label={label}
        path={path}
        value={own(holder, "where") ?? ""}
        choices={[
          ["", "every combination"],
          ...filters.map((name): [string, string] => [name, `those of ${name}`]),
        ]}
        rows={rows}
        undo={`set ${label.slice(0, 1).toLowerCase()}${label.slice(1)}`}
        edits={(now, chosen, to) => wordEdits(now, of(to), "where", chosen)}
      />
      <FieldIssues issues={ctx.issues.filter((issue) => issue.path === path)} />
    </>
  );
}

/** The terms of the goal or a limit that can take a filter or read an earlier member. */
export function TermWords({
  ctx,
  holder,
  base,
  of,
  rows,
  owner,
}: {
  ctx: PlanContext;
  holder: unknown;
  base: string;
  of: (rows: Rows) => string;
  rows: Rows;
  owner: string;
}) {
  const shown = termsOf(holder).flatMap((term) => {
    const variable = variablesOf(ctx.model).find(({ item }) => item.id === term.variable)?.item;
    const over = setsOf(variable, "over");
    return over.length === 0 ? [] : [{ term, over }];
  });
  if (shown.length === 0) return null;
  return (
    <ul className="plan-terms" aria-label={`The terms of ${owner}`}>
      {shown.map(({ term, over }) => (
        <OneTerm
          key={term.index}
          {...{ ctx, holder, term, over, rows, owner }}
          path={`${base}/terms/${term.index}`}
          of={(to) => `${of(to)}/terms/${term.index}`}
        />
      ))}
    </ul>
  );
}

/** The lags that are offered: a year of months and the one after. */
const LAGS = [0, 1, 2, 3, 12, -1];

function OneTerm({
  ctx,
  holder,
  term,
  over,
  rows,
  owner,
  path,
  of,
}: {
  ctx: PlanContext;
  holder: unknown;
  term: PlanTerm;
  over: readonly string[];
  rows: Rows;
  owner: string;
  path: string;
  of: (rows: Rows) => string;
}) {
  const { model } = ctx;
  const list = own(holder, "terms");
  const item: unknown = Array.isArray(list) ? list[term.index] : undefined;
  const places = placesOfTerm(item, over);
  const name = `${term.variable} (term ${term.index + 1}) in ${owner}`;
  const bound = setsOf(holder, "for");
  const sets = (places ?? []).map(({ set }) => set);
  // A filter is offered where the term adds several up, and an earlier member where it reads one.
  const isSummed = sets.some((set) => !bound.includes(set));
  const filters = isSummed ? filtersFor(model, [...bound, ...sets]) : [];
  const isLagged = places?.some(({ lag }) => lag !== 0) === true;
  const factor = term.coefficient === undefined ? "" : `${amountText(model, term.coefficient)} × `;
  return (
    <li>
      <span className="mono">
        {factor}
        {String(term.variable)}
      </span>
      {filters.length === 0 && own(item, "where") === undefined ? null : (
        <span className="plan-word">
          <span aria-hidden="true">over</span>
          <WhereChoice
            {...{ ctx, filters, rows, path: `${path}/where`, of }}
            holder={item}
            label={`What is added of ${name}`}
          />
        </span>
      )}
      {places?.map(({ set, lag }, at) =>
        lag === 0 && !(bound.includes(set) && hasOrder(model, set)) ? null : (
          // biome-ignore lint/suspicious/noArrayIndexKey: a place has no other name
          <span key={at} className="plan-word">
            <span aria-hidden="true">of {set}</span>
            <Choice
              ctx={ctx}
              label={`Which of ${set} is read of ${name}`}
              path={`${path}/index/${at}`}
              value={String(lag)}
              choices={[...new Set([...LAGS, lag])].map((by): [string, string] => [
                String(by),
                lagText(by),
              ])}
              rows={rows}
              undo={`set which of ${set} is read in ${owner}`}
              edits={(now, chosen, to) => lagEdits(now, of(to), over, at, Number(chosen))}
            />
          </span>
        ),
      )}
      {isLagged ? (
        <span className="plan-word">
          <span aria-hidden="true">and where there is none</span>
          <Cell
            ctx={ctx}
            path={`${path}/outside`}
            label={`What is read of ${name} where there is none`}
            value={own(item, "outside")}
            blank="0"
            rows={rows}
            undo={`set what is read outside in ${owner}`}
            edits={(now, typed, to) => outsideEdits(now, of(to), typed)}
          />
        </span>
      ) : null}
    </li>
  );
}
