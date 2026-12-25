/** A wait says what for at once, and after a second how long it has been and why (issue 696). */
import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { TOLD_MS, Waiting } from "./Waiting";

beforeEach(() => {
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
});

it("tells the seconds from the first on, for the eye alone", () => {
  const { container } = render(<Waiting why="A large plan takes a few.">Reading…</Waiting>);
  expect(container).toHaveTextContent(/^Reading…$/);
  act(() => void vi.advanceTimersByTime(TOLD_MS));
  expect(screen.getByRole("status")).toHaveTextContent("Reading… A large plan takes a few.");
  expect(container.querySelector(".waited")).toHaveTextContent("1 s");
  expect(container.querySelector(".waited")).toHaveAttribute("aria-hidden", "true");
  act(() => void vi.advanceTimersByTime(2 * TOLD_MS));
  expect(container.querySelector(".waited")).toHaveTextContent("3 s");
  // Heard once: what a screen reader is told does not change with the seconds.
  expect(screen.getByRole("status")).toHaveTextContent("Reading… A large plan takes a few.");
});
