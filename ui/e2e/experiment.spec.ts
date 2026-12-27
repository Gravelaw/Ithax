/**
 * The Experiment screen against a real service (AKS-120; the AKS-121 gate).
 *
 * A Process project made on Home has the `base` experiment of a new project (24 h, 0 s, 30
 * repeat runs). Set by pointer on the Experiment screen (pickers, and typing into fields
 * that are committed by clicking elsewhere), the coffee shop's `base` experiment (210 h,
 * 10 h warm-up, so 200 h measured, 30 replications, seed 12345) is saved equal to `examples/coffee_shop.json`'s
 * `experiments`, through `set_experiment` edits only. A scenario is added and removed, and
 * the screen meets WCAG 2.2 AA.
 */
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import type { Service } from "./service";

const REPOSITORY = dirname(dirname(dirname(fileURLToPath(import.meta.url))));
const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
const coffeeShop = JSON.parse(
  readFileSync(join(REPOSITORY, "examples", "coffee_shop.json"), "utf8"),
) as { experiments: unknown[] };

async function settled(page: Page): Promise<void> {
  await expect(page.locator(".save-state")).toHaveText("Saved");
}

/** Types into a field and leaves it by clicking the experiment's title, which commits it. */
async function enter(page: Page, name: string, value: string): Promise<void> {
  const field = page.getByRole("textbox", { name, exact: true });
  await field.fill(value);
  await page.locator("#experiment-id-heading").click();
  await settled(page);
  await expect(field).toHaveValue(value);
}

test("the coffee shop's base experiment set by pointer equals the example's", async ({
  page,
  service,
  sent,
}) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  await page.goto(service.url);
  await page.getByRole("button", { name: "New empty project" }).click();
  const dialog = page.getByRole("dialog", { name: "New empty project" });
  await dialog.getByRole("textbox", { name: "Name" }).fill("Coffee shop");
  await dialog.getByRole("button", { name: "Create" }).click();
  await settled(page);
  const pid = decodeURIComponent(new URL(page.url()).hash.split("/").pop() ?? "");

  await page
    .getByRole("navigation", { name: "Screens" })
    .getByRole("button", { name: "Study" })
    .click();
  await expect(page.getByRole("heading", { name: "base", exact: true })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Run length" })).toHaveValue("24");
  await expect(page.getByRole("combobox", { name: "Unit of Run length" })).toHaveValue("h");

  const before = sent.length;
  await enter(page, "Run length", "210");
  await page.getByRole("combobox", { name: "Unit of Settling-in time" }).selectOption("h");
  await settled(page);
  await enter(page, "Settling-in time", "10");
  await expect(page.getByRole("textbox", { name: "Repeat runs" })).toHaveValue("30");
  await enter(page, "Seed", "12345");

  const saved = (await service.api("GET", `/v1/projects/${pid}/model`)).body as {
    model: { experiments: unknown[] };
  };
  expect(saved.model.experiments).toEqual(coffeeShop.experiments);
  const checked = await service.api("POST", `/v1/projects/${pid}/validate`);
  // The project has an experiment and no blocks, so its one issue is W204 (#95).
  expect(
    (checked.body as { issues: { code: string }[] }).issues.map((issue) => issue.code),
  ).toEqual(["W204"]);
  // Every change was a documented model edit, and only documented routes were used.
  const writes = sent.slice(before).filter((request) => request.method !== "GET");
  expect(writes.length).toBeGreaterThan(0);
  for (const request of writes) {
    expect([`/v1/projects/${pid}/model/edits`, `/v1/projects/${pid}/validate`]).toContain(
      request.path,
    );
  }
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);

  // A scenario: added, shown, then removed; undo puts it back.
  const added = page.getByRole("textbox", { name: "New scenario id" });
  await added.fill("busy_day");
  await page.getByRole("button", { name: "Add scenario" }).click();
  await settled(page);
  await expect(page.getByRole("rowheader", { name: "busy_day" })).toBeVisible();
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  await page.getByRole("button", { name: "Remove scenario busy_day" }).click();
  await settled(page);
  await expect(page.getByRole("rowheader", { name: "busy_day" })).toHaveCount(0);
  await page.getByRole("button", { name: "Undo: remove scenario busy_day" }).click();
  await settled(page);
  await expect(page.getByRole("rowheader", { name: "busy_day" })).toBeVisible();

  // The service that refuses "3 agents" (E111) takes the name offered, and a rename (#798).
  await expect(page.getByText(/Add one in the Parameters panel of the canvas/)).toBeVisible();
  await added.fill("3 agents");
  await added.press("Enter");
  await expect(page.getByRole("alert")).toContainText("“3 agents” cannot be the name");
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  await page.getByRole("button", { name: "Use scenario_3_agents" }).click();
  await settled(page);
  const name = page.getByRole("textbox", { name: "Name of scenario busy_day" });
  await name.fill("quiet_day");
  await name.press("Enter");
  await settled(page);
  const renamed = (await service.api("GET", `/v1/projects/${pid}/model`)).body as {
    model: { experiments: { scenarios: unknown[] }[] };
  };
  expect(renamed.model.experiments[0]?.scenarios).toEqual([
    { id: "quiet_day", set: {} },
    { id: "scenario_3_agents", set: {} },
  ]);
  const after = await service.api("POST", `/v1/projects/${pid}/validate`);
  expect((after.body as { issues: { code: string }[] }).issues.map((issue) => issue.code)).toEqual([
    "W204",
  ]);
});

