/** What is to fill in and what is wrong (spec 3 "To fill in"; issue 600, checks 1, 3, 4 and 5). */
import { describe, expect, it } from "vitest";
import type { ComponentType, Issue, Model } from "../api/types";
import { foundIn } from "../issues/issueWords";
import types from "../test/component-types.json";
import worded from "../test/worded-issues.json";
import {
  byLook,
  countsText,
  isToFillIn,
  isTried,
  listed,
  RunTried,
  TABLES,
  unsetText,
} from "./toFillIn";

const issue = (path: string, code = "E123"): Issue => ({
  code,
  severity: "error",
  component: null,
  path,
  message: `${code} at ${path}`,
  hint: "",
});

const block = (id: string, type: string, params: Record<string, unknown> = {}) => ({
  id,
  type,
  params,
});
const line = {
  domain: "process",
  components: [
    block("arrivals", "source", { interarrival: { dist: "exponential" } }),
    block("till", "server", { capacity: 0 }),
    block("split", "branch", { routes: ["a", "b"], rule: "probability", weights: { a: 1 } }),
    block("rota", "schedule", { shifts: [{}] }),
    block("depot", "depot", { distance_to: { north: "3 km" }, time_to: {} }),
  ],
} as unknown as Model;
const plan = (variables: unknown[], constraints: unknown[] = []) =>
  ({ domain: "optimization", variables, constraints }) as unknown as Model;

describe("what is to fill in", () => {
  it.each([
    ["a setting", "/components/1/params/service", "E122"],
    ["a part that a routing model lacks", "/components", "E550"],
    ["a key of an entry of a list", "/components/3/params/shifts/0/capacity", "E122"],
    ["a distribution's mean", "/components/0/params/interarrival/mean", "E160"],
  ])("is %s that the file does not hold", (_, path, code) => {
    expect(isToFillIn(issue(path, code), line)).toBe(true);
  });

  it.each([
    ["a value that is wrong", "/components/1/params/capacity", "E123"],
    ["a value that is there", "/components/1/params/capacity", "E122"],
    ["a route with no weight", "/components/2/params/weights/b", "E122"],
    ["a distribution's value out of range", "/components/0/params/interarrival/dist", "E160"],
    ["a way with no time", "/components/4/params/time_to/north", "E122"],
    ["a key of the model itself", "/experiments", "E100"],
  ])("is not %s", (_, path, code) => {
    expect(isToFillIn(issue(path, code), line)).toBe(false);
  });

  it("is a number of a table that a member lacks, and a set without members", () => {
    const model = {
      domain: "optimization",
      sets: { towns: ["a", "b"], none: [] },
      tables: {
        need: { over: ["towns"], values: { a: 1, mill: 2 } },
        way: { over: ["towns", "towns"], values: { a: { a: 1 }, b: 7 } },
      },
    } as unknown as Model;
    const asks = (path: string) => isToFillIn(issue(path, "E177"), model);
    expect(["/tables/need/values", "/tables/way/values/a", "/sets/none"].filter(asks)).toHaveLength(
      3,
    );
    // A key that is no member, a number where a level is due, and a table that is not there.
    expect(
      ["/tables/need/values/mill", "/tables/way/values/b", "/tables/gone/values"].filter(asks),
    ).toEqual([]);
    const unset = ["/tables/way/values/a", "/tables/way/values/b", "/tables/need/values"];
    expect(unsetText(unset.map((path) => issue(path, "E177")))).toBe("2 tables");
    expect(unsetText([issue("/sets/none", "E177")])).toBe("1 set");
  });

  it("reads a set once for all the numbers that its table lacks", () => {
    let reads = 0;
    const towns = Array.from({ length: 500 }, (_, at) => `t${at}`);
    const members = new Proxy(towns, {
      get(list, key, all) {
        if (key === Symbol.iterator) reads += 1;
        return Reflect.get(list, key, all);
      },
    });
    const model = {
      domain: "optimization",
      sets: { towns: members, goods: ["ore", "coal"] },
      tables: {
        way: {
          over: ["towns", "goods"],
          values: Object.fromEntries(towns.map((name) => [name, { ore: 1 }])),
        },
      },
    } as unknown as Model;
    const missing = towns.map((name) => issue(`/tables/way/values/${name}`, "E177"));
    expect(byLook(missing, model).unset).toHaveLength(500);
    expect(reads).toBe(1);
  });

  it("knows every setting with an entry for each route", () => {
    const keyed = Object.values(types as unknown as Record<string, ComponentType>).flatMap(
      ({ settings }) => settings.flatMap((one) => (one.keyed_by ? [one.name] : [])),
    );
    expect(keyed.length).toBeGreaterThan(0);
    // The ways between places of a routing model are tables too, keyed by the model's own items.
    expect(new Set([...keyed, "distance_to", "time_to"])).toEqual(TABLES);
  });

  it("tells the service's own issues apart", () => {
    const told = worded.cases.flatMap(({ issues }) => issues.filter(({ code }) => code === "E122"));
    expect(told.length).toBeGreaterThan(0);
    const rest = told.filter(({ path }) =>
      /(weights|matches|conditions|distance_to|time_to)\//.test(path),
    );
    // No model here holds anything, so all but an entry of a table are absent.
    const { unset, error } = byLook(told as Issue[], { components: [] } as unknown as Model);
    expect(error).toEqual(rest);
    expect(unset).toHaveLength(told.length - rest.length);
  });
});

