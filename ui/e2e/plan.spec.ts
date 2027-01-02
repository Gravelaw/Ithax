/**
 * The Canvas of an optimization model against a real service (AKS-137).
 *
 * A Plan project made on Home opens in the Table view; the product mix of spec 2, entered
 * by pointer (buttons, pickers and typing into fields; no keyboard shortcut), validates
 * with zero issues and saves `variables`, `objective` and `constraints` equal to
 * `benchmarks/product_mix/model.json`. The Diagram view shows the same model, and both
 * views meet WCAG 2.2 AA.
 */
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { openPlan } from "./plans";

const REPOSITORY = dirname(dirname(dirname(fileURLToPath(import.meta.url))));
const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
const benchmark = JSON.parse(
  readFileSync(join(REPOSITORY, "benchmarks", "product_mix", "model.json"), "utf8"),
) as Record<string, unknown>;

async function settled(page: Page): Promise<void> {
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await expect(page.locator(".problems [role=status]")).not.toContainText("Checking");
}

/** Types into a field and leaves it by clicking the screen's title, which commits it. */
async function enter(page: Page, name: string, value: string): Promise<void> {
  const field = page.getByRole("textbox", { name, exact: true });
  await field.fill(value);
  await page.locator("#plan-heading").click();
  await settled(page);
  await expect(field).toHaveValue(value);
}

/** The screen meets WCAG 2.2 AA in both themes. */
async function accessible(page: Page): Promise<void> {
  for (const colorScheme of ["dark", "light"] as const) {
    await page.emulateMedia({ colorScheme });
    expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  }
}

test("the product mix entered by pointer validates with no issues and equals the benchmark", async ({
  page,
  service,
  sent,
}) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  await page.goto(service.url);
  await page.getByRole("button", { name: "New empty project" }).click();
  const dialog = page.getByRole("dialog", { name: "New empty project" });
  await dialog.getByRole("textbox", { name: "Name" }).fill("Product mix");
  await dialog.getByRole("radio", { name: /Plan/ }).check();
  await dialog.getByRole("button", { name: "Create" }).click();
  await expect(page.getByRole("button", { name: "Table" })).toHaveAttribute("aria-pressed", "true");
  await settled(page);
  const pid = decodeURIComponent(new URL(page.url()).hash.split("/").pop() ?? "");

  for (const [index, name] of ["chairs", "tables"].entries()) {
    await page.getByRole("button", { name: "Add decision" }).click();
    await settled(page);
    await enter(page, `Name of decision ${index + 1}`, name);
    // A new decision starts at 0 (issue 1020).
    await expect(page.getByRole("textbox", { name: `Lower bound of ${name}` })).toHaveValue("0");
  }
  await enter(page, "Coefficient of chairs in the goal", "45");
  await enter(page, "Coefficient of tables in the goal", "80");
  for (const [index, [name, chairs, tables, limit]] of [
    ["wood", "5", "20", "400"],
    ["labour", "10", "15", "450"],
  ].entries()) {
    await page.getByRole("button", { name: "Add limit" }).click();
    await settled(page);
    await enter(page, `Name of limit ${index + 1}`, name as string);
    await enter(page, `Coefficient of chairs in ${name}`, chairs as string);
    await enter(page, `Coefficient of tables in ${name}`, tables as string);
    await enter(page, `Limit of ${name}`, limit as string);
  }
  await expect(page.getByText("Maximize 45 × chairs + 80 × tables")).toBeVisible();
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems");
  await expect(page.getByRole("button", { name: "Run", exact: true })).not.toHaveAttribute(
    "aria-disabled",
    "true",
  );

  const saved = (await service.api("GET", `/v1/projects/${pid}/model`)).body as {
    model: Record<string, unknown>;
  };
  for (const key of ["variables", "objective", "constraints"]) {
    expect(saved.model[key], key).toEqual(benchmark[key]);
  }
  const checked = await service.api("POST", `/v1/projects/${pid}/validate`);
  expect((checked.body as { issues: unknown[] }).issues).toEqual([]);
  // Every change went through the documented edits.
  expect(
    sent.some((request) => request.method === "POST" && request.path.endsWith("/model/edits")),
  ).toBe(true);
  await accessible(page);

  // The Diagram view shows the same model; a card opens its row in the Table view.
  await page.getByRole("button", { name: "Diagram" }).click();
  await expect(page.getByRole("button", { name: "chairs decision, continuous ≥ 0" })).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Goal Maximize 45 × chairs + 80 × tables" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "wood 5 × chairs + 20 × tables ≤ 400" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "labour 10 × chairs + 15 × tables ≤ 450" }),
  ).toBeVisible();
  await expect(page.locator(".plan-line")).toHaveCount(6);
  await accessible(page);
  await page.getByRole("button", { name: /^labour/ }).click();
  await expect(page.getByRole("textbox", { name: "Name of limit 2" })).toBeFocused();

  // It runs to a finite best answer: 45 × 24 + 80 × 14.
  await page.getByRole("banner").getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 60_000 });
  await page.getByRole("button", { name: "See the results" }).click();
  await expect(page.locator(".headline-card")).toContainText(/2,?200/);
});

