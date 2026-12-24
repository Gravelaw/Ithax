/**
 * The Python the interface's tests run the service's code with: `ITHAX_PYTHON` (or, for one
 * release, its old name `LCSIM_PYTHON`; #70), else the repository's `.venv`, else `python3`.
 */
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

export const REPOSITORY_ROOT = dirname(dirname(dirname(dirname(fileURLToPath(import.meta.url)))));

export function python(): string {
  const named = process.env.ITHAX_PYTHON || process.env.LCSIM_PYTHON;
  if (named) return named;
  const windows = process.platform === "win32";
  const venv = join(REPOSITORY_ROOT, ".venv", windows ? "Scripts" : "bin", "python");
  return existsSync(venv) ? venv : "python3";
}
