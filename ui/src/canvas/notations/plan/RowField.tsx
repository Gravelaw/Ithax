/** A field of a row that has a name of its own in the plan: a parameter's, or a scenario's. */
import type { Edit, Model } from "../../../api/types";
import { editsWrite } from "../../plans";
import { CommitInput, FieldIssues, saidOf } from "../../SettingFields";
import { GONE_WHY } from "../../waiting";
import type { PlanContext } from "./Table";

export interface RowChange {
  /** What an empty field means, shown in it. */
  blank?: string;
  /** The step's name for Undo. */
  undo: (typed: string) => string;
  edits: (model: Model, typed: string) => Edit[] | null;
  /** Why `typed` cannot be saved. */
  refuses?: (typed: string) => string | null;
}

export function RowField({
  ctx,
  path,
  label,
  value,
  keeps,
  isThere,
  blank,
  undo,
  edits,
  refuses,
}: RowChange & {
  ctx: PlanContext;
  path: string;
  label: string;
  value: string;
  /** The field's place by the row's name, which it is known by while a change waits. */
  keeps: string;
  /** Whether the row is still in the model. */
  isThere: (model: Model) => boolean;
}) {
  const id = `plan${path.replace(/[^a-zA-Z0-9_]/g, "-")}`;
  const issues = ctx.issues.filter((issue) => issue.path === path);
  const field = { place: keeps, words: label };
  return (
    <span className="plan-cell" data-path={path}>
      <CommitInput
        id={id}
        value={value}
        label={label}
        mono
        {...(blank === undefined ? {} : { placeholder: blank })}
        readOnly={ctx.readOnly}
        said={saidOf(id, issues, ctx.model)}
        keeps={field}
        onCommit={(typed) =>
          ctx.actions.commit({
            field,
            typed,
            plan: editsWrite(undo(typed), (model) => edits(model, typed)),
            gone: (model) => (isThere(model) ? (refuses?.(typed) ?? null) : GONE_WHY),
          })
        }
      />
      <FieldIssues issues={issues} of={id} />
    </span>
  );
}