/** A knapsack with ten limits and 100 yes/no decisions: a plan is found at once, and proving one
 * the best takes far longer than a test. */
function hardToProve(more: Record<string, unknown>): Record<string, unknown> {
  let drawn = 814;
  const next = () => {
    drawn = (drawn * 48271) % 2147483647;
    return drawn;
  };
  const names = Array.from({ length: 100 }, (_, index) => `item${index}`);
  const rows = Array.from({ length: 10 }, () =>
    Object.fromEntries(names.map((name) => [name, 1 + (next() % 1000)])),
  );
  const total = (name: string) => rows.reduce((sum, row) => sum + (row[name] ?? 0), 0);
  const values = names.map((name) => [name, Math.floor(total(name) / 10) + (next() % 500)]);
  return {
    format_version: "0.9",
    meta: { name: "Hard to prove" },
    domain: "optimization",
    variables: names.map((id) => ({ id, type: "binary" })),
    objective: { sense: "maximize", linear: Object.fromEntries(values) },
    constraints: rows.map((linear, index) => ({
      id: `room${index}`,
      linear,
      op: "<=",
      rhs: Math.floor(Object.values(linear).reduce((sum, value) => sum + value, 0) / 2),
    })),
    ...more,
  };
}

test("a plan's numbers pasted from a spreadsheet fill its tables, one undo step each (issue 822)", async ({
  page,
  service,
  context,
}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  const pid = await openPlan(page, service, {
    variables: [{ id: "a", type: "continuous", lower: 0 }],
    objective: { sense: "maximize", linear: {} },
    constraints: [],
  });
  await settled(page);
  const paste = async (name: string, text: string) => {
    await page.evaluate((copied) => navigator.clipboard.writeText(copied), text);
    await page.getByRole("textbox", { name, exact: true }).focus();
    await page.keyboard.press("Control+V");
    await settled(page);
  };
  await paste("Name of decision 1", "chairs\ntables\n");
  await paste("Coefficient of chairs in the goal", "45\t80\n");
  await page.getByRole("button", { name: "Add limit" }).click();
  await settled(page);
  await paste("Name of limit 1", "wood\t5\t20\t<=\t400\nlabour\t10\t15\t<=\t450\n");
  const saved = (await service.api("GET", `/v1/projects/${pid}/model`)).body as {
    model: Record<string, unknown>;
  };
  expect(saved.model.constraints).toEqual(benchmark.constraints);
  expect(saved.model.objective).toEqual(benchmark.objective);
  await accessible(page);
  await page.getByRole("button", { name: /^Undo/ }).click();
  await settled(page);
  await expect(page.getByRole("textbox", { name: "Name of limit 1" })).toHaveValue("limit_1");
  await expect(page.getByRole("textbox", { name: "Name of limit 2" })).toHaveCount(0);
});

