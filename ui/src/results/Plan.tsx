/**
 * An optimization's plan on Results (spec 3 "Run monitor, Results and Settings"; issue 693): the
 * goal's value and status, a chart of the largest decisions, and the decisions and the limits
 * each in a table that is read a page at a time.
 */

import { type ReactNode, type RefObject, useMemo, useRef, useState } from "react";
import type { Finding, Summary } from "../api/types";
import { own } from "../canvas/own";
import { Chart } from "../charts/Chart";
import { rowsHeight } from "../charts/names";
import { useRowLight } from "../charts/RowLight";
import { LoadedWhenShown, partOf } from "../components/LoadedWhenShown";
import { decisionsOption, drawnDecisions, leftOutText } from "./charts";
import { planNumber, roomText, UNDEFINED, usedText } from "./display";
import { frontCell, frontName, pointName, shownTradeOff } from "./front";
import { NoPlanReasons } from "./NoPlanReasons";
import { type PagedColumn, PagedTable } from "./PagedTable";
import {
  answerOf,
  type FrontPoint,
  type NoPlan,
  noiseOf,
  noPlanOf,
  type PlanLimit,
  type PlanScenario,
  planScenariosOf,
  type Solution,
  solutionOf,
  type TradeOff,
} from "./summary";
import { Front } from "./TradeOffFront";
import { rangeText, worthOfMore, worthSentences, worthText } from "./worth";

const SCENARIOS = partOf(() => import("./ScenarioPlans").then((module) => module.ScenarioPlans));

interface Decision {
  name: string;
  value: number;
}

const decisionColumns = (noise: number): PagedColumn<Decision>[] => [
  { heading: "Value", value: ({ value }) => value, text: ({ value }) => planNumber(value, noise) },
];

const limitColumns = (noise: number): PagedColumn<PlanLimit>[] => [
  {
    heading: "Fully used?",
    value: ({ tight, applies }) => (applies === false ? -1 : tight ? 1 : 0),
    text: usedText,
  },
  { heading: "Room left", value: ({ slack }) => slack, text: roomText },
  {
    heading: "Goal change per unit more, at best",
    value: worthOfMore,
    text: (limit) => worthText(limit, noise),
  },
];

/** The range of each limit, in a run that told it (issue 1157). */
const RANGE: PagedColumn<PlanLimit> = {
  heading: "Holds while the limit is",
  value: ({ worth }) => worth?.to ?? worth?.from ?? null,
  text: rangeText,
};

/** By how much each limit that may be missed is, and its cost in the goal (issue 1158). */
const MISSED: PagedColumn<PlanLimit>[] = [
  {
    heading: "Missed by",
    value: ({ missed }) => missed?.by ?? null,
    text: ({ missed }) => (missed === undefined ? "must hold" : planNumber(missed.by)),
  },
  {
    heading: "Cost of that",
    value: ({ missed }) => missed?.cost ?? null,
    text: ({ missed }) => (missed === undefined ? "" : planNumber(missed.cost ?? 0)),
  },
];

/** What a limit's figure promises: a bound, not a gain (issue 1018). */
export const AT_BEST =
  "At best: when another limit then holds the plan back, a gain can be smaller, or nothing, and a cost can be larger.";

/** The plan's heading, which claims no more than the headline does: a solve that stopped at its
 * limit found a plan, not proven the best, and one without a solution found none (issue 799). */
export function planHeading(status: string): string {
  if (status === "optimal") return "The best plan";
  if (status === "feasible") return "The plan found";
  return status === "infeasible" || status === "unbounded" ? "There is no plan" : "The plan";
}

/** Why a run has no plan, and what to change. */
const NO_PLAN: Readonly<Record<string, string>> = {
  infeasible: "The limits rule each other out: no values keep them all. Loosen one of them.",
  unbounded:
    "Nothing stops the goal from getting better without end. Add the limit or the bound that is missing.",
};

const HOLLOW = "A decision's own bounds leave it no whole number. Widen them, for: ";

/** What the plan is the best at, as the findings tell it (issue 593): "the most 45 chairs + 80
 * tables"; `null` for a run from before it was told. */
export function goalOf(findings: readonly Finding[]): string | null {
  const goal = findings.find(({ rule }) => rule === "optimization_result")?.evidence.goal;
  return typeof goal === "string" ? goal : null;
}

