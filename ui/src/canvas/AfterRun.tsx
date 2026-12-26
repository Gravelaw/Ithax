/**
 * The last run on the canvas (spec 3 "Canvas behaviour", After a run;
 * `docs/design/design-system.md` "After a run"; issue 269): on each block that has them, a ring
 * with its busy share, a chip with its average wait and one that says it is the bottleneck; and a
 * bar that says of which run and option they are, and that they are old once the model changed.
 */
import { WarningIcon } from "@phosphor-icons/react";
import { Panel } from "@xyflow/react";
import type { Finding } from "../api/types";
import { whenText } from "../results/display";
import { unitsOf } from "../results/measureUnits";
import { dependsOnStep, scenariosOf } from "../results/summary";
import type { LastAnswer } from "./ModelAbout";

/** What the last run says of a block. */
export interface RanMark {
  /** The busy share, from 0 to 1, and in words. */
  busy: { share: number; text: string } | null;
  /** The average wait: "4.5 min". */
  wait: string | null;
  isBottleneck: boolean;
  /** Whether the model has changed since. */
  isOld: boolean;
}

const isBottleneck = ({ rule, scenario, component }: Finding, option: string, id: string) =>
  rule === "bottleneck" && scenario === option && component === id;

/** What the run says of each block it has a busy share or a wait of, by the block's id. */
export function ranMarks({ body }: LastAnswer, option: string): Map<string, RanMark> {
  const { summary, findings } = body;
  const units = unitsOf(summary);
  const marks = new Map<string, RanMark>();
  // Numbers that change with the length of the step give no answer (W212).
  if (dependsOnStep(summary)) return marks;
  const metrics = scenariosOf(summary).find(({ id }) => id === option)?.metrics ?? [];
  for (const [name, estimate] of metrics) {
    const [, id, measure] = /^(.+)\.(utilization|wait\.mean)$/.exec(name) ?? [];
    if (id === undefined || id === "model" || estimate.mean === null) continue;
    const mark = marks.get(id) ?? {
      busy: null,
      wait: null,
      isBottleneck: findings.some((finding) => isBottleneck(finding, option, id)),
      isOld: body.model_changed === true,
    };
    const text = units.mean(name, estimate);
    marks.set(
      id,
      measure === "utilization"
        ? { ...mark, busy: { share: estimate.mean, text } }
        : { ...mark, wait: text },
    );
  }
  return marks;
}

/** The marks as a screen reader says them, after the block's name. */
export function ranWords({ busy, wait, isBottleneck, isOld }: RanMark): string {
  return [
    isOld ? "in the last run, before the model changed" : "in the last run",
    ...(busy === null ? [] : [`busy ${busy.text}`]),
    ...(wait === null ? [] : [`average wait ${wait}`]),
    ...(isBottleneck ? ["the bottleneck"] : []),
  ].join(", ");
}

const [RING, TURN] = [7, 2 * Math.PI * 7];

export function RunMarks({ mark }: { mark: RanMark }) {
  const { busy, wait, isOld } = mark;
  const share = Math.min(1, Math.max(0, busy?.share ?? 0));
  const state = `${mark.isBottleneck ? " ran-bottleneck" : ""}${isOld ? " ran-old" : ""}`;
  return (
    <span className={`block-ran small${state}`} aria-hidden="true">
      {busy === null ? null : (
        <span className="ran-busy" title={`Busy ${busy.text} of the time in the last run`}>
          <svg viewBox="0 0 18 18" width="18" height="18" aria-hidden="true">
            <circle cx="9" cy="9" r={RING} className="ring-track" />
            <circle
              cx="9"
              cy="9"
              r={RING}
              className="ring-share"
              strokeDasharray={`${share * TURN} ${TURN}`}
              transform="rotate(-90 9 9)"
            />
          </svg>
          {busy.text}
        </span>
      )}
      {wait === null ? null : (
        <span className="ran-wait" title="The average wait here in the last run">
          wait {wait}
        </span>
      )}
      {mark.isBottleneck ? (
        <span className="ran-tag">
          <WarningIcon size={14} weight="fill" />
          Bottleneck
        </span>
      ) : null}
    </span>
  );
}

/** Which run the marks are of, with its options, and a way to hide them. */
export function AfterRunBar({
  answer,
  options,
  option,
  isShown,
  onOption,
  onShow,
}: {
  answer: LastAnswer;
  options: readonly string[];
  option: string;
  isShown: boolean;
  onOption: (option: string) => void;
  onShow: (isShown: boolean) => void;
}) {
  if (!isShown) {
    return (
      <Panel position="bottom-right" className="after-run">
        <button type="button" className="link" onClick={() => onShow(true)}>
          Show the last run
        </button>
      </Panel>
    );
  }
  return (
    <Panel position="bottom-right" className="after-run small">
      <span>
        {answer.body.model_changed === true
          ? "The model has changed since the run of"
          : "Showing the run of"}{" "}
        {whenText(answer.run.created)}
      </span>
      {options.length > 1 ? (
        <label className="inline-field">
          <span>Option</span>
          <select value={option} onChange={(event) => onOption(event.target.value)}>
            {options.map((id) => (
              <option key={id}>{id}</option>
            ))}
          </select>
        </label>
      ) : null}
      <button type="button" className="link" onClick={() => onShow(false)}>
        Hide the run
      </button>
    </Panel>
  );
}
