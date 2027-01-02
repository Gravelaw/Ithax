/**
 * The plan's scenarios as a table (issue 835): a row for each, and a column for each parameter,
 * where an empty cell keeps the parameter's own value, shown in it.
 */
import { GitBranchIcon } from "@phosphor-icons/react";
import { takenWhy } from "../../../experiment/typed";
import { parameterOf, pointer, shown } from "../../model";
import { own } from "../../own";
import { FieldIssues } from "../../SettingFields";
import { AddButton, GhostRows, MarkCell, markOf, RemoveButton, TableBox } from "../../tables";
import { type RowChange, RowField } from "./RowField";
import {
  addScenario,
  type PlanScenario,
  planScenarios,
  removeScenario,
  renameScenario,
  scenarioAt,
  scenarioParameters,
  scenarioValue,
} from "./scenarios";
import { besides, type PlanContext } from "./Table";

export function Scenarios({ ctx }: { ctx: PlanContext }) {
  const scenarios = planScenarios(ctx.model);
  const columns = scenarioParameters(ctx.model);
  const names = scenarios.map(({ id }) => id);
  return (
    <section className="plan-section" aria-labelledby="scenarios-heading">
      <h3 className="heading plan-heading" id="scenarios-heading">
        <GitBranchIcon aria-hidden="true" size={18} />
        Scenarios <span className="muted small">what if a number were different</span>
      </h3>
      {columns.length === 0 ? (
        <p className="muted">
          A scenario gives parameters other values, and this plan has no parameter yet. Add one
          above, and type its name where the number stands.
        </p>
      ) : (
        <p className="muted">
          A run solves the plan as written and then each scenario, and Results shows what each
          changes. An empty cell keeps the value of the parameter.
        </p>
      )}
      <FieldIssues issues={ctx.issues.filter(({ path }) => path === "/scenarios")} />
      {scenarios.length === 0 ? null : (
        <TableBox rows={scenarios.map((item) => ({ item }))}>
          <table className="plan-table">
            <thead>
              <tr>
                <th scope="col">Name</th>
                {columns.map((name) => (
                  <th key={name} scope="col" className="mono">
                    {name}
                  </th>
                ))}
                <th scope="col">
                  <span className="visually-hidden">Remove</span>
                </th>
                <th scope="col">
                  <span className="visually-hidden">Review</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {scenarios.map((scenario) => (
                <ScenarioRow
                  key={scenario.index}
                  {...{ ctx, scenario, columns }}
                  others={names.filter((_, at) => scenarios[at] !== scenario)}
                />
              ))}
              <GhostRows
                marks={ctx.marks}
                list="scenarios"
                noun="scenario"
                columns={columns.length + 2}
              />
            </tbody>
          </table>
        </TableBox>
      )}
      <AddButton
        label="Add scenario"
        readOnly={ctx.readOnly}
        onAdd={() => ctx.edit("add a scenario", addScenario)}
      />
    </section>
  );
}

function ScenarioRow({
  ctx,
  scenario,
  columns,
  others,
}: {
  ctx: PlanContext;
  scenario: PlanScenario;
  columns: readonly string[];
  /** The other scenarios' names. */
  others: readonly string[];
}) {
  const { index, id, set } = scenario;
  const base = `/scenarios/${index}`;
  const pathOf = (name: string) => `${base}/set${pointer([name])}`;
  const left = besides(ctx.issues, base, [`${base}/id`, ...columns.map(pathOf)]);
  const field = (path: string, place: string, label: string, value: string, more: RowChange) => (
    <RowField
      {...{ ctx, path, label, value, ...more }}
      keeps={`plan scenario ${id} ${place}`}
      isThere={(model) => scenarioAt(model, scenario) !== undefined}
    />
  );
  return (
    <>
      <tr className="plan-row">
        <td>
          {field(`${base}/id`, "name", `Name of scenario ${index + 1}`, id, {
            undo: (name) => `rename scenario ${id} to ${name}`,
            edits: (model, name) => renameScenario(model, scenario, name),
            refuses: (name) => takenWhy(name, others, "scenario"),
          })}
        </td>
        {columns.map((name) => (
          <td key={name}>
            {field(pathOf(name), name, `${name} in ${id}`, shown(own(set, name)), {
              blank: shown(parameterOf(ctx.model, name)?.value),
              undo: () => `set ${name} in scenario ${id}`,
              edits: (model, typed) => scenarioValue(model, scenario, name, typed),
            })}
          </td>
        ))}
        <td>
          <RemoveButton
            label={`Remove scenario ${id}`}
            readOnly={ctx.readOnly}
            onRemove={() =>
              ctx.edit(`remove scenario ${id}`, (model) => removeScenario(model, scenario))
            }
          />
        </td>
        <MarkCell item={markOf(ctx.marks, "scenarios", id)} subject={`scenario ${id}`} />
      </tr>
      {left.length > 0 ? (
        <tr>
          <td colSpan={columns.length + 3}>
            <FieldIssues issues={left} />
          </td>
        </tr>
      ) : null}
    </>
  );
}
