/** The pickers of the Experiment screen: a goal's direction, a limit's, and any other choice. */
import { lock, useBusy } from "../canvas/busy";
import { shown } from "../canvas/model";

export const SENSES = [
  ["minimize", "Make it smaller (minimize)"],
  ["maximize", "Make it larger (maximize)"],
] as const;

export const OPS = [
  ["<=", "at most (≤)"],
  [">=", "at least (≥)"],
] as const;

/** A picker whose saved value it does not list still shows that value. */
export function Choice({
  id,
  label,
  value,
  options,
  readOnly,
  onChoose,
  mono,
  empty = "Choose",
  ...said
}: {
  id?: string;
  label: string;
  value: unknown;
  options: readonly (readonly [string, string])[];
  readOnly: boolean;
  onChoose: (value: string) => void;
  mono?: boolean;
  /** What is shown until something is chosen. */
  empty?: string;
  "aria-invalid"?: true;
  "aria-describedby"?: string;
}) {
  const busy = useBusy();
  const current = typeof value === "string" ? value : shown(value);
  return (
    <select
      id={id}
      aria-label={label}
      {...said}
      className={mono ? "mono" : undefined}
      value={current}
      {...lock(readOnly, busy)}
      onChange={(event) => onChoose(event.target.value)}
    >
      {options.some(([option]) => option === current) ? null : (
        <option value={current}>{current === "" ? empty : current}</option>
      )}
      {options.map(([option, words]) => (
        <option key={option} value={option}>
          {words}
        </option>
      ))}
    </select>
  );
}
