/**
 * The Results screen's content as the PDF export holds it (spec 3 "Run monitor, Results
 * and Settings": the headline, the findings, the key numbers and the run kind's tables,
 * with the footer on every page). Charts are left out: the PDF is text, and each chart's
 * numbers are in a table here or on the screen.
 */

import type { Finding, Issue, Summary } from "../api/types";
import { own } from "../canvas/own";
import { counted, plural } from "../components/counts";
import {
  figures,
  meanText,
  metricPhrase,
  metricWords,
  NO_DUAL,
  planNumber,
  rangeText,
  roomText,
  UNDEFINED,
} from "./display";
import { frontCell, frontName, unprovenText } from "./front";
import type { Block } from "./pdf";
import {
  bestSettingOf,
  differencesOf,
  kindOf,
  noiseOf,
  partialText,
  sameScenarioSet,
  sameSet,
  scenariosOf,
  searchesOf,
  solutionOf,
  tradeOffOf,
} from "./summary";

/** The rules' names in plain words (spec 4 "Findings in plain language"). */
export const RULE_NAMES: Readonly<Record<string, string>> = {
  bottleneck: "Bottleneck",
  unstable: "Cannot keep up",
  below_zero: "Below zero",
  idle_capacity: "Idle capacity",
  pool_use: "Pool use",
  not_enough_runs: "Not enough runs",
  optimization_result: "Optimization result",
  sketch_preview: "Sketch preview",
};

/** A finding's rule in plain words; an unknown rule as the service named it. */
export function ruleName(rule: string): string {
  return Object.hasOwn(RULE_NAMES, rule) ? (RULE_NAMES[rule] ?? rule) : rule;
}

/** The headline: the first finding, in the rules' order; or that none fired. */
export const NO_FINDING = "No finding rule fired at the thresholds in Settings.";

/** The measures a comparison headline names first, by the end of their name. */
const HEADLINE_MEASURES = [".wait.mean", ".cycle_time.mean", ".throughput", ".queue_length.mean"];

/** The measure a model is about, with its value in the run's first option: the first of the
 * headline's measures it has, else its first; `null` for a plan, whose goal is the headline. */
export function keyMeasure(summary: Summary): { name: string; text: string } | null {
  const metrics = scenariosOf(summary)[0]?.metrics ?? [];
  const [name, estimate] =
    HEADLINE_MEASURES.map((end) => metrics.find(([each]) => each.endsWith(end))).find(
      (found) => found !== undefined,
    ) ??
    metrics[0] ??
    [];
  if (name === undefined || estimate === undefined) return null;
  return { name, text: meanText(name, estimate.mean, estimate.unit, estimate.half_width) };
}

/** The findings that name a cause (spec 4 "Finding rules"). */
const CAUSES = ["bottleneck", "idle_capacity", "pool_use"];

/**
 * The headline (canvas-interactions.md "Results say why"; #94). With two options or more
 * it names the change between the first pair the summary compares, on the measure it tells
 * apart first (a wait, then a time in the system, a throughput, a queue, else the first
 * told apart), and the cause a finding of the earlier option points to: "Option faster
 * cuts the average wait at weld from 15.7 min to 10.7 min, because weld is the
 * bottleneck: …". With no cause it gives the change only; when nothing is told apart it
 * says so. With one option it is the first finding, or that none fired.
 */
