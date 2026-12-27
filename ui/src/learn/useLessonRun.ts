/**
 * A run a lesson started, followed until it has ended (spec 4 "Learn and Build modes", Run it and
 * Before and after; issue 598): its state, and its summary once it is done.
 */
import { useEffect, useState } from "react";
import type { ApiClient } from "../api/client";
import { FINAL_STATES, type RunState, type SummaryBody } from "../api/types";
import { useRunFeed } from "../canvas/useSession";

/** How long after an answer it is asked again, where no event may come to say so. */
const ASK_AGAIN_MS = 3000;

export interface LessonRun {
  id: string;
  /** `null` until it is known, and `"gone"` where the service will not give the run or what it
   * found. */
  state: RunState | "gone" | null;
  /** What it found, once it is done. */
  body: SummaryBody | null;
}

export function useLessonRun(client: ApiClient, pid: string, rid: string | null): LessonRun | null {
  const { changes } = useRunFeed(client, pid);
  const [found, setFound] = useState<LessonRun | null>(null);
  const run =
    rid === null ? null : found?.id === rid ? found : { id: rid, state: null, body: null };
  const isEnded = run !== null && (run.body !== null || run.state === "gone" || failed(run));
  // biome-ignore lint/correctness/useExhaustiveDependencies: a run event asks for the run again
  useEffect(() => {
    if (rid === null || isEnded) return;
    let open = true;
    let timer = 0;
    const ask = async () => {
      const read = await client.getRun(rid);
      const state = read.kind === "ok" ? read.data.state : null;
      const summary = state === "done" ? await client.getSummary(rid) : null;
      if (!open) return;
      // A refusal is an answer: asking again would give the same.
      if (read.kind === "refused" || summary?.kind === "refused") {
        setFound({ id: rid, state: "gone", body: null });
        return;
      }
      if (state !== null) {
        setFound({ id: rid, state, body: summary?.kind === "ok" ? summary.data : null });
      }
      // The events may be lost, and an answer may fail.
      if (summary?.kind !== "ok") timer = window.setTimeout(ask, ASK_AGAIN_MS);
    };
    void ask();
    return () => {
      open = false;
      window.clearTimeout(timer);
    };
  }, [client, rid, changes, isEnded]);
  return run;
}

/** Whether the run ended without an answer. */
export function failed({ state }: LessonRun): boolean {
  return state !== null && state !== "done" && FINAL_STATES.some((final) => final === state);
}
