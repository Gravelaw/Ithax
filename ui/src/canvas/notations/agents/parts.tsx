/** What the canvas of an `agent` model shows beside its drawing. */
import { PlusIcon, TrashIcon } from "@phosphor-icons/react";
import { type ComponentProps, useContext, useId, useState } from "react";
import type { Component, Issue, Model } from "../../../api/types";
import { Dialog } from "../../../components/Dialog";
import { lock, RowKeysContext, useBusy } from "../../busy";
import type { Between, GraphNotation, OwnFieldProps, Parts } from "../../graph/types";
import { components, farEnd, fieldOf, pointer, readNumber, shown } from "../../model";
import { own } from "../../own";
import { PlaceFields } from "../../PlaceFields";
import type { EditPlan } from "../../plans";
import { insideBlock, type RowKeys } from "../../rows";
import { CommitInput, FieldIssues, saidOf } from "../../SettingFields";
import type { PanelActions } from "../../SidePanel";
import { blockCommit, blockField, GONE_WHY, innerKey, innerRow } from "../../waiting";
import { addState, nameProblem, renameState, setInitial } from "./edits";
import { drawingOf, type State, stateOf, statesOf } from "./populations";

/** A state shown, and the population it is of, by the key it keeps through a rename. */
interface StateShown {
  state: State;
  population: Component;
  rowKey: string;
}

/** The fields of a state: what it is called, how many agents start in it, and where it is. */
function useStateFields(
  { state, population, rowKey }: StateShown,
  model: Model,
  actions: PanelActions,
  onRenamed: (id: string) => void,
) {
  const [problem, setProblem] = useState<string | null>(null);
  const block = { key: rowKey, id: population.id };
  const list = insideBlock(rowKey, "/states");
  const rowKeys = useContext(RowKeysContext);
  /** The state as it is when the change is made: the write before it may have renamed it. */
  const stateNow = (now: Component, keys: RowKeys): State | undefined => {
    const at = innerRow(rowKeys, list, state.index, keys);
    return statesOf(now).find(({ index }) => index === at);
  };
  const field = (place: string, name: string) => ({
    place: `state ${innerKey(rowKeys, list, state.index)} ${place}`,
    name: `${name} of ${state.name}`,
  });
  const commit = (
    named: ReturnType<typeof field>,
    typed: string,
    label: string,
    edits: (id: string) => EditPlan,
    refuses?: (id: string, model: Model) => string | null,
    saved?: () => void,
  ): boolean =>
    actions.commit({
      ...blockCommit(
        block,
        { ...named, typed, label },
        (now, keys) => {
          const at = stateNow(now, keys);
          return at === undefined ? [] : edits(at.id);
        },
        (now, model, keys) => {
          const at = stateNow(now, keys);
          return at === undefined ? GONE_WHY : (refuses?.(at.id, model) ?? null);
        },
      ),
      ...(saved === undefined ? {} : { saved }),
    });
  const [called, starts] = [field("name", "Name"), field("start", "How many start")];
  const placed = (axis: "x" | "y") => field(axis, axis);
  const kept = ({ place, name }: ReturnType<typeof field>) => blockField(block, place, name);
  return {
    problem,
    name: {
      keeps: kept(called),
      onCommit: (text: string) => {
        const name = text.trim();
        const wrong = nameProblem(model, state.id, name);
        setProblem(wrong);
        if (wrong !== null) return;
        let made: string | null = null;
        return commit(
          called,
          text,
          `rename ${state.name}`,
          (id) => (now) => {
            const plan = renameState(now, id, name);
            made = plan?.id ?? null;
            return plan?.edits ?? null;
          },
          (id, now) => nameProblem(now, id, name),
          () => {
            if (made !== null) onRenamed(made);
          },
        );
      },
    },
    start: {
      keeps: kept(starts),
      onCommit: (text: string) =>
        commit(starts, text, `set how many start ${state.name}`, (id) => (now) => {
          const count = text.trim() === "" ? undefined : readNumber(text);
          return setInitial(now, id, count)?.edits ?? null;
        }),
    },
    place: {
      keeps: (axis: "x" | "y") => kept(placed(axis)),
      onCommit: (
        moves: ComponentProps<Parts["Panel"]>["moves"],
        axis: "x" | "y",
        text: string,
      ): boolean => commit(placed(axis), text, "move", (id) => moves(id, axis, text)),
    },
  };
}

