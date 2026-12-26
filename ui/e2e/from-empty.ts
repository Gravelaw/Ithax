/**
 * A template's model built from an empty project by pointer (spec 3's M23a acceptance rows for
 * the drug infusion and the epidemic): what both tests share around the drawing itself.
 */
import { spawnSync } from "node:child_process";
import { join } from "node:path";
import type { Page } from "@playwright/test";
import { expect } from "./fixtures";
import { settled, showModel } from "./palette";
import { python, REPOSITORY_ROOT, type Service } from "./service";

interface Written {
  components: { ui?: unknown }[];
  [key: string]: unknown;
}

/** Makes an empty project called as the template and opens its Canvas. */
export async function openEmpty(page: Page, service: Service, template: Written): Promise<string> {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const { name } = template.meta as { name: string };
  const made = await service.api("POST", "/v1/projects", { name, domain: template.domain });
  const { id } = made.body as { id: string };
  await page.goto(service.url);
  await page.getByRole("heading", { name: "Projects" }).waitFor();
  await page.evaluate((pid) => {
    window.location.hash = `#/canvas/${encodeURIComponent(pid)}`;
  }, id);
  await settled(page);
  return id;
}

/** Adds a parameter in the side panel, which the project's name opens on the model. */
export async function addParameter(
  page: Page,
  values: { Id: string; Type: string; Value: string; "Unit (optional)"?: string },
): Promise<void> {
  await showModel(page);
  const form = page.getByRole("form", { name: "Add parameter" });
  if (!(await form.isVisible())) await page.getByText("Add a parameter", { exact: true }).click();
  const { Type, ...typed } = values;
  await form.getByRole("combobox", { name: "Type" }).selectOption(Type);
  for (const [name, value] of Object.entries(typed)) {
    await form.getByRole("textbox", { name, exact: true }).fill(value);
  }
  await form.getByRole("button", { name: "Add parameter" }).click();
  await settled(page);
}

/** Sets the fields of the experiment on the Study screen; a unit goes before its number. */
export async function setExperiment(page: Page, fields: [name: string, value: string][]) {
  await page
    .getByRole("navigation", { name: "Screens" })
    .getByRole("button", { name: "Study" })
    .click();
  await expect(page.getByRole("heading", { name: "base", exact: true })).toBeVisible();
  for (const [name, value] of fields) {
    if (/^(Unit of|Time unit)/.test(name)) {
      await page.getByRole("combobox", { name, exact: true }).selectOption(value);
    } else {
      await page.getByRole("textbox", { name, exact: true }).fill(value);
      await page.locator("#experiment-id-heading").click();
    }
    await expect(page.locator(".save-state")).toHaveText("Saved");
  }
}

/** Checks that the saved model is the template's, but for its places, its format and its
 * description, which no control writes; runs it to its results; and reads the service's log. */
export async function isTemplate(page: Page, service: Service, id: string, template: Written) {
  const plain = ({ format_version: _f, ui: _u, meta, components, ...rest }: Written) => ({
    ...rest,
    meta: { ...(meta as object), description: undefined },
    components: components.map(({ ui: _, ...part }) => part),
  });
  const held = await service.api("GET", `/v1/projects/${id}/model`);
  expect(plain((held.body as { model: Written }).model)).toEqual(plain(template));
  const validated = await service.api("POST", `/v1/projects/${id}/validate`);
  expect((validated.body as { issues: unknown[] }).issues).toEqual([]);

  await page.getByRole("banner").getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 120_000 });
  await page.getByRole("button", { name: "See the results" }).click();
  await expect(page.locator(".headline-card")).toBeVisible();

  await page.close();
  const checked = spawnSync(
    python(),
    [join(REPOSITORY_ROOT, "tests", "service", "request_log.py"), service.requestLog ?? ""],
    { encoding: "utf8" },
  );
  const found = JSON.parse(checked.stdout) as {
    clients: Record<string, number>;
    problems: string[];
  };
  expect(found.problems).toEqual([]);
  expect(checked.status).toBe(0);
  expect(found.clients.ui ?? 0).toBeGreaterThan(20);
}
