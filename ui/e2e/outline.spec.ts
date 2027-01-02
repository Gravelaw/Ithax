/**
 * The Canvas of a model whose domain has no drawing, against a real service (issue 581):
 * the read-only outline (spec 3 "Canvas behaviour", A domain the Canvas cannot draw).
 *
 * A project of such a domain opens with the notice, lists every component and setting in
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
  models?: {
    id: string;
    model: { components: Entry[]; parameters?: Record<string, { value: unknown }> };
  }[];
}

/** The one domain the service runs that no canvas draws: a model of staff training that feeds
 * a shop. A domain the interface has never heard of is in `OutlineScreen.test.tsx`. */
const chain = (): Written =>
  JSON.parse(
    readFileSync(join(REPOSITORY_ROOT, "tests", "fixtures", "chain_training_shop.json"), "utf8"),
  );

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

test("a chain opens as an outline, read-only, and runs", async ({ page, service }) => {
  const model = chain();
  const id = await open(page, service, model);
  const { revision } = await held(service, id);
  await expect(page.getByRole("note")).toContainText(
    "Ithax cannot draw chain models yet. This is the model as it is written.",
  );
  await expect(page.getByRole("heading", { name: model.meta.name })).toBeVisible();
  for (const [index, inner] of (model.models ?? []).entries()) {
    await page.locator("summary").nth(index).click();
    await listed(page, inner.model.components);
  }

  // Nothing that changes the model: no palette, no field, no block and no picture.
  const canvas = page.locator(".outline-screen");
  await expect(canvas.locator("input, textarea, [contenteditable], [draggable]")).toHaveCount(0);
  // The panes' size menus are the only pickers.
  await expect(canvas.locator("select:not(.pane-sizes select)")).toHaveCount(0);
  await expect(page.locator(".palette, .react-flow")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /^Run options/ })).toHaveCount(0);
  for (const colorScheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme });
    const { violations } = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze();
    expect(violations.map(({ id, nodes }) => [id, nodes.map(({ html }) => html)])).toEqual([]);
  }

  await page.getByRole("banner").getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Runs", level: 1, exact: true })).toBeVisible();
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 120_000 });
  expect((await held(service, id)).revision).toBe(revision);
  await page.getByRole("button", { name: "See the results" }).click();
  await expect(
    page.getByText(/^These are the results of .* the last model of the chain/),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: "Key numbers" })).toBeVisible();
  // The outline gives the answer too (#1064).
  const told = await page.locator(".headline-card").innerText();
  await page.getByRole("navigation").getByRole("button", { name: "Model", exact: true }).click();
  const answer = page.locator(".answer-card");
  await expect(answer.getByRole("heading")).toHaveText(told);
  await answer.getByRole("button", { name: "Hide the run" }).click();
  await expect(answer.getByRole("button", { name: "Show the last run" })).toBeFocused();

  await page.close();
  const checked = spawnSync(
    python(),
    [join(REPOSITORY_ROOT, "tests", "service", "request_log.py"), service.requestLog ?? ""],
    { encoding: "utf8" },
  );
  expect(JSON.parse(checked.stdout).problems).toEqual([]);
  expect(checked.status).toBe(0);
});

test("a plan in a chain sizes a crew that the chain then simulates (#1159)", async ({
  page,
  service,
}) => {
  const path = ["tests", "compat", "models", "0.23", "chain-with-a-plan.json"];
  const model: Written = JSON.parse(readFileSync(join(REPOSITORY_ROOT, ...path), "utf8"));
  await open(page, service, model);
  const crew = page.locator(".outline-row").filter({ hasText: "1 decision and 1 limit" });
  await expect(crew.first()).toBeVisible();
  await expect(page.locator(".outline-main")).toContainText("model crew, variable clerks");
  await page.getByRole("banner").getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 120_000 });
  await page.getByRole("button", { name: "See the results" }).click();
  // By hand: 60 people an hour at 16 a clerk is 3.75, so 4 clerks, at 20 each.
  await expect(
    page.getByRole("list", { name: "What the models passed on" }).getByRole("listitem"),
  ).toHaveText([
    "In crew, people is 60: the average of people.value.final of demand.",
    "In shop, clerks is 4: the decision clerks of crew.",
    "In shop, cost is 80: the goal's value of crew.",
  ]);
  await expect(page.getByText("93.8%").first()).toBeVisible();
});

