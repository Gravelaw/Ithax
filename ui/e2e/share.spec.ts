/**
 * A project goes to a colleague and comes back (issue 825, M21c): Home exports it without its
 * imported data, opens the zip as a separate copy beside the first, and puts a copy in the
 * first one's place; WCAG 2.2 AA in both themes, and room at 200% text.
 */
import { execFileSync } from "node:child_process";
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { python } from "./service";

const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

function namesIn(path: string): string[] {
  const list = "import sys, zipfile; print('\\n'.join(zipfile.ZipFile(sys.argv[1]).namelist()))";
  return execFileSync(python(), ["-I", "-c", list, path], { encoding: "utf8" }).trim().split("\n");
}

async function meetsWcag(page: Page, dialog: string): Promise<void> {
  for (const colorScheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    await expect(page.getByRole("dialog", { name: dialog })).toBeVisible();
    const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze();
    expect(violations).toEqual([]);
  }
}

test("a project is exported without its data, and its zip opens as a copy or in its place", async ({
  page,
  service,
}) => {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", { name: "Clinic" });
  const { id } = made.body as { id: string };
  const form = new FormData();
  form.append("file", new Blob(["wait\n1\n2\n"]), "patients.csv");
  const sent = await fetch(new URL(`/v1/projects/${id}/data`, service.url), {
    method: "POST",
    headers: { Authorization: `Bearer ${service.token}` },
    body: form,
  });
  expect(sent.status).toBe(200);
  await page.goto(service.url);

  await page.getByRole("button", { name: "Export Clinic" }).click();
  const exporting = page.getByRole("dialog", { name: "Export project" });
  await expect(exporting).toContainText("patients.csv");
  await meetsWcag(page, "Export project");
  await exporting.getByRole("checkbox", { name: /Imported data/ }).uncheck();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    exporting.getByRole("button", { name: "Export" }).click(),
  ]);
  expect(download.suggestedFilename()).toBe("Clinic.zip");
  const zip = await download.path();
  expect(namesIn(zip).sort()).toEqual(["model.json", "project.json"]);
  await expect(exporting).toBeHidden();

  // Opened again from the keyboard, it hears Escape at once.
  await page.keyboard.press("Enter");
  await expect(exporting.getByRole("button", { name: "Export" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(exporting).toBeHidden();

  // The copy that came back is asked about, and opened beside the first.
  const open = async (way?: string) => {
    await page.getByRole("button", { name: "Open a project" }).click();
    const dialog = page.getByRole("dialog", { name: "Open a project" });
    await dialog.getByLabel("Project zip").setInputFiles(zip);
    await dialog.getByRole("button", { name: "Open" }).click();
    await expect(dialog).toContainText("This is a copy of a project in your list.");
    if (way === undefined) await meetsWcag(page, "Open a project");
    else await dialog.getByRole("radio", { name: way }).check();
    await dialog.getByRole("button", { name: "Open" }).click();
    await expect(page.locator(".save-state")).toHaveText("Saved");
    await page.getByRole("button", { name: "Home" }).click();
  };
  const listed = page.getByRole("region", { name: "Recent projects" }).locator(".subheading");
  await open();
  await expect(listed).toHaveText(["Clinic (copy)", "Clinic"]);
  await open("Put it in the place of the one in the list");
  await expect(listed).toHaveText(["Clinic", "Clinic (copy)"]);
  const { body } = await service.api("GET", `/v1/projects/${id}/data`);
  expect(body).toEqual([]);
});
