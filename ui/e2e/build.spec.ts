/**
 * Spec 4's M9/M10 acceptance row "A Build-mode user without data reaches a completed run
 * changing only parameters" (AKS-124), against a real service and the built interface.
 *
 * From the first start: Home's Build opens the form; the first answer, "How long will
 * people or items wait?", and "No, I will estimate" make the coffee shop from its template
 * and open "Your numbers" (issue 599), where every number is changed; Run, the Run monitor to
 * Done, and Results. Then:
 *
 * - the saved model equals the template's `model.json` except `meta` (the project's name
 *   and template of origin) and the places those numbers name, and no data file was imported;
 * - the service's own request log (`tests/service/logged_service.py`) holds only routes of
 *   spec 3's endpoint table, none refused (`tests/service/request_log.py`), as for the
 *   pointer-only test; the page sent nothing but `/v1` requests to the service.
 *
 * Also: the form meets WCAG 2.2 AA in both themes, and works from the keyboard alone.
 */
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { test as base, expect } from "./fixtures";
import { galleryTitles } from "./gallery";
import { python, REPOSITORY_ROOT, type Service, startService } from "./service";

const logged = base.extend<{ service: Service }>({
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

const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

type Model = Record<string, unknown> & {
  meta: Record<string, unknown>;
  parameters: Record<string, { value: unknown }>;
  components: { id: string; params: Record<string, unknown> }[];
};

const EVERY = "A customer arrives every …";
const SERVING = "Serving one customer takes …";
const TILLS = "… tills are open";

function setIn(model: Model, id: string, setting: string, value: unknown): void {
  const found = model.components.find((component) => component.id === id);
  if (found === undefined) throw new Error(`no ${id}`);
  found.params[setting] = value;
}

const template = JSON.parse(
  readFileSync(join(REPOSITORY_ROOT, "templates", "coffee_shop", "model.json"), "utf8"),
) as Model;

async function accessible(page: Page): Promise<void> {
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
}

async function settled(page: Page): Promise<void> {
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await expect(page.locator(".problems [role=status]")).not.toContainText("Checking");
}

logged.setTimeout(240_000);

logged(
  "a Build-mode user without data reaches a completed run changing only the numbers asked for",
  async ({ page, service, sent, outside }) => {
    const requests: string[] = [];
    page.on("request", (request) => requests.push(request.url()));

    await page.goto(service.url);
    await page
      .getByRole("dialog", { name: "Welcome" })
      .getByRole("button", { name: "Continue" })
      .click();
    await expect(page.locator(".gallery .card")).toHaveCount((await galleryTitles(service)).length);
    await page.getByRole("button", { name: /^Build/ }).click();
    await expect(page.getByRole("heading", { name: "Build a model" })).toBeVisible();
    const first = page.getByRole("group", { name: "Step 1 of 2: What do you want to find out?" });
    await expect(first.getByRole("radio")).toHaveCount(6);
    await accessible(page);

    await first.getByRole("radio", { name: /How long will people or items wait\?/ }).check();
    await expect(first).toContainText("Opens: Coffee shop queue");
    await page.getByRole("radio", { name: /No, I will estimate/ }).check();
    await expect(page.getByRole("textbox", { name: "Project name" })).toHaveValue(
      "Coffee shop queue",
    );
    await page.getByRole("button", { name: "Continue" }).click();

    // "Your numbers": each number the template asks for, in a sentence.
    await expect(page.getByRole("heading", { name: "Your numbers", level: 2 })).toBeFocused();
    const pid = decodeURIComponent(new URL(page.url()).hash.split("/").pop() ?? "");
    expect(new URL(page.url()).hash).toBe(`#/numbers/${pid}`);
    const field = (name: string) => page.getByRole("textbox", { name });
    await expect(field(EVERY)).toHaveValue("2");
    await expect(field(SERVING)).toHaveValue("1.5");
    await expect(field(TILLS)).toHaveValue("1");
    await accessible(page);
    // Its model opens with the parameters shown, once: a panel closed stays so on coming back.
    await page.getByRole("button", { name: "Open the model" }).click();
    await expect(page.getByRole("heading", { name: "Model" })).toBeAttached();
    await settled(page);
    await expect(page.locator(".problems [role=status]")).toHaveText("No problems");
    await expect(page.getByRole("heading", { name: "Parameters" })).toBeVisible();
    await page.getByRole("button", { name: "Close the side panel" }).click();
    const rail = page.getByRole("navigation", { name: "Screens" });
    await rail.getByRole("button", { name: "Settings" }).click();
    await rail.getByRole("button", { name: "Model" }).click();
    await settled(page);
    await expect(page.locator(".side-sheet")).toBeHidden();
    await page.getByRole("banner").getByRole("button", { name: "Your numbers" }).click();

    // Every number is changed, the last one with Run pressed straight after.
    await field(EVERY).fill("3");
    await field(SERVING).fill("2 minutes");
    await field(TILLS).fill("2");
    const run = page.getByRole("main").getByRole("button", { name: "Run", exact: true });
    await run.click();
    await expect(page.getByRole("heading", { name: "Runs", level: 1, exact: true })).toBeVisible();

    // Only the places the inputs name changed.
    const stored = (await service.api("GET", `/v1/projects/${pid}/model`)).body as {
      model: Model;
    };
    const wanted = structuredClone(template);
    wanted.meta = { ...template.meta, name: "Coffee shop queue", template: "coffee_shop" };
    setIn(wanted, "arrivals", "interarrival", { dist: "exponential", mean: "3 min" });
    setIn(wanted, "till", "service", { dist: "exponential", mean: "2 min" });
    wanted.parameters.tills = { ...template.parameters.tills, value: 2 };
    expect(stored.model).toEqual(wanted);
    expect((await service.api("GET", `/v1/projects/${pid}/data`)).body).toEqual([]);

    // Follow it to Done, then Results.
    await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 120_000 });
    await page.getByRole("button", { name: "See the results" }).click();
    await expect(page.locator(".headline-card")).toBeVisible();
    await expect(page.locator(".results-footer")).toContainText("Model: Coffee shop queue");
    await expect(page.getByRole("rowheader", { name: "till: average wait" })).toBeVisible();

    // The service's log: only documented routes, none refused.
    await page.close();
    const checked = spawnSync(
      python(),
      [join(REPOSITORY_ROOT, "tests", "service", "request_log.py"), service.requestLog ?? ""],
      { encoding: "utf8" },
    );
    const found = JSON.parse(checked.stdout) as {
      clients: Record<string, number>;
      routes: Record<string, number>;
      problems: string[];
    };
    console.log(`request log: ${JSON.stringify(found)}`);
    expect(found.problems).toEqual([]);
    expect(checked.status).toBe(0);
    expect(found.clients.ui ?? 0).toBeGreaterThan(10);
    for (const route of [
      "GET /v1/templates",
      "POST /v1/projects",
      "POST /v1/projects/{pid}/model/edits",
      "POST /v1/projects/{pid}/runs",
      "GET /v1/runs/{rid}/events",
      "GET /v1/runs/{rid}/summary",
    ]) {
      expect(Object.keys(found.routes)).toContain(route);
    }
    // No file was imported: Build mode never requires a data file. (The one data route in
    // the log is the test's own listing above, which found none.)
    expect(Object.keys(found.routes).filter((route) => route.includes("/data"))).toEqual([
      "GET /v1/projects/{pid}/data",
    ]);

    const origin = new URL(service.origin);
    for (const url of requests) {
      expect(new URL(url).host, url).toBe(origin.host);
      expect(new URL(url).pathname.startsWith("/v1/"), url).toBe(true);
    }
    const api = requests.filter((url) => !new URL(url).pathname.startsWith("/v1/ui/"));
    expect(api.length).toBe(sent.length);
    expect(outside).toEqual([]);
  },
);