test("a name selects the row it names, and the details say what names it", async ({
  page,
  service,
}) => {
  await open(page, service, chain());
  await page.locator("summary").first().click();
  const practice = page.locator(".outline-row").filter({
    has: page.locator(".outline-name", { hasText: /^practice$/ }),
  });
  await practice.last().getByRole("button", { name: "trained", exact: true }).click();
  await expect(page.locator(".outline-row.chosen .outline-name")).toHaveText("trained");
  const details = page.getByRole("complementary", { name: "Row details" });
  await expect(details.getByRole("heading", { name: "trained" })).toBeVisible();
  await expect(details.locator(".outline-naming li")).toHaveText(["practice", "service_minutes"]);
  // From the details, by keyboard, the focus goes to the row.
  await details.getByRole("button", { name: "practice", exact: true }).press("Enter");
  await expect(page.locator(".outline-row.chosen .outline-name")).toBeFocused();
  await expect(page.locator(".outline-row.chosen .outline-name")).toHaveText("practice");
  // The details go with the selection, and the keyboard stays on the row's name (#1064).
  await page.keyboard.press("Escape");
  await expect(details).toHaveCount(0);
  await expect(page.locator(".outline-name:focus")).toHaveText("practice");
  await page.locator(".outline-name:focus").press("Enter");
  await details.getByRole("button", { name: "Close the side panel" }).click();
  await expect(details).toHaveCount(0);
  await expect(page.locator(".outline-name:focus")).toHaveText("practice");
});

test("a problem inside a chain's model selects its row", async ({ page, service }) => {
  const model = chain();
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
  const model = chain();
  const id = await open(page, service, model);
  // No edit reaches inside a chain's models, so a script writes the whole model.
  const faster = chain();
  const learning = faster.models?.[0]?.model.parameters?.learning;
  if (learning === undefined) throw new Error("the training has no learning rate");
  learning.value = 0.25;
  const put = await service.api("PUT", `/v1/projects/${id}/model`, faster);
  expect(put.status, JSON.stringify(put.body)).toBe(200);
  await expect(page.locator(".notice").filter({ hasText: "The model was changed" })).toBeVisible();
  const row = page.locator(".outline-row").filter({
    has: page.locator(".outline-name", { hasText: /^training$/ }),
  });
  await row.locator("summary").click();
  await expect(row).toContainText("0.25");
  await expect(row.locator(".mark-chip")).toHaveText("Changed");
  await page.getByRole("button", { name: /^Reject the change to .*training$/ }).click();
  await expect(row).not.toContainText("0.25");
  await expect(row.locator(".mark-chip")).toHaveCount(0);
  expect((await held(service, id)).model.models).toEqual(model.models);
  // Undo takes the Reject back, as on every canvas.
  await page.getByRole("button", { name: /^Undo/ }).click();
  await expect(row).toContainText("0.25");
});

test("in a narrow window the rows, the details and the problems stand one under another", async ({
  page,
  service,
}) => {
  await page.setViewportSize({ width: 640, height: 800 });
  const model = chain();
  const till = model.models?.[1]?.model.components[1];
  if (till === undefined) throw new Error("the shop has no second component");
  const id = await open(page, service, model);
  // Without a problem there is no list to stand anywhere.
  till.params.capacity = -1;
  const put = await service.api("PUT", `/v1/projects/${id}/model`, model);
  expect(put.status, JSON.stringify(put.body)).toBe(200);
  await expect(page.locator(".problem-row").first()).toBeVisible();
  await page.locator(".outline-name").first().click();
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
