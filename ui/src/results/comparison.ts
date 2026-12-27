/**
 * The headline of a run that compares options (canvas-interactions.md "Results say why"; issues 94
 * and 1023): what the change does to the whole comes first, a station's wait after it.
 */

import { asWritten } from "../api/optionNames";
import type { Estimate, Finding, Summary } from "../api/types";
import { figures, isDetail, metricPhrase } from "./display";
import { type Units, unitsOf } from "./measureUnits";
import {
  bestSettingOf,
  type Difference,
  differencesOf,
  sameScenarioSet,
  sameSet,
  scenariosOf,
} from "./summary";

type Item = Difference["metrics"][number];

/** The findings that name a cause (spec 4 "Finding rules"). */
const CAUSES = ["bottleneck", "idle_capacity", "pool_use"];
/** The measures of the whole: the time in the system, and what is finished. */
const TIME = [".cycle_time.mean"];
const FINISHED = [".throughput"];
const STATION = [".wait.mean", ".queue_length.mean"];
/** Shares of time, which say how busy a station is and not whether anything is gained. */
const SHARES = [".utilization", ".availability", ".scheduled_fraction"];
const LOSSES = [".discarded", ".reneged"];
/** The share of what is finished from which more or fewer finished, or more lost, counts. */
const NOTABLE = 0.01;

const endsWith = (name: string, ends: readonly string[]) => ends.some((end) => name.endsWith(end));

const firstOf = (items: readonly Item[], ends: readonly string[]) =>
  ends
    .map((end) => items.find(({ name }) => name.endsWith(end)))
    .find((item) => item !== undefined);

/** Each option's estimates by metric. */
function estimatesOf(summary: Summary, id: string): Map<string, Estimate> {
  return new Map(scenariosOf(summary).find((scenario) => scenario.id === id)?.metrics);
}

/** What an option's estimates that end in one of `ends` add up to. */
const total = (estimates: Map<string, Estimate>, ends: readonly string[]) =>
  [...estimates]
    .filter(([name]) => endsWith(name, ends))
    .reduce((sum, [, { mean }]) => sum + (mean ?? 0), 0);

/** The one of `apart` that ends in one of `ends` and moved furthest, up (1) or down (-1). */
const furthest = (apart: readonly Item[], ends: readonly string[], way: 1 | -1) =>
  apart
    .filter(({ name, estimate }) => endsWith(name, ends) && way * (estimate.mean ?? 0) > 0)
    .sort((one, other) => way * ((other.estimate.mean ?? 0) - (one.estimate.mean ?? 0)))[0];

/** What the change does to all the items finished and lost, over every exit and every place of
 * loss together, from 1% of what the earlier option finishes. */
function flow(apart: readonly Item[], before: Map<string, Estimate>, after: Map<string, Estimate>) {
  const finished = total(before, FINISHED);
  const gained = total(after, FINISHED) - finished;
  const lost = total(after, LOSSES) - total(before, LOSSES);
  const large = (change: number) => change > 0 && change >= NOTABLE * finished;
  // What is told apart must show the change too, or a tiny one at another exit would stand for it.
  const known = (ends: readonly string[]) =>
    apart
      .filter(({ name }) => endsWith(name, ends))
      .reduce((sum, { estimate }) => sum + (estimate.mean ?? 0), 0);
  const [passed, wasted] = [known(FINISHED), known(LOSSES)];
  const rises = furthest(apart, FINISHED, 1);
  const falls = furthest(apart, FINISHED, -1);
  const moved = [rises, falls].every(
    (item) => item !== undefined && large(Math.abs(item.estimate.mean ?? 0)),
  );
  // A large change at an exit that is not told apart.
  const told = new Set(apart.map(({ name }) => name));
  const unsure = [...before].some(
    ([name, { mean }]) =>
      endsWith(name, FINISHED) &&
      !told.has(name) &&
      large(Math.abs((after.get(name)?.mean ?? 0) - (mean ?? 0))),
  );
  return {
    /** The largest fall in items finished, or else rise in items lost, that a gain elsewhere
     * would hide. */
    harm:
      (large(-gained) && large(-passed) ? falls : undefined) ??
      (large(lost) && large(wasted) ? furthest(apart, LOSSES, 1) : undefined),
    more: large(gained) && large(passed) ? rises : undefined,
    /** Whether the items finished are known to differ by too little to count. */
    little: !large(Math.abs(gained)) && !unsure,
    /** As many finished, at other exits: neither a gain nor a loss that can be told. */
    elsewhere: moved && !large(Math.abs(gained)) ? rises : undefined,
  };
}

/** A measure as it stands after "cuts" or "raises". */
function objectOf(name: string): string {
  const [component, measure] = name.split(".");
  if (measure === "reneged") return `the items that gave up waiting at ${component}`;
  if (measure === "discarded") return `the items turned away at ${component}`;
  return metricPhrase(name);
}

/** What one measure does: "Option faster cuts the average wait at weld from 15.7 min to 10.7
 * min"; `null` when an option's own mean is not defined. */
function changeText(
  subject: string,
  { name, estimate }: Item,
  before: Estimate | undefined,
  after: Estimate | undefined,
  units: Units,
): string | null {
  // Each option's own mean, as its key numbers show it; the paired difference only says
  // whether they are told apart and which way (review of pull request 199: with a
  // replication undefined on one side, the baseline plus the difference is not the option's
  // mean).
  if (before === undefined || before.mean === null) return null;
  if (after === undefined || after.mean === null) return null;
  return (
    `${subject} ${(estimate.mean ?? 0) < 0 ? "cuts" : "raises"} ` +
    `${objectOf(name)} from ${units.mean(name, before)} to ` +
    `${units.mean(name, after)}`
  );
}