function Problem({ id, text }: { id: string; text: string | null }) {
  if (text === null) return null;
  return (
    <p className="field-issue error" id={id} role="alert">
      {text}
    </p>
  );
}

function StateRow({
  shown: about,
  model,
  readOnly,
  actions,
}: {
  shown: StateShown;
  model: Model;
  readOnly: boolean;
  actions: PanelActions;
}) {
  const { state } = about;
  const id = useId();
  const busy = useBusy();
  const { problem, name, start } = useStateFields(about, model, actions, () => {});
  return (
    <li>
      <div className="ag-state-row">
        <CommitInput
          id={`${id}-name`}
          label={`Name of ${state.name}`}
          value={state.name}
          mono
          readOnly={readOnly}
          invalid={problem !== null}
          {...(problem === null ? {} : { describedBy: `${id}-problem` })}
          {...name}
        />
        <CommitInput
          id={`${id}-start`}
          label={`How many start ${state.name}`}
          value={shown(state.initial)}
          placeholder="0"
          readOnly={readOnly}
          {...start}
        />
        <button
          type="button"
          className="link"
          {...lock(readOnly, busy)}
          aria-label={`Remove ${state.name}`}
          onClick={() => actions.remove([state.id])}
        >
          Remove
        </button>
      </div>
      <Problem id={`${id}-problem`} text={problem} />
    </li>
  );
}

/** The issues of a setting and of everything inside it. */
function issuesIn(issues: ReadonlyMap<string, Issue[]>, setting: string): Issue[] {
  const at = pointer([setting]);
  return [...issues].flatMap(([path, found]) =>
    path === at || path.startsWith(`${at}/`) ? found : [],
  );
}

/** `states` and `initial` as one list: each state, and how many agents start in it. */
export function StatesField({ ctx, actions }: OwnFieldProps) {
  const busy = useBusy();
  const { component, issues, readOnly } = ctx;
  const states = statesOf(component);
  const id = fieldOf(component.id, ["states"]);
  const mine = [...issuesIn(issues, "states"), ...issuesIn(issues, "initial")];
  const { "aria-describedby": described } = saidOf(id, mine, ctx.model);
  return (
    <fieldset className="group" id={id} tabIndex={-1} aria-describedby={described}>
      <legend className="field-label">States and how many start there</legend>
      {states.length === 0 ? <p className="muted">No states yet.</p> : null}
      <ul
        className="ag-states"
        id={fieldOf(component.id, ["initial"])}
        tabIndex={-1}
        aria-describedby={described}
      >
        {states.map((state) => (
          <StateRow
            key={innerKey(ctx.rowKeys, insideBlock(ctx.rowKey, "/states"), state.index)}
            shown={{ state, population: component, rowKey: ctx.rowKey }}
            {...{ model: ctx.model, readOnly, actions }}
          />
        ))}
      </ul>
      <button
        type="button"
        className="secondary"
        {...lock(readOnly, busy)}
        onClick={() =>
          actions.edit(
            `add a state to ${component.id}`,
            (model) => addState(model, component.id, null)?.edits ?? null,
          )
        }
      >
        <PlusIcon aria-hidden="true" size={16} />
        Add state
      </button>
      <FieldIssues issues={mine} of={id} />
    </fieldset>
  );
}

