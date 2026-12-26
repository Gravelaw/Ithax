/**
 * The remote target from the interface, against a real service whose `ssh` is the stand-in of
 * the remote target's tests (issue 591; the target itself runs against a real sshd in
 * `tests/runs/test_remote_sshd.py`): the host is checked and saved in Settings, and once it is
 * in use a run is sent to it by the choice beside Run, and shows its results.
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { test as base, expect } from "./fixtures";
import { python, REPOSITORY_ROOT, startService } from "./service";

const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
const HOST = "testhost";

const test = base.extend<{ hasHost: boolean }>({
  hasHost: [false, { option: true }],
  service: async ({ hasHost }, use, info) => {
    const remote = { destination: HOST, python: python(), folder: info.outputPath("host") };
    const service = await startService({
      standInSsh: true,
      settings: {
        interface: { first_start_seen: true },
        ...(hasHost ? { remote } : {}),
      },
    });
    try {
      await use(service);
    } finally {
      await service.stop();
    }
  },
});

test("the remote host is checked and saved in Settings (issue 591)", async ({
  page,
  service,
}, info) => {
  await page.goto(service.url);
  await page
    .getByRole("navigation", { name: "Screens" })
    .getByRole("button", { name: "Settings" })
    .click();
  const remote = page.getByRole("row", { name: /^remote/ });
  await expect(remote).toContainText("No host set");
  const host = page.getByRole("textbox", { name: "Host", exact: true });
  await host.fill("unreachable");
  await page.getByRole("button", { name: "Check the host" }).click();
  await expect(page.getByText(/^The host cannot run models: ssh could not connect/)).toBeVisible();
  await host.fill(HOST);
  await page.getByRole("textbox", { name: "Python there" }).fill(python());
  await page.getByRole("button", { name: "Check the host" }).click();
  await expect(page.getByText(/^The host can run models, with \d+ processors?\.$/)).toBeVisible({
    timeout: 30_000,
  });
  await page.screenshot({ path: info.outputPath("settings.png"), fullPage: true });
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([]);
  await page.getByRole("button", { name: "Save the host" }).click();
  await expect(remote).toContainText(HOST);
  await expect(page.getByText(/^Until the engine service starts again, no host/)).toBeVisible();
  await page.getByRole("button", { name: "Remove the host" }).click();
  await expect(remote).toContainText("No host set");
});

test.describe("with a host in use", () => {
  test.use({ hasHost: true });

  test("a run goes to the host that is chosen beside Run, and shows its results (issue 591)", async ({
    page,
    service,
  }, info) => {
    const model = JSON.parse(
      readFileSync(join(REPOSITORY_ROOT, "examples", "three_machine_line.json"), "utf8"),
    );
    const made = await service.api("POST", "/v1/projects", { name: "Line" });
    const { id } = made.body as { id: string };
    expect((await service.api("PUT", `/v1/projects/${id}/model`, model)).status).toBe(200);
    const bodies: unknown[] = [];
    page.on("request", (request) => {
      if (request.method() === "POST" && request.url().endsWith("/runs")) {
        bodies.push(request.postDataJSON());
      }
    });
    await page.goto(service.url);
    const open = (screen: string) =>
      page.evaluate((hash) => {
        window.location.hash = hash;
      }, `#/${screen}/${id}`);
    const start = async () => {
      const button = page.getByRole("banner").getByRole("button", { name: "Run", exact: true });
      await expect(button).not.toHaveAttribute("aria-disabled", "true");
      await button.click();
      await expect(page.locator(".state-badge")).toHaveText("Done", { timeout: 60_000 });
    };
    const hostOf = async () => {
      const runs = (await service.api("GET", `/v1/projects/${id}/runs`)).body;
      return (runs as { target: string; host: string }[]).at(-1);
    };

    await open("canvas");
    await page.getByRole("button", { name: "Run options" }).click();
    const picker = page.getByRole("combobox", { name: "Run on" });
    await expect(picker).toHaveValue("local");
    await page.screenshot({ path: info.outputPath("canvas.png") });
    await start();
    expect(bodies.at(-1)).toEqual({ experiment_id: "base" });
    expect((await hostOf())?.target).toBe("local");

    await open("experiment");
    await picker.selectOption({ label: HOST });
    await start();
    expect(bodies.at(-1)).toEqual({ experiment_id: "base", target: "remote" });
    expect(await hostOf()).toMatchObject({ target: "remote", host: HOST });
    await page.getByRole("button", { name: "See the results" }).click();
    await expect(page.getByRole("heading", { name: "Key numbers" })).toBeVisible();
  });
});
