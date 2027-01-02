/**
 * The goals weighed against the first (issue 1160; spec 3 "Canvas behaviour", Optimization
 * models): a card for each, with its coefficients and its formula, and how the plans between them
 * are found.
 */
import { ScalesIcon } from "@phosphor-icons/react";
import { takenWhy } from "../../../experiment/typed";
import { pointer } from "../../model";
import { hasOwn, own } from "../../own";
import { FieldIssues } from "../../CommitInput";
import { AddButton, RemoveButton } from "../../tables";
import { FormulaField } from "./FormulaField";
import {
  addGoal,
  goalAt,
  goalPath,
  METHODS,
  type OtherGoal,
  otherGoals,
  removeGoal,
  renameGoal,
  STEPS,
  stepEdits,
} from "./goals";
import { coefficientEdits, linearOf, otherGoalText, setsOf, textEdits, variablesOf } from "./plan";
import { RowField } from "./RowField";
import { besides, Cell, Choice, idAt, type PlanContext, SENSES } from "./Table";

export function OtherGoals({ ctx }: { ctx: PlanContext }) {
  const goals = otherGoals(ctx.model);
  const tradeOff = own(ctx.model, "trade_off");
  const shownPaths = ["/trade_off/method", "/trade_off/points"];
  const left = besides(ctx.issues, "/trade_off", shownPaths).filter(
    ({ path }) => !goals.some((goal) => `${path}/`.startsWith(`${goalPath(goal)}/`)),
  );
  return (
    <section className="plan-section" aria-labelledby="other-goals-heading">
      <h3 className="heading plan-heading" id="other-goals-heading">
        <ScalesIcon aria-hidden="true" size={18} />
        Other goals <span className="muted small">when one goal costs another</span>
      </h3>
      <p className="muted">
        {goals.length === 0
          ? "Want the cheapest plan that is also the cleanest? Add a goal, and Results shows the plans between the two, for you to choose from."
          : "Results shows the best plan for the goal above, then the plans where no goal can gain unless another loses."}
      </p>
      <FieldIssues issues={left} />
      {goals.map((goal) => (
        <GoalCard
          key={goal.index}
          {...{ ctx, goal }}
          others={["objective", "variables"].concat(
            goals.flatMap((other) => (other === goal ? [] : [other.id])),
          )}
        />
      ))}
      {tradeOff === undefined ? null : (
        <div className="plan-goal">
          <div className="panel-field">
            <span className="field-label" aria-hidden="true">
              How the plans between are found
            </span>
            <Choice
              label="How the plans between are found"
              path="/trade_off/method"
              value={own(tradeOff, "method")}
              choices={METHODS}
              ctx={ctx}
              undo="set how the goals are weighed"
              edits={(model, method) => textEdits(model, "/trade_off/method", method)}
            />
            <FieldIssues issues={ctx.issues.filter(({ path }) => path === "/trade_off/method")} />
            <p className="hint">
              Holding them to steps (the ε-constraint method) finds plans that weighing can miss.
            </p>
          </div>
          <div className="panel-field">
            <span className="field-label" aria-hidden="true">
              Steps along each goal
            </span>
            <Cell
              ctx={ctx}
              path="/trade_off/points"
              label="Steps along each goal"
              value={own(tradeOff, "points")}
              blank={String(STEPS)}
              undo="set the steps along each goal"
              edits={stepEdits}
            />
            <p className="hint">From 2 to 101. Each step is one or two more solves.</p>
          </div>
        </div>
      )}
      <AddButton
        label="Add another goal"
        readOnly={ctx.readOnly}
        onAdd={() => ctx.edit("add a goal", addGoal)}
      />
    </section>
  );
}

function GoalCard({
  ctx,
  goal,
  others,
}: {
  ctx: PlanContext;
  goal: OtherGoal;
  /** The names this goal cannot have. */
  others: readonly string[];
}) {
  const { id, holder } = goal;
  const base = goalPath(goal);
  const linear = linearOf(holder);
  const decisions = variablesOf(ctx.model).filter(({ item }) => setsOf(item, "over").length === 0);
  const pathOf = (name: string) => `${base}/linear${pointer([name])}`;
  // A decision over a set has no number here, so a formula is the way to count it.
  const formula =
    ctx.formulas ||
    hasOwn(holder, "expression") ||
    variablesOf(ctx.model).length > decisions.length;
  const left = besides(ctx.issues, base, [
    `${base}/id`,
    ...decisions.map(({ item }) => pathOf(String(item.id))),
  ]).filter(({ path }) => !formula || !`${path}/`.startsWith(`${base}/expression/`));
  return (
    <fieldset className="plan-other-goal" aria-label={`Goal ${id}`}>
      <div className="plan-goal">
        <RowField
          {...{ ctx }}
          path={`${base}/id`}
          label={`Name of goal ${goal.index + 2}`}
          value={id}
          keeps={`plan goal ${id} name`}
          isThere={(model) => goalAt(model, goal) !== undefined}
          undo={(name) => `rename goal ${id} to ${name}`}
          edits={(model, name) => renameGoal(model, goal, name)}
          refuses={(name) => takenWhy(name, others, "goal")}
        />
        <Choice
          label={`Maximize or minimize ${id}`}
          path={`${base}/sense`}
          value={own(holder, "sense")}
          choices={SENSES}
          ctx={ctx}
          undo={`set the goal ${id}`}
          edits={(model, sense) => {
            const found = goalAt(model, goal);
            return found === undefined ? null : textEdits(model, `${goalPath(found)}/sense`, sense);
          }}
        />
        {decisions.map(({ index, item }) => {
          const name = String(item.id);
          return (
            <div key={ctx.keys.variables[index]} className="plan-coefficient">
              <span className="field-label mono" aria-hidden="true">
                {name}
              </span>
              <Cell
                ctx={ctx}
                path={pathOf(name)}
                label={`Coefficient of ${name} in ${id}`}
                value={own(linear, name)}
                rows={{ variables: index }}
                undo={`set ${name} in the goal ${id}`}
                edits={(model, value, at) => {
                  const found = goalAt(model, goal);
                  return found === undefined
                    ? null
                    : coefficientEdits(
                        model,
                        goalPath(found),
                        idAt(model, "variables", at.variables),
                        value,
                      );
                }}
              />
            </div>
          );
        })}
        <RemoveButton
          label={`Remove goal ${id}`}
          readOnly={ctx.readOnly}
          onRemove={() => ctx.edit(`remove goal ${id}`, (model) => removeGoal(model, goal))}
        />
      </div>
      {formula ? (
        <div className="panel-field">
          <span className="field-label" aria-hidden="true">
            Formula (optional), added to the numbers above
          </span>
          <FormulaField
            key={id}
            ctx={ctx}
            holder={holder}
            of={(_, model) => {
              const found = goalAt(model, goal);
              return found === undefined ? null : goalPath(found);
            }}
            label={`Formula of ${id}`}
          />
        </div>
      ) : null}
      <p className="muted">{otherGoalText(ctx.model, holder)}</p>
      <FieldIssues issues={left} />
    </fieldset>
  );
}
