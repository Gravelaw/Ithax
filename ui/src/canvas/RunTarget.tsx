/**
 * Where the next run goes, chosen beside Run once a remote host is in use (spec 3 "Run monitor,
 * Results and Settings", Settings; issue 591). It starts at the model's own `run.target`, and a
 * run sends a target only when another was chosen.
 */
import { useEffect, useState } from "react";
import type { ApiClient } from "../api/client";
import type { Model, RunTarget } from "../api/types";
import { targetOf } from "../experiment/runCount";

export interface TargetChoice {
  /** The remote host that runs go to until the service restarts; `null` with none. */
  host: string | null;
  /** The target picked; `null` until one is. */
  picked: RunTarget | null;
  choose: (target: RunTarget) => void;
}

export function useRunTarget(client: ApiClient): TargetChoice {
  const [host, setHost] = useState<string | null>(null);
  const [picked, setPicked] = useState<RunTarget | null>(null);
  useEffect(() => {
    let open = true;
    void client.getSystem().then((system) => {
      if (open && system.kind === "ok") setHost(system.data.remote_host ?? null);
    });
    return () => {
      open = false;
    };
  }, [client]);
  return { host, picked, choose: setPicked };
}

/** The target that a run of `model` sends: the one picked, unless it is the model's own. */
export function targetSent({ picked }: TargetChoice, model: Model): RunTarget | null {
  return picked === targetOf(model) ? null : picked;
}

export function RunTargetPicker({ choice, model }: { choice: TargetChoice; model: Model }) {
  const { host, picked, choose } = choice;
  if (host === null) return null;
  const own = targetOf(model);
  const isOther = own !== "local" && own !== "remote";
  return (
    <label className="experiment-picker">
      <span className="muted small">Run on</span>
      <select
        value={picked ?? String(own)}
        onChange={(event) => choose(event.target.value as RunTarget)}
      >
        <option value="local">this computer</option>
        <option value="remote">{host}</option>
        {isOther ? <option disabled>{String(own)}</option> : null}
      </select>
    </label>
  );
}
