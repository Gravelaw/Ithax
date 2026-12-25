/** A system dynamics model read as a stock-and-flow diagram (issue 585). */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import type { Component, Model } from "../../../api/types";
import { cloudId, END_NAMES, SIZES, stockFlowOf, stockFlowPlaces } from "./stocks";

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
    expect(drawing.uses.get("infusion")).toEqual(["infusion_rate"]);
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
    expect(drawing.uses.get("a")).toEqual(["pop"]);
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

  /** The pairs of items and clouds that overlap. */
  function overlapping(model: Model): [string, string][] {
    const drawing = stockFlowOf(model);
    const boxes = [...stockFlowPlaces(drawing)].map(([id, at]) => ({
      id,
      ...at,
      ...SIZES[drawing.items.find((item) => item.component.id === id)?.shape ?? "cloud"],
    }));
    expect(boxes.length).toBeGreaterThanOrEqual(drawing.items.length);
    return boxes.flatMap((a, index) =>
      boxes
        .slice(index + 1)
        .filter(
          (b) =>
            a.x < b.x + b.width &&
            b.x < a.x + a.width &&
            a.y < b.y + b.height &&
            b.y < a.y + a.height,
        )
        .map((b): [string, string] => [a.id, b.id]),
    );
  }
  type Ends = [from: string | null, to: string | null];
  const flow = (id: string, [from, to]: Ends, ui?: Component["ui"]): Component => ({
    id,
    type: "flow",
    params: { from, to, rate: "1" },
    ...(ui === undefined ? {} : { ui }),
  });
  const placesIn = (...parts: Component[]) =>
    Object.fromEntries(stockFlowPlaces(stockFlowOf(sd(...parts))));

  it.each(all)("lays %s out with no two items overlapping", (_path, model) => {
    expect(overlapping(model)).toEqual([]);
  });

  it("puts a cloud across the valve from the flow's other end, whichever way it runs", () => {
    const at = { x: 1800, y: 1500 };
    const beside = (x: number, ends: Ends) => {
      const found = placesIn({ ...stock("a"), ui: { x, y: 1500 } }, flow("f", ends, at));
      return (found[cloudId("f", ends[0] === null ? "from" : "to")]?.x ?? 0) - at.x;
    };
    expect(beside(2000, [null, "a"])).toBeLessThan(0);
    expect(beside(1600, [null, "a"])).toBeGreaterThan(0);
    expect(beside(2000, ["a", null])).toBeLessThan(0);
    expect(beside(1600, ["a", null])).toBeGreaterThan(0);
  });

  it("puts a cloud over or under the valve where items with a place stand on both sides", () => {
    const model = sd(
      { ...stock("a"), ui: { x: 600, y: 300 } },
      { ...stock("b"), ui: { x: 220, y: 300 } },
      flow("f", [null, "a"], { x: 420, y: 300 }),
    );
    expect(overlapping(model)).toEqual([]);
  });

  it("moves no other item when a cloud gets a place", () => {
    const before = placesIn(flow("f", [null, "a"]), stock("a"));
    const after = placesIn(flow("f", [null, "a"], { from_at: { x: 48, y: 96 } }), stock("a"));
    expect(after).toEqual({ ...before, [cloudId("f", "from")]: { x: 48, y: 96 } });
  });

  it("never lays an item on another, among items and clouds that have places", () => {
    let state = 976;
    const below = (limit: number) => {
      state = (state + 0x6d2b79f5) | 0;
      const mixed = Math.imul(state ^ (state >>> 15), 1 | state);
      return ((mixed ^ (mixed >>> 14)) >>> 0) % limit;
    };
    const place = () => ({ x: below(900), y: below(500) });
    for (let round = 0; round < 300; round += 1) {
      const held = new Set<string>();
      const end = () => (below(3) === 0 ? null : `s${below(4)}`);
      const stocks = [0, 1, 2, 3].map((index): Component => {
        if (below(2) === 0) return stock(`s${index}`);
        held.add(`s${index}`);
        return { ...stock(`s${index}`), ui: place() };
      });
      const flows = [0, 1, 2, 3].map((index) => {
        const id = `f${index}`;
        const ends = END_NAMES.filter(() => below(4) === 0);
        for (const name of ends) held.add(cloudId(id, name));
        const own = below(2) === 0 ? {} : place();
        // A cloud beside a flow with a place goes with it, as if it were held too.
        if ("x" in own)
          for (const name of [null, ...END_NAMES]) held.add(name ? cloudId(id, name) : id);
        const clouds = Object.fromEntries(ends.map((name) => [`${name}_at`, place()]));
        return flow(id, [end(), end()], { ...own, ...clouds });
      });
      const laid = overlapping(sd(...stocks, ...flows)).filter(
        ([a, b]) => !(held.has(a) && held.has(b)) && !isOwnCloud(a, b) && !isOwnCloud(b, a),
      );
      expect(laid).toEqual([]);
    }
    /** A user can put a cloud on its own flow, which does not make room for it. */
    function isOwnCloud(item: string, other: string): boolean {
      return END_NAMES.some((name) => other === cloudId(item, name));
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
