/**
 * What a lesson's runs answer (spec 4 "Learn and Build modes", Run it and Before and after; issue
 * 598): the template's key measure, in its words, and how far apart two runs have it.
 */
import type { Summary, SummaryBody, Template } from "../api/types";
import { firstSentence } from "../canvas/ModelAbout";
import { own } from "../canvas/own";
import { noiseAmong, planNumber } from "../results/display";
import { unitsOf } from "../results/measureUnits";
import { headline } from "../results/report";
import { dependsOnStep, scenariosOf } from "../results/summary";

/** Where the value goes in the words of a key measure (`ithax.templates.package` `BLANK`). */
const BLANK = "…";

type Estimate = ReturnType<typeof scenariosOf>[number]["metrics"][number][1];

/** The measure of a simulation, as its run has it. */
function estimateOf(summary: Summary, metric: string): Estimate | null {
  if (dependsOnStep(summary)) return null;
  const found = scenariosOf(summary)[0]?.metrics.find(([name]) => name === metric);
  return found === undefined || found[1].mean === null ? null : found[1];
}

/** The goal of a plan, or the decision that `metric` names. */
function plannedOf(summary: Summary, metric: string): number | null {
  const id = metric.replace(/^variables\./, "");
  const value =
    metric === "objective" ? own(summary, "objective") : own(own(summary, "variables"), id);
  return typeof value === "number" ? value : null;
}

/** The run's answer as a sentence: the key measure in the template's words, or the headline. */
export function answerOf({ key_measure }: Template, { summary, findings }: SummaryBody): string {
  const { metric = "", words = "" } = key_measure ?? {};
  const estimate = estimateOf(summary, metric);
  if (estimate !== null) return words.replace(BLANK, unitsOf(summary).mean(metric, estimate));
  const planned = plannedOf(summary, metric);
  if (planned !== null) return words.replace(BLANK, planNumber(planned));
  return firstSentence(headline(findings, summary))[0];
}

/** How much more the key measure is after than before ("-4.22 min"), or `null` where a run has
 * no value of it. */
export function changeText(
  { key_measure }: Template,
  before: SummaryBody,
  after: SummaryBody,
): string | null {
  const metric = key_measure?.metric ?? "";
  const [was, is] = [estimateOf(before.summary, metric), estimateOf(after.summary, metric)];
  if (was !== null && is !== null) {
    const mean = (is.mean ?? 0) - (was.mean ?? 0);
    return unitsOf(before.summary).difference(metric, { ...was, half_width: null, mean });
  }
  const [first, last] = [plannedOf(before.summary, metric), plannedOf(after.summary, metric)];
  if (first === null || last === null) return null;
  const text = planNumber(last - first, noiseAmong([first, last]));
  const [, currency = ""] = /(\p{Sc})…/u.exec(key_measure?.words ?? "") ?? [];
  const sign = text.startsWith("-") ? "-" : last - first > 0 ? "+" : "";
  return `${sign}${currency}${text.replace(/^-/, "")}`;
}
