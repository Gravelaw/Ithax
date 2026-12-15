/** The bundle budget (issue 267): the start's chunks, their gzipped size and lazy packages. */
import { gzipSync } from "node:zlib";
import { describe, expect, it } from "vitest";
import { type Built, type BuiltChunk, budgetProblems, startChunks, startGzipBytes } from "./budget";

function chunk(fileName: string, fields: Partial<BuiltChunk> = {}): BuiltChunk {
  return {
    type: "chunk",
    fileName,
    isEntry: false,
    imports: [],
    moduleIds: [],
    code: `/* ${fileName} */`,
    ...fields,
  };
}

function bundleOf(...items: Built[]): Record<string, Built> {
  return Object.fromEntries(items.map((item) => [item.fileName, item]));
}

const ENTRY = chunk("index.js", {
  isEntry: true,
  imports: ["shared.js"],
  moduleIds: ["/app/src/main.tsx"],
});
const SHARED = chunk("shared.js", {
  imports: ["index.js"],
  moduleIds: ["/app/node_modules/react/index.js"],
});
const DRAW = chunk("draw.js", {
  moduleIds: ["/app/src/charts/draw.ts", "/app/node_modules/echarts/core.js"],
  code: "x".repeat(5000),
});
const BUDGET = { startGzipBytes: 1000, lazy: ["echarts", "zrender"] };

describe("the bundle budget", () => {
  it("counts the entries and what they import statically, each once", () => {
    const bundle = bundleOf(ENTRY, SHARED, DRAW, { type: "asset", fileName: "a.css" });
    expect(
      startChunks(bundle)
        .map((item) => item.fileName)
        .sort(),
    ).toEqual(["index.js", "shared.js"]);
    expect(startGzipBytes([ENTRY, SHARED])).toBe(
      gzipSync(ENTRY.code).length + gzipSync(SHARED.code).length,
    );
  });

  it("holds when the lazy packages are in a chunk loaded when shown", () => {
    expect(budgetProblems(bundleOf(ENTRY, SHARED, DRAW), BUDGET)).toEqual([]);
  });

  it("fails when a lazy package loads at start, through a static import", () => {
    const eager = { ...SHARED, imports: ["draw.js"] };
    expect(budgetProblems(bundleOf(ENTRY, eager, DRAW), BUDGET)).toEqual([
      "echarts loads at start (in draw.js); it is to load when shown.",
    ]);
    const windows = chunk("w.js", {
      isEntry: true,
      moduleIds: ["C:\\app\\node_modules\\zrender\\lib\\index.js"],
    });
    expect(budgetProblems(bundleOf(windows), BUDGET)).toEqual([
      "zrender loads at start (in w.js); it is to load when shown.",
    ]);
  });

  it("fails when the start passes its budget, and with no entry", () => {
    const heavy = { ...ENTRY, code: Array.from({ length: 4000 }, (_, i) => i).join(",") };
    const bytes = gzipSync(heavy.code).length;
    expect(bytes).toBeGreaterThan(BUDGET.startGzipBytes);
    expect(budgetProblems(bundleOf(heavy, SHARED), BUDGET)).toEqual([
      `The start weighs ${bytes + gzipSync(SHARED.code).length} bytes gzipped, over its budget of 1000.`,
    ]);
    expect(budgetProblems(bundleOf(DRAW), BUDGET)).toEqual(["The build has no entry chunk."]);
  });
});
