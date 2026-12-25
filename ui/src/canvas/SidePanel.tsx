/**
 * The side panel follows the selection (`docs/design/canvas-interactions.md` "Selecting"):
 * one block shows its issues, id, label, position, settings and connections; one connection
 * its ends and Disconnect; several items their count and Delete; nothing, the model's
 * parameters and a table of every block, which is the text alternative to the drawing
 * (`docs/design/accessibility.md` "Screen readers"). After an outside change the list of
 * changes to review comes first with nothing selected, and a marked block shows its change
 * above its settings (AKS-137).
 */

import { TrashIcon } from "@phosphor-icons/react";
import { useEffect, useMemo, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { Component, ComponentType, Connection, Issue, Model } from "../api/types";
import { counted } from "../components/counts";
import { IssueList, ServiceProblem } from "../components/ServiceProblem";
import { lock, useBusy } from "./busy";
import {
  components,
  connections,
  isShown,
  issueSetting,
  issuesByComponent,
  portsOf,
  positionOf,
  readNumber,
  splitEnd,
  typeName,
} from "./model";
import { own } from "./own";
import { type AskedParameter, type ParameterActions, Parameters } from "./Parameters";
import type { EditPlan } from "./plans";
import { BlockReview, ReviewList } from "./ReviewParts";
import type { Change } from "./review";
import { CommitInput, type FieldActions, type FieldContext, SettingField } from "./SettingFields";
import { useRowKeys } from "./waiting";

export interface PanelActions extends FieldActions, ParameterActions {
  /** Sends one batch and gives the service's answer. */
  send(label: string, edits: EditPlan): Promise<ApiResult<unknown> | null>;
  select(blocks: string[]): void;
  remove(): void;
  connect(from: string, to: string): void;
}

export interface Selection {
  blocks: string[];
  /** Selected connections, by their index in `connections`. */
  connections: number[];
}

const cache = new WeakMap<ApiClient, Map<string, ApiResult<ComponentType>>>();

/** `GET /v1/schema/components/{type}`, once per type for each client. */
export function useComponentType(client: ApiClient, type: string): ApiResult<ComponentType> | null {
  const known = cache.get(client)?.get(type) ?? null;
  const [result, setResult] = useState(known);
  useEffect(() => {
    const stored = cache.get(client)?.get(type);
    if (stored) {
      setResult(stored);
      return;
    }
    setResult(null);
    let live = true;
    void client.getComponentType(type).then((answer) => {
      if (answer.kind === "ok") {
        const forClient = cache.get(client) ?? new Map();
        forClient.set(type, answer);
        cache.set(client, forClient);
      }
      if (live) setResult(answer);
    });
    return () => {
      live = false;
    };
  }, [client, type]);
  return result;
}

function inputPorts(model: Model, types: Record<string, ComponentType>): string[] {
  const ends: string[] = [];
  for (const component of components(model)) {
    for (const port of portsOf(component, own(types, component.type)).inputs) {
      ends.push(`${component.id}.${port}`);
    }
  }
  return ends;
}

function BlockPanel({
  client,
  model,
  component,
  types,
  issues,
  readOnly,
  actions,
}: {
  client: ApiClient;
  model: Model;
  component: Component;
  types: Record<string, ComponentType>;
  issues: Issue[];
  readOnly: boolean;
  actions: PanelActions;
}) {
  const busy = useBusy();
  const type = useComponentType(client, component.type);
  const [idProblem, setIdProblem] = useState<ApiResult<unknown> | null>(null);
  const [labelProblem, setLabelProblem] = useState<ApiResult<unknown> | null>(null);

  const byField = new Map<string, Issue[]>();
  for (const issue of issues) {
    const setting = issueSetting(issue);
    if (setting !== null) byField.set(setting, [...(byField.get(setting) ?? []), issue]);
  }
  const ctx: FieldContext = { model, component, issues: byField, readOnly, actions };
  const ports = portsOf(component, own(types, component.type));
  const targets = inputPorts(model, types);
  const drawnAt = positionOf(
    component,
    components(model).findIndex((item) => item.id === component.id),
  );

  const rename = async (text: string) => {
    const result = await actions.send(`rename ${component.id} to ${text}`, [
      { edit: "rename_component", id: component.id, new_id: text },
    ]);
    setIdProblem(result !== null && result.kind !== "ok" ? result : null);
    if (result?.kind === "ok") actions.select([text]);
  };
  const relabel = async (text: string) => {
    const result = await actions.send(`label ${component.id}`, [
      { edit: "set_label", id: component.id, label: text === "" ? null : text },
    ]);
    setLabelProblem(result !== null && result.kind !== "ok" ? result : null);
  };
  const move = (axis: "x" | "y", text: string) => {
    const value = readNumber(text);
    const id = component.id;
    actions.edit(`move ${id}`, (current) => {
      const all = components(current);
      const index = all.findIndex((item) => item.id === id);
      const now = all[index];
      if (now === undefined) return null;
      // Both axes are written: a block drawn in the grid (no saved position) keeps the
      // other axis where it is drawn.
      const at = positionOf(now, index);
      return [{ edit: "set_ui", id, ui: { ...(now.ui ?? {}), x: at.x, y: at.y, [axis]: value } }];
    });
  };

  return (
    <section className="panel-section" aria-labelledby="block-heading">
      <h2 className="heading" id="block-heading">
        {component.label ?? component.id}{" "}
        <span className="muted small">{typeName(component.type)}</span>
      </h2>
      {issues.length > 0 ? <IssueList issues={issues} /> : null}
      <div className="panel-pair">
        <div className="panel-field">
          <label htmlFor="block-id" className="field-label">
            Id
          </label>
          <CommitInput
            id="block-id"
            value={component.id}
            mono
            readOnly={readOnly}
            describedBy="block-id-hint"
            onCommit={(text) => void rename(text.trim())}
          />
          <p className="hint" id="block-id-hint">
            A lower-case letter, then lower-case letters, digits or _.
          </p>
          <ServiceProblem result={idProblem} />
        </div>
        <div className="panel-field">
          <label htmlFor="block-label" className="field-label">
            Label (optional)
          </label>
          <CommitInput
            id="block-label"
            value={component.label ?? ""}
            readOnly={readOnly}
            onCommit={(text) => void relabel(text.trim())}
          />
          <ServiceProblem result={labelProblem} />
        </div>
      </div>
      <fieldset className="group">
        <legend className="field-label">Position</legend>
        <div className="panel-pair">
          {(["x", "y"] as const).map((axis) => (
            <div className="panel-field" key={axis}>
              <label htmlFor={`block-${axis}`} className="field-label">
                {axis}
              </label>
              <CommitInput
                id={`block-${axis}`}
                value={String(drawnAt[axis])}
                readOnly={readOnly}
                onCommit={(text) => move(axis, text)}
              />
            </div>
          ))}
        </div>
      </fieldset>
      <h3 className="subheading">Settings</h3>
      {type === null ? <p className="muted">Loading the settings…</p> : null}
      {type !== null && type.kind !== "ok" ? <ServiceProblem result={type} /> : null}
      {type?.kind === "ok" ? (
        type.data.settings.length === 0 ? (
          <p className="muted">This block has no settings.</p>
        ) : (
          type.data.settings
            .filter((setting) => isShown(setting, component.params))
            .map((setting) => (
              <SettingField
                key={setting.name}
                ctx={ctx}
                setting={setting}
                segments={[setting.name]}
              />
            ))
        )
      ) : null}
      {ports.outputs.length > 0 ? (
        <>
          <h3 className="subheading">Connections</h3>
          {ports.outputs.map((port) => {
            const from = `${component.id}.${port}`;
            const current = connections(model).find((item) => item.from === from)?.to ?? "";
            return (
              <div className="panel-field" key={port}>
                <label htmlFor={`connect-${port}`} className="field-label">
                  <span className="mono">{port}</span> goes to
                </label>
                <select
                  id={`connect-${port}`}
                  className="mono"
                  value={current}
                  {...lock(readOnly, busy)}
                  onChange={(event) => {
                    const to = event.target.value;
                    if (to === "")
                      actions.edit(`disconnect ${from}`, [{ edit: "disconnect", from }]);
                    else actions.connect(from, to);
                  }}
                >
                  <option value="">Not connected</option>
                  {current !== "" && !targets.includes(current) ? (
                    <option value={current}>{current}</option>
                  ) : null}
                  {targets.map((end) => (
                    <option key={end} value={end}>
                      {end}
                    </option>
                  ))}
                </select>
              </div>
            );
          })}
        </>
      ) : null}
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

function ConnectionPanel({
  connection,
  readOnly,
  actions,
}: {
  connection: Connection;
  readOnly: boolean;
  actions: PanelActions;
}) {
  const busy = useBusy();
  return (
    <section className="panel-section" aria-labelledby="connection-heading">
      <h2 className="heading" id="connection-heading">
        Connection
      </h2>
      <p>
        From <span className="mono">{connection.from}</span> to{" "}
        <span className="mono">{connection.to}</span>
      </p>
      <button
        type="button"
        className="secondary"
        {...lock(readOnly, busy)}
        onClick={() =>
          actions.edit(`disconnect ${connection.from}`, [
            { edit: "disconnect", from: connection.from },
          ])
        }
      >
        Disconnect
      </button>
    </section>
  );
}

function BlocksTable({
  model,
  types,
  issues,
  actions,
}: {
  model: Model;
  types: Record<string, ComponentType>;
  issues: Issue[];
  actions: PanelActions;
}) {
  const all = components(model);
  const mine = useMemo(() => issuesByComponent(issues, model), [issues, model]);
  if (all.length === 0) {
    return (
      <section className="panel-section" aria-labelledby="blocks-heading">
        <h2 className="heading" id="blocks-heading">
          Blocks
        </h2>
        <p className="muted">No blocks yet. Add one from the palette.</p>
      </section>
    );
  }
  return (
    <section className="panel-section" aria-labelledby="blocks-heading">
      <h2 className="heading" id="blocks-heading">
        Blocks
      </h2>
      <table className="blocks-table">
        <thead>
          <tr>
            <th scope="col">Block</th>
            <th scope="col">Type</th>
            <th scope="col">Goes to</th>
            <th scope="col">Problems</th>
            <th scope="col">
              <span className="visually-hidden">Select</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {all.map((component) => {
            const goes = connections(model)
              .filter((item) => splitEnd(item.from)?.[0] === component.id)
              .map((item) => item.to);
            const count = mine.get(component.id)?.length ?? 0;
            return (
              <tr key={component.id}>
                <td className="mono">{component.id}</td>
                <td>{typeName(component.type)}</td>
                <td className="mono">
                  {goes.join(", ") ||
                    (portsOf(component, own(types, component.type)).outputs.length ? "—" : "")}
                </td>
                <td>{counted(count)}</td>
                <td>
                  <button
                    type="button"
                    className="link"
                    onClick={() => actions.select([component.id])}
                    aria-label={`Select ${component.id}`}
                  >
                    Select
                  </button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}

export function SidePanel({
  client,
  model,
  selection,
  types,
  issues,
  readOnly,
  actions,
  marks = [],
  onShowChange,
  parameter = null,
}: {
  client: ApiClient;
  model: Model;
  selection: Selection;
  types: Record<string, ComponentType>;
  issues: Issue[];
  readOnly: boolean;
  actions: PanelActions;
  /** The review marks shown: listed with nothing selected, and on a marked block. */
  marks?: readonly Change[];
  onShowChange?: (item: Change) => void;
  /** The parameter to turn to, once for each object (`Parameters`). */
  parameter?: AskedParameter | null;
}) {
  const busy = useBusy();
  // A block's panel stays the block's own when it is renamed, so the focus stays in it.
  const keys = useRowKeys(components(model));
  const count = selection.blocks.length + selection.connections.length;
  let body: React.ReactNode;
  if (count === 0) {
    body = (
      <>
        <ReviewList
          marks={marks}
          model={model}
          {...(onShowChange ? { onShow: onShowChange } : {})}
          shows={(item) =>
            item.ref.kind === "list" && item.ref.key === "components" && item.after !== undefined
          }
        />
        <Parameters
          model={model}
          issues={issues}
          readOnly={readOnly}
          actions={actions}
          asked={parameter}
        />
        <BlocksTable model={model} types={types} issues={issues} actions={actions} />
      </>
    );
  } else if (count > 1) {
    body = (
      <section className="panel-section" aria-labelledby="selection-heading">
        <h2 className="heading" id="selection-heading">
          {counted(count)} items selected
        </h2>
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
  } else if (selection.blocks.length === 1) {
    const component = components(model).find((item) => item.id === selection.blocks[0]);
    const mark = marks.find(
      (item) =>
        item.ref.kind === "list" && item.ref.key === "components" && item.ref.id === component?.id,
    );
    body = component ? (
      <>
        {mark ? <BlockReview item={mark} model={model} /> : null}
        <BlockPanel
          key={keys[components(model).indexOf(component)]}
          client={client}
          model={model}
          component={component}
          types={types}
          issues={issuesByComponent(issues, model).get(component.id) ?? []}
          readOnly={readOnly}
          actions={actions}
        />
      </>
    ) : null;
  } else {
    const connection = connections(model)[selection.connections[0] ?? -1];
    body = connection ? (
      <ConnectionPanel connection={connection} readOnly={readOnly} actions={actions} />
    ) : null;
  }
  return (
    <aside className="side-panel" data-region="side" aria-label="Block settings" tabIndex={-1}>
      {body}
    </aside>
  );
}
