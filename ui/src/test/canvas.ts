/**
 * The one wait for the Canvas in component tests (issue 649): the blocks a test names are
 * drawn, and the opening fit is applied.
 *
 * React Flow draws the blocks first and the Canvas fits the view to them a few frames later.
 * A test that acted in between lost its zoom to the fit, or added a block by the old view
 * that the new one left outside, where React Flow never draws it: a longer wait cannot help.
 */
import { screen, waitFor, within } from "@testing-library/react";
import { expect } from "vitest";

/** Waits until the Canvas's view is settled (`useFitOnce`). */
export async function fitted(): Promise<void> {
  await waitFor(() =>
    expect(screen.getByRole("region", { name: "Canvas" })).toHaveAttribute("data-fitted", "true"),
  );
}

/** A drawn block's element; throws when there is none. */
export function node(id: string): HTMLElement {
  const found = document.querySelector<HTMLElement>(`.react-flow__node[data-id="${id}"]`);
  if (found === null) throw new Error(`no block ${id}`);
  return found;
}

/**
 * Waits until block `id` is drawn, the view is settled, and the block is drawn in that view.
 * In that order, so that opening the model and fitting the view each have their own time.
 */
export async function drawn(id: string): Promise<HTMLElement> {
  await waitFor(() => node(id));
  await fitted();
  return waitFor(() => node(id));
}

/**
 * Waits until the model is saved and checked and the view is settled. A plan is shown in its
 * own screen, which has no view to fit.
 */
export async function settled(toolbar: HTMLElement) {
  await waitFor(() => expect(within(toolbar).getByRole("status")).toHaveTextContent("Saved"));
  const counts = within(screen.getByRole("region", { name: "Problems" })).getByRole("status");
  await waitFor(() => expect(counts).not.toHaveTextContent("Checking"));
  if (screen.queryByRole("region", { name: "Canvas" }) !== null) await fitted();
}
