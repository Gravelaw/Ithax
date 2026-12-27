/**
 * Why an optimization has no plan (issue 826; spec 3 "Results"): the limits and the bounds that
 * rule each other out, the change that allows a plan, and the decisions that run away.
 */
import { planNumber } from "./display";
import { type PagedColumn, PagedTable } from "./PagedTable";
import type { NoPlan } from "./summary";

type Row<Part extends "conflict" | "changes" | "away"> = NoPlan[Part][number];

const CONFLICT: PagedColumn<Row<"conflict">>[] = [
  { heading: "What it is", value: ({ part }) => part, text: ({ part }) => part },
];
const CHANGES: PagedColumn<Row<"changes">>[] = [
  { heading: "Now", value: ({ from }) => from, text: ({ from }) => planNumber(from) },
  { heading: "Allows a plan", value: ({ to }) => to, text: ({ to }) => planNumber(to) },
];
const AWAY: PagedColumn<Row<"away">>[] = [
  {
    heading: "Without end, it can",
    value: ({ direction }) => direction,
    text: ({ direction }) => (direction === "up" ? "Grow" : "Fall"),
  },
];

export function NoPlanReasons({ reasons }: { reasons: NoPlan }) {
  const { conflict, changes, isLeast, away } = reasons;
  return (
    <>
      {conflict.length > 0 ? (
        <PagedTable
          caption="These cannot all be kept"
          noun="name"
          rows={conflict}
          columns={CONFLICT}
        />
      ) : null}
      {changes.length > 0 ? (
        <PagedTable
          caption={isLeast ? "The least change that allows a plan" : "A change that allows a plan"}
          noun="limit"
          rows={changes}
          columns={CHANGES}
        />
      ) : null}
      {changes.length > 0 && isLeast ? (
        <p className="chart-caption">
          Least in all, each change counted as a share of its limit. Another change may suit you
          better.
        </p>
      ) : null}
      {away.length > 0 ? (
        <PagedTable
          caption="The goal gets better without end with these"
          noun="decision"
          rows={away}
          columns={AWAY}
        />
      ) : null}
    </>
  );
}
