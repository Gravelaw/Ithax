/**
 * The Results screen's content as the PDF export holds it (spec 3 "Run monitor, Results
 * and Settings": the headline, the findings, the key numbers and the run kind's tables,
 * with the footer on every page). `exportPdf.ts` puts the first page's tables and the charts
 * between them, and the inputs after.
 */

import type { Finding, Issue, Summary } from "../api/types";
import { own } from "../canvas/own";
import { plural } from "../components/counts";
import { wordsOf } from "../issues/issueWords";
import { becauseOf, comparison } from "./comparison";
import {
  figures,
  isDetail,
  isShown,
  meanText,
  metricWords,
  planNumber,
  rangeText,
  roomText,
  STATE,
  UNDEFINED,
  usedText,
  valueText,
} from "./display";
import { emptyText, frontCell, frontName, shownTradeOff, unprovenText } from "./front";
import { unitsOf } from "./measureUnits";
import { goalOf, planHeading } from "./Plan";
import type { Block } from "./pdf";
import { verdict } from "./sideBySide";
import { spreadOf } from "./spread";
import { stationRows } from "./stationShares";
import {
  answerOf,
  dependsOnStep,
  differencesOf,
  keyNumbersOf,
  kindOf,
  noiseOf,
  type PlanLimit,
  partialText,
  replacedText,
  scenariosOf,
  searchesOf,
  solutionOf,
  warningsOf,
} from "./summary";
import { worthSentences, worthText } from "./worth";

/** The rules' names in plain words (spec 4 "Findings in plain language"). */
export const RULE_NAMES: Readonly<Record<string, string>> = {
  bottleneck: "Bottleneck",
  unstable: "Cannot keep up",
  lost_items: "Lost items",
  below_zero: "Below zero",
  unfinished: "Not finished at the end",
  idle_capacity: "Idle capacity",
  pool_use: "Pool use",
  not_enough_runs: "Not enough runs",
  optimization_result: "Optimization result",
  sketch_preview: "Sketch preview",
  answer: "The answer",
  busiest: "Busiest",
  no_answer: "No answer yet",
};

/** How the report says whether a limit is used up. */
const USED: Readonly<Record<string, string>> = {
  Yes: "fully used",
  No: "not fully used",
  "Did not apply": "did not apply",
};

/** "missed by 5 at a cost of 15, ", for a limit that is missed (issue 1158). */
function missedText({ missed }: PlanLimit): string {
  if (missed === undefined || missed.by === 0) return "";
  return `missed by ${planNumber(missed.by)} at a cost of ${planNumber(missed.cost ?? 0)}, `;
}

/** A finding's rule in plain words; an unknown rule as the service named it. */
export function ruleName(rule: string): string {
  return Object.hasOwn(RULE_NAMES, rule) ? (RULE_NAMES[rule] ?? rule) : rule;
}

/** The headline of a run in which nothing could be measured. */
export const NO_ANSWER = "This run measured nothing that has a value.";

/** What to watch out for, which is never the answer (issue 595). */
const CAVEATS: readonly string[] = ["sketch_preview", "not_enough_runs"];

/** The findings that say why the answer is what it is; the first of its option follows it. */
const REASONS: readonly string[] = [
  ...["unstable", "lost_items", "below_zero", "unfinished"],
  ...["bottleneck", "pool_use", "busiest"],
];

/** The headline of a model that is solved once, whose answer its domain lays out. */
export const SOLVED = "The model is solved, and the results of this run hold its answer.";

/** The headline of a run whose numbers change with its step (W212; issue 1017). */
export const STEP_TOO_LONG =
  "The numbers depend on the length of the step, so this run gives no answer yet. The warning above says what to change.";

/** What stands in place of the findings of such a run, which read the same numbers. */
export const NO_FINDINGS_YET = "None are made from numbers that depend on the length of the step.";

/** The measures the side panel names first, by the end of their name. */
export const KEY_MEASURES = [".wait.mean", ".cycle_time.mean", ".throughput", ".queue_length.mean"];

/** The measure a model is about, with its value in the run's first option: the one that its
 * `answer` states, else the first of the headline's measures it has, else its first; `null` for a plan, whose goal is the headline, and
 * for a run whose numbers depend on its step. */