test("scenarios are put in order by dragging and by keyboard (#715)", async ({ page, service }) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", { name: "Shop", template: "coffee_shop" });
  const pid = encodeURIComponent((made.body as { id: string }).id);
  const read = async () =>
    (await service.api("GET", `/v1/projects/${pid}/model`)).body as {
      model: { experiments: { id: string; scenarios: { id: string }[] }[] };
      model_hash: string;
    };
  const first = await read();
  const experiment = first.model.experiments[0]?.id ?? "";
  const added = await service.api("POST", `/v1/projects/${pid}/model/edits`, {
    base_hash: first.model_hash,
    edits: ["quiet", "usual", "busy"].map((id) => ({
      edit: "set_scenario",
      experiment_id: experiment,
      id,
      set: {},
    })),
  });
  expect(added.status).toBe(200);
  const order = async () =>
    (await read()).model.experiments[0]?.scenarios
      .map(({ id }) => id)
      .filter((id) => ["quiet", "usual", "busy"].includes(id));
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  await page.evaluate((id) => {
    window.location.hash = `#/experiment/${id}`;
  }, pid);
  const row = (name: string) =>
    page
      .getByRole("row")
      .filter({ has: page.getByRole("rowheader", { name: new RegExp(`^${name}\\b`) }) });
  await row("busy").scrollIntoViewIfNeeded();
  await settled(page);

  const handle = await row("busy").locator(".row-handle").boundingBox();
  const target = await row("quiet").boundingBox();
  if (handle === null || target === null) throw new Error("the rows are not drawn");
  const x = handle.x + handle.width / 2;
  await page.mouse.move(x, handle.y + handle.height / 2);
  await page.mouse.down();
  await page.mouse.move(x, target.y + 4, { steps: 4 });
  await expect(row("quiet")).toHaveAttribute("data-lands", "before");
  await page.mouse.up();
  await expect.poll(order).toEqual(["busy", "quiet", "usual"]);

  // One undo step, and then the same by the keyboard, one place at a time.
  await page.getByRole("button", { name: "Undo: move scenario busy" }).click();
  await expect.poll(order).toEqual(["quiet", "usual", "busy"]);
  await settled(page);
  const up = page.getByRole("button", { name: "Move busy up" });
  await up.focus();
  await page.keyboard.press("Enter");
  await expect.poll(order).toEqual(["quiet", "busy", "usual"]);
  await settled(page);
  await expect(up).toBeFocused();
  await page.keyboard.press("Enter");
  await expect.poll(order).toEqual(["busy", "quiet", "usual"]);
  const found = await new AxeBuilder({ page }).withTags(WCAG).analyze();
  expect(found.violations).toEqual([]);
});