base("a Build-mode user with a file fills in a number from it", async ({ page, service }) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  await page.goto(service.url);
  await page.getByRole("button", { name: /^Build/ }).click();
  await page.getByRole("radio", { name: /How long will people or items wait\?/ }).check();
  await page.getByRole("radio", { name: /Yes, import a file/ }).check();
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByText(/It fills in/)).toContainText(EVERY);
  const gaps = Array.from({ length: 60 }, (_, at) => (-3 * Math.log((at + 0.5) / 60)).toFixed(3));
  await page.getByLabel("Import CSV, Excel or Parquet").setInputFiles({
    name: "gaps.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(`gap\n${gaps.join("\n")}\n`),
  });
  await page.getByRole("button", { name: "Fit a distribution" }).click();
  await page.getByRole("combobox", { name: "What gap is in" }).selectOption("min");
  await expect(page.getByRole("combobox", { name: "Block setting" })).toHaveValue(
    "arrivals/interarrival",
  );
  await page.getByRole("radio", { name: /Use the data as it is/ }).check();
  await page.getByRole("button", { name: "Use it" }).click();
  // Back, with the column in the sentence's blank.
  await expect(page.getByRole("heading", { name: "Your numbers", level: 2 })).toBeVisible();
  await expect(page.locator(".number-line").first()).toContainText("as in gap of gaps.csv");
  await accessible(page);
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 120_000 });
});

