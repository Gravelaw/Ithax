/**
 * The last run on the canvas (spec 3 "Canvas behaviour", After a run;
 * `docs/design/design-system.md` "After a run"; issues 269, 1064): in each block that has them, a
 * ring with its busy share, a line with its average wait or the items that arrived or went out, and
 * a chip on the edge of the bottleneck. The card that says which run they are of: `AnswerCard`.
 */
import { WarningIcon } from "@phosphor-icons/react";
import type { Finding } from "../api/types";
import { unitsOf } from "../results/measureUnits";
import { dependsOnStep, scenariosOf } from "../results/summary";
import type { LastAnswer } from "./ModelAbout";

/** What the last run says of a block. */
export interface RanMark {
  /** The busy share, from 0 to 1, and in words. */
  busy: { share: number; text: string } | null;
  /** The average wait: "4.5 min". */
  wait: string | null;
  /** The items a source made or a sink took out: "2,880 arrived". */
  items: string | null;
  isBottleneck: boolean;
  /** Whether the model has changed since. */
  isOld: boolean;
}

const isBottleneck = ({ rule, scenario, component }: Finding, option: string, id: string) =>
  rule === "bottleneck" && scenario === option && component === id;

/** What a source and a sink count, in words. */
const MOVED: Readonly<Record<string, string>> = { created: "arrived", count: "went out" };

/** A mean number of items: whole, but for a few of them. */
const counted = (mean: number) =>
  mean.toLocaleString("en-US", { maximumFractionDigits: mean < 10 ? 1 : 0 });

/** What the run says of each block it has a busy share or a wait of, by the block's id. */
export function ranMarks({ body }: LastAnswer, option: string): Map<string, RanMark> {
  const { summary, findings } = body;
  const units = unitsOf(summary);
  const marks = new Map<string, RanMark>();
  // Numbers that change with the length of the step give no answer (W212).
  if (dependsOnStep(summary)) return marks;
  const metrics = scenariosOf(summary).find(({ id }) => id === option)?.metrics ?? [];
  // What is inside a batch or an assembly, where a sink took some: `count` has each as one (issue 820).
  const inside = new Map(metrics.map(([name, { mean }]) => [name, mean]));
  for (const [name, estimate] of metrics) {
    const [, id, measure = ""] =
      /^([^.]+)\.(utilization|wait\.mean|created|count)$/.exec(name) ?? [];
    if (id === undefined || id === "model" || estimate.mean === null) continue;
    const mark = marks.get(id) ?? {
      busy: null,
      wait: null,
      items: null,
      isBottleneck: findings.some((finding) => isBottleneck(finding, option, id)),
      isOld: body.model_changed === true,
    };
    const text = units.mean(name, estimate);
    const moved = MOVED[measure];
    if (moved !== undefined) {
      const mean = inside.get(`${id}.items`) ?? estimate.mean;
      marks.set(id, { ...mark, items: `${counted(mean)} ${moved}` });
    } else if (measure === "utilization")
      marks.set(id, { ...mark, busy: { share: estimate.mean, text } });
    else marks.set(id, { ...mark, wait: text });
  }
  return marks;
}

/** The marks as a screen reader says them, after the block's name. */
export function ranWords({ busy, wait, items, isBottleneck, isOld }: RanMark): string {
  return [
    isOld ? "in the last run, before the model changed" : "in the last run",
    ...(busy === null ? [] : [`busy ${busy.text}`]),
    ...(wait === null ? [] : [`average wait ${wait}`]),
    ...(items === null ? [] : [items]),
    ...(isBottleneck ? ["the bottleneck"] : []),
  ].join(", ");
}

const [RING, TURN] = [18, 2 * Math.PI * 18];

export function RunMarks({ mark }: { mark: RanMark }) {
  const { busy, wait, items, isOld } = mark;
  const share = Math.min(1, Math.max(0, busy?.share ?? 0));
  const state = `${mark.isBottleneck ? " ran-bottleneck" : ""}${isOld ? " ran-old" : ""}`;
  return (
    <span className={`block-ran small${state}`} aria-hidden="true">
      {busy === null ? null : (
        <span className="ran-busy" title={`Busy ${busy.text} of the time in the last run`}>
          <svg viewBox="0 0 40 40" aria-hidden="true">
            <circle cx="20" cy="20" r={RING} className="ring-track" />
            <circle
              cx="20"
              cy="20"
              r={RING}
              className="ring-share"
              strokeDasharray={`${share * TURN} ${TURN}`}
              transform="rotate(-90 20 20)"
            />
          </svg>
          {Math.round(share * 100)}%
        </span>
      )}
      {wait === null ? null : (
        <span className="ran-wait" title="The average wait here in the last run">
          average wait {wait}
        </span>
      )}
      {items === null ? null : (
        <span className="ran-items" title="The mean number of items in the last run">
          {items}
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
