/**
 * "Show results on the model" (issue 269): a switch on the canvas that reads the project's
 * last finished run and hands its numbers to the blocks, with a legend saying which run
 * they are from and how to read the fill.
 */
import { Panel } from "@xyflow/react";
import { useEffect, useId, useState } from "react";
import type { ApiClient } from "../api/client";
import { lastDone, type RunResults, resultsOf } from "./overlay";

export type Overlay =
  | { kind: "off" }
  | { kind: "reading" }
  | { kind: "none" }
  | { kind: "failed" }
  | { kind: "shown"; results: RunResults };

/** The last finished run's results while `on`; read again each time it is turned on. */
export function useRunResults(client: ApiClient, projectId: string, on: boolean): Overlay {
  const [overlay, setOverlay] = useState<Overlay>({ kind: "off" });
  useEffect(() => {
    if (!on) {
      setOverlay({ kind: "off" });
      return;
    }
    let open = true;
    setOverlay({ kind: "reading" });
    const read = async (): Promise<Overlay> => {
      const runs = await client.listRuns(projectId);
      if (runs.kind !== "ok") return { kind: "failed" };
      const run = lastDone(runs.data);
      if (run === null) return { kind: "none" };
      const body = await client.getSummary(run.run_id);
      if (body.kind !== "ok") return { kind: "failed" };
      return {
        kind: "shown",
        results: resultsOf(run.run_id, body.data.summary, body.data.findings),
      };
    };
    void read().then((found) => {
      if (open) setOverlay(found);
    });
    return () => {
      open = false;
    };
  }, [client, projectId, on]);
  return overlay;
}

function legend(overlay: Overlay): string | null {
  switch (overlay.kind) {
    case "off":
      return null;
    case "reading":
      return "Reading the last run…";
    case "none":
      return "No finished run yet: run the model to see its results here.";
    case "failed":
      return "The last run's results could not be read.";
    case "shown": {
      const { run, scenario } = overlay.results;
      const option = scenario === null ? "" : `, option ${scenario}`;
      return `From run ${run}${option}. The stronger a block's fill, the busier it was.`;
    }
  }
}

export function OverlayPanel({
  on,
  onToggle,
  overlay,
}: {
  on: boolean;
  onToggle: (on: boolean) => void;
  overlay: Overlay;
}) {
  const id = useId();
  const text = legend(overlay);
  return (
    <Panel position="top-right" className="overlay-panel">
      <label className="overlay-switch" htmlFor={id}>
        <input
          id={id}
          type="checkbox"
          checked={on}
          onChange={(event) => onToggle(event.target.checked)}
        />
        Show results on the model
      </label>
      {text === null ? null : (
        <p className="overlay-legend small" role="status">
          {text}
        </p>
      )}
    </Panel>
  );
}
