import { describe, expect, it } from "vitest";
import type { Component, Model } from "../api/types";
import { clockValue } from "../results/display";
import { clockAt, clockSpan } from "./clock";

const rota = (params: Record<string, unknown> = {}): Component => ({
  id: "rota",
  type: "schedule",
  params: { target: "till", shifts: [{}], ...params },
});
const START = ["shifts", 0, "start"];
const END = ["shifts", 0, "end"];

describe("clockAt", () => {
  it("shows a shift's times as times of day, and what is typed comes back the same", () => {
    const clock = clockAt(rota(), START);
    for (const [written, text] of [
      ["8 h", "8:00"],
      ["510 min", "8:30"],
      ["1 d", "24:00"],
      ["30 h", "30:00"],
      ["8.2 h", "8:12"],
    ] as const) {
      expect(clock?.text(written)).toBe(text);
      expect(clock?.text(clockValue(text))).toBe(text);
    }
    // What a time of day cannot show stays as the file has it.
    for (const written of ["90 s", "-1 h", "soon", ""]) expect(clock?.text(written)).toBe(written);
  });

  it("numbers the days of a list that repeats after several", () => {
    const week = rota({ period: "7 d" });
    expect(clockAt(week, START)?.text("32 h")).toBe("day 2, 8:00");
    expect(clockAt(week, START)?.text("48 h")).toBe("day 3, 0:00");
    expect(clockAt(week, END)?.text("48 h")).toBe("day 2, 24:00");
    expect(clockAt(week, END)?.text("0 h")).toBe("day 1, 0:00");
    expect(clockAt(week, END)?.example).toBe("day 1, 8:00");
  });

  it("is for the start and the end of an entry of a list that repeats after whole days", () => {
    const table = { arrival_rate: { period: "24 h", pieces: [{}] } };
    const source = { id: "calls", type: "source", params: table };
    expect(clockAt(source, ["arrival_rate", "pieces", 0, "end"])?.example).toBe("8:00");
    const day = { id: "day", type: "opening_hours", params: { hours: [{}] } };
    expect(clockAt(day, ["hours", 0, "start"])?.example).toBe("8:00");
    expect(clockAt(source, ["arrival_rate", "period"])).toBeNull();
    expect(clockAt(rota(), ["shifts", 0, "capacity"])).toBeNull();
    expect(clockAt(rota(), ["start"])).toBeNull();
    for (const period of ["8 h", "36 h", "0 h", { $param: "repeat" }, 24]) {
      expect(clockAt(rota({ period }), START)).toBeNull();
    }
  });
});

describe("clockSpan", () => {
  const model = (...components: Component[]): Model => ({ components }) as Model;
  const day = { length: "30 h", warmup: "6 h" };

  it("says what an experiment's results cover, for a model that goes by the hour", () => {
    expect(clockSpan(model(rota()), day)).toBe(
      "On the clock: results from day 1, 6:00 to day 2, 6:00",
    );
    const source = { id: "calls", type: "source", params: { arrival_rate: { pieces: [] } } };
    expect(clockSpan(model(source), { length: "24 h" })).toBe(
      "On the clock: results from day 1, 0:00 to day 1, 24:00",
    );
  });

  it("says nothing for a model that does not, nor for times that cannot be read", () => {
    const steady = { id: "calls", type: "source", params: {} };
    expect(clockSpan(model(steady), day)).toBeNull();
    for (const wrong of [{}, { length: "8 hours" }, { length: "8 h", warmup: "8 h" }]) {
      expect(clockSpan(model(rota()), wrong)).toBeNull();
    }
  });
});
