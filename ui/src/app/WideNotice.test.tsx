/** "Editing a model needs a wide window" (issue 845). */
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { WIDE_WORDS, WideNotice } from "./WideNotice";

function width(px: number): void {
  vi.stubGlobal("innerWidth", px);
  act(() => void window.dispatchEvent(new Event("resize")));
}

afterEach(() => vi.unstubAllGlobals());

it("is said on the screens that edit, below 768 px at 100% text, until it is dismissed", async () => {
  width(768);
  const { rerender } = render(<WideNotice screen="canvas" />);
  expect(screen.queryByText(WIDE_WORDS)).toBeNull();
  width(767);
  for (const edits of ["canvas", "data", "experiment"] as const) {
    rerender(<WideNotice screen={edits} />);
    expect(screen.getByText(WIDE_WORDS)).toBeVisible();
  }
  for (const reads of ["home", "results", "monitor", "settings"] as const) {
    rerender(<WideNotice screen={reads} />);
    expect(screen.queryByText(WIDE_WORDS)).toBeNull();
  }
  rerender(<WideNotice screen="data" />);
  await userEvent.click(screen.getByRole("button", { name: "Dismiss" }));
  rerender(<WideNotice screen="canvas" />);
  expect(screen.queryByText(WIDE_WORDS)).toBeNull();
});
