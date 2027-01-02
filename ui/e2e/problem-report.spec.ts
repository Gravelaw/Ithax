/**
 * "Save a problem report" in Settings (issue 829) against a real service: the user reads the
 * text, adds a run, and saves the same text to a file, in which the token is not.
 */
import { appendFileSync, readFileSync } from "node:fs";
import { join } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "./fixtures";

test("a problem report is read, then saved as it was read", async ({ page, service, outside }) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", { name: "Mix", template: "product_mix" });
  const pid = (made.body as { id: string }).id;
  const started = await service.api("POST", `/v1/projects/${pid}/runs`, {});
  const rid = (started.body as { run_id: string }).run_id;
  const state = async () =>
    ((await service.api("GET", `/v1/runs/${rid}`)).body as { state: string }).state;
  await expect.poll(state, { timeout: 30_000 }).toBe("done");
  const earlier = "Ab_9".repeat(11).slice(0, 43);
  appendFileSync(
    join(service.configDir, "service.log"),
    `seen ${service.token} and #code=${earlier}\n`,
  );

  await page.goto(service.url);
  await page
    .getByRole("navigation", { name: "Screens" })
    .getByRole("button", { name: "Settings" })
    .click();
  await expect(page.getByText(/^Engines: .*simpy \d/)).toBeVisible();
  await page.getByRole("button", { name: "Save a problem report" }).click();
  const text = page.getByRole("region", { name: "The report" });
  await expect(text).toContainText("Browser: Mozilla/");
  await expect(text).toContainText("seen <removed> and #code=<removed>");
  await page.getByRole("combobox", { name: "Add a run of the project" }).selectOption("Mix");
  await page.getByRole("combobox", { name: "Run", exact: true }).selectOption(rid);
  await expect(text).toContainText(`== The run ${rid} ==`);
  await expect(text).toContainText("== The end of the run's log ==");
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);

  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Save the file" }).click(),
  ]);
  expect(download.suggestedFilename()).toMatch(/^ithax-problem-report-[\dT-]+\.txt$/);
  const held = readFileSync(await download.path(), "utf8");
  expect(held).toBe(await text.locator("pre").textContent());
  for (const secret of [service.token, earlier]) expect(held).not.toContain(secret);
  expect(outside).toEqual([]);
});
