/** The side panel's fields for expressions and conditions on an item (issue 1168). */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { ComponentType, Edit, Model } from "../api/types";
import types from "../test/component-types.json";
import { typeLine } from "./model";
import { routeOrder } from "./RouteOrder";
import { movedKeys, NO_ROWS, rowPlaces } from "./rows";
import { type EditPlan, SettingField } from "./SettingFields";
import type { Commit } from "./waiting";

const TYPES = types as unknown as Record<string, ComponentType>;
const MODEL: Model = {
  domain: "process",
  parameters: { width: { type: "number", value: 3 } },
  components: [
    {
      id: "sheets",
      type: "source",
      params: { attributes: { length: { dist: "constant", value: 2 } } },
    },
    { id: "measured", type: "assign", params: { set: { area: "length * $width" } } },
    {
      id: "by_area",
      type: "branch",
      params: {
        rule: "condition",
        routes: ["middle", "large", "others"],
        conditions: { middle: "area < 4" },
      },
    },
    { id: "press", type: "server", params: { service: { dist: "constant", value: "30 s" } } },
  ],
};
const KEYS = movedKeys(NO_ROWS, rowPlaces(null, MODEL, null), MODEL, null);

function show(at: number, name: string) {
  const component = MODEL.components?.[at];
  const settings = TYPES[component?.type ?? ""]?.settings ?? [];
  const setting = settings.find((one) => one.name === name);
  if (component === undefined || setting === undefined) throw new Error(`no ${name}`);
  const sent: Edit[] = [];
  const edit = vi.fn((_label: string, edits: EditPlan) => {
    sent.push(...((typeof edits === "function" ? edits(MODEL) : edits) ?? []));
  });
  const commit = vi.fn((change: Commit) => {
    const write = change.plan(MODEL, KEYS);
    if (write?.kind === "edits") sent.push(...write.edits);
    return write !== null;
  });
  render(
    <SettingField
      ctx={{
        model: MODEL,
        component,
        settings,
        issues: new Map(),
        readOnly: false,
        actions: { edit, commit },
        rowKey: KEYS.components[at] ?? "",
        rowKeys: KEYS,
      }}
      setting={setting}
      segments={[name]}
    />,
  );
  return { sent, user: userEvent.setup() };
}

describe("expressions on an item", () => {
  it("multiplies a server's time by one that names attributes and parameters", async () => {
    const { sent, user } = show(3, "service_factor");
    const box = screen.getByRole("textbox", { name: "Multiply service time by (optional)" });
    expect(box).toHaveAccessibleDescription(/own number/);
    const names = screen.getByRole("combobox", { name: /^Name to insert/ });
    expect(
      [...(names as HTMLSelectElement).options].map((option) => option.value).filter(Boolean),
    ).toEqual(["area", "length", "$width"]);
    expect(within(names).getByRole("group", { name: "Of the item" })).toBeInTheDocument();
    await user.type(box, "area / 2{Enter}");
    expect(sent).toEqual([
      { edit: "set_setting", id: "press", path: "/service_factor", value: "area / 2" },
    ]);
  });

  it("asks for the condition of each route but the last", async () => {
    const { sent, user } = show(2, "conditions");
    expect(screen.getByRole("textbox", { name: "middle" })).toHaveValue("area < 4");
    expect(screen.getByText("others takes every other item.")).toBeVisible();
    expect(screen.queryByRole("textbox", { name: "others" })).toBeNull();
    await user.type(
      screen.getByRole("textbox", { name: "large" }),
      "area > 9 and length > 1{Enter}",
    );
    expect(sent).toEqual([
      {
        edit: "set_setting",
        id: "by_area",
        path: "/conditions/large",
        value: "area > 9 and length > 1",
      },
    ]);
  });

  it("calculates attributes, and starts a new one at 0", async () => {
    const { sent, user } = show(1, "set");
    expect(screen.getByRole("textbox", { name: "area" })).toHaveValue("length * $width");
    await user.type(
      screen.getByRole("textbox", { name: "Add to attributes to calculate" }),
      "cost{Enter}",
    );
    expect(sent).toEqual([{ edit: "set_setting", id: "measured", path: "/set/cost", value: "0" }]);
  });

  it("says what the order of the routes means, and what an assign block gives", () => {
    const [, assign, branch] = MODEL.components ?? [];
    if (assign === undefined || branch === undefined) throw new Error("no blocks");
    expect(routeOrder(branch)?.meaning).toMatch(/first route whose condition it meets/);
    expect(typeLine(assign)).toBe("Assign · area");
    expect(typeLine({ ...assign, params: {} })).toBe("Assign");
    const measure = { ...assign, type: "measure", params: {} };
    expect(typeLine(measure)).toBe("Measure · count");
    const params = { value: "size", since: "came" };
    expect(typeLine({ ...measure, params })).toBe("Measure · size, time since came");
  });
});
