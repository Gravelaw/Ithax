/**
 * Every distribution setting takes its dimension from the service's catalogue (reviews of
 * PR 402): the canvas edits its fields as times only for a time, and the Data screen offers
 * a column only to a setting of its kind. This walks the served component types, so a
 * distribution setting added later is covered; `tests/model/test_distribution_dimensions.py`
 * checks the service's side over the same catalogue.
 */
import { describe, expect, it } from "vitest";
import type { SettingDescription } from "../api/types";
import { columnFits, type Target } from "../data/DataScreen";
import componentTypes from "../test/component-types.json";
import { distributionSlots } from "./distributionSlots";
import { fieldIsTime } from "./SettingFields";

const types = componentTypes as unknown as Record<string, { settings: SettingDescription[] }>;
const found: [string, SettingDescription][] = Object.entries(types).flatMap(([name, type]) =>
  distributionSlots(type.settings).map(({ path, setting }): [string, SettingDescription] => [
    `${name}/${path.join("/")}`,
    setting,
  ]),
);

describe("a distribution setting's dimension", () => {
  it("is a time or plain numbers, and the walk finds both", () => {
    expect(new Set(found.map(([, setting]) => setting.dimension))).toEqual(
      new Set(["time", "dimensionless"]),
    );
    expect(found.map(([path]) => path)).toContain("source/attributes/<attribute>");
    expect(found.map(([path]) => path)).toContain("failure/preventive/duration");
  });

  it.each(found)("%s edits a time field as a time only when it takes a time", (_, setting) => {
    expect(fieldIsTime(setting, true)).toBe(setting.dimension === "time");
    expect(fieldIsTime(setting, false)).toBe(false);
  });

  it("offers a column only to a setting of its kind", () => {
    const target = (dimension: string): Target => ({
      key: "k",
      id: "c",
      setting: "s",
      path: ["s"],
      work: false,
      dimension,
    });
    expect(columnFits(target("time"), "min")).toBe(true);
    expect(columnFits(target("time"), null)).toBe(false);
    expect(columnFits(target("dimensionless"), null)).toBe(true);
    expect(columnFits(target("dimensionless"), "min")).toBe(false);
  });
});
