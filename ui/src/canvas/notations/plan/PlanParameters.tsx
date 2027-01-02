/**
 * The plan's parameters as a table (issue 835): numbers with a name, which stand in the fields
 * above by that name and which a scenario gives other values.
 */
import { TagIcon } from "@phosphor-icons/react";
import type { Edit, Model } from "../../../api/types";
import { nextName } from "../../../experiment/experiment";
import { takenWhy } from "../../../experiment/typed";
import { usePicked } from "../../busy";
import { parameterNames, parameterOf, parameters, pointer, readNumber, shown } from "../../model";
import { editsWrite } from "../../plans";
import { MarkButtons, MarkChip } from "../../ReviewParts";
import { changeKind } from "../../review";
import { FieldIssues } from "../../SettingFields";
import { AddButton, RemoveButton, TableBox } from "../../tables";
import { GONE_WHY } from "../../waiting";
import { RowField } from "./RowField";
import { besides, type PlanContext } from "./Table";

/** A plan has no units of its own, so a parameter that it uses is one of these (spec 1). */
const KINDS: readonly [string, string][] = [
  ["number", "Any number"],
  ["integer", "Whole number"],
];

export function addParameter(model: Model): Edit[] {
  const id = nextName(parameterNames(model), "parameter");
  return [{ edit: "set_parameter", id, type: "number", value: 0 }];
}

/** Sets a number of the parameter `id`; an emptied `min` or `max` is removed. */
export function parameterEdits(
  model: Model,
  id: string,
  field: "value" | "min" | "max",
  typed: string,
): Edit[] | null {
  const held = parameterOf(model, id)?.[field];
  if (typed.trim() === "") {
    if (field === "value" || held === undefined) return null;
    return [{ edit: "remove_parameter_field", id, field }];
  }
  const value = parameterOf(model, id)?.type === "quantity" ? typed.trim() : readNumber(typed);
  return held === value ? null : [{ edit: "set_parameter", id, [field]: value }];
}

export function PlanParameters({ ctx }: { ctx: PlanContext }) {
  const rows = parameters(ctx.model);
  return (
    <section className="plan-section" aria-labelledby="parameters-heading">
      <h3 className="heading plan-heading" id="parameters-heading">
        <TagIcon aria-hidden="true" size={18} />
        Parameters <span className="muted small">numbers with a name</span>
      </h3>
      <p className="muted">
        Type a parameter's name in a field above in place of a number, alone or multiplied, as in 2
        * growth or demand * growth. A scenario then gives it another value.
      </p>
      {rows.length === 0 ? null : (
        <TableBox rows={rows.map(([id]) => ({ item: { id } }))}>
          <table className="plan-table">
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Kind</th>
                <th scope="col">Value</th>
                <th scope="col">Min</th>
                <th scope="col">Max</th>
                <th scope="col">
                  <span className="visually-hidden">Remove</span>
                </th>
                <th scope="col">
                  <span className="visually-hidden">Review</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map(([id], index) => (
                // By its place, so that a rename keeps the focus.
                // biome-ignore lint/suspicious/noArrayIndexKey: see above
                <ParameterRow key={index} {...{ ctx, id, index }} />
              ))}
            </tbody>
          </table>
        </TableBox>
      )}
      <AddButton
        label="Add parameter"
        readOnly={ctx.readOnly}
        onAdd={() => ctx.edit("add a parameter", addParameter)}
      />
    </section>
  );
}

function ParameterRow({ ctx, id, index }: { ctx: PlanContext; id: string; index: number }) {
  const parameter = parameterOf(ctx.model, id);
  const base = pointer(["parameters", id]);
  const row = {
    ctx,
    isThere: (model: Model) => parameterOf(model, id) !== undefined,
  };
  const others = parameterNames(ctx.model).filter((name) => name !== id);
  const left = besides(
    ctx.issues,
    base,
    ["id", "value", "min", "max"].map((field) => `${base}/${field}`),
  );
  const mark = ctx.marks.find(
    ({ ref }) => ref.kind === "map" && ref.key === "parameters" && ref.id === id,
  );
  return (
    <>
      <tr className={`plan-row${mark ? ` mark-${changeKind(mark)}` : ""}`}>
        <td>
          <RowField
            {...row}
            path={`${base}/id`}
            keeps={`plan parameter ${id} name`}
            label={`Name of parameter ${index + 1}`}
            value={id}
            undo={(name) => `rename parameter ${id} to ${name}`}
            edits={(_, name) =>
              name.trim() === "" || name.trim() === id
                ? null
                : [{ edit: "rename_parameter", id, new_id: name.trim() }]
            }
            refuses={(name) => takenWhy(name.trim(), others, "parameter")}
          />
        </td>
        <td>
          <Kind {...{ ctx, id }} type={shown(parameter?.type)} />
        </td>
        {(["value", "min", "max"] as const).map((field) => (
          <td key={field}>
            <RowField
              {...row}
              path={`${base}/${field}`}
              keeps={`plan parameter ${id} ${field}`}
              label={`${field === "value" ? "Value" : field === "min" ? "Min" : "Max"} of ${id}`}
              value={shown(parameter?.[field])}
              {...(field === "value" ? {} : { blank: "no limit" })}
              undo={() => `set the ${field} of ${id}`}
              edits={(model, typed) => parameterEdits(model, id, field, typed)}
            />
          </td>
        ))}
        <td>
          <RemoveButton
            label={`Remove parameter ${id}`}
            readOnly={ctx.readOnly}
            onRemove={() =>
              ctx.edit(`remove parameter ${id}`, () => [{ edit: "remove_parameter", id }])
            }
          />
        </td>
        {mark === undefined ? (
          <td />
        ) : (
          <td className="plan-mark">
            <MarkChip kind={changeKind(mark)} />
            <MarkButtons item={mark} subject={`parameter ${id}`} />
          </td>
        )}
      </tr>
      {left.length > 0 ? (
        <tr>
          <td colSpan={7}>
            <FieldIssues issues={left} />
          </td>
        </tr>
      ) : null}
    </>
  );
}

function Kind({ ctx, id, type }: { ctx: PlanContext; id: string; type: string }) {
  const [current, pick] = usePicked(type);
  const label = `Kind of parameter ${id}`;
  return (
    <select
      aria-label={label}
      data-path={pointer(["parameters", id, "type"])}
      value={current}
      disabled={ctx.readOnly}
      onChange={(event) => {
        const chosen = event.target.value;
        pick(chosen);
        ctx.actions.commit({
          field: { place: `plan parameter ${id} kind`, words: label },
          typed: chosen,
          plan: editsWrite(`set the kind of ${id}`, [{ edit: "set_parameter", id, type: chosen }]),
          gone: (model) => (parameterOf(model, id) === undefined ? GONE_WHY : null),
        });
      }}
    >
      {KINDS.some(([kind]) => kind === current) ? null : <option value={current}>{current}</option>}
      {KINDS.map(([kind, words]) => (
        <option key={kind} value={kind}>
          {words}
        </option>
      ))}
    </select>
  );
}