base("a plan's numbers do not come from a file, which is said", async ({ page, service }) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  await page.goto(service.url);
  await page.getByRole("button", { name: /^Build/ }).click();
  await page.getByRole("radio", { name: /What mix, plan or rota is best\?/ }).check();
  await page.getByRole("radio", { name: /A product mix/ }).check();
  await page.getByRole("radio", { name: /Yes, import a file/ }).check();
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByText(/do not come from a file/)).toBeVisible();
  await page.getByRole("textbox", { name: "A chair earns £…" }).fill("50");
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 60_000 });
});

for (const scheme of ["light", "dark"] as const) {
  base(`the Build form meets WCAG 2.2 AA in the ${scheme} theme`, async ({ page, service }) => {
    await page.emulateMedia({ colorScheme: scheme });
    await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
    await page.goto(service.url);
    await expect(page.locator(".gallery .card")).toHaveCount((await galleryTitles(service)).length);
    await page.getByRole("button", { name: /^Build/ }).click();
    await page.getByRole("radio", { name: /What mix, plan or rota is best\?/ }).check();
    await expect(page.getByRole("group", { name: "Which of these?" })).toBeVisible();
    await accessible(page);
  });
}

base("the Build form works from the keyboard alone", async ({ page, service }) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  await page.goto(service.url);
  await expect(page.getByRole("heading", { name: "What would you like to do?" })).toBeVisible();
  const build = page.getByRole("button", { name: /^Build/ });
  // Build is available once the templates are listed.
  await expect(page.locator(".gallery .card")).toHaveCount((await galleryTitles(service)).length);
  await expect(build).not.toHaveAttribute("aria-disabled", "true");
  await build.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Build a model" })).toBeFocused();
  await expect(page.getByText("Opens: Coffee shop queue")).toBeVisible();
  // Tab into the first group, arrows choose, Space takes the focused answer.
  await page.keyboard.press("Tab");
  await expect(page.getByRole("radio", { name: /How long will people/ })).toBeFocused();
  await page.keyboard.press("Space");
  for (let press = 0; press < 5; press += 1) await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("radio", { name: /What mix, plan or rota/ })).toBeChecked();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("radio", { name: /A product mix/ })).toBeFocused();
  await page.keyboard.press("Space");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("radio", { name: /Yes, import a file/ })).toBeFocused();
  await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("radio", { name: /No, I will estimate/ })).toBeChecked();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("textbox", { name: "Project name" })).toHaveValue("Product mix");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Continue" })).toBeFocused();
  await page.keyboard.press("Enter");
  // "Your numbers", from its heading to its last button.
  await expect(page.getByRole("heading", { name: "Your numbers", level: 2 })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("textbox", { name: "A chair earns £…" })).toBeFocused();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Run", exact: true })).toBeFocused();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  // A plan opens in the Table view: its decisions, goal and limits are its parameters.
  await expect(page.getByRole("textbox", { name: "Name of decision 1" })).toHaveValue("chairs");
  await expect(page.getByRole("button", { name: "Table", exact: true })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
});
