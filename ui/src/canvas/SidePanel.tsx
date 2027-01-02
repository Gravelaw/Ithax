/**
 * The side panel follows the selection (`docs/design/canvas-interactions.md` "Selecting"):
 * one block shows its settings, connections, id, label and position, with the issues that no field
 * shows first; one connection
 * its ends and Disconnect; several items their count and Delete; nothing, the model's
 * parameters and a table of every block, which is the text alternative to the drawing
 * (`docs/design/accessibility.md` "Screen readers"). After an outside change the list of
 * changes to review comes first with nothing selected, and a marked block shows its change
 * above its settings (AKS-137).
 */

import { TrashIcon } from "@phosphor-icons/react";
import { type ReactNode, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { Component, ComponentType, Connection, Edit, Issue, Model } from "../api/types";
import { counted } from "../components/counts";
import { IssueList, ServiceProblem } from "../components/ServiceProblem";
import { useUnclaimed } from "../issues/claims";
import { wordsOf } from "../issues/issueWords";
import { KeepingContext, lock, RowKeysContext, useBusy } from "./busy";
import { CommitInput, FieldIssues } from "./CommitInput";
import type { GraphNotation } from "./graph/types";
import {
  components,
  connections,
  isShown,
  issueSetting,
  issuesByComponent,
  portsOf,
  readNumber,
  titled,
  typeName,
} from "./model";
import { own } from "./own";
import { type AskedParameter, Parameters } from "./Parameters";
import { PlaceFields, SizeFields } from "./PlaceFields";
import type { EditPlan } from "./plans";
import { BlockReview, ReviewList } from "./ReviewParts";
import type { Change } from "./review";
import { type FieldActions, type FieldContext, SettingField } from "./SettingFields";
import { byLook } from "./toFillIn";
import { UnsetMark } from "./Unset";
import { blockCommit, blockField } from "./waiting";

export interface PanelActions extends FieldActions {
  /** Sends one batch and gives the service's answer. */
  send(label: string, edits: EditPlan): Promise<ApiResult<unknown> | null>;
  select(blocks: string[]): void;
  /** Deletes the selection, or the items named, after the question the Delete key asks. */
  remove(items?: string[]): void;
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

/** Moves an item along one axis, from where it is drawn. */
function movePlan(
  graph: GraphNotation,
  marks: readonly Change[],
  id: string,
  axis: "x" | "y",
  text: string,
): EditPlan {
  // A number that cannot be read is sent as written, for the service to refuse.
  const value = readNumber(text);
  return (current) => {
    const at = graph.places(current, graph.marks(marks)).get(id);
    if (at === undefined) return null;
    // Both axes are written: an item without a saved place keeps the other where it is drawn.
    return graph.moves(current, new Map([[id, { x: at.x, y: at.y, [axis]: value }]]));
  };
}

/** How the drawing beside the panel has the model. */
interface DrawnBy {
  graph: GraphNotation;
  places: ReturnType<GraphNotation["places"]>;
}

/** The setting a lesson's step is about (issue 598). */
export interface SettingShown {
  component: string;
  path: string;
}

function BlockPanel({
  client,
  model,
  component,
  types,
  issues,
  readOnly,
  actions,
  graph,
  places,
  marks,
  lesson,
  turned,
  rowKey,
}: DrawnBy & {
  rowKey: string;
  marks: readonly Change[];
  lesson: SettingShown | null;
  /** The setting that the panel last turned to. */
  turned: { current: SettingShown | null };
  client: ApiClient;
  model: Model;
  component: Component;
  types: Record<string, ComponentType>;
  issues: Issue[];
  readOnly: boolean;
  actions: PanelActions;
}) {
  const busy = useBusy();
  const rowKeys = useContext(RowKeysContext);
  const { settle } = useContext(KeepingContext);
  const type = useComponentType(client, component.type);
  const [idProblem, setIdProblem] = useState<ApiResult<unknown> | null>(null);
  const [labelProblem, setLabelProblem] = useState<ApiResult<unknown> | null>(null);

  // A lesson's step opens the panel at the setting it is about, once for each step; the focus
  // stays on the step card.
  const panel = useRef<HTMLElement>(null);
  const hasFields = type?.kind === "ok";
  // The step's block stays the step's under a new id: its fields, and the focus in them, stay.
  const [renamed, setRenamed] = useState<{ step: SettingShown; ids: string[] } | null>(null);
  const isAbout =
    lesson?.component === component.id ||
    (renamed !== null && renamed.step === lesson && renamed.ids.includes(component.id));
  const about = isAbout ? lesson : null;
  useEffect(() => {
    if (about === null || !hasFields || turned.current === about) return;
    turned.current = about;
    const [, name = ""] = about.path.split("/");
    const field = panel.current?.querySelector(`[data-setting="${CSS.escape(name)}"]`);
    field?.firstElementChild?.scrollIntoView?.({ block: "nearest" });
  }, [about, hasFields, turned]);

  const byField = new Map<string, Issue[]>();
  for (const issue of issues) {
    const setting = issueSetting(issue);
    if (setting !== null) byField.set(setting, [...(byField.get(setting) ?? []), issue]);
  }
  const ofId = issues.filter(({ path }) => /^\/components\/\d+\/id$/.test(path));
  const { rest, claiming } = useUnclaimed(issues);
  const { error, warning, unset } = byLook(rest, model);
  const wrong = [...error, ...warning];
  const settings = type?.kind === "ok" ? type.data.settings : [];
  const ctx: FieldContext = {
    ...{ model, component, rowKey, rowKeys, readOnly, actions, settings },
    issues: byField,
  };
  const ports = portsOf(component, own(types, component.type));
  const targets = inputPorts(model, types);

  /** What is typed in one of the block's own fields, at its turn. */
  const typedIn = (
    { place, name }: { place: string; name: string },
    typed: string,
    label: string,
    edits: (now: Component) => EditPlan,
    saved?: () => void,
  ) =>
    actions.commit({
      ...blockCommit({ key: rowKey, id: component.id }, { place, name, typed, label }, edits),
      ...(saved === undefined ? {} : { saved }),
    });
  const kept = (place: string, name: string) =>
    blockField({ key: rowKey, id: component.id }, place, name);
  const rename = async (text: string) => {
    if (about !== null) {
      // The id it has too: a second new name may be refused, and takes a moment.
      setRenamed({ step: about, ids: [component.id, text] });
    }
    const label = `rename ${component.id} to ${text}`;
    const edits = ({ id }: Component): Edit[] => [{ edit: "rename_component", id, new_id: text }];
    // A refusal is told beside the field, and that of one that waits its turn above the model.
    if (busy) {
      typedIn({ place: "id", name: "Id" }, text, label, edits, () => setIdProblem(null));
      return;
    }
    const result = await actions.send(label, edits(component));
    setIdProblem(result !== null && result.kind !== "ok" ? result : null);
    if (result?.kind === "ok") settle(kept("id", "Id"), text);
    if (result?.kind === "ok") actions.select([text]);
  };
  const relabel = async (text: string) => {
    const edits = ({ id }: Component): Edit[] => [
      { edit: "set_label", id, label: text === "" ? null : text },
    ];
    if (busy) {
      typedIn({ place: "label", name: "Label" }, text, `label ${component.id}`, edits, () =>
        setLabelProblem(null),
      );
      return;
    }
    const result = await actions.send(`label ${component.id}`, edits(component));
    setLabelProblem(result !== null && result.kind !== "ok" ? result : null);
    if (result?.kind === "ok") settle(kept("label", "Label"), text);
  };

  const place = (
    <>
      <div className="panel-pair">
        <div className="panel-field">
          <label htmlFor="block-id" className="field-label">
            Id
          </label>
          <CommitInput
            id="block-id"
            keeps={kept("id", "Id")}
            value={component.id}
            mono
            readOnly={readOnly}
            describedBy="block-id-hint"
            onCommit={(text) => void rename(text.trim())}
          />
          <p className="hint" id="block-id-hint">
            A lower-case letter, then lower-case letters, digits or _.
          </p>
          <FieldIssues issues={ofId} />
          <ServiceProblem result={idProblem} />
        </div>
        <div className="panel-field">
          <label htmlFor="block-label" className="field-label">
            Label (optional)
          </label>
          <CommitInput
            id="block-label"
            keeps={kept("label", "Label")}
            value={component.label ?? ""}
            readOnly={readOnly}
            onCommit={(text) => void relabel(text.trim())}
          />
          <ServiceProblem result={labelProblem} />
        </div>
      </div>
      {graph.placesOf(component).map(({ id, words }, place) => (
        <PlaceFields
          key={id}
          words={words}
          at={places.get(id)}
          nth={place}
          readOnly={readOnly}
          keeps={(axis) => kept(`${axis} ${place}`, axis)}
          onCommit={(axis, text) =>
            typedIn(
              { place: `${axis} ${place}`, name: axis },
              text,
              `move ${component.id}`,
              (now) => movePlan(graph, marks, graph.placesOf(now)[place]?.id ?? id, axis, text),
            )
          }
        />
      ))}
      {graph.size?.has(component) ? (
        <SizeFields
          box={places.get(component.id)}
          readOnly={readOnly}
          keeps={(side) => kept(side, side)}
          onCommit={(side, text) =>
            typedIn(
              { place: side, name: side },
              text,
              `resize ${component.id}`,
              ({ id }) =>
                (current) =>
                  graph.size?.set(current, id, { [side]: readNumber(text) }) ?? null,
            )
          }
        />
      ) : null}
    </>
  );

  return (
    <section ref={panel} className="panel-section" aria-labelledby="block-heading">
      <h2 className="heading" id="block-heading">
        {component.label ?? component.id}{" "}
        <span className="muted small">{typeName(component.type)}</span>
      </h2>
      {/* Until its settings are here, no field can say that it shows an issue. */}
      {type !== null && wrong.length > 0 ? <IssueList issues={wrong} /> : null}
      {type === null
        ? null
        : unset.map((issue) => (
            <div key={issue.path}>
              <UnsetMark of={[issue]} />
              <p className="hint">{wordsOf(issue, model).text}</p>
            </div>
          ))}
      {claiming(
        <>
          <h3 className="subheading">Settings</h3>
          {type === null ? <p className="muted">Loading the settings…</p> : null}
          {type !== null && type.kind !== "ok" ? <ServiceProblem result={type} /> : null}
          {type?.kind === "ok" ? (
            type.data.settings.length === 0 ? (
              <p className="muted">This {graph.noun} has no settings.</p>
            ) : (
              type.data.settings
                .filter((setting) => isShown(setting, component.params, model))
                .map((setting) => {
                  const Own = graph.fields?.get(`${component.type}.${setting.name}`);
                  if (Own === null) return null;
                  return (
                    <div key={setting.name} className="setting-place" data-setting={setting.name}>
                      {Own === undefined ? (
                        <SettingField ctx={ctx} setting={setting} segments={[setting.name]} />
                      ) : (
                        <Own ctx={ctx} setting={setting} actions={actions} />
                      )}
                    </div>
                  );
                })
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
          {about === null ? (
            <>
              <h3 className="subheading">Name and place</h3>
              {place}
            </>
          ) : (
            <details open={ofId.length > 0 || undefined}>
              <summary className="subheading">Name and place</summary>
              <div className="panel-section">{place}</div>
            </details>
          )}
        </>,
      )}
      {graph.Actions === undefined ? null : (
        <graph.Actions component={component} readOnly={readOnly} edit={actions.edit} />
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

function ItemRow({
  name,
  type,
  goes,
  problems,
  onSelect,
}: {
  name: string;
  type: string;
  goes: string[] | null;
  /** How many; `null` for a part, whose problems are its item's. */
  problems: number | null;
  onSelect: () => void;
}) {
  return (
    <tr>
      <td className="mono">{name}</td>
      <td>{type}</td>
      <td className="mono">{goes === null ? "" : goes.join(", ") || "—"}</td>
      <td>{problems === null ? "" : counted(problems)}</td>
      <td>
        <button type="button" className="link" onClick={onSelect} aria-label={`Select ${name}`}>
          Select
        </button>
      </td>
    </tr>
  );
}

function BlocksTable({
  model,
  types,
  issues,
  actions,
  graph,
}: Pick<DrawnBy, "graph"> & {
  model: Model;
  types: Record<string, ComponentType>;
  issues: Issue[];
  actions: PanelActions;
}) {
  const all = components(model);
  const mine = useMemo(() => issuesByComponent(issues, model), [issues, model]);
  const what = titled(graph.noun);
  const heading = `${what}s`;
  if (all.length === 0) {
    return (
      <section className="panel-section" aria-labelledby="blocks-heading">
        <h2 className="heading" id="blocks-heading">
          {heading}
        </h2>
        <p className="muted">No {graph.noun}s yet. Add one from the palette.</p>
      </section>
    );
  }
  return (
    <section className="panel-section" aria-labelledby="blocks-heading">
      <h2 className="heading" id="blocks-heading">
        {heading}
      </h2>
      <table className="blocks-table">
        <thead>
          <tr>
            <th scope="col">{what}</th>
            <th scope="col">Type</th>
            <th scope="col">Goes to</th>
            <th scope="col">Problems</th>
            <th scope="col">
              <span className="visually-hidden">Select</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {all.flatMap((component) => [
            <ItemRow
              key={component.id}
              name={component.id}
              type={typeName(component.type)}
              goes={graph.leadsTo(model, component, types)}
              problems={mine.get(component.id)?.length ?? 0}
              onSelect={() => actions.select([component.id])}
            />,
            ...(graph.parts?.of(model, component) ?? []).map(({ id, name, goes }) => (
              <ItemRow
                key={id}
                name={name}
                type={`${titled(graph.parts?.noun ?? "")} of ${component.id}`}
                goes={goes}
                problems={null}
                onSelect={() => actions.select([id])}
              />
            )),
          ])}
        </tbody>
      </table>
    </section>
  );
}

/** The key of the panel of the part `id`, which has no row of its own: that of the part it was
 * before the last write renamed it, so the focus stays in its panel (issue 1143). */
function useKeyThroughRenames(id: string, renamed: Readonly<Record<string, string>>): number {
  const [shown, setShown] = useState({ id, key: 0 });
  if (shown.id === id) return shown.key;
  const now = { id, key: own<string>(renamed, shown.id) === id ? shown.key : shown.key + 1 };
  setShown(now);
  return now.key;
}

export function SidePanel({
  client,
  model,
  graph,
  places,
  keys,
  renamed,
  selection,
  types,
  issues,
  readOnly,
  actions,
  marks = [],
  onShowChange,
  parameter = null,
  about = null,
  lesson = null,
}: DrawnBy & {
  client: ApiClient;
  model: Model;
  /** The key of each block, its own through a rename, so the focus stays in its panel. */
  keys: readonly string[];
  /** What the last write renamed, old id to new. */
  renamed: Readonly<Record<string, string>>;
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
  /** What is said of the model itself, with nothing selected (`ModelAbout`). */
  about?: ReactNode;
  /** The setting the lesson's step is about: its block's panel opens there. */
  lesson?: SettingShown | null;
}) {
  const busy = useBusy();
  const turned = useRef<SettingShown | null>(null);
  const partKey = useKeyThroughRenames(selection.blocks[0] ?? "", renamed);
  const count = selection.blocks.length + selection.connections.length;
  let body: ReactNode;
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
        {about}
        <Parameters
          model={model}
          issues={issues}
          readOnly={readOnly}
          actions={actions}
          asked={parameter}
        />
        <BlocksTable {...{ model, types, issues, actions, graph }} />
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
          rowKey={keys[components(model).indexOf(component)] ?? ""}
          client={client}
          model={model}
          component={component}
          types={types}
          issues={issuesByComponent(issues, model).get(component.id) ?? []}
          readOnly={readOnly}
          actions={actions}
          graph={graph}
          places={places}
          marks={marks}
          lesson={lesson}
          turned={turned}
        />
      </>
    ) : null;
    const [id = ""] = selection.blocks;
    if (component === undefined && graph.parts !== undefined && places.has(id)) {
      body = (
        <graph.parts.Panel
          key={partKey}
          {...{ model, id, places, readOnly, actions, keys }}
          moves={(id, axis, text) => movePlan(graph, marks, id, axis, text)}
        />
      );
    }
  } else {
    const connection = connections(model)[selection.connections[0] ?? -1];
    body = connection ? (
      <ConnectionPanel connection={connection} readOnly={readOnly} actions={actions} />
    ) : null;
  }
  return (
    <aside
      className="side-panel"
      data-region="side"
      aria-label={`${titled(graph.noun)} settings`}
      tabIndex={-1}
    >
      {body}
    </aside>
  );
}
