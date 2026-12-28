/** The side panel's expression field and "Outside the model" (issue 584; spec 5). */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Edit, Issue, Model, SettingDescription } from "../api/types";
import { movedKeys, NO_ROWS, rowPlaces } from "./rows";
import { type EditPlan, SettingField } from "./SettingFields";
import type { Commit } from "./waiting";

const MODEL: Model = {
  domain: "system_dynamics",
  time_unit: "h",
  parameters: { rate: { type: "number", value: 0.2 } },
  components: [
    { id: "body", type: "stock", params: { initial: "0" } },
    { id: "bag", type: "stock", params: { initial: "10" } },
    { id: "infusion", type: "flow", params: { from: "bag", to: null, rate: "2 * bag" } },
  ],
};
const KEYS = movedKeys(NO_ROWS, rowPlaces(null, MODEL, null), MODEL, null);
const RATE: SettingDescription = { name: "rate", kind: "expression", required: true };
const end = (name: string): SettingDescription => ({
  name,
  kind: "identifier",
  required: true,
  refers_to: ["stock"],
  nullable: true,
});

function show(setting: SettingDescription, issues: Issue[] = []) {
  const sent: Edit[][] = [];
  const edit = vi.fn((_label: string, edits: EditPlan) => {
    const built = typeof edits === "function" ? edits(MODEL) : edits;
    if (built) sent.push(built);
  });
  const commit = vi.fn((change: Commit) => {
    const write = change.plan(MODEL, KEYS);
    if (write?.kind === "edits") sent.push(write.edits);
    return write !== null;
  });
  const component = MODEL.components?.[2];
  if (component === undefined) throw new Error("no flow");
  const field = (model: Model) => (
    <>
      <SettingField
        ctx={{
          model,
          component,
          issues: new Map([[`/${setting.name}`, issues]].filter(([, list]) => list?.length) as []),
          readOnly: false,
          actions: { edit, commit },
          rowKey: KEYS.components[2] ?? "",
          rowKeys: KEYS,
        }}
        setting={setting}
        segments={[setting.name]}
      />
      <button type="button">Elsewhere</button>
    </>
  );
  const { rerender } = render(field(MODEL));
  return {
    sent,
    user: userEvent.setup(),
    change: (model: Model) => rerender(field(model)),
  };
}

const RATE_BOX = () => screen.getByRole("textbox", { name: "Rate" });
const NAMES = () => screen.getByRole("combobox", { name: "Name to insert into Rate" });
const INSERT = () => screen.getByRole("button", { name: "Insert" });

describe("an expression setting", () => {
  it("puts a chosen name in the draft at the caret, and sends it once it is committed", async () => {
    const { sent, user } = show(RATE);
    await user.click(RATE_BOX());
    (RATE_BOX() as HTMLInputElement).setSelectionRange(0, 1);
    // The arrow keys choose each name they pass, so choosing one puts nothing in.
    expect(INSERT()).toBeDisabled();
    await user.selectOptions(NAMES(), "body");
    await user.selectOptions(NAMES(), "$rate");
    expect(RATE_BOX()).toHaveValue("2 * bag");
    await user.click(INSERT());
    expect(RATE_BOX()).toHaveValue("$rate * bag");
    expect(NAMES()).toHaveValue("");
    expect(RATE_BOX()).toHaveFocus();
    expect((RATE_BOX() as HTMLInputElement).selectionStart).toBe("$rate".length);
    expect(sent).toEqual([]);
    await user.keyboard("{Enter}");
    expect(sent).toEqual([
      [{ edit: "set_setting", id: "infusion", path: "/rate", value: "$rate * bag" }],
    ]);
  });

  it("says what unit of time a rate is per", () => {
    show(RATE);
    expect(RATE_BOX()).toHaveAccessibleDescription("per h");
  });

  it("adds the name at the end when the keyboard has selected the whole text", async () => {
    const { sent, user } = show(RATE);
    await user.tab();
    expect(RATE_BOX()).toHaveFocus();
    (RATE_BOX() as HTMLInputElement).select();
    await user.tab();
    await user.selectOptions(NAMES(), "body");
    await user.tab();
    await user.keyboard("{Enter}");
    expect(RATE_BOX()).toHaveValue("2 * bag body");
    expect(RATE_BOX()).toHaveFocus();
    expect(sent).toEqual([]);
  });

  it("forgets a chosen name that has gone from the model", async () => {
    const { change, user } = show(RATE);
    await user.selectOptions(NAMES(), "$rate");
    expect(INSERT()).toBeEnabled();
    change({ ...MODEL, parameters: {} });
    expect(NAMES()).toHaveValue("");
    expect(INSERT()).toBeDisabled();
  });

  it("offers the other items, the parameters and time, not the item itself", () => {
    show(RATE);
    const offered = [...(NAMES() as HTMLSelectElement).options].map((option) => option.value);
    expect(offered).toEqual(["", "body", "bag", "$rate", "time"]);
  });

  it("sends a draft when the list is left without a choice", async () => {
    const { sent, user } = show(RATE);
    await user.type(RATE_BOX(), " + 1");
    await user.tab();
    expect(NAMES()).toHaveFocus();
    expect(sent).toEqual([]);
    await user.tab();
    expect(sent).toHaveLength(1);
    expect(sent[0]?.[0]).toMatchObject({ path: "/rate", value: "2 * bag + 1" });
  });

  it("shows the service's issue, and keeps a required expression that is emptied", async () => {
    const { sent, user } = show(RATE, [
      { severity: "error", code: "E403", message: "Not an expression.", path: "/rate" } as Issue,
    ]);
    expect(screen.getByText("Not an expression.")).toBeVisible();
    expect(RATE_BOX()).toHaveAttribute("aria-invalid", "true");
    await user.clear(RATE_BOX());
    await user.keyboard("{Enter}");
    expect(RATE_BOX()).toHaveValue("2 * bag");
    expect(sent).toEqual([]);
  });
});

describe("a reference that may be outside the model", () => {
  it("shows null as Outside the model, and writes null", async () => {
    const { sent, user } = show(end("from"));
    expect(screen.getByRole("combobox", { name: "From" })).toHaveDisplayValue("bag");
    await user.selectOptions(screen.getByRole("combobox", { name: "From" }), "Outside the model");
    expect(sent).toEqual([[{ edit: "set_setting", id: "infusion", path: "/from", value: null }]]);
  });

  it("shows a null end, which a stock can take", async () => {
    const { sent, user } = show(end("to"));
    expect(screen.getByRole("combobox", { name: "To" })).toHaveDisplayValue("Outside the model");
    await user.selectOptions(screen.getByRole("combobox", { name: "To" }), "body");
    expect(sent[0]?.[0]).toMatchObject({ path: "/to", value: "body" });
  });
});