export function headline(findings: readonly Finding[], summary?: Summary): string {
  const compared = summary === undefined ? null : comparison(summary, findings);
  const [first] = findings;
  return compared ?? (first === undefined ? NO_FINDING : (planSentences(first)?.[0] ?? first.text));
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

/** A finding as Findings lists it: a plan's without the sentence that is the headline. */
export function findingText(finding: Finding): string {
  return planSentences(finding)?.[1] ?? finding.text;
}

function comparison(summary: Summary, findings: readonly Finding[]): string | null {
  const [pair] = differencesOf(summary);
  if (pair === undefined) return null;
  const apart = pair.metrics.filter((item) => item.separated && item.estimate.mean !== 0);
  const chosen =
    HEADLINE_MEASURES.map((end) => apart.find((item) => item.name.endsWith(end))).find(
      (item) => item !== undefined,
    ) ?? apart[0];
  if (chosen === undefined || chosen.estimate.mean === null) {
    // Searches that picked the same setting are not told apart by more repeat runs
    // (issue 420).
    const best = bestSettingOf(summary, pair.scenario);
    const other = bestSettingOf(summary, pair.against);
    if (
      best !== null &&
      other !== null &&
      Object.keys(best).length > 0 &&
      sameSet(best, other) &&
      sameScenarioSet(summary, pair.scenario, pair.against)
    ) {
      const setting = Object.entries(best)
        .map(([name, value]) => `${name} ${figures(value, 4)}`)
        .join(", ");
      return `The searches in option ${pair.scenario} and option ${pair.against} picked the same setting, ${setting}, so the two cannot be told apart on any measure.`;
    }
    return `Option ${pair.scenario} and option ${pair.against} cannot be told apart yet on any measure; more repeat runs would tell.`;
  }
  // Each option's own mean, as its key numbers show it; the paired difference only says
  // whether they are told apart and which way (review of pull request 199: with a
  // replication undefined on one side, the baseline plus the difference is not the option's
  // mean).
  const meanOf = (id: string) =>
    scenariosOf(summary)
      .find((scenario) => scenario.id === id)
      ?.metrics.find(([name]) => name === chosen.name)?.[1];
  const before = meanOf(pair.against);
  const later = meanOf(pair.scenario);
  const after = later?.mean;
  if (before === undefined || before.mean === null || after === undefined || after === null) {
    return null;
  }
  const name = chosen.name;
  const change =
    `Option ${pair.scenario} ${chosen.estimate.mean < 0 ? "cuts" : "raises"} ` +
    `${metricPhrase(name)} from ${meanText(name, before.mean, before.unit, before.half_width)} to ` +
    `${meanText(name, after, before.unit, later?.half_width ?? null, before.mean)}`;
  const cause = findings.find(
    (finding) => finding.scenario === pair.against && CAUSES.includes(finding.rule),
  );
  if (cause === undefined) return `${change}.`;
  const text = cause.text.replace(/\.$/, "");
  return `${change}, because ${text.charAt(0).toLowerCase()}${text.slice(1)}.`;
}

const H1 = 18;
const H2 = 14;
const BODY = 11;

export function reportBlocks(
  summary: Summary,
  findings: readonly Finding[],
  issues: readonly Issue[],
): Block[] {
  const blocks: Block[] = [];
  const heading = (text: string) => blocks.push({ text, size: H2, bold: true, before: 12 });
  const line = (text: string, before = 2) => blocks.push({ text, size: BODY, before });
  const model = typeof summary.model === "string" ? summary.model : "";
  blocks.push({ text: `Results${model === "" ? "" : `: ${model}`}`, size: H1, bold: true });
  blocks.push({ text: headline(findings, summary), size: H2, bold: true, before: 10 });

  const stopped = partialText(summary);
  if (stopped !== null) line(stopped, 4);

  heading("Findings");
  if (findings.length === 0) line("None.");
  const options = scenariosOf(summary).length > 1;
  for (const finding of findings) {
    const option = options && finding.scenario !== null ? ` (option ${finding.scenario})` : "";
    line(`${ruleName(finding.rule)}${option}: ${findingText(finding)}`, 4);
  }
  for (const issue of issues) line(`${issue.code} ${issue.message}`, 4);

  const kind = kindOf(summary);
  if (kind === "optimization") {
    const solution = solutionOf(summary);
    const noise = noiseOf(solution);
    heading("Best plan");
    line(`Status: ${solution.status}`);
    line(
      `Goal: ${solution.objective === null ? UNDEFINED : planNumber(solution.objective, noise.goal)}`,
    );
    const used = solution.variables.filter(([, value]) => Math.abs(value) > noise.decisions);
    for (const [name, value] of used) line(`${name}: ${planNumber(value)}`);
    const zero = solution.variables.length - used.length;
    if (zero > 0) line(`${plural(zero, "decision")} at 0`);
    heading("Limits");
    for (const limit of solution.limits) {
      const slack = roomText(limit);
      const dual = limit.dual === null ? NO_DUAL : planNumber(limit.dual, noise.duals);
      line(
        `${limit.name}: ${limit.tight ? "fully used" : "not fully used"}, slack ${slack}, ` +
          `goal change per unit more, at best ${dual}`,
      );
    }
    const tradeOff = tradeOffOf(summary);
    if (tradeOff !== null) {
      heading("Trade-off");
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
          : `${meanText(search.metric, objective.mean, objective.unit, objective.half_width)} ${rangeText(search.metric, objective.half_width, objective.unit, objective.mean)}`;
      line(
        `${trial.index}${trial.best ? " (best)" : ""}: ${values}; ${metricWords(search.metric)} ${average}; ` +
          `${trial.feasible ? "meets every limit" : "breaks a limit"}; ` +
          `${trial.confirmed ? "checked with all repeat runs" : "not checked"}`,
      );
    }
  }

  for (const scenario of scenariosOf(summary)) {
    heading(`Key numbers: ${scenario.id}`);
    for (const [name, estimate] of scenario.metrics) {
      line(
        `${metricWords(name)}: ${meanText(name, estimate.mean, estimate.unit, estimate.half_width)}, likely range ` +
          `${rangeText(name, estimate.half_width, estimate.unit, estimate.mean)}, ` +
          `${counted(estimate.n)} repeat runs`,
      );
    }
  }
  for (const difference of differencesOf(summary)) {
    heading(`${difference.scenario} against ${difference.against}`);
    for (const { name, estimate, separated } of difference.metrics) {
      line(
        `${metricWords(name)}: ${meanText(name, estimate.mean, estimate.unit, estimate.half_width)} ` +
          `${rangeText(name, estimate.half_width, estimate.unit, estimate.mean)}, ` +
          `${separated ? "told apart" : "cannot be told apart yet"}`,
      );
    }
  }
  return blocks;
}
