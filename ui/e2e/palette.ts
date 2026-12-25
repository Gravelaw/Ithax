/**
 * Shared canvas helpers for the end-to-end specs: a block's locator, the wait for a saved and
 * checked model, and `drop`, the one way a spec drags a palette item onto the canvas.
 */
import type { Locator, Page } from "@playwright/test";
import { typeName } from "../src/canvas/model";
import { expect } from "./fixtures";

export function block(page: Page, id: string): Locator {
  return page.locator(`.react-flow__node[data-id="${id}"]`);
}

export async function settled(page: Page): Promise<void> {
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await expect(page.locator(".problems [role=status]")).not.toContainText("Checking");
}

/** Drags the palette item for `type` onto the canvas at (x, y) and waits for block `id`. */
export async function drop(
  page: Page,
  type: string,
  x: number,
  y: number,
  id: string,
): Promise<void> {
  const pane = page.locator(".react-flow__pane");
  const item = page.getByRole("button", { name: typeName(type), exact: true });
  // A drop was once lost with no block made, cause unknown (#516): the canvas ignores a drop
  // while it is busy, and the palette offers no drag then (a button that is off, `aria-disabled`). So wait for both to say they take
  // one, as the product shows it, before dragging.
  await expect(page.locator(".canvas-screen")).toHaveAttribute("aria-busy", "false");
  await expect(item).toBeEnabled();
  await item.dragTo(pane, { targetPosition: { x, y } });
  await expect(block(page, id)).toBeVisible();
  await settled(page);
}
