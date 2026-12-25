/** A pane's keyboard, size menu, collapse and what is saved (#714); dragging is `e2e/panes.spec.ts`. */
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { Panes } from "../api/types";
import { SettingsProvider } from "../settings/SettingsContext";
import { FakeService, SETTINGS } from "../test/fakes";
import { Pane } from "./Pane";

function open(panes: Panes = {}, props: Partial<Parameters<typeof Pane>[0]> = {}) {
  let stored = panes;
  const fake = new FakeService().on("PUT /v1/settings", (body) => {
    stored = (body as { panes: Panes }).panes;
    return { status: 200, body: { settings: { ...SETTINGS, panes: stored }, issues: [] } };
  });
  render(
    <SettingsProvider
      client={fake.client()}
      initial={{ ...SETTINGS, panes }}
      root={document.documentElement}
    >
      <Pane name="palette" side="left" called="the palette" title={<h2>Blocks</h2>} {...props}>
        <input aria-label="Draft" />
      </Pane>
    </SettingsProvider>,
  );
  return {
    user: userEvent.setup(),
    divider: () => screen.getByRole("separator", { name: "Resize the palette" }),
    /** What the service holds in the end. */
    saved: (expected: Panes) => waitFor(() => expect(stored).toEqual(expected)),
  };
}

const size = () => Number(screen.getByRole("separator").getAttribute("aria-valuenow"));

describe("a pane (#714)", () => {
  it("resizes from the keyboard within its limits, and is remembered", async () => {
    const { user, divider, saved } = open();
    expect(size()).toBe(13);
    expect(divider()).toHaveAttribute("aria-valuemin", "11");
    expect(divider()).toHaveAttribute("aria-valuemax", "20");
    divider().focus();
    await user.keyboard("{ArrowRight}");
    expect(size()).toBe(14);
    await user.keyboard("{Shift>}{ArrowRight}{/Shift}");
    expect(size()).toBe(18);
    await user.keyboard("{Shift>}{ArrowRight}{/Shift}");
    expect(size()).toBe(20);
    await user.keyboard("{Home}");
    expect(size()).toBe(11);
    await user.keyboard("{ArrowLeft}{End}{ArrowLeft}");
    expect(size()).toBe(19);
    await saved({ palette: { size: 19 } });
    await user.dblClick(divider());
    expect(size()).toBe(13);
    await saved({ palette: {} });
  });

  it("collapses and comes back at its size, with what was typed in it and the focus", async () => {
    const { user, divider, saved } = open({ palette: { size: 16 } });
    await user.type(screen.getByRole("textbox", { name: "Draft" }), "half");
    await user.click(screen.getByRole("button", { name: "Collapse the palette" }));
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.queryByRole("combobox")).toBeNull();
    const expand = screen.getByRole("button", { name: "Expand the palette" });
    expect(expand).toHaveFocus();
    expect(expand).toHaveAttribute("aria-expanded", "false");
    expect(divider()).toHaveAttribute("aria-valuetext", "Collapsed");
    await saved({ palette: { size: 16, collapsed: true } });
    divider().focus();
    await user.keyboard("{Enter}");
    expect(screen.getByRole("textbox", { name: "Draft" })).toHaveValue("half");
    expect(size()).toBe(16);
    await saved({ palette: { size: 16 } });
  });

  it("takes a size from its menu, without dragging", async () => {
    const { user, saved } = open({ palette: { size: 16 }, problems: { size: 8 } });
    const menu = screen.getByRole("combobox", { name: "Size of the palette" });
    expect(menu).toHaveDisplayValue("Your own size");
    for (const [word, rem] of [
      ["Wide", 20],
      ["Narrow", 11],
      ["Standard", 13],
    ] as const) {
      await user.selectOptions(menu, word);
      expect(size()).toBe(rem);
      expect(menu).toHaveDisplayValue(word);
    }
    // Another pane's size is kept in every write.
    await saved({ palette: {}, problems: { size: 8 } });
  });

  it("that does not collapse has no such button, and Enter leaves it", async () => {
    const { user, divider } = open({}, { name: "data-fit", side: "right", collapses: false });
    expect(screen.queryByRole("button")).toBeNull();
    divider().focus();
    await user.keyboard("{Enter}");
    expect(screen.getByRole("textbox")).toBeVisible();
    // The divider of a pane on the right grows it to the left.
    await user.keyboard("{ArrowLeft}");
    expect(size()).toBe(25);
  });

  it("with nothing to show is its bar alone, whatever was chosen", () => {
    open({}, { empty: true });
    expect(screen.getByRole("heading", { name: "Blocks" })).toBeVisible();
    for (const role of ["separator", "button", "combobox", "textbox"])
      expect(screen.queryByRole(role)).toBeNull();
  });
});
