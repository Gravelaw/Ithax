/**
 * The planning words of a plan (#1158), set on the screen and solved: two plants make for three
 * months, and the store holds 10. The plan that the shared model file has (562.5) is built from
 * the same plan without any of the words; HiGHS was checked against trying every choice.
 */
import { readFileSync } from "node:fs";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { openPlan } from "./plans";

const FILE = new URL(
  "../../tests/compat/models/0.23/plan-with-planning-words.json",
  import.meta.url,
);

interface Parts {
  variables: Record<string, unknown>[];
  constraints: Record<string, unknown>[];
  objective: Record<string, unknown>;
  sets: Record<string, unknown>;
  [key: string]: unknown;
}

/** The plan of the file with every planning word taken out. */
function plain(): Parts {
  const whole = JSON.parse(readFileSync(FILE, "utf-8")) as Parts;
  const { working: _, ...sets } = whole.sets;
  const variables = whole.variables.map(({ or_zero: _, ...kept }) => kept);
  const constraints = whole.constraints.map(({ soft: _, when: __, ...kept }) => ({
    ...kept,
    terms: (kept.terms as Record<string, unknown>[]).map(
      ({ where: _, index: __, outside: ___, ...term }) => term,
    ),
  }));
  const { parameters, tables, objective } = whole;
  return { format_version: "0.23", parameters, sets, tables, variables, objective, constraints };
}

async function saved(page: Page): Promise<void> {
  await expect(page.locator(".save-state")).toHaveText("Saved");
}

test("a smallest lot, a shut plant, carried stock, a filter and a soft limit are set on screen", async ({
  page,
  service,
}) => {
  const pid = await openPlan(page, service, plain() as never);
  await page.getByRole("checkbox", { name: "make may also be 0" }).click();
  await saved(page);

  // The filter: the south plant does not work in January.
  await page.getByRole("button", { name: "Add filter" }).click();
  await saved(page);
  await page.getByRole("checkbox", { name: /^south, jan in / }).click();
  await saved(page);
  await expect(page.getByText("5 combinations of plants and months")).toBeVisible();

  await page.getByRole("button", { name: "More rules for each limit" }).click();
  const choose = async (name: string | RegExp, value: string) => {
    await page.getByRole("combobox", { name }).selectOption({ label: value });
    await saved(page);
  };
  await choose("What is added of make (term 1) in balance", "those of plants_months_that_count");
  await choose("Which of months is read of stock (term 2) in balance", "the one before");
  const fill = async (name: string, value: string) => {
    const field = page.getByRole("textbox", { name, exact: true });
    await field.fill(value);
    await field.press("Tab");
    await saved(page);
  };
  await fill("What is read of stock (term 2) in balance where there is none", "opening");
  await choose("When shut holds", "only when open is no");
  await fill("Cost of each unit that store is missed by", "overflow_cost");
  await expect(
    page.getByText("For each months: stock[months] ≤ 10, or overflow_cost for each unit missed"),
  ).toBeVisible();
  await expect(page.locator(".problems [role=status]")).toHaveText("No problems");

  const { model } = (await service.api("GET", `/v1/projects/${pid}/model`)).body as {
    model: Parts;
  };
  const text = JSON.stringify(model).replaceAll("plants_months_that_count", "working");
  const file = JSON.parse(readFileSync(FILE, "utf-8")) as Parts;
  for (const key of ["variables", "constraints", "sets"]) {
    expect((JSON.parse(text) as Parts)[key]).toEqual(file[key]);
  }

  await page.getByRole("banner").getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 60_000 });
  await page.getByRole("button", { name: "See the results" }).click();
  await expect(page.getByText(/This plan reaches 562\.5\./)).toBeVisible();
  const limits = page.getByRole("table", { name: /^Limits/ });
  await expect(limits.getByRole("columnheader", { name: /Missed by/ })).toBeVisible();
  await expect(limits.getByRole("row", { name: /^shut\[north,jan\]/ })).toContainText(
    "Did not apply",
  );
});
