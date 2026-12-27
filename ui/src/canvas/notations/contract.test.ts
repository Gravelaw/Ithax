/**
 * What every notation of the registry keeps (spec 3 "Canvas behaviour", Notations; issue 580).
 * A notation added to the registry is checked here without a change to this file.
 */
import { afterEach, describe, expect, it } from "vitest";
import type { ComponentType, DomainDescription, Model } from "../../api/types";
import { fieldsOf } from "../../experiment/experiment";
import componentTypes from "../../test/component-types.json";
import domainsFixture from "../../test/domains.json";
import { paletteGroups } from "../Palette";
import {
  defaultEngine,
  isDeterministic,
  isDrawn,
  isUnfamiliar,
  learnDomains,
  NOTATIONS,
  notationOf,
  nounOf,
  offeredDomains,
} from "./registry";

const TYPES = componentTypes as unknown as Record<string, ComponentType>;
const DOMAINS = [...new Set(Object.values(TYPES).map((type) => type.domain))];

describe.each(NOTATIONS.map((notation) => [notation.domain, notation] as const))(
  "the notation of %s",
  (domain, notation) => {
    it("is the one its domain gets", () => {
      expect(NOTATIONS.filter((other) => other.domain === domain)).toEqual([notation]);
      expect(notationOf(domain)).toBe(notation);
    });

    it("has words for the domain and for what a change is about", () => {
      expect(notation.words).toMatch(/^[a-z]+( [a-z]+)*$/);
      expect(Object.values(notation.nouns)).not.toHaveLength(0);
      for (const noun of Object.values(notation.nouns)) expect(noun).toMatch(/^[a-z ]+$/);
    });

    it("offers a new project only of a domain that is drawn", () => {
      if (notation.offer !== undefined) expect(isDrawn(domain)).toBe(true);
    });

    it("lists all the types of its domain in the palette, and no other domain's", () => {
      const options = { domain, filter: "", kind: "all", order: "name", counts: {} } as const;
      const listed = paletteGroups(TYPES, options).flatMap((group) => group.types);
      const own = Object.keys(TYPES).filter((type) => TYPES[type]?.domain === domain);
      expect([...listed].sort()).toEqual(own.sort());
    });
  },
);

describe("a domain and its notation", () => {
  it("knows by name every domain whose types the service gives", () => {
    expect(DOMAINS.length).toBeGreaterThan(1);
    for (const domain of DOMAINS) expect(NOTATIONS).toContain(notationOf(domain));
  });

  it("is process for a model without a domain (spec 1)", () => {
    expect(notationOf(undefined)).toBe(notationOf("process"));
  });

  it.each(["queueing_network", "constructor", "__proto__", ""])(
    "is the read-only outline for a domain the interface does not know: %j",
    (domain) => {
      expect(notationOf(domain)).toMatchObject({ domain, canvas: "outline" });
      expect(isDrawn(domain)).toBe(false);
      expect(isDeterministic(domain)).toBe(false);
    },
  );

  it("shows an unknown domain's name in words", () => {
    expect(notationOf("queueing_network").words).toBe("queueing network");
  });

  it.each<{ domain: unknown }>([
    { domain: null },
    { domain: 3 },
    { domain: { toString: "x" } },
    { domain: ["process"] },
  ])("does not fail on a domain that is not text: %j", ({ domain }) =>
    expect(notationOf(domain)).toMatchObject({ words: "unknown", canvas: "outline" }),
  );

  it("calls a key without a noun by its name", () => {
    expect(nounOf("optimization", "objective")).toBe("the goal");
    expect(nounOf("process", "meta")).toBe("meta");
    expect(nounOf("process", "constructor")).toBe("constructor");
  });
});

describe("what the service says of a domain", () => {
  const served = domainsFixture as unknown as Record<string, DomainDescription>;
  const tides: DomainDescription = {
    name: "tides",
    words: "tide table",
    engine: "moon",
    component_types: ["harbour"],
    experiment_kind: { new: {}, stepped: true, deterministic: true, search: false },
    keys: ["components", "experiments", "time_unit"],
    model_measures: [],
  };
  afterEach(() => learnDomains(undefined));

  it.each(Object.values(served))("agrees with the notation of $name", (domain) => {
    expect(notationOf(domain.name)).toMatchObject({
      words: domain.words,
      stepped: domain.experiment_kind?.stepped ?? false,
      searches: domain.experiment_kind?.search ?? false,
      // A plan's constraints are its limits, not limits on what a run measures.
      goals: ["objectives", "constraints"].filter(
        (key) => domain.experiment_kind !== null && domain.keys.includes(key),
      ),
      hasTimeUnit: domain.keys.includes("time_unit"),
      wholeModelMeasures: domain.model_measures.length > 0,
    });
    expect(notationOf(domain.name).noExperiments === null).toBe(domain.experiment_kind !== null);
    expect(isDeterministic(domain.name)).toBe(domain.experiment_kind?.deterministic ?? false);
  });

  it("is waited for only by a domain that it alone can describe", () => {
    expect(["tides", "process", undefined, 3].map(isUnfamiliar)).toEqual([
      true,
      false,
      false,
      false,
    ]);
    expect(defaultEngine("process")).toBeUndefined();
    learnDomains({ ...served, tides });
    expect(isUnfamiliar("tides")).toBe(false);
    expect(isUnfamiliar("constructor")).toBe(true);
    expect(["process", undefined, "tides", "constructor"].map(defaultEngine)).toEqual([
      ...["simpy", "simpy", "moon"],
      undefined,
    ]);
  });

  it("says what an experiment of an extension's domain holds", () => {
    const kind = { new: {}, stepped: false, deterministic: true, search: true };
    learnDomains({ tides: { ...tides, experiment_kind: kind } });
    const model = { domain: "tides" } as unknown as Model;
    expect(fieldsOf(model).map(({ key }) => key)).not.toContain("replications");
    expect(fieldsOf(model).map(({ key }) => key)).not.toContain("time_step");
    expect(notationOf("tides")).toMatchObject({ searches: true, goals: [] });
    const keys = [...tides.keys, "objectives", "constraints"];
    learnDomains({ tides: { ...tides, keys } });
    expect(notationOf("tides")).toMatchObject({
      searches: false,
      goals: ["objectives", "constraints"],
    });
  });

  it("is how a domain of an extension is shown", () => {
    learnDomains({ ...served, tides });
    expect(notationOf("tides")).toMatchObject({
      words: "tide table",
      canvas: "outline",
      stepped: true,
      hasTimeUnit: true,
      noExperiments: null,
    });
    expect(isDeterministic("tides")).toBe(true);
    expect(offeredDomains().map(({ domain }) => domain)).toEqual([
      ...["process", "optimization", "system_dynamics", "agent", "routing"],
      "tides",
    ]);
    expect(offeredDomains().at(-1)?.label).toBe("Tide table");
    learnDomains({ tides: { ...tides, experiment_kind: null } });
    expect(notationOf("tides").noExperiments).toContain("no experiments");
    learnDomains(served);
    expect(notationOf("tides")).toMatchObject({ words: "tides", stepped: false });
  });
});
