/**
 * The formula of the goal or of a limit as one line of text (spec 3 "Canvas behaviour",
 * Optimization models; issue 853), added to the coefficients. One that cannot be read is not
 * saved: it stays in the box with what is wrong, by its character, and the caret stands before it.
 */
import { WarningCircleIcon } from "@phosphor-icons/react";
import { useRef, useState } from "react";
import type { Model } from "../../../api/types";
import { CommitInput, type Draft, FieldIssues, saidOf } from "../../CommitInput";
import { own } from "../../own";
import { GONE_WHY, type PlanRows, planField } from "../../waiting";
import { faultText, formulaTyped } from "./formula";
import { formulaEdits, formulaFault } from "./plan";
import type { PlanContext } from "./Table";

export function FormulaField({
  ctx,
  holder,
  of,
  label,
  rows = {},
}: {
  ctx: PlanContext;
  /** The goal or the limit as the model holds it. */
  holder: unknown;
  /** Its path, by where the limit or the goal is when the change is sent; `null` once it is gone. */
  of: (rows: PlanRows, model: Model) => string | null;
  label: string;
  rows?: PlanRows;
}) {
  const at = of(rows, ctx.model) ?? "";
  const path = `${at}/expression`;
  const id = `plan${path.replace(/[^a-zA-Z0-9_]/g, "-")}`;
  const issues = ctx.issues.filter((one) => one.path === path || one.path.startsWith(`${path}/`));
  const draft = useRef<Draft>(null);
  // What was typed and not saved, and why.
  const [unread, setUnread] = useState<{ typed: string; why: string } | null>(null);
  const field = planField(ctx.keys, path, label, rows);
  return (
    <span className="plan-formula" data-path={path}>
      <CommitInput
        id={id}
        value={formulaTyped(ctx.model, own(holder, "expression"))}
        label={label}
        mono
        placeholder="such as exp(0.5 * x) + 2 * y"
        readOnly={ctx.readOnly}
        said={{
          ...saidOf(id, issues, ctx.model, unread === null ? undefined : `${id}-unread`),
          ...(unread === null ? {} : { "aria-invalid": true }),
        }}
        onTyping={() => setUnread(null)}
        keeps={field}
        draft={draft}
        onCommit={(typed) => {
          const fault = formulaFault(ctx.model, at, typed);
          if (fault !== null) {
            setUnread({ typed, why: faultText(fault) });
            draft.current?.point(fault.at);
            return true;
          }
          return ctx.commit(
            field,
            typed,
            `write the ${label.charAt(0).toLowerCase()}${label.slice(1)}`,
            rows,
            (model, now) => {
              const holder = of(now, model);
              return holder === null ? null : formulaEdits(model, holder, typed);
            },
            (model, now) => {
              const holder = of(now, model);
              if (holder === null) return GONE_WHY;
              const found = formulaFault(model, holder, typed);
              return found === null ? null : faultText(found);
            },
          );
        }}
      />
      <span role="alert" id={`${id}-unread`}>
        {unread === null ? null : (
          <span className="field-issue error">
            <WarningCircleIcon aria-hidden="true" size={14} weight="fill" />
            <span>
              {unread.why} <span className="mono">{unread.typed}</span> is not saved.
            </span>
          </span>
        )}
      </span>
      <FieldIssues issues={issues} of={id} />
    </span>
  );
}