/** Why nothing is told apart: the options are the same, or more repeat runs would tell. */
function alike(summary: Summary, { scenario, against, metrics }: Difference): string {
  // Searches that picked the same setting are not told apart by more repeat runs (issue 420).
  const best = bestSettingOf(summary, scenario);
  const other = bestSettingOf(summary, against);
  if (
    best !== null &&
    other !== null &&
    Object.keys(best).length > 0 &&
    sameSet(best, other) &&
    sameScenarioSet(summary, scenario, against)
  ) {
    const setting = Object.entries(best)
      .map(([name, value]) => `${name} ${figures(value, 4)}`)
      .join(", ");
    return `The searches in option ${asWritten(scenario)} and option ${asWritten(against)} picked the same setting, ${setting}, so the two cannot be told apart on any measure.`;
  }
  const pair = `Option ${scenario} and option ${against}`;
  const compared = metrics.filter(({ estimate }) => estimate.mean !== null && estimate.n > 0);
  if (metrics.length > 0 && compared.length === 0) {
    return `${pair} cannot be compared: no measure has a value in the same repeat run of both.`;
  }
  // Every repeat run gave the same: more of them would hardly tell (issue 887).
  if (compared.length > 0 && compared.every(({ estimate }) => same(estimate))) {
    return `${pair} gave the same numbers in every repeat run, so what was changed made no difference in these runs.`;
  }
  return `${pair} cannot be told apart yet on any measure; more repeat runs would tell.`;
}

/** A difference of 0 in every repeat run (`half_width` is `null` for one). */
function same({ mean, half_width }: Estimate): boolean {
  return mean === 0 && (half_width ?? 0) === 0;
}

/** The cause a finding of the earlier option gives for the change at its own station. */
function causeText(findings: readonly Finding[], against: string, name: string): string {
  const cause = findings.find(
    ({ scenario, rule, component }) =>
      scenario === against &&
      CAUSES.includes(rule) &&
      component !== null &&
      name.startsWith(`${component}.`),
  );
  return cause === undefined ? "." : becauseOf(cause);
}

/** How a comparison ends with the finding that gives its cause. */
export function becauseOf({ text }: Finding): string {
  const said = text.replace(/\.$/, "");
  return `, because ${said.charAt(0).toLowerCase()}${said.slice(1)}.`;
}

/** What to say of the whole when neither the time in the system nor the items finished lead. */
function wholeText(
  option: string,
  main: readonly Item[],
  apart: readonly Item[],
  little: boolean,
): string {
  if (main.every(({ estimate }) => same(estimate))) {
    return `${option} gains nothing overall: the time in the system and the items finished are the same.`;
  }
  const some = main.some((item) => apart.includes(item));
  if (some && !little) return `${option} shows no gain overall that can be told yet.`;
  return some
    ? `${option} changes little overall: the items finished differ by less than 1%.`
    : `${option} shows no gain overall yet: the time in the system and the items finished cannot be told apart.`;
}

/**
 * The change between the first pair of options the summary compares, or `null` for a run of
 * one. In order: fewer items finished or more lost; the time in the system, with more items
 * finished beside it; the items finished; else, after what is known of the whole, a station's
 * wait or queue. A share of time alone never leads, nor does a difference too small to be seen
 * in the numbers shown.
 */
export function comparison(summary: Summary, findings: readonly Finding[]): string | null {
  const [pair] = differencesOf(summary);
  if (pair === undefined) return null;
  const separate = pair.metrics.filter(
    ({ name, separated, estimate }) =>
      separated && !isDetail(name) && estimate.mean !== null && estimate.mean !== 0,
  );
  if (separate.length === 0) return alike(summary, pair);
  const before = estimatesOf(summary, pair.against);
  const after = estimatesOf(summary, pair.scenario);
  const units = unitsOf(summary);
  const option = `Option ${pair.scenario}`;
  const apart = separate.filter(({ name }) =>
    shows(before.get(name), after.get(name), name, units),
  );
  if (apart.length === 0) {
    return `${option} and option ${pair.against} differ by too little to matter: the numbers shown are the same.`;
  }
  const said = (item: Item, subject = option) => {
    const text = changeText(subject, item, before.get(item.name), after.get(item.name), units);
    return text === null ? null : `${text}${causeText(findings, pair.against, item.name)}`;
  };
  const { harm, more, little, elsewhere } = flow(apart, before, after);
  const time = firstOf(apart, TIME);
  const first = harm ?? time;
  if (first !== undefined) {
    const lead = said(first);
    const also = more === undefined ? null : said(more, "It also");
    return lead === null || also === null ? lead : `${lead} ${also}`;
  }
  if (more !== undefined) return said(more);
  if (elsewhere !== undefined) {
    return `${option} finishes as many items overall, at other exits. ${said(elsewhere, "It")}`;
  }
  const main = pair.metrics.filter(({ name }) => endsWith(name, [...TIME, ...FINISHED]));
  const other =
    firstOf(apart, STATION) ??
    apart.find(({ name }) => !endsWith(name, [...SHARES, ...LOSSES, ...FINISHED]));
  const overall = wholeText(option, main, separate, little);
  if (other === undefined) {
    return main.length > 0
      ? overall
      : `${option} changes only how busy the stations are: no other measure can be told apart.`;
  }
  if (main.length === 0) return said(other);
  const detail = said(other, "It");
  return detail === null ? overall : `${overall} ${detail}`;
}

/** Whether a measure's two averages read differently as the headline writes them. */
function shows(
  before: Estimate | undefined,
  after: Estimate | undefined,
  name: string,
  units: Units,
): boolean {
  if (typeof before?.mean !== "number" || typeof after?.mean !== "number") return true;
  return units.mean(name, before) !== units.mean(name, after);
}