/** The states of the population a transition is of. */
function statesFor(ctx: OwnFieldProps["ctx"]): State[] {
  const named = own(ctx.component.params, "population");
  const population = components(ctx.model).find(
    ({ id, type }: Component) => type === "population" && id === named,
  );
  return population === undefined ? [] : statesOf(population);
}

const STATE_WORDS: ReadonlyMap<string, string> = new Map([
  ["from", "From"],
  ["to", "To"],
  ["contact", "By contact with"],
]);

/** A picker of one of the population's states. */
export function StateField({ ctx, setting }: OwnFieldProps) {
  const words = STATE_WORDS.get(setting.name) ?? setting.name;
  const busy = useBusy();
  const { component, issues, readOnly, actions } = ctx;
  const id = fieldOf(component.id, [setting.name]);
  const far = farEnd(component, setting.name);
  const names = statesFor(ctx).flatMap(({ name }) => (name === far ? [] : [name]));
  const held = own(component.params, setting.name);
  const value = shown(held);
  const path = pointer([setting.name]);
  return (
    <div className="panel-field">
      <label htmlFor={id} className="field-label">
        {setting.required ? words : `${words} (optional)`}
      </label>
      <select
        id={id}
        className="mono"
        value={value}
        {...saidOf(id, issues.get(path), ctx.model)}
        {...lock(readOnly, busy)}
        onChange={({ target }) =>
          actions.edit(`set ${setting.name} of ${component.id}`, [
            target.value === ""
              ? { edit: "remove_setting", id: component.id, path }
              : { edit: "set_setting", id: component.id, path, value: target.value },
          ])
        }
      >
        {setting.required && held !== undefined ? null : (
          <option value="">{setting.required ? "Choose a state" : "None"}</option>
        )}
        {held === undefined || names.includes(value) ? null : (
          <option value={value}>{value}</option>
        )}
        {names.map((name) => (
          <option key={name} value={name}>
            {name}
          </option>
        ))}
      </select>
      <FieldIssues issues={issues.get(path)} of={id} />
    </div>
  );
}

/** The side panel of a selected state. */
export function StatePanel({
  model,
  id,
  places,
  readOnly,
  actions,
  keys,
  moves,
}: ComponentProps<Parts["Panel"]>) {
  const at = stateOf(id);
  const population = components(model).find((component) => component.id === at?.population);
  const state = population && statesOf(population).find((one) => one.id === id);
  if (population === undefined || state === undefined) return null;
  const rowKey = keys[components(model).indexOf(population)] ?? "";
  return (
    <StateFields
      shown={{ state, population, rowKey }}
      {...{ model, places, readOnly, actions, moves }}
    />
  );
}