test("a plan and a trade-off stopped at a limit show what was found, not proven", async ({
  page,
  service,
}) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const created = await service.api("POST", "/v1/projects", {
    name: "Hard to prove",
    domain: "optimization",
  });
  const { id } = created.body as { id: string };
  const count = { id: "count", sense: "minimize", linear: { item0: 1, item1: 1, item2: 1 } };
  await service.api(
    "PUT",
    `/v1/projects/${id}/model`,
    hardToProve({
      solver: { time_limit: "1 s" },
      trade_off: { method: "epsilon_constraint", points: 2, objectives: [count] },
    }),
  );
  const started = await service.api("POST", `/v1/projects/${id}/runs`, {});
  const { run_id } = started.body as { run_id: string };
  await expect
    .poll(
      async () =>
        ((await service.api("GET", `/v1/runs/${run_id}`)).body as { state: string }).state,
      {
        timeout: 60_000,
      },
    )
    .toBe("done");
  await page.goto(service.url);
  await expect(page.getByText("Hard to prove").first()).toBeVisible();
  await page.evaluate((hash) => {
    window.location.hash = hash;
  }, `#/results/${id}/${run_id}`);
  await expect(page.getByRole("heading", { name: "The plan found" })).toBeVisible();
  await expect(page.getByText(/may be better than this one by up to/)).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Proven the best?" })).toBeVisible();
  await expect(
    page.getByText(/came from a solve that ended before it proved its plan the best/),
  ).toBeVisible();
  await accessible(page);
});

test("a number is named, a scenario changes it, and Results compares the two plans (issue 835)", async ({
  page,
  service,
}) => {
  const { variables, objective, constraints } = benchmark;
  await openPlan(page, service, {
    format_version: "0.23",
    variables: variables as unknown[],
    objective,
    constraints: constraints as unknown[],
  });
  await settled(page);
  await page.getByRole("button", { name: "Add parameter" }).click();
  await settled(page);
  await enter(page, "Name of parameter 1", "time");
  await enter(page, "Value of time", "450");
  await enter(page, "Limit of labour", "time");
  // A new name goes where the old one stands.
  await enter(page, "Name of parameter 1", "hours");
  await expect(page.getByRole("textbox", { name: "Limit of labour" })).toHaveValue("hours");
  await enter(page, "Coefficient of tables in the goal", "2 * hours");
  await expect(page.getByText("Maximize 45 × chairs + 2 × hours × tables")).toBeVisible();
  await enter(page, "Coefficient of tables in the goal", "80");
  await page.getByRole("button", { name: "Add scenario" }).click();
  await settled(page);
  await enter(page, "Name of scenario 1", "more");
  await enter(page, "hours in more", "500");
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems");
  await accessible(page);
  await page.getByRole("banner").getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 60_000 });
  await page.getByRole("button", { name: "See the results" }).click();
  const table = page.getByRole("table", { name: "What each scenario reaches" });
  // What a limit is worth is told with the numbers it holds between (issue 1157).
  const worth = page.getByRole("list", { name: "What the limits are worth" });
  await expect(worth.getByRole("listitem")).toHaveText([
    "Raising labour adds 4 to the goal for each unit, while the limit is between 300 and 800.",
    "Raising wood adds 1 to the goal for each unit, while the limit is between 225 and 600.",
  ]);
  await expect(
    table.getByRole("row", { name: "more hours 500 2,400 +200 The best plan" }),
  ).toBeVisible();
  const changed = page.getByRole("table", { name: "2 of 2 decisions differ" });
  await expect(changed.getByRole("row", { name: "chairs 24 32" })).toBeVisible();
  await expect(page.getByText(/It changes chairs from 24 to 32 and tables/)).toBeVisible();
  await table.getByRole("button", { name: "more" }).click();
  await expect(page.getByRole("heading", { name: "The best plan in scenario more" })).toBeVisible();
  await accessible(page);
});
