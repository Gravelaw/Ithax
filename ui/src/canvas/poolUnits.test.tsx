/** The side panel's settings for the units of several pools (issue 924), and the interruption of
 * a less urgent item (issue 1180). */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { ComponentType, Edit, Model } from "../api/types";
import types from "../test/component-types.json";
import { isShown, references } from "./model";
import { movedKeys, NO_ROWS, rowPlaces } from "./rows";
import { type EditPlan, SettingField } from "./SettingFields";
import type { Commit } from "./waiting";

const TYPES = types as unknown as Record<string, ComponentType>;
const ward = (admit: Record<string, unknown>, ...pools: string[]): Model => ({
  domain: "process",
  components: [
    { id: "admit", type: "server", params: admit },
    { id: "treat", type: "server", params: {} },
    ...pools.map((id) => ({ id, type: "resource_pool", params: { capacity: 2 } })),
  ],
});

function shownFor(model: Model, at: number): string[] {
  const component = model.components?.[at];
  return (TYPES.server?.settings ?? [])
    .filter((setting) => isShown(setting, component?.params ?? {}, model))
    .map(({ name }) => name)
    .filter((name) => ["pool", "pools", "keep", "give_back", "release_at_end"].includes(name));
}

function show(model: Model, name: string): Edit[] {
  const component = model.components?.[0];
  const settings = TYPES.server?.settings ?? [];
  const setting = settings.find((one) => one.name === name);
  if (component === undefined || setting === undefined) throw new Error(`no ${name}`);
  const sent: Edit[] = [];
  const keys = movedKeys(NO_ROWS, rowPlaces(null, model, null), model, null);
  const commit = (change: Commit) => {
    const write = change.plan(model, keys);
    if (write?.kind === "edits") sent.push(...write.edits);
    return write !== null;
  };
  const edit = (_label: string, edits: EditPlan) => {
    sent.push(...((typeof edits === "function" ? edits(model) : edits) ?? []));
  };
  render(
    <SettingField
      ctx={{
        model,
        component,
        settings,
        issues: new Map(),
        readOnly: false,
        actions: { edit, commit },
        rowKeys: keys,
        rowKey: keys.components[0] ?? "",
      }}
      setting={setting}
      segments={[name]}
    />,
  );
  return sent;
}

describe("units of several pools", () => {
  it("asks only what has something to choose", () => {
    expect(shownFor(ward({}), 0)).toEqual(["pool"]);
    expect(shownFor(ward({}, "bed"), 0)).toEqual(["pool", "pools"]);
    expect(shownFor(ward({ pool: "bed" }, "bed"), 0)).toEqual([
      ...["pool", "pools", "keep", "release_at_end"],
    ]);
    const keeping = ward({ pools: { bed: 1 }, keep: ["bed"] }, "bed");
    expect(shownFor(keeping, 0)).toEqual(["pools", "keep", "release_at_end"]);
    expect(shownFor(keeping, 1)).toEqual(["pool", "pools", "give_back"]);
    // One that is set stays in view, to be cleared.
    expect(shownFor(ward({ keep: ["bed"] }), 0)).toEqual(["pool", "keep"]);
  });

  it("asks whether urgent items interrupt only where some are more urgent", () => {
    const shown = (params: Record<string, unknown>) => {
      const setting = TYPES.server?.settings.find(({ name }) => name === "interrupts");
      return setting !== undefined && isShown(setting, params, ward(params));
    };
    expect(shown({})).toBe(false);
    expect(shown({ discipline: "lifo" })).toBe(false);
    expect(shown({ discipline: "priority" })).toBe(true);
    expect(shown({ discipline: "fifo", interrupts: true })).toBe(true); // to turn it off
  });

  it("asks who repairs a machine, and whether repairs go first, in their turn", async () => {
    const jam = { target: "admit" };
    const asked = (params: Record<string, unknown>, ...pools: string[]) =>
      ["repair_pool", "repair_first"].filter((name) => {
        const setting = TYPES.failure?.settings.find((each) => each.name === name);
        return setting !== undefined && isShown(setting, params, ward({}, ...pools));
      });
    expect(asked(jam)).toEqual([]);
    expect(asked(jam, "crew")).toEqual(["repair_pool"]);
    expect(asked({ ...jam, repair_pool: "crew" }, "crew")).toEqual(["repair_pool", "repair_first"]);
  });

  it("says what a tick does, and not its name in the file", async () => {
    const sent = show(ward({ discipline: "priority" }), "interrupts");
    await userEvent.click(screen.getByLabelText(/^A more urgent item interrupts/));
    expect(sent).toEqual([{ edit: "set_setting", id: "admit", path: "/interrupts", value: true }]);
    show(ward({ pool: "bed" }, "bed"), "release_at_end");
    expect(screen.getByLabelText(/^Give pool units back at the end/)).toBeTruthy();
  });

  it("adds a pool from a menu that leaves out those taken", async () => {
    const sent = show(ward({ pool: "nurse", pools: { bed: 2 } }, "bed", "nurse", "van"), "pools");
    const menu = screen.getByLabelText("Add to units of each pool");
    expect([...menu.querySelectorAll("option")].map(({ value }) => value)).toEqual(["", "van"]);
    expect((screen.getByLabelText("bed") as HTMLInputElement).value).toBe("2");
    await userEvent.selectOptions(menu, "van");
    expect(sent).toEqual([{ edit: "set_setting", id: "admit", path: "/pools/van", value: 1 }]);
  });

  it("offers to keep only what the block takes", () => {
    show(ward({ pool: "nurse", pools: { bed: 2 } }, "bed", "nurse", "van"), "keep");
    expect(screen.getAllByRole("checkbox")).toHaveLength(2);
    expect(screen.queryByLabelText("van")).toBeNull();
  });

  it("draws a line from each pool a server takes units of", () => {
    const model = ward({ pool: "nurse", pools: { bed: 2, gone: 1, nurse: 1 } }, "bed", "nurse");
    expect(references(model)).toEqual([
      { from: "nurse", to: "admit", kind: "pool" },
      { from: "bed", to: "admit", kind: "pool" },
    ]);
  });

  it("draws a line from the pool that repairs to the failure", () => {
    const model = ward({}, "crew");
    const jam = { id: "jam", type: "failure", params: { target: "admit", repair_pool: "crew" } };
    (model.components as unknown[]).push(jam);
    expect(references(model)).toEqual([
      { from: "crew", to: "jam", kind: "repair" },
      { from: "jam", to: "admit", kind: "failure" },
    ]);
  });
});
