/**
 * A Vite plugin that holds the interface's start to a size (issue 267).
 *
 * What every screen loads at start is the entry chunk and the chunks it imports statically.
 * The build fails when their gzipped size passes the budget, or when a package that is to
 * load only when first shown (ECharts and zrender, `src/charts/draw.ts`) is among their
 * modules. Each build prints the sizes, so a change that grows the start says by how much.
 * CI runs the build in its interface job, so the budget is checked on every change.
 */
import { gzipSync } from "node:zlib";
import type { Plugin } from "vite";

export interface Budget {
  /** The most the start's chunks may weigh, gzipped at zlib's default level, in bytes. */
  startGzipBytes: number;
  /** Packages that must not load at start, by their folder under `node_modules`. */
  lazy: readonly string[];
}

/** The parts of a built chunk the budget reads (Rollup's `OutputChunk`). */
export interface BuiltChunk {
  type: "chunk";
  fileName: string;
  isEntry: boolean;
  imports: readonly string[];
  moduleIds: readonly string[];
  code: string;
}

/** A built file: a chunk, or an asset, which the budget leaves out. */
export type Built = BuiltChunk | { type: "asset"; fileName: string };

/** The chunks loaded at start: the entries and what they import statically, in turn. */
export function startChunks(bundle: Readonly<Record<string, Built>>): BuiltChunk[] {
  const chunks = new Map<string, BuiltChunk>();
  for (const item of Object.values(bundle)) {
    if (item.type === "chunk") chunks.set(item.fileName, item);
  }
  const found = new Map<string, BuiltChunk>();
  const waiting = [...chunks.values()].filter((chunk) => chunk.isEntry);
  // bound: each chunk is taken once, and there are finitely many.
  while (waiting.length > 0) {
    const chunk = waiting.pop() as BuiltChunk;
    if (found.has(chunk.fileName)) continue;
    found.set(chunk.fileName, chunk);
    for (const name of chunk.imports) {
      const imported = chunks.get(name);
      if (imported !== undefined) waiting.push(imported);
    }
  }
  return [...found.values()];
}

/** The gzipped size of the start's chunks, in bytes. */
export function startGzipBytes(chunks: readonly BuiltChunk[]): number {
  return chunks.reduce((total, chunk) => total + gzipSync(chunk.code).length, 0);
}

/** Whether `id`, a module's path, is inside the package `name`. */
function inPackage(id: string, name: string): boolean {
  return id.replace(/\\/g, "/").includes(`/node_modules/${name}/`);
}

/** What breaks the budget, in words; none when it holds. */
export function budgetProblems(bundle: Readonly<Record<string, Built>>, budget: Budget): string[] {
  const start = startChunks(bundle);
  const problems: string[] = [];
  if (start.length === 0) problems.push("The build has no entry chunk.");
  const bytes = startGzipBytes(start);
  if (bytes > budget.startGzipBytes) {
    problems.push(
      `The start weighs ${bytes} bytes gzipped, over its budget of ${budget.startGzipBytes}.`,
    );
  }
  for (const name of budget.lazy) {
    const where = start.find((chunk) => chunk.moduleIds.some((id) => inPackage(id, name)));
    if (where !== undefined) {
      problems.push(`${name} loads at start (in ${where.fileName}); it is to load when shown.`);
    }
  }
  return problems;
}

export function bundleBudget(budget: Budget): Plugin {
  return {
    name: "ithax-bundle-budget",
    apply: "build",
    generateBundle(_options, bundle) {
      const built = bundle as unknown as Record<string, Built>;
      const bytes = startGzipBytes(startChunks(built));
      // Printed with every build, so a change that grows the start shows by how much.
      console.log(`Start: ${bytes} bytes gzipped, budget ${budget.startGzipBytes} (issue 267).`);
      const problems = budgetProblems(built, budget);
      if (problems.length > 0) this.error(problems.join("\n"));
    },
  };
}
