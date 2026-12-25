/** What the canvas of a `system_dynamics` model shows beside its diagram. */
import { ArrowsLeftRightIcon } from "@phosphor-icons/react";
import { type ComponentProps, useId, useState } from "react";
import { Dialog } from "../../../components/Dialog";
import { lock, useBusy } from "../../busy";
import type { Between, End, GraphNotation } from "../../graph/types";
import { componentIn } from "../../plans";
import { reverseEdits } from "./edits";
import { drawingOf, END_NAMES, type EndName, shapeOf } from "./stocks";

/** Turns a flow round. */
export function Reverse({
  component,
  readOnly,
  edit,
}: ComponentProps<NonNullable<GraphNotation["Actions"]>>) {
  const busy = useBusy();
  if (shapeOf(component) !== "flow") return null;
  const { id } = component;
  return (
    <button
      type="button"
      className="secondary"
      {...lock(readOnly, busy)}
      onClick={() =>
        edit(`reverse ${id}`, (model) => {
          const flow = componentIn(model, id);
          return flow === undefined ? null : reverseEdits(flow);
        })
      }
    >
      <ArrowsLeftRightIcon aria-hidden="true" size={16} />
      Reverse
    </button>
  );
}

const ENDS: Readonly<Record<EndName, string>> = { from: "From", to: "To" };

/** Adds a flow by choosing its ends, for the keyboard. */
export function FlowDialog({ model, from, onCancel, onAdd }: ComponentProps<Between["Dialog"]>) {
  const [chosen, setChosen] = useState<Record<EndName, string>>({
    from: from ?? "",
    to: "",
  });
  const field = useId();
  const stocks = drawingOf(model)
    .items.filter(({ shape }) => shape === "stock")
    .map(({ component }) => component.id);
  // One that another client has removed since is no longer chosen.
  const shown = (end: EndName) => (stocks.includes(chosen[end]) ? chosen[end] : "");
  const endOf = (end: EndName): End => {
    const id = shown(end);
    return id === "" ? { at: null } : { item: id };
  };
  return (
    <Dialog labelledBy="flow-title" onEscape={onCancel}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          onAdd({ from: endOf("from"), to: endOf("to") });
        }}
      >
        <h2 className="subheading" id="flow-title">
          Add a flow
        </h2>
        {END_NAMES.map((end) => (
          <div className="panel-field" key={end}>
            <label htmlFor={`${field}-${end}`} className="field-label">
              {ENDS[end]}
            </label>
            <select
              id={`${field}-${end}`}
              value={shown(end)}
              onChange={(event) => setChosen({ ...chosen, [end]: event.target.value })}
            >
              <option value="">Outside the model</option>
              {stocks
                .filter((id) => id !== shown(end === "from" ? "to" : "from"))
                .map((id) => (
                  <option key={id} value={id}>
                    {id}
                  </option>
                ))}
            </select>
          </div>
        ))}
        <div className="dialog-actions">
          <button type="button" className="secondary" onClick={onCancel}>
            Cancel
          </button>
          <button type="submit" className="primary">
            Add
          </button>
        </div>
      </form>
    </Dialog>
  );
}

/** What to do first, over the empty canvas, without taking a drop or a click from it. */
export function BlankStockFlow() {
  return (
    <div className="canvas-empty" role="note" aria-label="An empty model">
      <p className="subheading">An empty model</p>
      <p>
        Drag a stock from the palette onto the canvas, or choose one and click here. A stock holds
        an amount, and a flow fills or empties it. A stock with a flow is the smallest model that
        runs.
      </p>
      <p className="muted small">Or start from a template on Home.</p>
    </div>
  );
}
