/**
 * A whole model is written only by the session (issue 262): undo, redo, and Reject and
 * Reject all of an outside change restore a model that was shown, and nothing else writes
 * one. A screen changes the model with edits, clearing included (`remove_setting`,
 * `remove_parameter_field`, `remove_experiment_field`), so its undo step is one edit and
 * the API, the MCP tools and the interface change a model the same way.
 */
import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { describe, expect, it } from "vitest";

const SRC = join(__dirname, "..");
/** The files allowed to send or build a whole-model write, and why. */
const ALLOWED = new Set([
  "api/client.ts", // the client's `putModel`, the request itself
  "canvas/session.ts", // undo, redo, Reject and Reject all
]);
const WHOLE_MODEL = /putModel\(|kind:\s*"model"/;

function sources(folder: string): string[] {
  return readdirSync(folder, { withFileTypes: true }).flatMap((entry) => {
    const path = join(folder, entry.name);
    if (entry.isDirectory()) return sources(path);
    const source = /\.tsx?$/.test(entry.name) && !/\.test\.tsx?$/.test(entry.name);
    return source ? [path] : [];
  });
}

/** The files of `files` (paths under `src`) that write a whole model. */
export function wholeModelWriters(files: readonly [string, string][]): string[] {
  return files.filter(([, text]) => WHOLE_MODEL.test(text)).map(([path]) => path);
}

describe("whole-model writes", () => {
  it("are made only by the session and the client", () => {
    const files = sources(SRC).map(
      (path) => [relative(SRC, path), readFileSync(path, "utf8")] as [string, string],
    );
    const writers = wholeModelWriters(files).filter((path) => !ALLOWED.has(path));
    expect(writers).toEqual([]);
  });

  it("finds a screen that writes one", () => {
    expect(
      wholeModelWriters([
        ["canvas/Field.tsx", 'session.write({ kind: "model", label, model })'],
        ["data/Data.tsx", "client.putModel(pid, model, revision)"],
        ["canvas/Edit.tsx", 'session.write({ kind: "edits", label, edits })'],
      ]),
    ).toEqual(["canvas/Field.tsx", "data/Data.tsx"]);
  });
});
