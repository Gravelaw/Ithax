/** "Optional" is said only of what a block is valid without (spec 3 "Optional means optional";
 * issue 600, check 6), of every setting of the service's catalogue. */
import { expect, it } from "vitest";
import type { ComponentType } from "../api/types";
import types from "../test/component-types.json";
import { labelOf } from "./SettingFields";

const all = Object.entries(types as unknown as Record<string, ComponentType>);

it.each(all)("the labels of %s say which settings it needs", (_, { settings }) => {
  for (const setting of settings) {
    const label = labelOf({ settings }, setting, setting.required);
    const unless = setting.required_unless;
    const stands = settings.some((one) => one.required_unless === setting.name);
    const isOneOfTwo = unless !== undefined || stands;
    expect(label.endsWith("one is needed)"), label).toBe(isOneOfTwo);
    expect(label.endsWith("(optional)"), label).toBe(!isOneOfTwo && !setting.required);
  }
});

it("a setting that another makes needed is not optional then", () => {
  const settings = all.flatMap(([, type]) => type.settings).filter((one) => one.required_when);
  expect(settings.length).toBeGreaterThan(0);
  for (const setting of settings) expect(labelOf({}, setting, true)).not.toContain("optional");
});