export function keyMeasure(
  summary: Summary,
  findings: readonly Finding[] = [],
): { name: string; text: string } | null {
  if (dependsOnStep(summary)) return null;
  const metrics = scenariosOf(summary)[0]?.metrics ?? [];
  const answer = findings.find(({ rule }) => rule === "answer")?.evidence ?? {};
  const [name, estimate] =
    metrics.find(([each]) => each in answer) ??
    KEY_MEASURES.map((end) => metrics.find(([each]) => each.endsWith(end))).find(
      (found) => found !== undefined,
    ) ??
    metrics[0] ??
    [];
  if (name === undefined || estimate === undefined) return null;
  return { name, text: unitsOf(summary).mean(name, estimate) };
}

/**
 * The headline (canvas-interactions.md "Results say why"; issues 94, 595). With two options or
 * more it is what the change does (`comparison`); with one option the first finding that is no
 * caveat, which is what the run answers, and the reason that another gives. A run whose numbers
 * depend on its step gets no other verdict (W212).
 */
export function headline(findings: readonly Finding[], summary?: Summary): string {
  return leading(findings, summary).text;
}

/** The headline, and the findings that it says in full. */
function leading(
  findings: readonly Finding[],
  summary?: Summary,
): { text: string; said: readonly Finding[] } {
  if (summary !== undefined && dependsOnStep(summary)) return { text: STEP_TOO_LONG, said: [] };
  // A search whose best setting leaves a queue that keeps growing has no answer to compare.
  const grows = findings.filter(({ evidence }) => Array.isArray(evidence.cannot_keep_up));
  if (grows.length > 0) {
    const isOne = findings.filter(({ rule }) => rule === "optimization_result").length === 1;
    const text = grows
      .map((each) => (isOne ? each.text : `In option ${each.scenario}: ${each.text}`))
      .join(" ");
    return { text, said: grows };
  }
  const compared = summary === undefined ? null : comparison(summary, findings);
  if (compared !== null) {
    const cause = findings.find((finding) => compared.includes(becauseOf(finding)));
    return { text: compared, said: cause === undefined ? [] : [cause] };
  }
  const first = findings.find(({ rule }) => !CAVEATS.includes(rule));
  if (first === undefined) {
    const isSolved = summary !== undefined && kindOf(summary) === "answer";
    return { text: isSolved ? SOLVED : NO_ANSWER, said: [] };
  }
  if (first.rule !== "answer") {
    const plan = planSentences(first);
    return plan === null ? { text: first.text, said: [first] } : { text: plan[0], said: [] };
  }
  const reason = findings.find(
    (finding) =>
      REASONS.includes(finding.rule) &&
      finding.scenario === first.scenario &&
      !explainsNothing(finding),
  );
  if (reason === undefined) return { text: first.text, said: [first] };
  return { text: `${first.text} ${reason.text}`, said: [first, reason] };
}

/** The findings to watch out for; none are made from numbers that depend on the step. */
export function caveatsOf(summary: Summary, findings: readonly Finding[]): Finding[] {
  if (dependsOnStep(summary)) return [];
  return findings.filter(({ rule }) => CAVEATS.includes(rule));
}

/** The findings that Findings lists: neither a caveat nor in the headline (issue 595). */
export function furtherFindings(summary: Summary, findings: readonly Finding[]): Finding[] {
  if (dependsOnStep(summary)) return [];
  const { said } = leading(findings, summary);
  return findings.filter((each) => !CAVEATS.includes(each.rule) && !said.includes(each));
}

/** What stands under Findings where there is none to list. */
export function noFindings(summary: Summary, findings: readonly Finding[]): string {
  if (dependsOnStep(summary)) return NO_FINDINGS_YET;
  return leading(findings, summary).said.length > 0 ? "None besides the answer above." : "None.";
}

/** A pool that is hardly used (`pool_use` tells of both ends), and items left inside that
 * the service does not warn of. */
function explainsNothing({ rule, severity, component, evidence }: Finding): boolean {
  if (rule === "unfinished") return severity !== "warning";
  return rule === "pool_use" && `${component}.idle` in evidence;
}

