/**
 * The Canvas is loaded when it is first opened (#704): a line says so meanwhile, a second
 * opening draws at once, and a load that fails is the screen's error, asked again by
 * "Reload this screen".
 */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { type ComponentProps, useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ScreenBoundary } from "../app/ErrorBoundary";

const load = vi.hoisted(() => ({ fails: false }));

function Canvas() {
  return <h1>The canvas</h1>;
}

beforeEach(() => {
  load.fails = false;
  vi.resetModules();
  vi.doMock("./CanvasScreen", () => {
    if (load.fails) throw new Error("no answer");
    return { CanvasScreen: Canvas };
  });
});
afterEach(() => vi.doUnmock("./CanvasScreen"));

async function loader() {
  const { CanvasLoader } = await import("./CanvasLoader");
  const props = { project: null } as unknown as ComponentProps<typeof CanvasLoader>;
  return <CanvasLoader {...props} />;
}

function Screen({ children }: { children: React.ReactNode }) {
  const [attempt, setAttempt] = useState(0);
  return (
    <ScreenBoundary
      name="Canvas"
      screenKey="canvas"
      attempt={attempt}
      onReload={() => setAttempt((count) => count + 1)}
    >
      {children}
    </ScreenBoundary>
  );
}

describe("the Canvas's loader", () => {
  it("says it is opening, then draws the Canvas, and at once the next time", async () => {
    const element = await loader();
    const { unmount } = render(element);
    expect(screen.getByRole("status")).toHaveTextContent("Opening the project…");
    expect(await screen.findByRole("heading", { name: "The canvas" })).toBeVisible();
    unmount();
    render(element);
    expect(screen.getByRole("heading", { name: "The canvas" })).toBeVisible();
  });

  it("hands a failed load to the screen's boundary, and Reload loads it again", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    load.fails = true;
    render(<Screen>{await loader()}</Screen>);
    expect(await screen.findByRole("alert")).toHaveTextContent("The Canvas screen failed");
    load.fails = false;
    await userEvent.click(screen.getByRole("button", { name: "Reload this screen" }));
    expect(await screen.findByRole("heading", { name: "The canvas" })).toBeVisible();
  });
});
