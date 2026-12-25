/**
 * End-to-end tests against a real engine service (`e2e/service.ts`) and the built interface
 * (`npm run build` first). One worker: each test starts its own service on its own port.
 * `ITHAX_CHROMIUM` (or, for one release, its old name `LCSIM_CHROMIUM`; #70) names a
 * Chromium to use instead of Playwright's own download.
 */
import { defineConfig, devices } from "@playwright/test";

const executablePath = process.env.ITHAX_CHROMIUM || process.env.LCSIM_CHROMIUM;

export default defineConfig({
  testDir: "e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 90_000,
  reporter: [["list"]],
  use: {
    ...devices["Desktop Chrome"],
    viewport: { width: 1280, height: 800 },
    // Still, so that no check reads a half-faded text; `motion.spec.ts` asks for motion.
    contextOptions: { reducedMotion: "reduce" },
    // CI's interface job runs `npm run e2e -- --trace retain-on-failure` and uploads `test-results/`
    // when a test fails, so a failure that does not repeat (#516) leaves its evidence.
    trace: "off",
    screenshot: "only-on-failure",
    video: "off",
    ...(executablePath ? { launchOptions: { executablePath } } : {}),
  },
});