/**
 * A mathematical optimization's finding (spec 4 `optimization_result`): its first sentence, the
 * goal's value and the status, and the sentences after it; `null` for another finding, or one
 * sentence (issue 693). A search's finding names its scenario.
 */
function planSentences({ rule, scenario, text }: Finding): [string, string] | null {
  if (rule !== "optimization_result" || scenario !== null) return null;
  const end = text.indexOf(". ");
  return end < 0 ? null : [text.slice(0, end + 1), text.slice(end + 2)];
}

/** A finding as Findings lists it: a plan's without the sentence that is the headline, which
 * it is where no `answer` leads. */
export function findingText(finding: Finding, findings: readonly Finding[] = []): string {
  const isHeadline = !findings.some(({ rule }) => rule === "answer");
  return (isHeadline ? planSentences(finding)?.[1] : undefined) ?? finding.text;
}

const H1 = 18;
const H2 = 14;
const BODY = 11;

export function reportBlocks(
  summary: Summary,
  findings: readonly Finding[],
  issues: readonly Issue[],
  /** What follows the findings, before the numbers. */
  between: readonly Block[] = [],
): Block[] {
  const blocks: Block[] = [];
  const heading = (text: string) =>
    blocks.push({ text, size: H2, bold: true, before: 12, keep: true });
  const line = (text: string, before = 2) => blocks.push({ text, size: BODY, before });
  const model = typeof summary.model === "string" ? summary.model : "";
  blocks.push({
    text: `Results${model === "" ? "" : `: ${model}`}`,
    size: H1,
    bold: true,
    most: 3,
  });
  for (const warning of warningsOf(summary)) {
    const { text, hint } = wordsOf(warning, null);
    line(`Warning: ${text}${hint === undefined ? "" : ` ${hint}`} (${warning.code})`, 6);
  }
  blocks.push({ text: headline(findings, summary), size: H2, bold: true, before: 10 });

  const stopped = partialText(summary);
  if (stopped !== null) line(stopped, 4);

  const options = scenariosOf(summary).length > 1;
  const list = (shown: readonly Finding[]) => {
    for (const finding of shown) {
      const option = options && finding.scenario !== null ? ` (option ${finding.scenario})` : "";
      line(`${ruleName(finding.rule)}${option}: ${findingText(finding, findings)}`, 4);
    }
  };
  const caveats = caveatsOf(summary, findings);
  if (caveats.length > 0 || issues.length > 0) heading("What to watch out for");
  list(caveats);
  for (const issue of issues) line(`${wordsOf(issue, null).text} (${issue.code})`, 4);
  heading("Findings");
  const further = furtherFindings(summary, findings);
  if (further.length === 0) line(noFindings(summary, findings));
  list(further);
  blocks.push(...between);

  const kind = kindOf(summary);
  if (kind === "answer") {
    heading("The answer");
    line(`Status: ${solutionOf(summary).status}`);
    for (const [name, value] of answerOf(summary, Number.POSITIVE_INFINITY)) {
      line(`${name}: ${value}`);
    }
    return blocks;
  }
  if (kind === "optimization") {
    const solution = solutionOf(summary);
    const noise = noiseOf(solution);
    const tradeOff = shownTradeOff(summary);
    const ofMany = tradeOff !== null ? " for the main goal" : "";
    heading(`${planHeading(solution.status)}${ofMany}`);
    line(`Status: ${solution.status}`);
    const goal = goalOf(findings);
    if (solution.objective !== null) {
      const reached = planNumber(solution.objective, noise.goal);
      line(`Goal: ${goal === null ? "" : `${goal}, `}${reached}`);
    }
    const used = solution.variables.filter(([, value]) => Math.abs(value) > noise.decisions);
    for (const [name, value] of used) line(`${name}: ${planNumber(value)}`);
    const zero = solution.variables.length - used.length;
    if (zero > 0) line(`${plural(zero, "decision")} at 0`);
    heading("Limits");
    for (const limit of solution.limits) {
      const slack = roomText(limit);
      line(
        `${limit.name}: ${USED[usedText(limit)]}, slack ${slack}, ${missedText(limit)}` +
          `goal change per unit more, at best ${worthText(limit, noise.duals)}`,
      );
    }
    for (const text of worthSentences(solution.limits, noise.duals)) line(text);
    if (tradeOff !== null) {
      heading("Trade-off");
      if (tradeOff.points.length === 0) line(emptyText(tradeOff));
      tradeOff.points.forEach((point, index) => {
        const values = point.values.map(
          (_, column) => `${frontName(tradeOff, column)} ${frontCell(tradeOff, point, column)}`,
        );
        const mark = point.proven ? "" : " (not proven the best)";
        line(`Plan ${index + 1}: ${values.join(", ")}${mark}`);
      });
      const unproven = unprovenText(tradeOff);
      if (unproven !== null) line(unproven);
    }
    return blocks;
  }

  for (const { scenario, search } of searchesOf(summary)) {
    const front = search.front;
    if (front !== null) {
      heading(scenario === null ? "Trade-off" : `Trade-off in option ${scenario}`);
      if (front.basis !== null) line(front.basis);
      for (const point of front.points) {
        const setting = point.variables
          .map(([name, value]) => `${name} ${figures(value, 4)}`)
          .join(", ");
        const values = point.values.map(
          (_, column) => `${frontName(front, column)} ${frontCell(front, point, column)}`,
        );
        line(`${setting}: ${values.join(", ")}`);
      }
    }
    heading(scenario === null ? "All trials" : `All trials in option ${scenario}`);
    if (search.selection !== null) line(`Selection: ${search.selection}`);
    for (const trial of search.trials) {
      const values = search.variables
        .map((name) => {
          const value = own<number>(trial.set, name);
          return `${name} ${value === undefined ? "-" : figures(value, 4)}`;
        })
        .join(", ");
      const objective = trial.objective;
      const average =
        objective === null
          ? UNDEFINED
          : `${meanText(search.metric, objective.mean, objective.unit, objective.half_width, search.like, search.rate)} ${rangeText(search.metric, objective.half_width, objective.unit, search.like ?? objective.mean, search.rate)}`;
      line(
        `${trial.index}${trial.best ? " (best)" : ""}: ${values}; ${metricWords(search.metric)} ${average}; ` +
          `${trial.feasible ? "meets every limit" : "breaks a limit"}; ` +
          `${trial.confirmed ? "checked with all repeat runs" : "not checked"}`,
      );
    }
  }

  const replaced = replacedText(summary);
  if (replaced !== null) line(replaced);
  const units = unitsOf(summary);
  for (const scenario of scenariosOf(summary)) {
    heading(`Key numbers: ${scenario.id}`);
    for (const [name, words, estimate] of keyNumbersOf(scenario)) {
      line(
        `${words}: ${units.mean(name, estimate)}, ` +
          (estimate.half_width === null ? "" : `likely range ${units.range(name, estimate)}, `) +
          plural(estimate.n, "repeat run"),
      );
    }
  }
  const spreads = spreadOf(scenariosOf(summary), units);
  if (spreads.rows.length > 0) heading("Waits and times in the system");
  for (const { what, scenario, cells } of spreads.rows) {
    const spread = spreads.columns.map(({ title }, at) => `${title.toLowerCase()} ${cells[at]}`);
    line(`${what}${options ? ` (option ${scenario})` : ""}: ${spread.join(", ")}`);
  }
  const stations = stationRows(scenariosOf(summary));
  if (stations.rows.length > 0) heading("How stations spend their time");
  for (const { station, scenario, shares } of stations.rows) {
    const spent = stations.states.flatMap(({ key, title }) => {
      const share = shares[key];
      if (share === undefined || share === null || !isShown(share)) return [];
      return [`${title.toLowerCase()} ${valueText(`${station}.${STATE}${key}`, share, "1")}`];
    });
    line(`${station}${options ? ` (option ${scenario})` : ""}: ${spent.join(", ")}`);
  }
  for (const difference of differencesOf(summary)) {
    heading(`${difference.scenario} against ${difference.against}`);
    for (const { name, estimate, separated } of difference.metrics) {
      if (isDetail(name)) continue;
      const range = estimate.half_width === null ? "" : ` ${units.differenceRange(name, estimate)}`;
      line(
        `${metricWords(name)}: ${units.difference(name, estimate)}${range}, ` +
          verdict(estimate, separated),
      );
    }
  }
  return blocks;
}