function StateFields({
  shown: about,
  model,
  places,
  readOnly,
  actions,
  moves,
}: Omit<ComponentProps<Parts["Panel"]>, "id" | "keys"> & { shown: StateShown }) {
  const { state, population } = about;
  const busy = useBusy();
  const { problem, name, start, place } = useStateFields(about, model, actions, (id) =>
    actions.select([id]),
  );
  const uses = drawingOf(model).transitions.filter(({ ends }) =>
    Object.values(ends).includes(state.id),
  );
  return (
    <section className="panel-section" aria-labelledby="block-heading">
      <h2 className="heading" id="block-heading">
        {state.name} <span className="muted small">State of {population.id}</span>
      </h2>
      <div className="panel-field">
        <label htmlFor="block-id" className="field-label">
          Name
        </label>
        <CommitInput
          id="block-id"
          value={state.name}
          mono
          readOnly={readOnly}
          invalid={problem !== null}
          {...(problem === null ? {} : { describedBy: "block-id-problem" })}
          {...name}
        />
        <Problem id="block-id-problem" text={problem} />
      </div>
      <div className="panel-field">
        <label htmlFor="state-start" className="field-label">
          How many start here
        </label>
        <CommitInput
          id="state-start"
          value={shown(state.initial)}
          placeholder="0"
          readOnly={readOnly}
          {...start}
        />
      </div>
      <PlaceFields
        words={`Position in ${population.id}`}
        at={places.get(state.id)}
        nth={0}
        readOnly={readOnly}
        keeps={place.keeps}
        onCommit={(axis, text) => place.onCommit(moves, axis, text)}
      />
      {uses.length === 0 ? null : (
        <>
          <h3 className="subheading">Transitions</h3>
          <ul className="ag-uses">
            {uses.map(({ component }) => (
              <li key={component.id}>
                <button
                  type="button"
                  className="link mono"
                  onClick={() => actions.select([component.id])}
                >
                  {component.id}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
      <button
        type="button"
        className="danger"
        {...lock(readOnly, busy)}
        onClick={() => actions.remove()}
      >
        <TrashIcon aria-hidden="true" size={16} />
        Delete
      </button>
    </section>
  );
}

/** Adds a transition by choosing its states, for the keyboard. */
export function TransitionDialog({
  model,
  from,
  onCancel,
  onAdd,
}: ComponentProps<Between["Dialog"]>) {
  const field = useId();
  const { populations } = drawingOf(model);
  const [chosen, setChosen] = useState({ from: from ?? "", to: "" });
  const nameOf = (id: string) => stateOf(id)?.name ?? "";
  const population = stateOf(chosen.from)?.population;
  // Only the states of the first one's population: a transition stays inside it.
  const others = populations
    .filter(({ component }) => component.id === population)
    .flatMap(({ states }) => states.filter(({ id }) => id !== chosen.from));
  // One that another client has removed since is no longer chosen.
  const isFrom = populations.some(({ states }) => states.some(({ id }) => id === chosen.from));
  const to = isFrom && others.some(({ id }) => id === chosen.to) ? chosen.to : "";
  const isReady = to !== "";
  return (
    <Dialog labelledBy="transition-title" onEscape={onCancel}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (isReady) onAdd({ from: { item: chosen.from }, to: { item: to } });
        }}
      >
        <h2 className="subheading" id="transition-title">
          Add a transition
        </h2>
        {populations.every(({ states }) => states.length < 2) ? (
          <p>A transition joins two states of one population. Add two states first.</p>
        ) : null}
        {from === null ? (
          <div className="panel-field">
            <label htmlFor={`${field}-from`} className="field-label">
              From
            </label>
            <select
              id={`${field}-from`}
              value={isFrom ? chosen.from : ""}
              onChange={(event) => setChosen({ from: event.target.value, to: "" })}
            >
              <option value="">Choose a state</option>
              {populations.map(({ component, states }) => (
                <optgroup key={component.id} label={component.id}>
                  {states.map(({ id, name }) => (
                    <option key={id} value={id}>
                      {name}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </div>
        ) : (
          <p>
            From <span className="mono">{nameOf(from)}</span>
          </p>
        )}
        <div className="panel-field">
          <label htmlFor={`${field}-to`} className="field-label">
            To
          </label>
          <select
            id={`${field}-to`}
            value={to}
            onChange={(event) => setChosen({ ...chosen, to: event.target.value })}
          >
            <option value="">Choose a state</option>
            {others.map(({ id, name }) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
        </div>
        <div className="dialog-actions">
          <button type="button" className="secondary" onClick={onCancel}>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={!isReady}>
            Add
          </button>
        </div>
      </form>
    </Dialog>
  );
}

/** What to do first, over the empty canvas, without taking a drop or a click from it. */
export const BlankAgents: GraphNotation["Blank"] = () => (
  <div className="canvas-empty" role="note" aria-label="An empty model">
    <p className="subheading">An empty model</p>
    <p>
      Drag a population from the palette onto the canvas, or choose one and click here. Each agent
      of a population is in one of its states, and a transition moves it to another.
    </p>
    <p className="muted small">Or start from a template on Home.</p>
  </div>
);
