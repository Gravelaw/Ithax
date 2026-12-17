/**
 * The results of the last finished run drawn on the canvas, while "Show results on the
 * model" is on (issue 269; `docs/research/spec-3-results-visualization.md`, "Canvas overlay
 * after a run"): each block's busy share and average queue from the run's summary, its fill
 * from light to strong by how busy it is, and the bottleneck named in words. Colour is
 * never the only cue: the numbers and the word are on the block.
 */
import type { Finding, Run, Summary } from "../api/types";
import { scenariosOf } from "../results/summary";

export interface BlockResult {
  /** The share of time it was busy, 0 to 1; `null` for a block with no busy share. */
  busy: number | null;
  /** Its average queue length; `null` for a block with no queue. */
  queue: number | null;
  bottleneck: boolean;
}

export interface RunResults {
  run: string;
  /** The option the numbers are from, when the run compared several. */
  scenario: string | null;
  blocks: Map<string, BlockResult>;
}

/** The fill step of a busy share: 1 (light) to 4 (strong), 0 for none. */
export function busyStep(busy: number | null): 0 | 1 | 2 | 3 | 4 {
  if (busy === null) return 0;
  if (busy >= 0.85) return 4;
  if (busy >= 0.7) return 3;
  if (busy >= 0.5) return 2;
  return 1;
}

/** The newest `done` run among `runs`, by its end. */
export function lastDone(runs: readonly Run[]): Run | null {
  let found: Run | null = null;
  for (const run of runs) {
    if (run.state !== "done" || run.ended === null) continue;
    if (found === null || (found.ended ?? "") < run.ended) found = run;
  }
  return found;
}

/**
 * Each block's numbers from the summary's first scenario (`<id>.utilization` and
 * `<id>.queue_length.mean`), and the blocks the `bottleneck` finding names in it.
 */
export function resultsOf(run: string, summary: Summary, findings: readonly Finding[]): RunResults {
  const scenarios = scenariosOf(summary);
  const first = scenarios[0];
  const blocks = new Map<string, BlockResult>();
  const entry = (id: string) => {
    const found = blocks.get(id) ?? { busy: null, queue: null, bottleneck: false };
    blocks.set(id, found);
    return found;
  };
  for (const [name, estimate] of first?.metrics ?? []) {
    const dot = name.indexOf(".");
    if (dot < 1 || estimate.mean === null) continue;
    const [id, measure] = [name.slice(0, dot), name.slice(dot + 1)];
    if (measure === "utilization") entry(id).busy = estimate.mean;
    if (measure === "queue_length.mean") entry(id).queue = estimate.mean;
  }
  for (const finding of findings) {
    if (finding.rule !== "bottleneck" || finding.component === null) continue;
    if (first !== undefined && finding.scenario !== null && finding.scenario !== first.id) continue;
    entry(finding.component).bottleneck = true;
  }
  return { run, scenario: scenarios.length > 1 ? (first?.id ?? null) : null, blocks };
}

/** A block's numbers in words, as the block shows them: "Busy 90% · Avg queue 4.2". */
export function resultText(result: BlockResult): string {
  const parts: string[] = [];
  if (result.busy !== null) parts.push(`Busy ${Math.round(result.busy * 100)}%`);
  if (result.queue !== null)
    parts.push(
      `Avg queue ${result.queue < 10 ? result.queue.toFixed(1) : Math.round(result.queue)}`,
    );
  return parts.join(" · ");
}
