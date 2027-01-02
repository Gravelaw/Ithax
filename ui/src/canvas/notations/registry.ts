/**
 * The notations: how the interface shows a model of each domain (spec 3 "Canvas behaviour",
 * Notations; issue 580; `docs/design/canvas-redesign.md`).
 *
 * This is the one place that names a domain. Every screen asks `notationOf` for what it needs
 * to know, and none compares `model.domain` with a name (`domainNames.test.ts`). A domain
 * that is not listed gets the fallback, which reads the service's description of it
 * (`learnDomains`; issue 604), so an engine installed later is never shown as another domain's
 * model.
 */

import type { Component, DomainDescription } from "../../api/types";
import { own, record } from "../own";
import { titleOf } from "./fleet/titles";

/** The part of the Canvas that draws the model; `CanvasScreen.tsx` has one screen for each. */
export type CanvasKind = "blocks" | "stock-flow" | "agents" | "plan" | "fleet" | "outline";

export interface Notation {
  /** The model's `domain`, whose component types the palette offers. */
  domain: string;
  /** The domain in words, as in "Ithax cannot draw chain models yet". */
  words: string;
  canvas: CanvasKind;
  /** The title that its screen gives a setting of a component, where that is not its own name. */
  titleOf?: (type: unknown, setting: string) => string | undefined;
  /** How "New empty project" offers it; a domain without this is not offered. */
  offer?: { label: string; hint: string };
  /** What to add first to a model with no components, where the service does not warn of one
   * (its W204 is for a process alone). */
  first?: string;
  /** What an entry of each top-level key is called; a key without a name is called by itself. */
  nouns: Readonly<Record<string, string>>;
  /** Why a model has no experiments, for the Experiment screen; `null` when it has them. */
  noExperiments: string | null;
  /** Whether a run goes by a fixed `time_step` (spec 5 "Stepped domains"): its experiments
   *  hold one, and no `search`. */
  stepped: boolean;
  /** Whether an experiment may hold a `search` (spec 2). */
  searches: boolean;
  /** Which of `objectives` and `constraints`, on what a run measures, the model may hold. */
  goals: readonly string[];
  /** Whether a run may be sent to a target: a chain takes none. */
  hasTarget: boolean;
  /** Whether the model holds a `time_unit`, the unit of time in its expressions (spec 5). */
  hasTimeUnit: boolean;
  /** Whether `model.<measure>` names a measure of the whole model, not of a block `model`. */
  wholeModelMeasures: boolean;
  /** The measures over time that a component adds to what the model is about, for the chart that
   * opens its results, each with the state of the component it counts, or `null` where it is the
   * component's own value (issue 595). */
  states?: (component: Component) => { measure: string; state: string | null }[];
}

const GOALS = ["objectives", "constraints"] as const;

const shared = {
  noExperiments: null,
  stepped: false,
  searches: false,
  goals: [],
  hasTarget: true,
  hasTimeUnit: false,
  wholeModelMeasures: false,
} as const;

/** The nouns of a model made of components. */
const COMPONENT_NOUNS = nouns({
  components: "block",
  connections: "connection",
  parameters: "parameter",
  experiments: "experiment",
  objectives: "objective",
  constraints: "constraint",
});

/** The same, where a component is no block. */
const ITEM_NOUNS = nouns({ ...COMPONENT_NOUNS, components: "item" });

/** Every domain the interface knows by name, in the order "New empty project" offers them. */
export const NOTATIONS: readonly Notation[] = [
  {
    ...shared,
    domain: "process",
    words: "process",
    canvas: "blocks",
    offer: { label: "Process (flows and queues)", hint: "Items move through steps." },
    nouns: COMPONENT_NOUNS,
    searches: true,
    goals: GOALS,
    wholeModelMeasures: true,
  },
  {
    ...shared,
    domain: "optimization",
    words: "optimization",
    canvas: "plan",
    offer: {
      label: "Plan (decisions and limits)",
      hint: "Choose the best values within limits.",
    },
    nouns: nouns({
      variables: "decision",
      constraints: "limit",
      objective: "the goal",
      sets: "set",
      tables: "table",
    }),
    noExperiments:
      "A plan has no experiments: it is solved once, so it has no run length, repeat runs or " +
      "scenarios. Its goal and limits are set on the Model screen.",
  },
  {
    ...shared,
    domain: "system_dynamics",
    words: "system dynamics",
    canvas: "stock-flow",
    offer: { label: "Stocks and flows", hint: "Amounts fill and drain over time." },
    first: "stock",
    stepped: true,
    goals: GOALS,
    hasTimeUnit: true,
    nouns: ITEM_NOUNS,
    states: ({ id, type }) => (type === "stock" ? [{ measure: `${id}.value`, state: null }] : []),
  },
  {
    ...shared,
    domain: "agent",
    words: "agent",
    canvas: "agents",
    offer: { label: "Agents (people and states)", hint: "People change from state to state." },
    first: "population",
    stepped: true,
    goals: GOALS,
    nouns: ITEM_NOUNS,
    states: ({ id, type, params }) => {
      const states = type === "population" ? own(params, "states") : null;
      if (!Array.isArray(states)) return [];
      return states.flatMap((state) =>
        typeof state === "string" ? [{ measure: `${id}.${state}`, state }] : [],
      );
    },
  },
  {
    ...shared,
    domain: "routing",
    words: "routing",
    canvas: "fleet",
    titleOf,
    offer: { label: "Deliveries (vehicles and stops)", hint: "Which vehicle visits which stops." },
    nouns: nouns({ components: "item", parameters: "parameter" }),
    noExperiments:
      "A routing model has no experiments: it is solved once, so it has no run length, repeat " +
      "runs or scenarios.",
  },
  {
    ...shared,
    domain: "chain",
    words: "chain",
    canvas: "outline",
    hasTarget: false,
    nouns: nouns({ models: "model", links: "link" }),
    noExperiments:
      "A chain has no experiments of its own: each of its models names the one it runs, and a " +
      "plan, which is solved once, needs none.",
  },
];