test("the experiment is run where it is set up, with today's model among its options (#695)", async ({
  page,
  service,
}) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", { name: "Shop", template: "coffee_shop" });
  const pid = encodeURIComponent((made.body as { id: string }).id);
  const read = async () =>
    (await service.api("GET", `/v1/projects/${pid}/model`)).body as {
      model: { experiments: { id: string; scenarios: { id: string; set: unknown }[] }[] };
      model_hash: string;
    };
  const first = await read();
  const experiment = first.model.experiments[0]?.id ?? "";
  const added = await service.api("POST", `/v1/projects/${pid}/model/edits`, {
    base_hash: first.model_hash,
    edits: [
      { edit: "set_experiment", id: experiment, length: "12 h", replications: 3 },
      { edit: "set_parameter", id: "tills", value: 2, type: "integer", min: 1, max: 5 },
      ...[3, 4, 5].map((tills) => ({
        edit: "set_scenario",
        experiment_id: experiment,
        id: `tills_${tills}`,
        set: { tills },
      })),
    ],
  });
  expect(added.status).toBe(200);
  await page.goto(`${service.url}`);
  await expect(page.locator("#home-heading")).toBeVisible();
  await page.evaluate((hash) => {
    window.location.hash = hash;
  }, `#/experiment/${pid}`);
  await expect(page.getByText(/^The model as written is not among these scenarios/)).toBeVisible();
  await page.getByRole("button", { name: "Add the model as written" }).click();
  await expect(page.getByRole("rowheader", { name: "baseline as written" })).toBeVisible();
  await settled(page);
  expect((await read()).model.experiments[0]?.scenarios.map(({ id }) => id)).toEqual([
    "baseline",
    "tills_3",
    "tills_4",
    "tills_5",
  ]);
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);

  // A press that also saves the value typed starts nothing, and says so; Run has not moved.
  const run = page.getByRole("button", { name: "Run", exact: true });
  await expect(run).toHaveAttribute("aria-disabled", "false");
  await page.getByRole("textbox", { name: "Repeat runs" }).fill("4");
  await run.click();
  await expect(page.getByText(/^Not started: the model was being saved/)).toBeVisible();
  await expect(run).toHaveAttribute("aria-disabled", "false");
  await run.click();
  await expect(page).toHaveURL(/#\/monitor\//);
  await page.getByRole("button", { name: "See the results" }).click();
  // Each option is compared with today's: the later one minus the baseline.
  await expect(page.getByText(/tills_3.*baseline/).first()).toBeVisible();
});

/** A project of the template, opened on its Experiment screen. */
async function openTemplate(page: Page, service: Service, template: string): Promise<string> {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", { name: "Steps", template });
  const { id } = made.body as { id: string };
  await page.goto(service.url);
  await page.getByRole("heading", { name: "Projects" }).waitFor();
  await page.evaluate((pid) => {
    window.location.hash = `#/experiment/${pid}`;
  }, id);
  await expect(page.getByRole("heading", { name: "base", exact: true })).toBeVisible();
  await settled(page);
  return id;
}

for (const domain of ["system_dynamics", "agent"]) {
  test(`a new experiment in a new project has no error (${domain})`, async ({ page, service }) => {
    await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
    const made = await service.api("POST", "/v1/projects", { name: "New", domain });
    const { id } = made.body as { id: string };
    await page.goto(service.url);
    await page.getByRole("heading", { name: "Projects" }).waitFor();
    await page.evaluate((pid) => {
      window.location.hash = `#/experiment/${pid}`;
    }, id);
    await page.getByRole("textbox", { name: "New experiment id" }).fill("short");
    await page.getByRole("button", { name: "Add experiment" }).click();
    await expect(page.getByRole("heading", { name: "short", exact: true })).toBeVisible();
    await settled(page);
    const checked = await service.api("POST", `/v1/projects/${id}/validate`);
    const { issues } = checked.body as { issues: { code: string }[] };
    expect(issues.filter(({ code }) => code.startsWith("E"))).toEqual([]);
  });
}

for (const [template, domain, repeats, step] of [
  ["drug_infusion", "system_dynamics", 0, "0.5"],
  ["epidemic_agents", "agent", 1, "0.05"],
] as const) {
  test(`a new experiment that runs by steps has no problem, and shows its results (${domain})`, async ({
    page,
    service,
  }) => {
    const pid = await openTemplate(page, service, template);
    const held = async () =>
      (
        (await service.api("GET", `/v1/projects/${pid}/model`)).body as {
          model: { time_unit?: string; experiments: Record<string, unknown>[] };
        }
      ).model;
    const [base] = (await held()).experiments;
    // Where every run is the same, nothing asks for repeats or a warm-up.
    await expect(page.getByRole("textbox", { name: "Repeat runs" })).toHaveCount(repeats);
    await expect(page.getByRole("textbox", { name: "Settling-in time" })).toHaveCount(repeats);
    const id = page.getByRole("textbox", { name: "New experiment id" });
    await id.fill("short");
    await page.getByRole("button", { name: "Add experiment" }).click();
    await expect(page.getByRole("heading", { name: "short", exact: true })).toBeVisible();
    await settled(page);
    const { length, time_step } = base ?? {};
    // The service gives a model with chance in it a number of repeats.
    const given = repeats === 0 ? {} : { replications: 30 };
    expect((await held()).experiments[1]).toEqual({ id: "short", length, time_step, ...given });
    await enter(page, "Time step", step);
    if (repeats > 0) await enter(page, "Repeat runs", "3");
    const checked = await service.api("POST", `/v1/projects/${pid}/validate`);
    expect((checked.body as { issues: unknown[] }).issues).toEqual([]);

    const unit = page.getByRole("combobox", { name: "Time unit of the model" });
    await expect(unit).toHaveCount(repeats === 0 ? 1 : 0);
    if (repeats === 0) {
      await unit.selectOption("d");
      await settled(page);
      expect((await held()).time_unit).toBe("d");
      await page.getByRole("button", { name: /^Undo/ }).click();
      await expect(unit).toHaveValue("h");
      await settled(page);
    }
    for (const colorScheme of ["dark", "light"] as const) {
      await page.emulateMedia({ colorScheme });
      expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
    }

    await page.getByRole("banner").getByRole("button", { name: "Run", exact: true }).click();
    await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 120_000 });
    await page.getByRole("button", { name: "See the results" }).click();
    await expect(page.locator(".headline-card")).toBeVisible();
    await expect(page.locator("#main, main").first()).not.toContainText("NaN");
  });
}

