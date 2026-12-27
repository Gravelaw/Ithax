/**
 * What every item drawn on the canvas carries besides its shape (`design-system.md` "Block
 * states"): its count of issues, its review mark after an outside change and the lesson's tag.
 */
import type { Component, Issue, Model } from "../../api/types";
import { plural } from "../../components/counts";
import { wordsOf } from "../../issues/issueWords";
import type { RanMark } from "../AfterRun";
import { MarkButtons, MarkChip } from "../ReviewParts";
import { type Change, type ChangeKind, changeKind } from "../review";
import { byLook, isTried } from "../toFillIn";
import { UnsetWords, unsetClass } from "../Unset";

export interface ItemData extends Record<string, unknown> {
  component: Component;
  errors: number;
  warnings: number;
  /** Its settings that are to fill in (issue 600), and whether Run was pressed meanwhile. */
  unset: number;
  tried: boolean;
  /** The messages of its issues, for the badge's title. */
  messages: string;
  /** Its review mark after an outside change, if any. */
  review?: Change;
  /** The lesson's tag ("Step 2 of 4") while a Learn step highlights it (AKS-124). */
  learn?: string;
  /** What the last run says of it, while the canvas shows that run (issue 269). */
  ran?: RanMark;
}

/** What an item carries, from its issues, the review's marks and the lesson. */
export function itemData(
  component: Component,
  issues: readonly Issue[],
  review: Change | undefined,
  learn: { id: string; tag: string } | null,
  model: Model,
): ItemData {
  const { error, warning, unset } = byLook(issues, model);
  return {
    component,
    errors: error.length,
    warnings: warning.length,
    unset: unset.length,
    tried: unset.some(isTried),
    messages: issues.map((issue) => wordsOf(issue, model).text).join("\n"),
    ...(review ? { review } : {}),
    ...(learn?.id === component.id ? { learn: learn.tag } : {}),
  };
}

const MARK_WORDS: Readonly<Record<ChangeKind, string>> = {
  added: "added",
  changed: "changed",
  removed: "removed",
};

/** What an item of a type its domain has not is called; it can be read, changed and deleted. */
export const strangeType = (type: string): string => `${type}, a type this model cannot have`;

/** The label, if it has one, and the id. */
export function namesOf(component: Component): string[] {
  return component.label ? [component.label, component.id] : [component.id];
}

/** The marks as a screen reader says them, after the item's name. */
export function markWords(data: ItemData): string[] {
  const parts: string[] = [];
  if (data.errors) parts.push(plural(data.errors, "error"));
  if (data.unset) parts.push(`${plural(data.unset, "setting")} to fill in`);
  if (data.warnings) parts.push(plural(data.warnings, "warning"));
  if (data.review) {
    parts.push(`${MARK_WORDS[changeKind(data.review)]} by another client, to review`);
  }
  if (data.learn) parts.push(`highlighted by the lesson, ${data.learn}`);
  return parts;
}

/** The classes of the item's state, after those of its shape. */
export function stateClasses(data: ItemData, selected: boolean): string {
  const mark = data.review ? ` block-mark block-mark-${changeKind(data.review)}` : "";
  return `${data.errors > 0 || data.tried ? " block-error" : ""}${selected ? " block-selected" : ""}${mark}${
    data.learn ? " block-learn" : ""
  }`;
}

export function Badge({ data }: { data: ItemData }) {
  if (data.errors > 0) {
    return (
      <span className="badge badge-error" title={data.messages}>
        <span className="badge-count">{data.errors}</span>
        <span className="badge-mark" aria-hidden="true">
          !
        </span>
      </span>
    );
  }
  if (data.unset > 0) {
    return (
      <span className={`badge ${unsetClass(data.tried)}`} title={data.messages}>
        <UnsetWords />
      </span>
    );
  }
  if (data.warnings > 0) {
    return (
      <span className="badge badge-warning" title={data.messages}>
        <span className="badge-count">{data.warnings}</span>
        <span className="badge-mark badge-triangle" aria-hidden="true">
          !
        </span>
      </span>
    );
  }
  return null;
}

/** The lesson's tag, and the review mark with its Accept and Reject. */
export function ItemMarks({ data, noun }: { data: ItemData; noun: string }) {
  return (
    <>
      {data.learn ? (
        <span className="block-learn-tag small" aria-hidden="true">
          {data.learn}
        </span>
      ) : null}
      {data.review ? (
        <span className="block-review-mark">
          <MarkChip kind={changeKind(data.review)} />
          <MarkButtons item={data.review} subject={`${noun} ${data.component.id}`} />
        </span>
      ) : null}
    </>
  );
}