describe("a plan", () => {
  const empty = issue("/variables", "E179");
  const limit = issue("/constraints/0/linear", "E179");
  const rows = [{ id: "c", linear: {} }];

  it("with no decisions lists nothing until Run is pressed", () => {
    const model = plan([], rows);
    expect(listed([empty, limit], model)).toEqual([]);
    const wrong = issue("/constraints/0/rhs");
    expect(listed([empty, wrong], model)).toEqual([wrong]);
    expect(listed(new RunTried().press([empty, limit], model), model)).toHaveLength(2);
  });

  it("with a decision lists a limit on nothing as to fill in", () => {
    const model = plan([{ id: "x" }], rows);
    expect(listed([limit], model)).toEqual([limit]);
    expect(isToFillIn(limit, model)).toBe(true);
    expect(unsetText([limit])).toBe("1 limit");
    expect(unsetText([empty, limit])).toBe("1 limit");
    expect(unsetText([empty])).toBe("1 decision");
    expect(unsetText([issue("/components", "E550")])).toBe("1 part");
  });

  it("does not list a lack of decisions once there is one, while that is checked", () => {
    foundIn(plan([]), [empty]);
    expect(listed([empty], plan([{ id: "x" }]))).toEqual([]);
  });
});

describe("after a press of Run", () => {
  const service = issue("/components/1/params/service", "E122");
  const mean = issue("/components/0/params/interarrival/mean", "E160");
  const wrong = issue("/components/1/params/capacity");

  it("stays with a block that is renamed", () => {
    const tried = new RunTried();
    tried.press([service], line);
    const renamed = structuredClone(line);
    Object.assign(renamed.components?.[1] ?? {}, { id: "counter" });
    expect(tried.mark([service], renamed).some(isTried)).toBe(true);
    expect(tried.mark([service], renamed).some(isTried)).toBe(true);
    // One added after the press, in the place of one that is deleted, is not it either.
    const added = { ...line, components: [...(line.components ?? []), block("b", "server")] };
    const at = (index: number) => issue(`/components/${index}/params/service`, "E122");
    tried.press([service], line);
    expect(tried.mark([service, at(5)], added as Model).map(isTried)).toEqual([true, false]);
    const gone = { ...line, components: [line.components?.[0], block("b", "server")] };
    tried.press([service], line);
    tried.mark([service, at(5)], added as Model);
    expect(tried.mark([service], gone as unknown as Model).some(isTried)).toBe(false);
    // Another block in the place of one that is still there is not it.
    const swapped = { ...line, components: [...(line.components ?? [])] } as Model;
    swapped.components?.splice(1, 0, block("new", "server") as never);
    tried.press([service], line);
    expect(tried.mark([service], swapped).some(isTried)).toBe(false);
  });

  it("shows what was to fill in as errors until it is filled in, and nothing newer", () => {
    const tried = new RunTried();
    expect(tried.mark([service], line).some(isTried)).toBe(false);
    expect(tried.press([service, wrong], line).map(isTried)).toEqual([true, false]);
    // The till moves up a place, and an arrival's mean is asked for after the press.
    const moved = { ...line, components: line.components?.slice(1) } as Model;
    const up = issue("/components/0/params/service", "E122");
    expect(tried.mark([up], moved).map(isTried)).toEqual([true]);
    expect(tried.mark([service, mean], line).map(isTried)).toEqual([true, false]);
    // Filled in, and emptied again: Run was not pressed since.
    expect(tried.mark([mean], line).some(isTried)).toBe(false);
    expect(tried.mark([service], line).some(isTried)).toBe(false);
  });
});

describe("the counts", () => {
  it("counts errors and warnings in words", () => {
    const warning = { ...issue("/x"), severity: "warning" as const };
    const unset = issue("/components/1/params/service", "E122");
    expect(countsText([unset, issue("/a"), warning], line)).toBe(
      "1 error, 1 to fill in, 1 warning",
    );
    expect(countsText([], null)).toBe("No problems");
    expect(countsText([issue("/a")], null)).toBe("1 error");
    expect(countsText([issue("/a"), issue("/b"), warning], null)).toBe("2 errors, 1 warning");
    expect(countsText([warning, warning], null)).toBe("2 warnings");
  });

  it("says that a list that was cut has at least the problems it shows (#702)", () => {
    const warning = { ...issue("/x"), severity: "warning" as const };
    const rest = (code: string, severity: "error" | "warning") => ({
      ...issue(""),
      code,
      severity,
    });
    expect(countsText([issue("/a"), rest("E199", "error")], null)).toBe("At least 2 errors");
    expect(countsText([warning, rest("E199", "error")], null)).toBe("At least 1 error, 1 warning");
    expect(countsText([warning, rest("W205", "warning")], null)).toBe("At least 2 warnings");
    expect(countsText([issue("/a"), rest("E100", "error")], null)).toBe("At least 2 errors");
    // Issue 748: thousands are separated.
    const many = Array.from({ length: 5872 }, () => issue("/a"));
    expect(countsText([...many, rest("E199", "error")], null)).toBe("At least 5,873 errors");
    // Two keys the file lacks are both at the whole file, and nothing is left out.
    expect(countsText([rest("E100", "error"), rest("E100", "error")], null)).toBe("2 errors");
    // What ends a cut list is no error beside what is only to fill in.
    const unset = issue("/components/1/params/service", "E122");
    expect(countsText([unset, rest("E199", "error")], line)).toBe("At least 1 to fill in");
  });
});