/** The domains whose run has one replication (`Domain.deterministic` in `ithax.model.domain`,
 * held equal by `tests/runs/test_search_run_counts.py`; spec 5): `replications` is not
 * allowed in them. */
export const DETERMINISTIC_DOMAINS: readonly string[] = ["system_dynamics"];

/** Whether every run of a model of this domain gives the same numbers. */
export function isDeterministic(domain: unknown): boolean {
  const name = notationOf(domain).domain;
  return DETERMINISTIC_DOMAINS.includes(name) || howItRuns(name)?.deterministic === true;
}

/** The domains, as the service describes them. */
let described: Readonly<Record<string, DomainDescription>> = record();

/** Keeps what `GET /v1/schema` says of the domains that an installed engine runs. */
export function learnDomains(domains: Record<string, DomainDescription> | undefined): void {
  described = Object.assign(record<DomainDescription>(), domains);
}

function hasNotation(name: string): boolean {
  return NOTATIONS.some(({ domain }) => domain === name);
}

/** Whether a screen for a model of `domain` waits for the service's description of it. */
export function isUnfamiliar(domain: unknown): boolean {
  return typeof domain === "string" && !hasNotation(domain) && !Object.hasOwn(described, domain);
}

/** The engine that runs a model of `domain` that names none; `undefined` when not known. */
export function defaultEngine(domain: unknown): string | undefined {
  return own<DomainDescription>(described, String(domain ?? "process"))?.engine;
}

/** The domains a new empty project may have: those with a notation, then the others. */
export function offeredDomains(): { domain: string; label: string; hint: string }[] {
  const known = NOTATIONS.flatMap(({ domain, offer }) => (offer ? [{ domain, ...offer }] : []));
  const added = Object.values(described).filter(({ name }) => !hasNotation(name));
  const others = added.map(({ name, words }) => ({
    domain: name,
    label: words.charAt(0).toUpperCase() + words.slice(1),
    hint: "From an installed extension. The Canvas lists its parts and cannot change them yet.",
  }));
  return [...known, ...others];
}

/** How the experiments of a domain without a notation run: `null` when it has none, and
 * `undefined` before the service has said. */
function howItRuns(domain: string): DomainDescription["experiment_kind"] | undefined {
  return own<DomainDescription>(described, domain)?.experiment_kind;
}

/** A domain without a notation: read-only, and as the service describes it once that is read. */
function fallback(domain: string): Notation {
  const other = own<DomainDescription>(described, domain);
  const runs = howItRuns(domain);
  return {
    ...shared,
    domain,
    words: other?.words ?? domain.replaceAll("_", " "),
    canvas: "outline",
    nouns: COMPONENT_NOUNS,
    noExperiments:
      runs === null
        ? "A model of this kind has no experiments: it is solved once, as it is written."
        : null,
    stepped: runs?.stepped ?? false,
    searches: runs?.search ?? false,
    goals: runs ? GOALS.filter((key) => other?.keys.includes(key)) : [],
    hasTimeUnit: other?.keys.includes("time_unit") ?? false,
    wholeModelMeasures: (other?.model_measures.length ?? 0) > 0,
  };
}

/** The notation of a model's `domain`; a model without one is a `process` model (spec 1). */
export function notationOf(domain: unknown): Notation {
  // A file edited by hand can hold any value here (issue 751).
  const name = domain === undefined ? "process" : typeof domain === "string" ? domain : "unknown";
  return NOTATIONS.find((notation) => notation.domain === name) ?? fallback(name);
}

/** Whether the Canvas draws the model, so that Home lists its template (issue 537). */
export function isDrawn(domain: unknown): boolean {
  return notationOf(domain).canvas !== "outline";
}

/** What the notation calls an entry of the model's top-level `key`. */
export function nounOf(domain: unknown, key: string): string {
  return own<string>(notationOf(domain).nouns, key) ?? key;
}

function nouns(words: Record<string, string>): Readonly<Record<string, string>> {
  return Object.assign(record<string>(), words);
}
