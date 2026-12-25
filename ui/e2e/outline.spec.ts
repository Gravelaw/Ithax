/**
 * The Canvas of a model whose domain has no drawing, against a real service (issue 581):
 * the read-only outline (spec 3 "Canvas behaviour", A domain the Canvas cannot draw).
 *
 * A project of each such domain opens with the notice, lists every component and setting in
 * words, offers nothing that changes the model, and runs; an outside write is named and
 * marked, and Reject restores it; the service's log holds only documented routes.
 */
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { test as base, expect } from "./fixtures";
import { python, REPOSITORY_ROOT, type Service, startService } from "./service";

const test = base.extend<{ service: Service }>({
  // biome-ignore lint/correctness/noEmptyPattern: Playwright's fixture signature
  service: async ({}, use) => {
    const service = await startService({ requestLog: true });
    try {
      await use(service);
    } finally {
      await service.stop();
    }
  },
});

interface Entry {
  id: string;
  params: Record<string, unknown>;
}
interface Written {
  domain: string;
  meta: { name: string };
  components?: Entry[];
  models?: { id: string; model: { components: Entry[] } }[];
}

const DOMAINS = [
  ["system dynamics", ["templates", "drug_infusion", "model.json"]],
  ["agent", ["templates", "epidemic_agents", "model.json"]],
  ["chain", ["tests", "fixtures", "chain_training_shop.json"]],
] as const;
const written = (path: readonly string[]): Written =>
  JSON.parse(readFileSync(join(REPOSITORY_ROOT, ...path), "utf8"));

/** Makes a project of `model` and opens its Canvas. */
async function open(page: Page, service: Service, model: Written): Promise<string> {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", {
    name: model.meta.name,
    domain: model.domain,
  });
  const { id } = made.body as { id: string };
  const put = await service.api("PUT", `/v1/projects/${id}/model`, model);
  expect(put.status, JSON.stringify(put.body)).toBe(200);
  await page.goto(service.url);
  await page.getByRole("heading", { name: "Projects" }).waitFor();
  await page.evaluate((pid) => {
    window.location.hash = `#/canvas/${encodeURIComponent(pid)}`;
  }, id);
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems");
  return id;
}

/** The model as the service holds it now. */
async function held(service: Service, id: string): Promise<{ revision: number; model: Written }> {
  return (await service.api("GET", `/v1/projects/${id}/model`)).body as never;
}

/** One edit, sent as a script would. */
async function script(service: Service, id: string, edit: object): Promise<void> {
  const { revision: base_revision } = await held(service, id);
  const body = { base_revision, edits: [edit] };
  const edited = await service.api("POST", `/v1/projects/${id}/model/edits`, body);
  expect(edited.status, JSON.stringify(edited.body)).toBe(200);
}

const words = (name: string) => {
  const text = name.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
};

/** Each component's row, by its place in the file, holds its name and every setting's. */
async function listed(page: Page, entries: readonly Entry[]): Promise<void> {
  const main = page.locator(".outline-main");
  for (const { id, params } of entries) {
    const row = main.locator(".outline-row").filter({
      has: page.getByRole("button", { name: id, exact: true }).and(page.locator(".outline-name")),
    });
    await expect(row.last()).toBeVisible();
    for (const [name, value] of Object.entries(params)) {
      await expect(row.last().getByText(words(name), { exact: true }).first()).toBeVisible();
      if (typeof value === "string") await expect(row.last()).toContainText(value);
    }
  }
}

