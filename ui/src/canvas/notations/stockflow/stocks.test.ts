/** A system dynamics model read as a stock-and-flow diagram (issue 585). */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import type { Component, Model } from "../../../api/types";
import { cloudId, SIZES, stockFlowOf, stockFlowPlaces } from "./stocks";

const ROOT = join(__dirname, "../../../../..");
const read = (...path: string[]): Model => JSON.parse(readFileSync(join(ROOT, ...path), "utf8"));

/** Every system dynamics model of the templates and the benchmarks, by its path. */
function fixtures(): [string, Model][] {
  return ["templates", "benchmarks", "examples"].flatMap((folder) =>
    readdirSync(join(ROOT, folder), { recursive: true, encoding: "utf8" })
      .filter((path) => path.endsWith("model.json"))
      .map((path): [string, Model] => [`${folder}/${path}`, read(folder, path)])
      .filter(([, model]) => model.domain === "system_dynamics"),
  );
}

const sd = (...parts: Component[]): Model => ({ domain: "system_dynamics", components: parts });
const stock = (id: string, initial: unknown = "0"): Component => ({
  id,
  type: "stock",
  params: { initial },
});

describe("stockFlowOf", () => {
  it("reads the drug infusion as three stocks, two pipes and the links of its rates", () => {
    const drawing = stockFlowOf(read("templates", "drug_infusion", "model.json"));
    expect(drawing.items.map((item) => `${item.shape} ${item.component.id}`)).toEqual([
      "stock bag",
      "stock body",
      "stock eliminated",
      "flow infusion",
      "flow elimination_flow",
    ]);
    expect(drawing.pipes).toEqual([
      { flow: "infusion", from: { kind: "stock", id: "bag" }, to: { kind: "stock", id: "body" } },
      {
        flow: "elimination_flow",
        from: { kind: "stock", id: "body" },
        to: { kind: "stock", id: "eliminated" },
      },
    ]);
    expect(drawing.links).toEqual([{ from: "body", to: "elimination_flow", starts: false }]);
    expect(drawing.parameters.get("infusion")).toEqual(["infusion_rate"]);
  });

  it("tells a cloud from an end that names no stock and from one that is not set", () => {
    const drawing = stockFlowOf(
      sd(stock("bag"), { id: "f", type: "flow", params: { from: null, to: "gone", rate: "1" } }, {
        id: "g",
        type: "flow",
        params: { from: "f" },
      } as Component),
    );
    expect(drawing.pipes).toEqual([
      {
        flow: "f",
        from: { kind: "cloud", id: cloudId("f", "from") },
        to: { kind: "broken", name: "gone" },
      },
      { flow: "g", from: { kind: "broken", name: "f" }, to: { kind: "broken", name: null } },
    ]);
  });

  it("links by whole names, once each, and says where one only starts a stock", () => {
    const drawing = stockFlowOf(
      sd(
        stock("pop"),
        stock("pop2", "pop + pop"),
        { id: "a", type: "auxiliary", params: { equation: "pop2 * time + $pop + missing + a" } },
        { id: "b", type: "auxiliary", params: { equation: "pop +" } },
      ),
    );
    expect(drawing.links).toEqual([
      { from: "pop", to: "pop2", starts: true },
      { from: "pop2", to: "a", starts: false },
    ]);
    expect(drawing.parameters.get("a")).toEqual(["pop"]);
  });

  it("lists a component of a type it has no shape for, and a second one with an id", () => {
    const drawing = stockFlowOf(
      sd(stock("a"), stock("a"), { id: "d", type: "delay_line", params: {} }),
    );
    expect(drawing.items).toHaveLength(1);
    expect(drawing.others.map((item) => item.id)).toEqual(["a", "d"]);
  });
});

describe("stockFlowPlaces", () => {
  const all = fixtures();

  it("finds the fixtures", () => {
    expect(all.map(([path]) => path)).toContain("benchmarks/spec_5/sir_system_dynamics/model.json");
    expect(all.map(([path]) => path)).toContain("templates/drug_infusion/model.json");
  });

  it.each(all)("lays %s out with no two items overlapping", (_path, model) => {
    const drawing = stockFlowOf(model);
    const places = stockFlowPlaces(drawing);
    const sizes = new Map(
      [...places.keys()].map((id) => [
        id,
        SIZES[drawing.items.find((item) => item.component.id === id)?.shape ?? "cloud"],
      ]),
    );
    const ids = [...places.keys()];
    expect(ids.length).toBeGreaterThanOrEqual(drawing.items.length);
    for (const [index, a] of ids.entries()) {
      for (const b of ids.slice(index + 1)) {
        const [p, q] = [places.get(a), places.get(b)];
        const [s, t] = [sizes.get(a), sizes.get(b)];
        if (!p || !q || !s || !t) throw new Error("not placed");
        const apart =
          p.x + s.width <= q.x ||
          q.x + t.width <= p.x ||
          p.y + s.height <= q.y ||
          q.y + t.height <= p.y;
        expect(apart, `${a} and ${b}`).toBe(true);
      }
    }
  });

  it("keeps the places the model holds, a cloud's in its flow's ui", () => {
    const places = stockFlowPlaces(
      stockFlowOf(
        sd({ ...stock("a"), ui: { x: 500, y: 300 } }, {
          id: "f",
          type: "flow",
          params: { from: null, to: "a", rate: "1" },
          ui: { x: 200, y: 300, from_at: { x: 8, y: 304 } },
        } as Component),
      ),
    );
    expect(Object.fromEntries(places)).toEqual({
      a: { x: 500, y: 300 },
      f: { x: 200, y: 300 },
      [cloudId("f", "from")]: { x: 8, y: 304 },
    });
  });
});
