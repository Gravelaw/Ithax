/**
 * What the interface shows when a screen fails to draw (issue 535): the screen's message,
 * the error logged, and a way back; the rest of the app stays.
 */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, type MockInstance, vi } from "vitest";
import { errorText, ROOT_HINT, RootBoundary, SCREEN_HINT, ScreenBoundary } from "./ErrorBoundary";

let logged: MockInstance<typeof console.error>;

beforeEach(() => {
  logged = vi.spyOn(console, "error").mockImplementation(() => undefined);
});

afterEach(() => {
  logged.mockRestore();
});

/** A child that throws while `failing.now` holds. */
const failing = { now: true };
function Fragile() {
  if (failing.now) throw new Error('xAxis "5" not found');
  return <p>The chart.</p>;
}

/** A screen frame: a button outside the boundary, and the screen inside it. */
function Frame({ initial }: { initial: string }) {
  const [shown, setShown] = useState(initial);
  const [reloads, setReloads] = useState(0);
  return (
    <>
      <button type="button" onClick={() => setShown(shown === "results" ? "data" : "results")}>
        Switch
      </button>
      <ScreenBoundary
        name={shown === "results" ? "Results" : "Data"}
        screenKey={shown}
        attempt={reloads}
        onReload={() => setReloads((count) => count + 1)}
      >
        {shown === "results" ? <Fragile /> : <p>The data.</p>}
      </ScreenBoundary>
    </>
  );
}

describe("a screen that fails", () => {
  it("shows the screen's message and logs the error; the rest stays usable", async () => {
    failing.now = true;
    render(<Frame initial="results" />);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveAccessibleName("The Results screen failed");
    expect(alert).toHaveTextContent('xAxis "5" not found');
    expect(alert).toHaveTextContent(SCREEN_HINT);
    expect(
      logged.mock.calls.some(
        ([message, error]) =>
          message === "Ithax: the Results screen failed." &&
          String(error).includes('xAxis "5" not found'),
      ),
    ).toBe(true);
    // Another screen draws as ever.
    await userEvent.setup().click(screen.getByRole("button", { name: "Switch" }));
    expect(screen.getByText("The data.")).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("draws the screen afresh with Reload this screen", async () => {
    failing.now = true;
    render(<Frame initial="results" />);
    const user = userEvent.setup();
    // Still failing: the message comes back.
    await user.click(screen.getByRole("button", { name: "Reload this screen" }));
    expect(screen.getByRole("alert")).toHaveAccessibleName("The Results screen failed");
    failing.now = false;
    await user.click(screen.getByRole("button", { name: "Reload this screen" }));
    expect(screen.getByText("The chart.")).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("the interface that fails outside a screen", () => {
  it("shows its message and reloads the page", async () => {
    failing.now = true;
    const reload = vi.fn();
    render(
      <RootBoundary reload={reload}>
        <Fragile />
      </RootBoundary>,
    );
    expect(screen.getByRole("alert")).toHaveAccessibleName("The interface failed");
    // Nothing else of the interface is left, so it says only what reloading keeps.
    expect(screen.getByRole("alert")).toHaveTextContent(ROOT_HINT);
    expect(screen.getByRole("alert")).not.toHaveTextContent("other screens");
    await userEvent.setup().click(screen.getByRole("button", { name: "Reload the interface" }));
    expect(reload).toHaveBeenCalledTimes(1);
    expect(logged.mock.calls.some(([message]) => message === "Ithax: the interface failed.")).toBe(
      true,
    );
  });

  it("says what was thrown when it is not an error with a message", () => {
    expect(errorText(new Error("bad"))).toBe("bad");
    expect(errorText("plain")).toBe("plain");
    expect(errorText(new Error(""))).toBe("An error with no message.");
    expect(errorText(42)).toBe("An error with no message.");
  });
});
