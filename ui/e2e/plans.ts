/** Opens a project with a given optimization model on the Canvas, for the tests of its views. */
import type { Page } from "@playwright/test";
import { expect } from "./fixtures";
import type { Service } from "./service";

export async function openPlan(
  page: Page,
  service: Service,
  parts: {
    variables: unknown[];
    objective: unknown;
    constraints: unknown[];
    [key: string]: unknown;
  },
  settings: Record<string, unknown> = {},
): Promise<string> {
  await service.api("PUT", "/v1/settings", {
    interface: { first_start_seen: true, motion: "off", ...settings },
  });
  const made = await service.api("POST", "/v1/projects", { name: "Plan" });
  const pid = encodeURIComponent((made.body as { id: string }).id);
  const path = `/v1/projects/${pid}/model`;
  const { revision } = (await service.api("GET", path)).body as { revision: number };
  const model = {
    format_version: "0.7",
    meta: { name: "Plan" },
    domain: "optimization",
    ...parts,
    run: { target: "local", fidelity: "standard" },
  };
  const put = await service.api("PUT", `${path}?base_revision=${revision}`, model);
  expect(put.status, JSON.stringify(put.body)).toBe(200);
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  await page.evaluate((id) => {
    window.location.hash = `#/canvas/${id}`;
  }, pid);
  await expect(page.locator("#plan-heading")).toBeVisible();
  return pid;
}