test("the search is a form that saves nothing until it is complete (#597)", async ({
  page,
  service,
}) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", { name: "Shop", template: "coffee_shop" });
  const pid = encodeURIComponent((made.body as { id: string }).id);
  const read = async () =>
    (await service.api("GET", `/v1/projects/${pid}/model`)).body as {
      model: Record<string, unknown> & { experiments: { id: string; search?: unknown }[] };
      model_hash: string;
    };
  const first = await read();
  const added = await service.api("POST", `/v1/projects/${pid}/model/edits`, {
    base_hash: first.model_hash,
    edits: [
      { edit: "set_parameter", id: "tills", value: 2, type: "integer", min: 1, max: 5 },
      {
        edit: "set_scenario",
        experiment_id: first.model.experiments[0]?.id,
        id: "busy",
        set: { tills: 3 },
      },
    ],
  });
  expect(added.status).toBe(200);
  const before = await read();
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  await page.evaluate((id) => {
    window.location.hash = `#/experiment/${id}`;
  }, pid);
  const tick = page.getByRole("checkbox", { name: "Search for the best parameter values" });
  await tick.click();
  const form = page.getByRole("form", { name: "Search for the best parameter values" });
  await form.getByRole("button", { name: "Save" }).click();
  await expect(form.getByRole("alert")).toHaveText("Choose what should be best.");
  await expect(form.getByRole("combobox", { name: "What should be best" })).toBeFocused();
  for (const colorScheme of ["dark", "light"] as const) {
    await page.emulateMedia({ colorScheme });
    expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  }
  // Leaving the form writes nothing.
  await form.getByRole("button", { name: "Cancel" }).click();
  await expect(tick).not.toBeChecked();
  expect((await read()).model_hash).toBe(before.model_hash);

  await tick.click();
  await form
    .getByRole("combobox", { name: "What should be best" })
    .selectOption({ label: "till: average wait" });
  await form.getByRole("combobox", { name: "Smaller or larger" }).selectOption("minimize");
  // A parameter with a Min and a Max comes ticked.
  await form.getByRole("checkbox", { name: "tills" }).uncheck();
  await form.getByRole("button", { name: "Save" }).click();
  await expect(form.getByRole("alert")).toHaveText("Tick what may change.");
  await form.getByRole("textbox", { name: "Max of tills" }).fill("4");
  await expect(form.getByText(/^Scenario busy sets tills, which the search changes/)).toBeVisible();
  await form.getByRole("button", { name: "Save" }).click();
  await settled(page);
  await expect(form).toHaveCount(0);
  await expect(page.getByText("tills from 1 to 4")).toBeVisible();
  const saved = (await read()).model;
  expect(saved.objectives).toMatchObject([{ id: "objective_1", sense: "minimize" }]);
  expect(saved.experiments[0]?.search).toEqual({ objective: "objective_1", variables: ["tills"] });
  const checked = await service.api("POST", `/v1/projects/${pid}/validate`);
  const { issues } = checked.body as { issues: { code: string }[] };
  expect(issues.filter(({ code }) => code.startsWith("E"))).toEqual([]);

  // One batch, one undo step.
  await page.getByRole("button", { name: "Undo: set up the search" }).click();
  await settled(page);
  const undone = (await read()).model;
  expect(undone).toEqual(before.model);
});
