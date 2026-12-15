/**
 * A screen that fails inside the app (issue 535): its message replaces that screen alone,
 * and the navigation and the other screens still work.
 */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, type MockInstance, vi } from "vitest";
import { SETTINGS, startedService } from "../test/fakes";
import { Boot } from "./Boot";

// The Help screen fails as a chart did in the review of PR 533.
vi.mock("../settings/HelpScreen", () => ({
  HelpScreen: () => {
    throw new Error('xAxis "5" not found');
  },
}));

let logged: MockInstance<typeof console.error>;

beforeEach(() => {
  logged = vi.spyOn(console, "error").mockImplementation(() => undefined);
});

afterEach(() => {
  logged.mockRestore();
  window.location.hash = "";
});

describe("a screen that fails in the app", () => {
  it("shows its message in the main area, and the rail still goes to another screen", async () => {
    const seen = { ...SETTINGS, interface: { ...SETTINGS.interface, first_start_seen: true } };
    window.location.hash = "#/help";
    render(<Boot client={startedService(seen).client()} root={document.createElement("html")} />);
    const main = await screen.findByRole("main");
    const alert = await within(main).findByRole("alert");
    expect(alert).toHaveAccessibleName("The Help screen failed");
    expect(alert).toHaveTextContent('xAxis "5" not found');
    expect(
      logged.mock.calls.some(([message]) => message === "Ithax: the Help screen failed."),
    ).toBe(true);
    // The rail and the top bar are drawn, and another screen opens.
    const rail = screen.getByRole("navigation", { name: "Screens" });
    await userEvent.setup().click(within(rail).getByRole("button", { name: "Home" }));
    expect(await screen.findByRole("region", { name: "Recent projects" })).toBeVisible();
    expect(screen.queryByRole("alert", { name: "The Help screen failed" })).toBeNull();
  });
});
