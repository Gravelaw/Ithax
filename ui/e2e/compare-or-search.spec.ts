/**
 * Options that set what a search changes (issue 824): the clinic that added 2 and 3 doctors to the
 * template with a search, and read two columns that both ran with the number the search found.
 */
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import type { Service } from "./service";

const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

interface Saved {
  model: {
    constraints: unknown[];
    experiments: { id: string; scenarios?: unknown[]; search?: unknown }[];
  };
  model_hash: string;
}

const read = async (service: Service, pid: string) =>
  (await service.api("GET", `/v1/projects/${pid}/model`)).body as Saved;

/** "How many staff do I need?" with an option of one till and one of three, short enough to run. */
async function staffed(service: Service): Promise<string> {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", {
    name: "Clinic",
    template: "how_many_machines",
  });
  const pid = encodeURIComponent((made.body as { id: string }).id);
  const at = { edit: "set_scenario", experiment_id: "base" };
  const added = await service.api("POST", `/v1/projects/${pid}/model/edits`, {
    base_hash: (await read(service, pid)).model_hash,
    edits: [
      { edit: "set_experiment", id: "base", replications: 5 },
      { ...at, id: "one", set: { tills: 1 } },
      { ...at, id: "three", set: { tills: 3 } },
    ],
  });
  expect(added.status).toBe(200);
  return pid;
}

async function open(page: Page, service: Service, pid: string): Promise<void> {
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  await page.evaluate((id) => {
    window.location.hash = `#/experiment/${id}`;
  }, pid);
}

const QUESTION = /^Scenarios one, three set tills, which the search changes too/;

test("the options are compared, or the search is kept, as the user says", async ({
  page,
  service,
}) => {
  const pid = await staffed(service);
  const before = (await read(service, pid)).model;
  await open(page, service, pid);
  const question = page.getByText(QUESTION);
  await expect(question).toBeVisible();
  for (const colorScheme of ["dark", "light"] as const) {
    await page.emulateMedia({ colorScheme });
    expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  }

  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(question).toHaveCount(0);
  await expect(page.locator("#scenarios-heading")).toBeFocused();
  await expect(page.locator(".save-state")).toHaveText("Saved");
  const searched = (await read(service, pid)).model.experiments[0];
  expect(searched?.search).toEqual(before.experiments[0]?.search);
  expect(searched?.scenarios ?? []).toEqual([]);

  await page.getByRole("button", { name: "Undo: leave tills to the search" }).click();
  await expect(question).toBeVisible();
  await page.getByRole("button", { name: "Compare my options" }).click();
  await expect(question).toHaveCount(0);
  await expect(page.locator(".save-state")).toHaveText("Saved");
  const { constraints, experiments } = (await read(service, pid)).model;
  expect(experiments[0]).not.toHaveProperty("search");
  expect(experiments[0]?.scenarios).toEqual(before.experiments[0]?.scenarios);
  // The limit is still the model's: it is never dropped without a word.
  expect(constraints).toEqual(before.constraints);
});

test("a column shows the best found by name where the search replaced the option's value", async ({
  page,
  service,
}) => {
  test.slow(); // two searches of five settings each
  const pid = await staffed(service);
  const started = await service.api("POST", `/v1/projects/${pid}/runs`, { experiment_id: "base" });
  expect(started.status).toBeLessThan(300);
  const rid = (started.body as { run_id: string }).run_id;
  await expect
    .poll(
      async () => ((await service.api("GET", `/v1/runs/${rid}`)).body as { state: string }).state,
      {
        timeout: 90_000,
      },
    )
    .toBe("done");
  await page.goto(service.url);
  await expect(page.locator("#home-heading")).toBeVisible();
  await page.evaluate(
    ([id, run]) => {
      window.location.hash = `#/results/${id}/${run}`;
    },
    [pid, rid],
  );
  const table = page.getByRole("table", { name: /^The average of each measure/ });
  await expect(table.getByRole("columnheader")).toHaveText([
    "Measure",
    /^one \(best found\)5 repeat runs$/,
    /^three \(best found\)5 repeat runs$/,
    "Difference: three (best found) from one (best found)",
  ]);
  await expect(page.getByText(/^The search changed tills in one; tills in three\./)).toBeVisible();
  // The page says which limit kept more tills from being the answer (AJRN-3).
  await expect(
    page.getByText(/which breaks a limit: the busy share at till must be at least 35%/).first(),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: "The search in option three" })).toBeVisible();
  // Results writes through the project's one session, so another screen can undo it (issue 266).
  await page.getByRole("button", { name: "Use trial 4" }).first().click();
  await expect(page.getByText(/^Trial 4's settings are in the model: tills 5\.$/)).toBeVisible();
  await page.evaluate((id) => {
    window.location.hash = `#/experiment/${id}`;
  }, pid);
  await page.getByRole("button", { name: "Undo: use trial 4 in option one" }).click();
  await expect(page.locator(".save-state")).toHaveText("Saved");
  await page.goBack();
  await expect(table).toBeVisible();
  // No heading and no chart row is left with the option's own name for numbers that are not its own.
  for (const name of ["one", "three"]) {
    await expect(page.getByRole("columnheader", { name, exact: true })).toHaveCount(0);
  }
  for (const row of ["one", "three"]) {
    await expect(page.locator("td.mono").getByText(row, { exact: true })).toHaveCount(0);
  }
});