/** The answer of a model solved once that is no plan (issue 604). */
export function Answer({ summary }: { summary: Summary }) {
  const rows = [...answerOf(summary), ["Status", solutionOf(summary).status] as const];
  return (
    <>
      <h2 className="heading">The answer</h2>
      <dl className="outline-facts">
        {rows.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}

/** A point of the front as the solution that its plan is; its solve gives no duals. */
function solutionAt({ proven, values, variables, limits }: FrontPoint): Solution {
  const status = proven ? "optimal" : "feasible";
  return { status, objective: values[0] ?? null, variables, limits: limits ?? [] };
}

/** An optimization's plan, and with several goals the trade-off that others are picked from
 * (issue 1026). */
export function Plans({
  summary,
  goal,
  onModel,
}: {
  summary: Summary;
  goal: string | null;
  onModel: () => void;
}) {
  const tradeOff = useMemo(() => shownTradeOff(summary), [summary]);
  const [chosen, setChosen] = useState<number | null>(null);
  const point = chosen === null ? undefined : tradeOff?.points[chosen];
  const solution = useMemo(
    () => (point === undefined ? solutionOf(summary) : solutionAt(point)),
    [summary, point],
  );
  const reasons = useMemo(() => noPlanOf(summary), [summary]);
  const scenarios = useMemo(() => planScenariosOf(summary), [summary]);
  const written = useMemo(() => solutionOf(summary), [summary]);
  const [shown, setShown] = useState<number | null>(null);
  const scenario = shown === null ? undefined : scenarios[shown];
  // It stays as the plan changes, so the keyboard's place is kept when the button back goes.
  const title = useRef<HTMLHeadingElement>(null);
  const options =
    scenarios.length === 0 ? null : (
      <LoadedWhenShown
        part={SCENARIOS}
        props={{ written, scenarios, choice: { shown, onShow: setShown } }}
      >
        <p role="status">Opening the scenarios…</p>
      </LoadedWhenShown>
    );
  if (scenario !== undefined) {
    return (
      <>
        {options}
        <ScenarioPlan {...{ scenario, title, onModel }} />
      </>
    );
  }
  if (tradeOff === null) {
    return (
      <>
        {options}
        <Plan heading={planHeading(solution.status)} solution={solution}>
          <PlanGoal solution={solution} goal={goal} reasons={reasons} onModel={onModel} />
        </Plan>
      </>
    );
  }
  const main = `${planHeading(solution.status)} for the main goal`;
  return (
    <>
      {options}
      <Front tradeOff={tradeOff} choice={{ chosen, onChoose: setChosen }} />
      {chosen === null || point === undefined ? (
        <Plan title={title} heading={main} solution={solution}>
          <PlanGoal
            isOneOfMany
            solution={solution}
            goal={goal}
            reasons={reasons}
            onModel={onModel}
          />
        </Plan>
      ) : (
        <Plan
          title={title}
          heading={`${pointName(tradeOff, chosen)} of the trade-off`}
          hasDuals={false}
          solution={solution}
        >
          <p>{pointText(tradeOff, point)}</p>
          <div className="button-row">
            <button
              type="button"
              className="secondary"
              onClick={() => {
                title.current?.focus();
                setChosen(null);
              }}
            >
              Show the best plan for the main goal
            </button>
          </div>
        </Plan>
      )}
    </>
  );
}

/** The plan of one scenario, in full. Its goal has other numbers than the model as written, so
 * it is not told in words. */
function ScenarioPlan({
  scenario: { id, solution, problem, reasons },
  title,
  onModel,
}: {
  scenario: PlanScenario;
  title: RefObject<HTMLHeadingElement | null>;
  onModel: () => void;
}) {
  const heading = `${planHeading(solution.status)} in scenario ${id}`;
  return (
    <Plan title={title} heading={heading} solution={solution}>
      {problem === null ? (
        <PlanGoal solution={solution} goal={null} reasons={reasons} onModel={onModel} />
      ) : (
        <p>No plan was found. {problem}</p>
      )}
    </Plan>
  );
}

function pointText(tradeOff: TradeOff, point: FrontPoint): string {
  const values = tradeOff.objectives.map(
    (_, column) => `${frontName(tradeOff, column)} ${frontCell(tradeOff, point, column)}`,
  );
  const kept = point.limits === null ? " This run did not keep the limits of each plan." : "";
  return `It reaches ${values.join(", ")}.${point.proven ? "" : " It is not proven the best."}${kept}`;
}

/** What the plan reaches, or why there is none. */
function PlanGoal({
  solution,
  goal,
  reasons,
  isOneOfMany = false,
  onModel,
}: {
  solution: Solution;
  goal: string | null;
  /** Why there is none, as far as the run found it. */
  reasons: NoPlan | null;
  /** Whether the plan is one of a trade-off, so that the goal is not its only one. */
  isOneOfMany?: boolean;
  onModel: () => void;
}) {
  const noise = noiseOf(solution);
  const why = own<string>(NO_PLAN, solution.status);
  const hollow = reasons?.hollow ?? [];
  return (
    <>
      {why === undefined ? null : (
        <>
          <p>{hollow.length > 0 ? `${HOLLOW}${hollow.join(", ")}.` : why}</p>
          {reasons === null ? null : <NoPlanReasons reasons={reasons} />}
          <div className="button-row">
            <button type="button" className="secondary" onClick={onModel}>
              Go to the model
            </button>
          </div>
        </>
      )}
      <p>
        {why === undefined ? (
          <>
            {goal === null
              ? "Goal:"
              : `The ${isOneOfMany ? "main goal" : "goal"} is ${goal}. This plan reaches`}{" "}
            {solution.objective === null ? UNDEFINED : planNumber(solution.objective, noise.goal)}.{" "}
          </>
        ) : null}
        Status: <span className="mono">{solution.status}</span>.
      </p>
    </>
  );
}

function Plan({
  title,
  heading,
  solution,
  hasDuals = true,
  children,
}: {
  title?: RefObject<HTMLHeadingElement | null>;
  heading: string;
  solution: Solution;
  /** Whether its solve tells what a limit is worth; those of a trade-off do not. */
  hasDuals?: boolean;
  children: ReactNode;
}) {
  const light = useRowLight();
  const decisions = useMemo(
    () => solution.variables.map(([name, value]): Decision => ({ name, value })),
    [solution],
  );
  const noise = useMemo(() => noiseOf(solution), [solution]);
  const decisionTable = useMemo(
    () => ({
      columns: decisionColumns(noise.decisions),
      atZero: ({ value }: Decision) => Math.abs(value) <= noise.decisions,
    }),
    [noise],
  );
  const columnsOfLimits = useMemo(
    () => [
      ...limitColumns(noise.duals).slice(0, hasDuals ? undefined : -1),
      ...(solution.limits.some(({ worth }) => worth !== undefined && worth.oneMore === null)
        ? [RANGE]
        : []),
      ...(solution.limits.some(({ missed }) => missed !== undefined) ? MISSED : []),
    ],
    [solution, noise, hasDuals],
  );
  const told = useMemo(() => worthSentences(solution.limits, noise.duals), [solution, noise]);
  const drawn = useMemo(() => drawnDecisions(solution), [solution]);
  const draw = useMemo(() => decisionsOption(solution, drawn), [solution, drawn]);
  const leftOut = leftOutText(drawn);
  return (
    <>
      <h2 className="heading" aria-live="polite" tabIndex={-1} ref={title}>
        {heading}
      </h2>
      {children}
      {drawn.rows.length > 1 ? (
        <figure className="result-chart">
          <figcaption className="subheading">Decisions</figcaption>
          <Chart
            draw={draw}
            label={`The value of ${leftOut === null ? "each decision" : "the decisions drawn"}. The table below gives the numbers.`}
            light={light}
            height={rowsHeight(drawn.rows.map((row) => decisions[row]?.name ?? ""))}
          />
          {leftOut === null ? null : <p className="chart-caption">{leftOut}</p>}
        </figure>
      ) : null}
      {decisions.length > 0 ? (
        <PagedTable
          caption="The value of each decision"
          noun="decision"
          rows={decisions}
          {...decisionTable}
          light={light}
        />
      ) : null}
      {solution.limits.length > 0 ? (
        <PagedTable
          caption="Limits: the fully used ones hold the result back"
          noun="limit"
          rows={solution.limits}
          columns={columnsOfLimits}
        />
      ) : null}
      {told.length > 0 ? (
        <ul className="limit-worths" aria-label="What the limits are worth">
          {told.map((text) => (
            <li key={text}>{text}</li>
          ))}
        </ul>
      ) : null}
      {solution.limits.some(
        ({ dual, worth }) => worth === undefined && dual !== null && dual !== 0,
      ) ? (
        <p className="chart-caption">{AT_BEST}</p>
      ) : null}
    </>
  );
}
