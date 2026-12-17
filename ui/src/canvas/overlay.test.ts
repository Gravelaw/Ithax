/** The last run's results on the canvas (issue 269): the numbers, the fill and the words. */
import { describe, expect, it } from "vitest";
import { aRun, LINE_FINDINGS, lineSummary } from "../test/runs";
import { busyStep, lastDone, resultsOf, resultText } from "./overlay";

describe("the canvas's results overlay", () => {
  it("reads each block's busy share, queue and the bottleneck from the run", () => {
    const results = resultsOf("r1", lineSummary(), LINE_FINDINGS);
    expect(results.scenario).toBeNull();
    expect(results.blocks.get("weld")).toEqual({ busy: 0.901, queue: null, bottleneck: true });
    expect(results.blocks.get("cut")).toEqual({ busy: 0.6, queue: null, bottleneck: false });
    // `model.wip.mean` names no block's busy share or queue.
    expect(results.blocks.has("model")).toBe(false);
  });

  it("takes the first option of a comparison, and names it", () => {
    const summary = lineSummary();
    const scenarios = summary.scenarios as Record<string, unknown>;
    summary.scenarios = { faster: scenarios.default, ...scenarios };
    const findings = LINE_FINDINGS.map((finding) => ({ ...finding, scenario: "default" }));
    const results = resultsOf("r1", summary, findings);
    expect(results.scenario).toBe("faster");
    // The bottleneck finding is of the other option, so it is not drawn.
    expect(results.blocks.get("weld")?.bottleneck).toBe(false);
  });

  it("fills light to strong by busy share, and says the numbers in words", () => {
    expect([null, 0.2, 0.5, 0.7, 0.85, 1].map(busyStep)).toEqual([0, 1, 2, 3, 4, 4]);
    expect(resultText({ busy: 0.901, queue: 4.24, bottleneck: true })).toBe(
      "Busy 90% · Avg queue 4.2",
    );
    expect(resultText({ busy: null, queue: 12.6, bottleneck: false })).toBe("Avg queue 13");
    expect(resultText({ busy: null, queue: null, bottleneck: false })).toBe("");
  });

  it("reads the newest finished run", () => {
    const runs = [
      aRun({ run_id: "a", ended: "2026-11-08T10:00:00Z" }),
      aRun({ run_id: "b", ended: "2026-11-09T10:00:00Z" }),
      aRun({ run_id: "c", state: "failed", ended: "2026-11-10T10:00:00Z" }),
    ];
    expect(lastDone(runs)?.run_id).toBe("b");
    expect(lastDone([])).toBeNull();
  });
});
