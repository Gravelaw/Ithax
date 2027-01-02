/**
 * Every issue that a broken model can hold, as the Model screen says it (spec 3 "Plain words";
 * issue 596): a sentence in the screen's words, with the code, the path and the service's own
 * message under "Details". The issues are the service's, kept in `worded-issues.json`, which
 * `tests/test_ui_fixtures.py` holds to what the service says; here its answer is replaced by
 * them, so that one look finds all of a kind of model.
 */
import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import type { Service } from "./service";

interface Issue {
  code: string;
  severity: string;
  path: string;
  message: string;
  hint: string;
}

const FIXTURE = new URL("../src/test/worded-issues.json", import.meta.url);
const { bases, cases } = JSON.parse(readFileSync(FIXTURE, "utf8")) as {
  bases: Record<string, Record<string, unknown>>;
  cases: { base: string; set: Record<string, unknown>; remove: string[]; issues: Issue[] }[];
};
/** How many problems a page of the list has. */
const PAGE = 25;
/** What no main text holds: a path, a code, a key of the file, or the word "spec". */
const CODE = /\/\w+\/|\b[EW]\d{3}\b|\bspec\b|\b(params|variables|objectives|constraints)\b/;

/** Codes whose sentences name something that only the broken model holds: these have that model. */
const NAMES_WHAT_IT_HOLDS = [
  "process E125",
  "process E132",
  "process E162",
  "process W501",
  "process W213",
  "process W214",
  "process W215",
  "process W216",
  "agents E110",
  "indexed E110",
];

/** A model, and the first issue of each code that breaking it gives. */
interface Group {
  name: string;
  model: Record<string, unknown>;
  issues: Issue[];
}

const GROUPS = Object.entries(bases).map(([name, model]): Group => {
  const found = new Map<string, Issue>();
  for (const { issues } of cases.filter(({ base }) => base === name)) {
    for (const issue of issues) {
      const isOwn = NAMES_WHAT_IT_HOLDS.includes(`${name} ${issue.code}`);
      if (!isOwn && !found.has(issue.code)) found.set(issue.code, issue);
    }
  }
  return { name, model, issues: [...found.values()] };
});

/** The first broken model of a kind that gives an issue of a code, as the fixture says it. */
function broken(which: string): Group {
  const [base = "", code] = which.split(" ");
  const one = cases.find(
    (it) => it.base === base && it.issues.some((issue) => issue.code === code),
  );
  if (one === undefined) throw new Error(`the fixture has no case of ${which}`);
  const model = structuredClone(bases[base] ?? {});
  const holder = (path: string) => {
    const parts = path.slice(1).split("/");
    const last = parts.pop() ?? "";
    let held = model;
    for (const part of parts) held = held[part] as Record<string, unknown>;
    return { held, last };
  };
  for (const [path, value] of Object.entries(one.set)) {
    const { held, last } = holder(path);
    held[last] = value;
  }
  for (const path of one.remove) {
    const { held, last } = holder(path);
    delete held[last];
  }
  return { name: `broken ${base} (${code})`, model, issues: one.issues };
}

async function open(page: Page, service: Service, { model, issues }: Group): Promise<void> {
  await service.api("PUT", "/v1/settings", { interface: { first_start_seen: true } });
  const made = await service.api("POST", "/v1/projects", { name: "Shop" });
  const { id } = made.body as { id: string };
  const path = `/v1/projects/${id}/model`;
  const saved = await service.api("PUT", path, model);
  expect(saved.status, JSON.stringify(saved.body)).toBe(200);
  await page.route(`**/v1/projects/${id}/validate`, async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...(await response.json()), issues } });
  });
  await page.goto(service.url);
  await page.getByRole("heading", { name: "Projects" }).waitFor();
  await page.evaluate((hash) => {
    window.location.hash = hash;
  }, `#/canvas/${id}`);
  await expect(page.locator(".problems [role=status]").first()).toContainText(/error|warning/);
}

for (const group of [...GROUPS, ...NAMES_WHAT_IT_HOLDS.map(broken)]) {
  test(`every problem of a ${group.name} model is in plain words, its code under Details`, async ({
    page,
    service,
  }) => {
    const { issues } = group;
    expect(issues.length).toBeGreaterThan(0);
    await open(page, service, group);
    const rows = page.locator(".problem-rows > li");
    const next = page.locator(".problem-pages").getByRole("button", { name: /^Next/ });
    // A page at a time, errors before warnings, as the list has them.
    const isWarning = (issue: Issue) => Number(issue.severity !== "error");
    issues.sort((a, b) => isWarning(a) - isWarning(b));
    for (const [at, issue] of issues.entries()) {
      if (at > 0 && at % PAGE === 0) await next.click();
      const row = rows.filter({ hasText: `${issue.code} at ${issue.path}` });
      await expect(row).toHaveCount(1);
      const main = await row.getByRole("button").innerText();
      expect(main).not.toMatch(CODE);
      expect.soft(main).not.toContain(issue.message);
      const details = row.locator(".issue-details");
      await expect(details.getByText(issue.message)).toBeHidden();
      await details.locator("summary").click();
      await expect(details.getByText(issue.message)).toBeVisible();
      await expect(details.getByText(`${issue.code} at ${issue.path}`)).toBeVisible();
    }
    const problems = await new AxeBuilder({ page }).include(".problems").analyze();
    expect(problems.violations).toEqual([]);
  });
}
