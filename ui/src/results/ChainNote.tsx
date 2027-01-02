/** What the results of a chain say of its models (spec 3 "Results"; issues 1027 and 1159). */
import { useState } from "react";
import type { ChainInput, ChainMember, Summary } from "../api/types";
import { counted } from "../components/counts";
import { planNumber, quantity, unitWords } from "./display";

/** How many values passed on are listed before "Show all". */
const MOST_LISTED = 12;

/** A value as a link passed it: a time or a rate as a run gives it, else a number as a plan's. */
function givenText({ value, unit }: ChainInput): string {
  if (unit === "s" || unit === "1/s") return quantity(value, unit);
  const isPlain = unit === null || unit === "1";
  if (isPlain) return planNumber(value);
  const words = unitWords(unit);
  return `${planNumber(value)} ${value === 1 ? words.replace(/s$/, "") : words}`;
}

/** Where a value came from: a decision of a plan, its goal, or a metric of a run. */
function From({ metric, variable }: ChainInput) {
  const name = <span className="mono">{variable ?? metric}</span>;
  if (variable !== null) return <>the decision {name}</>;
  return metric === "objective" ? "the goal's value" : <>the average of {name}</>;
}

/** Which model of a chain the results are of, what each model was given by another, and where
 * the others' results are. */
export function ChainNote({ models, summary }: { models: ChainMember[]; summary: Summary }) {
  const [isAll, setIsAll] = useState(false);
  const last = models.at(-1);
  const name = typeof summary.model === "string" ? summary.model : last?.id;
  const given = models.flatMap(({ id, inputs }) => (inputs ?? []).map((input) => ({ id, input })));
  return (
    <div className="notice">
      <div>
        <p>
          These are the results of {name} (<span className="mono">{last?.id}</span>), the last model
          of the chain <span className="mono">{models.map(({ id }) => id).join(" → ")}</span>. "See
          the runs" lists the run of each of its models, with its own results.
        </p>
        {given.length > 0 ? (
          <ul aria-label="What the models passed on">
            {(isAll ? given : given.slice(0, MOST_LISTED)).map(({ id, input }) => (
              <li key={`${id} ${input.parameter}`}>
                In <span className="mono">{id}</span>,{" "}
                <span className="mono">{input.parameter}</span> is {givenText(input)}:{" "}
                <From {...input} /> of <span className="mono">{input.member}</span>.
              </li>
            ))}
          </ul>
        ) : null}
        {given.length > MOST_LISTED ? (
          <button
            type="button"
            className="link"
            aria-expanded={isAll}
            onClick={() => setIsAll(!isAll)}
          >
            {isAll ? "Show fewer" : `Show all ${counted(given.length)} values passed on`}
          </button>
        ) : null}
      </div>
    </div>
  );
}
