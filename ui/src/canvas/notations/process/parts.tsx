/** What the canvas of a `process` model shows beside its blocks. */
import type { ComponentProps } from "react";
import type { Edit } from "../../../api/types";
import { ConnectDialog } from "../../Dialogs";
import type { GraphNotation } from "../../graph/types";
import { categoryOf, components, connections, portsOf, typeName } from "../../model";
import { own } from "../../own";
import { iconOf } from "./BlockNode";

/** The fidelities a process run takes (spec 2 "Fidelity for process models"), in words. */
const FIDELITIES: Readonly<Record<string, string>> = {
  standard: "Standard",
  sketch: "Sketch (preview)",
};

export function Fidelity({
  model,
  readOnly,
  busy,
  send,
}: ComponentProps<NonNullable<GraphNotation["Tools"]>>) {
  // The run's fidelity (spec 2 "Fidelity for process models"; issue 416): `run.fidelity`, or
  // the whole `run` with the local target when the model has none (spec 1: both required).
  const written = own(model.run, "fidelity");
  const fidelity = typeof written === "string" ? written : "standard";
  const chooseFidelity = (chosen: string) => {
    if (busy || chosen === fidelity) return;
    const edit: Edit =
      model.run === undefined
        ? { edit: "set_path", path: "/run", value: { target: "local", fidelity: chosen } }
        : { edit: "set_path", path: "/run/fidelity", value: chosen };
    void send(`set the fidelity to ${FIDELITIES[chosen] ?? chosen}`, [edit]);
  };
  return (
    <label className="experiment-picker">
      <span className="muted small">Fidelity</span>
      <select
        value={fidelity}
        disabled={readOnly}
        aria-disabled={busy || undefined}
        onChange={(event) => chooseFidelity(event.target.value)}
      >
        {Object.hasOwn(FIDELITIES, fidelity) ? null : <option value={fidelity}>{fidelity}</option>}
        {Object.entries(FIDELITIES).map(([value, words]) => (
          <option key={value} value={value}>
            {words}
          </option>
        ))}
      </select>
    </label>
  );
}

/** Connects a block's output port to an input port, by pickers. */
export function LinkDialog({
  model,
  types,
  from: block,
  onCancel,
  onLink,
}: ComponentProps<NonNullable<GraphNotation["links"]>["LinkDialog"]>) {
  return (
    <ConnectDialog
      block={block.id}
      outputs={portsOf(block, own(types, block.type)).outputs}
      inputs={components(model).flatMap((component) =>
        portsOf(component, own(types, component.type)).inputs.map(
          (port) => `${component.id}.${port}`,
        ),
      )}
      current={(port) => connections(model).find((item) => item.from === `${block.id}.${port}`)?.to}
      onCancel={onCancel}
      onConnect={onLink}
    />
  );
}

/** A block held over the canvas. */
export function BlockLanding({ type, joins }: ComponentProps<GraphNotation["Landing"]>) {
  const Glyph = iconOf(type);
  return (
    <div className={`block block-${categoryOf(type)}`}>
      <span className="block-disc">
        <Glyph size={20} weight="duotone" />
      </span>
      <span className="block-text">
        <span className="block-title">{typeName(type)}</span>
        {joins ? <span className="block-type small">Joins this line</span> : null}
      </span>
    </div>
  );
}

/**
 * The blank canvas's guide (#95; owner decision 188, option A): what to do first, over the
 * empty canvas, without taking a drop or a click from it.
 */
export function BlankCanvas() {
  return (
    <div className="canvas-empty" role="note" aria-label="An empty model">
      <p className="subheading">An empty model</p>
      <p>
        Drag a block from the palette onto the canvas, or choose one and click here. A source, a
        server and a sink, connected in a line, are the smallest model that runs.
      </p>
      <p className="muted small">Or start from a template on Home.</p>
    </div>
  );
}
