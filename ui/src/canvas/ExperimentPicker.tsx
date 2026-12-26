/** Which experiment Run takes (spec 3 "Canvas behaviour", Run): the picker of the run's options. */
import type { Experiment } from "../api/types";

/** The experiment shown: the one chosen, else `base`, else the first. */
export function experimentShown(
  listed: readonly Experiment[],
  chosen: string | null,
): Experiment | undefined {
  return (
    listed.find((item) => item.id === chosen) ??
    listed.find((item) => item.id === "base") ??
    listed[0]
  );
}

export function ExperimentPicker({
  listed,
  shown,
  onChoose,
}: {
  listed: readonly Experiment[];
  /** The id of the experiment shown; none when the model has none. */
  shown: string | undefined;
  onChoose: (id: string) => void;
}) {
  return (
    <label className="experiment-picker">
      <span className="muted small">Experiment</span>
      <select
        className="mono"
        value={shown ?? ""}
        onChange={(event) => onChoose(event.target.value)}
      >
        {listed.map((item) => (
          <option key={item.id} value={item.id}>
            {item.id}
          </option>
        ))}
      </select>
    </label>
  );
}
