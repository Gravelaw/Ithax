/** A pane's keyboard, size menu, collapse and what is saved (#714); dragging is `e2e/panes.spec.ts`. */
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { Panes } from "../api/types";
import { SettingsProvider } from "../settings/SettingsContext";
import { FakeService, SETTINGS } from "../test/fakes";
import { Pane } from "./Pane";

/** The palette opened to its names, as it is only once the user asks (issue 1064). */
const NAMES = { collapsed: false };

function open(panes: Panes = { palette: NAMES }, props: Partial<Parameters<typeof Pane>[0]> = {}) {
  let stored = panes;
  const fake = new FakeService().on("PUT /v1/settings", (body) => {
    // As the service does: each pane sent replaces the stored one of its name.
    stored = { ...stored, ...(body as { panes: Panes }).panes };
    return { status: 200, body: { settings: { ...SETTINGS, panes: stored }, issues: [] } };
  });
  const client = fake.client();
  const drawn = (more: typeof props) => (
    <SettingsProvider
      client={client}
      initial={{ ...SETTINGS, panes }}
      root={document.documentElement}
    >
      <Pane name="palette" side="left" called="the palette" title={<h2>Blocks</h2>} {...more}>
        <input aria-label="Draft" />
      </Pane>
    </SettingsProvider>
  );
  const { rerender } = render(drawn(props));
  return {
    /** Draws the pane again with other properties. */
    again: (more: typeof props) => rerender(drawn(more)),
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
    await saved({ palette: { size: 19, ...NAMES } });
    await user.dblClick(divider());
    expect(size()).toBe(13);
    await saved({ palette: NAMES });
  });

  it("collapses and comes back at its size, with what was typed in it and the focus", async () => {
    const { user, divider, saved } = open({ palette: { size: 16, ...NAMES } });
    await user.type(screen.getByRole("textbox", { name: "Draft" }), "half");
    await user.click(screen.getByRole("button", { name: "Collapse the palette" }));
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.queryByRole("combobox")).toBeNull();
    const expand = screen.getByRole("button", { name: "Expand the palette" });
    expect(expand).toHaveFocus();
    expect(expand).toHaveAttribute("aria-expanded", "false");
    expect(divider()).toHaveAttribute("aria-valuetext", "Collapsed");
    await saved({ palette: { size: 16 } });
    divider().focus();
    await user.keyboard("{Enter}");
    expect(screen.getByRole("textbox", { name: "Draft" })).toHaveValue("half");
    expect(size()).toBe(16);
    await saved({ palette: { size: 16, ...NAMES } });
  });

  it("takes a size from its menu, without dragging", async () => {
    const { user, saved } = open({ palette: { size: 16, ...NAMES }, problems: { size: 8 } });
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
    // Another pane's size is kept.
    await saved({ palette: NAMES, problems: { size: 8 } });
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

  it("starts as a strip where it is the block types, which opens to the names", async () => {
    const { user, saved } = open({}, { strip: <p>Icons</p> });
    expect(screen.getByText("Icons")).toBeVisible();
    expect(screen.queryByRole("textbox")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Expand the palette" }));
    expect(screen.queryByText("Icons")).toBeNull();
    expect(screen.getByRole("textbox")).toBeVisible();
    await saved({ palette: NAMES });
    await user.click(screen.getByRole("button", { name: "Collapse the palette" }));
    await saved({ palette: {} });
  });

  it("that is closed has an X in place of a collapse", async () => {
    let closed = 0;
    const onClose = () => {
      closed += 1;
    };
    const { user } = open({}, { name: "side-panel", side: "right", collapses: false, onClose });
    await user.click(screen.getByRole("button", { name: "Close the palette" }));
    expect(closed).toBe(1);
    expect(screen.queryByRole("button", { name: /Collapse|Expand/ })).toBeNull();
  });

  it("with nothing to show is its bar alone, whatever was chosen", () => {
    open({}, { empty: true });
    expect(screen.getByRole("heading", { name: "Blocks" })).toBeVisible();
    for (const role of ["separator", "button", "combobox", "textbox"])
      expect(screen.queryByRole(role)).toBeNull();
  });

  describe("a drag whose end is not seen", () => {
    const MOUSE = { pointerId: 1, isPrimary: true };
    const drag = (to: number) => {
      const divider = screen.getByRole("separator");
      divider.setPointerCapture = () => {};
      fireEvent.pointerDown(divider, { ...MOUSE, button: 0, buttons: 1, clientX: 0 });
      fireEvent.pointerMove(divider, { ...MOUSE, buttons: 1, clientX: to });
      return divider;
    };

    it.each(["empty", "over"] as const)("ends when the pane is %s", async (what) => {
      const { again, saved } = open({ palette: { size: 16, ...NAMES } });
      drag(32);
      expect(size()).toBe(18);
      again({ [what]: true });
      expect(screen.queryByRole("separator")).toBeNull();
      again({});
      expect(size()).toBe(16);
      fireEvent.pointerMove(screen.getByRole("separator"), { ...MOUSE, buttons: 1, clientX: 48 });
      expect(size()).toBe(16);
      await saved({ palette: { size: 16, ...NAMES } });
    });

    it("ends where it was at the first move with no button pressed", async () => {
      const { saved } = open({ palette: { size: 16, ...NAMES } });
      const divider = drag(32);
      fireEvent.pointerMove(divider, { ...MOUSE, buttons: 0, clientX: 64 });
      fireEvent.pointerMove(divider, { ...MOUSE, buttons: 0, clientX: 48 });
      expect(size()).toBe(18);
      await saved({ palette: { size: 18, ...NAMES } });
    });

    // The first finger beside a mouse is primary too.
    it.each([false, true])(
      "goes on for the pointer that pressed, whatever a finger does (primary: %s)",
      async (isPrimary) => {
        const { saved } = open({ palette: { size: 16, ...NAMES } });
        const divider = drag(32);
        const finger = { pointerId: 2, isPrimary, clientX: 80 };
        fireEvent.pointerDown(divider, { ...finger, button: 0, buttons: 1 });
        fireEvent.pointerMove(divider, { ...finger, buttons: 1 });
        expect(size()).toBe(18);
        fireEvent.pointerUp(divider, finger);
        fireEvent.lostPointerCapture(divider, finger);
        expect(size()).toBe(18);
        fireEvent.pointerMove(divider, { ...MOUSE, buttons: 1, clientX: 48 });
        expect(size()).toBe(19);
        fireEvent.pointerUp(divider, { ...MOUSE, button: 0, clientX: 48 });
        await saved({ palette: { size: 19, ...NAMES } });
      },
    );

    it("ends when the main button is let go, though the right one is still down", async () => {
      const { saved } = open({ palette: { size: 16, ...NAMES } });
      const divider = drag(32);
      fireEvent.pointerMove(divider, { ...MOUSE, buttons: 2, clientX: 64 });
      fireEvent.pointerMove(divider, { ...MOUSE, buttons: 2, clientX: 80 });
      fireEvent.pointerUp(divider, { ...MOUSE, button: 2, clientX: 80 });
      expect(size()).toBe(18);
      await saved({ palette: { size: 18, ...NAMES } });
    });
  });
});
