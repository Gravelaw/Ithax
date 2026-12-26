/**
 * Starts a real engine service for an end-to-end test, the way a user does: through the
 * launcher (`python -m ithax.launcher --print-url`), with temporary configuration and data
 * folders and the built interface (`ui/dist`), and stops it after the test with SIGTERM,
 * waiting until `service.json` is gone (spec 3 "Discovery").
 *
 * With `requestLog`, the service is started first as `tests/service/logged_service.py`
 * (the service with every call that reaches it logged to `requestLog`, AKS-121), and the
 * launcher then finds it running, as it finds any running service.
 *
 * A stop that does not end within 30 s prints the service's log (`service.log`, and the
 * logged service's own) before the folder is removed, so a CI failure shows where the
 * service was stuck: the service writes every thread's traceback there 20 s after the
 * signal (#158).
 *
 * The Python is `python()`'s of `src/test/python.ts`.
 */
import { execFileSync, spawn } from "node:child_process";
import {
  closeSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  openSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { delimiter, join } from "node:path";
import { python, REPOSITORY_ROOT } from "../src/test/python";

export { python, REPOSITORY_ROOT };

const UI = join(REPOSITORY_ROOT, "ui");

export interface Service {
  /** The address the launcher printed: `http://127.0.0.1:<port>/v1/ui/#token=<token>`. */
  url: string;
  origin: string;
  token: string;
  configDir: string;
  dataDir: string;
  /** The service's request log, when started with `requestLog` (one JSON line per call). */
  requestLog?: string;
  /** Requests a test makes itself, as a script would. */
  api(method: string, path: string, body?: unknown): Promise<{ status: number; body: unknown }>;
  stop(): Promise<void>;
}

/** Prints the service's logs to standard error, for a stop that did not end (#158). */
function showLogs(folder: string, configDir: string): void {
  for (const log of [join(configDir, "service.log"), join(folder, "logged-service.log")]) {
    if (!existsSync(log)) continue;
    console.error(`--- ${log} ---\n${readFileSync(log, "utf8")}--- end of ${log} ---`);
  }
}

/** Starts the logged service and waits until `service.json` names it. */
async function startLogged(
  folder: string,
  configDir: string,
  args: string[],
  log: string,
): Promise<void> {
  const output = openSync(join(folder, "logged-service.log"), "a");
  const child = spawn(
    python(),
    [join(REPOSITORY_ROOT, "tests", "service", "logged_service.py"), ...args],
    {
      detached: true,
      stdio: ["ignore", output, output],
      env: { ...process.env, ITHAX_TEST_REQUEST_LOG: log },
    },
  );
  child.unref();
  closeSync(output);
  const file = join(configDir, "service.json");
  const deadline = Date.now() + 60_000;
  while (!existsSync(file)) {
    if (child.exitCode !== null)
      throw new Error(`the logged service exited with ${child.exitCode}`);
    if (Date.now() > deadline) throw new Error("the logged service wrote no service.json in 60 s");
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  if (JSON.parse(readFileSync(file, "utf8")).pid !== child.pid) {
    throw new Error("service.json names another service than the logged one");
  }
}

/** A service whose settings hold `settings` when it starts, as a restart reads them; with
 * `standInSsh`, its `ssh` is the stand-in of the remote target's tests
 * (`tests/runs/fake_ssh.py`), which runs each command on this machine. */
export interface ServiceOptions {
  requestLog?: boolean;
  settings?: Record<string, unknown>;
  standInSsh?: boolean;
}

/** `PATH` with a folder first whose `ssh` is the stand-in. */
function pathWithSsh(folder: string): string {
  const bin = join(folder, "bin");
  mkdirSync(bin);
  const script = join(REPOSITORY_ROOT, "tests", "runs", "fake_ssh.py");
  writeFileSync(join(bin, "ssh"), `#!/bin/sh\nexec "${python()}" "${script}" "$@"\n`, {
    mode: 0o755,
  });
  return `${bin}${delimiter}${process.env.PATH ?? ""}`;
}

export async function startService(options: ServiceOptions = {}): Promise<Service> {
  const dist = join(UI, "dist");
  if (!existsSync(join(dist, "index.html"))) {
    throw new Error("ui/dist has no index.html: run `npm run build` before the end-to-end tests");
  }
  const folder = mkdtempSync(join(tmpdir(), "ithax-e2e-"));
  const configDir = join(folder, "config");
  const dataDir = join(folder, "data");
  const args = [
    "--config-dir",
    configDir,
    "--data-dir",
    dataDir,
    "--ui-dir",
    dist,
    "--idle-minutes",
    "10",
  ];
  if (options.settings !== undefined) {
    mkdirSync(configDir, { recursive: true });
    writeFileSync(join(configDir, "settings.json"), JSON.stringify(options.settings));
  }
  const env = options.standInSsh ? { ...process.env, PATH: pathWithSsh(folder) } : process.env;
  const requestLog = options.requestLog ? join(folder, "requests.jsonl") : undefined;
  if (requestLog) await startLogged(folder, configDir, args, requestLog);
  const printed = execFileSync(python(), ["-m", "ithax.launcher", ...args, "--print-url"], {
    encoding: "utf8",
    env,
    timeout: 60_000,
  });
  const url = printed.trim().split("\n").pop() ?? "";
  const { port, token, pid } = JSON.parse(readFileSync(join(configDir, "service.json"), "utf8"));
  if (url !== `http://127.0.0.1:${port}/v1/ui/#token=${token}`) {
    throw new Error(`the launcher printed '${url}'`);
  }
  const origin = `http://127.0.0.1:${port}`;
  return {
    url,
    origin,
    token,
    configDir,
    dataDir,
    ...(requestLog ? { requestLog } : {}),
    async api(method, path, body) {
      const response = await fetch(origin + path, {
        method,
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        ...(body === undefined ? {} : { body: JSON.stringify(body) }),
      });
      return { status: response.status, body: await response.json() };
    },
    async stop() {
      try {
        process.kill(pid, "SIGTERM");
      } catch {
        // Already gone.
      }
      const deadline = Date.now() + 30_000;
      while (existsSync(join(configDir, "service.json")) && Date.now() < deadline) {
        await new Promise((resolve) => setTimeout(resolve, 100));
      }
      const left = existsSync(join(configDir, "service.json"));
      if (left) showLogs(folder, configDir);
      rmSync(folder, { recursive: true, force: true });
      if (left) throw new Error("the service did not remove service.json when stopped");
    },
  };
}