for (const [domain, path] of DOMAINS) {
  test(`a ${domain} model opens as an outline, read-only, and runs`, async ({ page, service }) => {
    const model = written(path);
    const id = await open(page, service, model);
    const { revision } = await held(service, id);
    await expect(page.getByRole("note")).toContainText(
      `Ithax cannot draw ${domain} models yet. This is the model as it is written.`,
    );
    await expect(page.getByRole("heading", { name: model.meta.name })).toBeVisible();
    for (const [index, inner] of (model.models ?? []).entries()) {
      await page.locator("summary").nth(index).click();
      await listed(page, inner.model.components);
    }
    await listed(page, model.components ?? []);

    // Nothing that changes the model: no palette, no field, no block and no picture.
    const canvas = page.locator(".outline-screen");
    await expect(canvas.locator("input, textarea, [contenteditable], [draggable]")).toHaveCount(0);
    // The panes' size menus are the only pickers.
    await expect(canvas.locator("select:not(.pane-sizes select)")).toHaveCount(0);
    await expect(page.locator(".palette, .react-flow")).toHaveCount(0);
    await expect(page.locator(".canvas-tools .experiment-picker")).toHaveCount(
      domain === "chain" ? 0 : 1,
    );
    for (const colorScheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme });
      const { violations } = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
        .analyze();
      expect(violations.map(({ id, nodes }) => [id, nodes.map(({ html }) => html)])).toEqual([]);
    }

    await page.getByRole("banner").getByRole("button", { name: "Run", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Run monitor" })).toBeVisible();
    await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 120_000 });
    expect((await held(service, id)).revision).toBe(revision);

    await page.close();
    const checked = spawnSync(
      python(),
      [join(REPOSITORY_ROOT, "tests", "service", "request_log.py"), service.requestLog ?? ""],
      { encoding: "utf8" },
    );
    expect(JSON.parse(checked.stdout).problems).toEqual([]);
    expect(checked.status).toBe(0);
  });
}

test("a name selects the row it names, and the details say what names it", async ({
  page,
  service,
}) => {
  await open(page, service, written(DOMAINS[0][1]));
  const flow = page.locator(".outline-row").filter({ hasText: "$infusion_rate" });
  await flow.getByRole("button", { name: "body" }).click();
  await expect(page.locator(".outline-row.chosen .outline-name")).toHaveText("body");
  const details = page.getByRole("complementary", { name: "Row details" });
  await expect(details.getByRole("heading", { name: "body" })).toBeVisible();
  await expect(details.locator(".outline-naming li")).toHaveText(["infusion", "elimination_flow"]);
  // From the details, by keyboard, the focus goes to the row.
  await details.getByRole("button", { name: "infusion", exact: true }).press("Enter");
  await expect(page.locator(".outline-row.chosen .outline-name")).toBeFocused();
  await expect(page.locator(".outline-row.chosen .outline-name")).toHaveText("infusion");
});

test("a problem inside a chain's model selects its row", async ({ page, service }) => {
  const model = written(DOMAINS[2][1]);
  const id = await open(page, service, model);
  const till = model.models?.[1]?.model.components[1];
  if (till === undefined) throw new Error("the shop has no second component");
  till.params.capacity = -1;
  const put = await service.api("PUT", `/v1/projects/${id}/model`, model);
  expect(put.status, JSON.stringify(put.body)).toBe(200);
  await page.locator(".problem-row").first().click();
  await expect(page.locator(".outline-row.chosen .outline-name")).toHaveText("till");
  await expect(page.locator(".outline-row.chosen")).toBeInViewport();
});

test("a script's write is named and marked, and Reject restores the model", async ({
  page,
  service,
}) => {
  const model = written(DOMAINS[0][1]);
  const id = await open(page, service, model);
  await script(service, id, { edit: "set_setting", id: "bag", path: "/initial", value: "500" });
  await expect(page.locator(".notice").filter({ hasText: "The model was changed" })).toBeVisible();
  const row = page.locator(".outline-row").filter({
    has: page.locator(".outline-name", { hasText: /^bag$/ }),
  });
  await expect(row).toContainText("500");
  await expect(row.locator(".mark-chip")).toHaveText("Changed");
  await page.getByRole("button", { name: "Reject the change to block bag" }).click();
  await expect(row).toContainText("1000");
  await expect(row.locator(".mark-chip")).toHaveCount(0);
  expect((await held(service, id)).model.components).toEqual(model.components);
  // Undo takes the Reject back, as on every canvas.
  await page.getByRole("button", { name: /^Undo/ }).click();
  await expect(row).toContainText("500");
});

test("in a narrow window the rows, the details and the problems stand one under another", async ({
  page,
  service,
}) => {
  await page.setViewportSize({ width: 640, height: 800 });
  await open(page, service, written(DOMAINS[1][1]));
  const boxes = await Promise.all(
    [".outline-main", ".outline-side", ".problems"].map((part) => page.locator(part).boundingBox()),
  );
  for (const [index, box] of boxes.slice(1).entries()) {
    const above = boxes[index];
    expect(box?.y).toBeGreaterThanOrEqual((above?.y ?? 0) + (above?.height ?? Number.NaN) - 1);
  }
  const wide = await page.locator(".main").evaluate((main) => main.scrollWidth - main.clientWidth);
  expect(wide).toBe(0);
});
