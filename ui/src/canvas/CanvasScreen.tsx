/**
 * The Canvas screen for a `process` model (spec 3 "Screens" 2 and "Canvas behaviour";
 * `docs/design/canvas-interactions.md`; `docs/design/wireframes/01-canvas.svg`).
 *
 * The canvas draws the model the service last returned and nothing else: one block per
 * component, one line per connection, one reference line per `pool` or `target`. Every
 * action is one batch of model edits (`CanvasSession`), one undo step: add (drag from the
 * palette, click then click, or Enter; onto a connection, the block joins it), connect (drag or click port to port, the side
 * panel's pickers, or C), move (drag, arrow keys: one step per burst, or the Position
 * fields), delete (with the confirmation), rename, label and settings in the side panel.
 * Undo and redo write whole models. Validation follows each write by half a second; its
 * issues mark the blocks and fill the problems list. Run waits for a saved, checked model
 * without errors. After another client's write the canvas names the client in a notice and
 * marks what it added, changed or removed (`review.ts`, `ReviewParts.tsx`), each
 * with Accept and Reject; the side panel lists the marks when nothing is selected. An
 * `optimization` model has the Table and Diagram views of `PlanScreen.tsx` instead.
 */

import {
  ArrowUUpLeftIcon,
  ArrowUUpRightIcon,
  CornersOutIcon,
  MagnifyingGlassMinusIcon,
  MagnifyingGlassPlusIcon,
} from "@phosphor-icons/react";
import {
  Background,
  BackgroundVariant,
  type Edge,
  type EdgeChangeset,
  type Connection as FlowConnection,
  MarkerType,
  MiniMap,
  type Node,
  type NodeChangeset,
  Panel,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  useReactFlowStoreApi,
  useUpdateNodeInternals,
  useViewport,
} from "@xyflow/react";
import {
  type KeyboardEvent as ReactKeyboardEvent,
  type MouseEvent as ReactMouseEvent,
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useReducer,
  useRef,
  useState,
} from "react";
import { createPortal } from "react-dom";
import type { ApiClient, ApiResult } from "../api/client";
import type { ComponentType, Edit, Issue, Model, Project, SchemaBody } from "../api/types";
import { useNarrow } from "../app/narrow";
import type { Route } from "../app/router";
import { plural } from "../components/counts";
import { Notice } from "../components/Notice";
import { Presence } from "../components/Presence";
import { LOST_CONTACT, ServiceProblem } from "../components/ServiceProblem";
import { Waiting } from "../components/Waiting";
import { useLessonFor } from "../learn/LearnContext";
import { StepCard } from "../learn/StepCard";
import { expanded, limitsOf } from "../panes/sizes";
import { useSettings } from "../settings/SettingsContext";
import { SETTLE_LIMIT_MS, whenSettled } from "../theme/motion";
import {
  type BlockData,
  BlockNode,
  type BlockNodeType,
  blockName,
  GhostNode,
  type GhostNodeType,
} from "./BlockNode";
import { RevisionContext } from "./busy";
import type { Carried } from "./carry";
import { ConnectDialog, DeleteDialog, type DeletePlan } from "./Dialogs";
import { useFitOnce } from "./fitOnce";
import { type Glide, useGlide } from "./glide";
import { Landing, type LandingPlace, lineAt, onCanvas, stillOver, throughPorts } from "./Landing";
import {
  BLOCK_HEIGHT,
  BLOCK_WIDTH,
  categoryOf,
  components,
  connections,
  experiments,
  freePlace,
  issueParameter,
  issuesByComponent,
  movesIn,
  nextId,
  type Point,
  portsOf,
  positionOf,
  readComponent,
  references,
  snap,
  splitEnd,
} from "./model";
import { NewLine } from "./NewLine";
import { notationOf } from "./notations/registry";
import { own, record } from "./own";
import { Palette } from "./Palette";
import { type AskedParameter, issueField } from "./Parameters";
import { PlanScreen } from "./PlanScreen";
import { ProblemsList } from "./ProblemsList";
import { type EditPlan, editsWrite } from "./plans";
import { ReferenceEdge } from "./ReferenceEdge";
import {
  OutsideNotice,
  type ReviewActions,
  ReviewContext,
  ReviewCount,
  ReviewNotice,
  Saving,
  UnsavedNotices,
} from "./ReviewParts";
import type { Change } from "./review";
import { type Box, lineRoom } from "./room";
import { type PanelActions, type Selection, SidePanel } from "./SidePanel";
import { ShowPanel, SideSheet, useSheet } from "./SideSheet";
import { clientsOf, marksOf, type SessionState } from "./session";
import { NOTICE_MS, RunButton, RunReason, SaveState, useRun, WAIT } from "./Toolbar";
import { undoSteps, useSession } from "./useSession";
import { MAX_ZOOM, MIN_ZOOM } from "./zoom";

/** How long the opening view waits for the first check, so that it has the list's true height. */
const CHECK_LIMIT_MS = 150;

export { NOTICE_MS, runBlocked, WAIT } from "./Toolbar";

const nodeTypes = { block: BlockNode, ghost: GhostNode };

type CanvasNode = BlockNodeType | GhostNodeType;
const edgeTypes = { reference: ReferenceEdge, new: NewLine };

type CanvasProps = {
  client: ApiClient;
  project: Project | null;
  /** The top bar's slot for the save state, undo, redo and Run. */
  toolbar: HTMLElement | null;
  onGo: (route: Route) => void;
};

/** The fidelities a process run takes (spec 2 "Fidelity for process models"), in words. */
const FIDELITIES: Readonly<Record<string, string>> = {
  standard: "Standard",
  sketch: "Sketch (preview)",
};

export function CanvasScreen(props: CanvasProps) {
  if (props.project === null) {
    return (
      <p className="canvas-message" role="status">
        Opening the project…
      </p>
    );
  }
  return (
    <ReactFlowProvider key={props.project.id}>
      <ProjectCanvas {...props} project={props.project} />
    </ReactFlowProvider>
  );
}

function useSchema(client: ApiClient): ApiResult<SchemaBody> | null {
  const [schema, setSchema] = useState<ApiResult<SchemaBody> | null>(null);
  useEffect(() => {
    let live = true;
    void client.getSchema().then((result) => {
      if (live) setSchema(result);
    });
    return () => {
      live = false;
    };
  }, [client]);
  return schema;
}

function ProjectCanvas({ client, project, toolbar, onGo }: CanvasProps & { project: Project }) {
  const { settings } = useSettings();
  const [state, session] = useSession(client, project.id, undoSteps(settings));
  const schema = useSchema(client);
  // The review reads a block's rename from these types (issue 263; review of pull request 505).
  useEffect(() => {
    if (schema?.kind === "ok") session?.setTypes(schema.data["x-component-types"] ?? null);
  }, [session, schema]);

  if (state.status === "unavailable") {
    return (
      <div className="canvas-message">
        <ServiceProblem result={state.loadProblem} />
      </div>
    );
  }
  if (schema !== null && schema.kind !== "ok") {
    return (
      <div className="canvas-message">
        <ServiceProblem result={schema} />
      </div>
    );
  }
  if (state.model === null || schema === null || session === null) {
    return (
      <Waiting className="canvas-message" why="A large model takes a few seconds.">
        Loading the model…
      </Waiting>
    );
  }
  const { canvas } = notationOf(state.model.domain);
  // A domain without a notation is still opened on the process canvas (issue 581 gives it the outline).
  if (canvas === "plan") {
    return (
      <PlanScreen
        project={project}
        toolbar={toolbar}
        onGo={onGo}
        state={state}
        model={state.model}
        session={session}
      />
    );
  }
  return (
    <ProcessCanvas
      client={client}
      project={project}
      toolbar={toolbar}
      onGo={onGo}
      state={state}
      model={state.model}
      session={session}
      types={schema.data["x-component-types"] ?? {}}
    />
  );
}

function isTyping(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return (
    target.isContentEditable ||
    ["INPUT", "SELECT", "TEXTAREA"].includes(target.tagName) ||
    target.closest('[role="dialog"]') !== null
  );
}

/** The marks on blocks, by the block's id now; and the removed blocks, by their old id. */
function blockMarks(marks: readonly Change[]): {
  live: Map<string, Change>;
  removed: Change[];
  connections: Map<string, Change>;
  gone: Change[];
} {
  const live = new Map<string, Change>();
  const removed: Change[] = [];
  const linked = new Map<string, Change>();
  const gone: Change[] = [];
  for (const item of marks) {
    const { ref } = item;
    if (ref.kind === "list" && ref.key === "components") {
      if (item.after === undefined) removed.push(item);
      else live.set(ref.id, item);
    } else if (ref.kind === "list" && ref.key === "connections") {
      if (item.after === undefined) gone.push(item);
      else linked.set(ref.id, item);
    }
  }
  return { live, removed, connections: linked, gone };
}

function buildNodes(
  model: Model,
  types: Record<string, ComponentType>,
  issues: Issue[],
  previous: CanvasNode[],
  wanted: string[] | null,
  locked: boolean,
  renamed: Readonly<Record<string, string>>,
  marks: ReturnType<typeof blockMarks>,
  learn: { id: string; tag: string } | null,
  landing: string | null,
): CanvasNode[] {
  // A renamed block keeps its selection and size under its new id.
  const before = new Map(previous.map((node) => [own<string>(renamed, node.id) ?? node.id, node]));
  const all = components(model);
  const linked = connections(model);
  const byBlock = issuesByComponent(issues, model);
  const blocks = all.map((component, index): BlockNodeType => {
    const ports = portsOf(component, own(types, component.type));
    const mine = byBlock.get(component.id) ?? [];
    const errors = mine.filter((issue) => issue.severity === "error").length;
    const connected = record<string[]>();
    for (const connection of linked) {
      const from = splitEnd(connection.from);
      const to = splitEnd(connection.to);
      if (from?.[0] === component.id)
        connected[from[1]] = [...(connected[from[1]] ?? []), connection.to];
      if (to?.[0] === component.id)
        connected[to[1]] = [...(connected[to[1]] ?? []), connection.from];
    }
    const data: BlockData = {
      component,
      category: categoryOf(component.type),
      inputs: ports.inputs,
      outputs: ports.outputs,
      connected,
      errors,
      warnings: mine.length - errors,
      messages: mine.map((issue) => `${issue.code} ${issue.message}`).join("\n"),
    };
    const mark = marks.live.get(component.id);
    if (mark) data.review = mark;
    if (learn?.id === component.id) data.learn = learn.tag;
    const old = before.get(component.id);
    const node: BlockNodeType = {
      id: component.id,
      type: "block",
      position: old?.dragging ? old.position : positionOf(component, index),
      data,
      ariaLabel: blockName(data),
      selected: wanted !== null ? wanted.includes(component.id) : (old?.selected ?? false),
      // Locked while read-only or while a write awaits its answer: a node's own flags win
      // over the flow's (review of PR #45).
      draggable: !locked,
      connectable: !locked,
      deletable: false,
    };
    if (component.id === landing) node.className = "landing";
    if (old?.measured) node.measured = old.measured;
    if (old?.dragging) node.dragging = true;
    return node;
  });
  // A removed block stays as a ghost where it was, until its change is reviewed.
  const ghosts = marks.removed.flatMap((item): GhostNodeType[] => {
    const component = readComponent(item.before);
    if (component === null) return [];
    const id = `ghost:${component.id}`;
    const node: GhostNodeType = {
      id,
      type: "ghost",
      position: positionOf(component, item.index ?? 0),
      data: { component, category: categoryOf(component.type), review: item },
      draggable: false,
      connectable: false,
      selectable: false,
      deletable: false,
      focusable: false,
    };
    const old = before.get(id);
    if (old?.measured) node.measured = old.measured;
    return [node];
  });
  return [...blocks, ...ghosts];
}

function buildEdges(
  model: Model,
  types: Record<string, ComponentType>,
  previous: Edge[],
  clear: boolean,
  marks: ReturnType<typeof blockMarks>,
  drawing: { from: string; to: string; onDrawn: () => void } | null,
): Edge[] {
  const selected = new Set(previous.filter((edge) => edge.selected).map((edge) => edge.id));
  const all = components(model);
  const byId = new Map(all.map((component) => [component.id, component]));
  const edges: Edge[] = [];
  connections(model).forEach((connection, index) => {
    const from = splitEnd(connection.from);
    const to = splitEnd(connection.to);
    if (!from || !to) return;
    const source = byId.get(from[0]);
    const target = byId.get(to[0]);
    if (!source || !target) return;
    if (!portsOf(source, own(types, source.type)).outputs.includes(from[1])) return;
    if (!portsOf(target, own(types, target.type)).inputs.includes(to[1])) return;
    const id = `c${index}:${connection.from}>${connection.to}`;
    const mark = marks.connections.get(connection.from);
    const isNew = drawing?.from === connection.from && drawing.to === connection.to;
    const kind = mark ? (mark.before === undefined ? "added" : "changed") : null;
    edges.push({
      ...(kind
        ? { className: `review-${kind}`, label: kind === "added" ? "Added" : "Changed" }
        : {}),
      id,
      source: from[0],
      sourceHandle: from[1],
      target: to[0],
      targetHandle: to[1],
      type: isNew ? "new" : "smoothstep",
      markerEnd: { type: MarkerType.ArrowClosed },
      ariaLabel: `Connection from ${connection.from} to ${connection.to}`,
      selected: !clear && selected.has(id),
      deletable: false,
      data: isNew ? { index, onDrawn: drawing.onDrawn } : { index },
    });
  });
  // A removed connection is drawn as a ghost line while both its ends are drawn.
  const ghosts = new Set(marks.removed.map((item) => (item.before as { id: string }).id));
  for (const item of marks.gone) {
    const removed = item.before as { from?: unknown; to?: unknown };
    const from = typeof removed.from === "string" ? splitEnd(removed.from) : null;
    const to = typeof removed.to === "string" ? splitEnd(removed.to) : null;
    if (!from || !to) continue;
    const end = (id: string, port: string, side: "inputs" | "outputs") => {
      if (ghosts.has(id))
        return { node: `ghost:${id}`, handle: side === "outputs" ? "ghost-out" : "ghost-in" };
      const component = byId.get(id);
      if (!component || !portsOf(component, own(types, component.type))[side].includes(port))
        return null;
      return { node: id, handle: port };
    };
    const source = end(from[0], from[1], "outputs");
    const target = end(to[0], to[1], "inputs");
    if (!source || !target) continue;
    edges.push({
      id: `g:${String(removed.from)}>${String(removed.to)}`,
      source: source.node,
      sourceHandle: source.handle,
      target: target.node,
      targetHandle: target.handle,
      type: "smoothstep",
      className: "review-removed",
      label: "Removed",
      selectable: false,
      focusable: false,
      deletable: false,
    });
  }
  for (const reference of references(model)) {
    edges.push({
      id: `r:${reference.kind}:${reference.from}>${reference.to}`,
      source: reference.from,
      sourceHandle: "ref-out",
      target: reference.to,
      targetHandle: "ref-in",
      type: "reference",
      data: { kind: reference.kind },
      selectable: false,
      focusable: false,
      deletable: false,
    });
  }
  return edges;
}

function ZoomControls({ glide, onFit }: { glide: Glide; onFit: () => void }) {
  const { zoom } = useViewport();
  return (
    <Panel position="bottom-left" className="zoom-controls">
      <button
        type="button"
        className="icon-button"
        aria-label="Zoom in"
        title="Zoom in (Ctrl+=)"
        onClick={glide.zoomIn}
      >
        <MagnifyingGlassPlusIcon aria-hidden="true" size={18} />
      </button>
      <button
        type="button"
        className="icon-button"
        aria-label="Zoom out"
        title="Zoom out (Ctrl+−)"
        onClick={glide.zoomOut}
      >
        <MagnifyingGlassMinusIcon aria-hidden="true" size={18} />
      </button>
      <button
        type="button"
        className="icon-button"
        aria-label="Fit the model in view"
        title="Fit (Ctrl+0)"
        onClick={onFit}
      >
        <CornersOutIcon aria-hidden="true" size={18} />
      </button>
      <button
        type="button"
        className="zoom-level"
        aria-label={`Zoom ${Math.round(zoom * 100)}%. Set to 100%`}
        title="Zoom to 100% (Ctrl+1)"
        onClick={() => glide.zoomTo(1)}
      >
        {Math.round(zoom * 100)}%
      </button>
    </Panel>
  );
}

interface ProcessProps {
  client: ApiClient;
  project: Project;
  toolbar: HTMLElement | null;
  onGo: (route: Route) => void;
  state: SessionState;
  model: Model;
  session: NonNullable<ReturnType<typeof useSession>[1]>;
  types: Record<string, ComponentType>;
}

function ProcessCanvas({
  client,
  project,
  toolbar,
  onGo,
  state,
  model,
  session,
  types,
}: ProcessProps) {
  const { settings, save, setPane } = useSettings();
  const flow = useReactFlow();
  const { nodesStore } = useReactFlowStoreApi();
  const glide = useGlide();
  const readOnly = state.failing;
  // While a write (or a reload) awaits its answer no change is taken: every action is
  // computed from the model shown, which then holds every accepted write.
  const busy = state.busy;
  const locked = readOnly || busy;
  const [nodes, setNodes] = useState<CanvasNode[]>([]);
  const [edges, setEdges] = useState<Edge[]>([]);
  const [placing, setPlacing] = useState<string | null>(null);
  const [carried, setCarried] = useState<Carried | null>(null);
  const [, findPlaceAgain] = useReducer((times: number) => times + 1, 0);
  // The block the pointer has just added, until it has settled where it landed.
  const landing = useRef<{ id: string; joined: boolean } | null>(null);
  const updateInternals = useUpdateNodeInternals();
  // How many blocks of each type the model holds: the palette's "Most used" order.
  const typeCounts = useMemo(() => {
    const counts: Record<string, number> = record<number>();
    for (const component of components(model)) {
      counts[component.type] = (own<number>(counts, component.type) ?? 0) + 1;
    }
    return counts;
  }, [model]);
  const [notice, setNotice] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<(DeletePlan & { edges: number[] }) | null>(null);
  const [connecting, setConnecting] = useState<string | null>(null);
  const [experiment, setExperiment] = useState<string>("");
  const wanted = useRef<string[] | null>(null);
  // The connection the user has just made, until its line is drawn.
  const [drawing, setDrawing] = useState<Parameters<typeof buildEdges>[5]>(null);
  // A line outside the view is not mounted, so it never says it is drawn: without a limit it
  // would be drawn when the user pans to it, long after it was made.
  useEffect(() => {
    if (drawing === null) return;
    const limit = setTimeout(() => setDrawing(null), SETTLE_LIMIT_MS);
    return () => clearTimeout(limit);
  }, [drawing]);
  const [focusAfter, setFocusAfter] = useState<string | null>(null);
  const shownLocally = useRef<ApiResult<unknown> | null>(null);
  const problems = useRef<HTMLElement>(null);
  const area = useRef<HTMLElement>(null);
  const drawn = useRef(new Set<string>());
  drawn.current = new Set(nodes.map((node) => node.id));
  const marks = useMemo(
    () => marksOf({ baseline: state.baseline, model, types: state.types }),
    [state.baseline, model, state.types],
  );
  const marked = useMemo(() => blockMarks(marks), [marks]);
  const [dismissed, setDismissed] = useState(0);
  const [openReview, setOpenReview] = useState(0);
  // A Learn lesson on this project: the step card, and the block its step highlights.
  const { learning } = useLessonFor(project.id);
  const lessonStep = learning
    ? (learning.lesson.steps[learning.step] ?? learning.lesson.exercise)
    : null;
  const learnTarget = lessonStep?.component ?? null;
  const learnTag = learning
    ? `Step ${learning.step + 1} of ${learning.lesson.steps.length + 1}`
    : "";
  const learn = useMemo(
    () => (learnTarget === null ? null : { id: learnTarget, tag: learnTag }),
    [learnTarget, learnTag],
  );

  // The drawing follows the model, the issues, the review marks and the selection.
  useEffect(() => {
    const want = wanted.current;
    setNodes((previous) =>
      buildNodes(
        model,
        types,
        state.issues,
        previous,
        want,
        locked,
        state.renamed,
        marked,
        learn,
        landing.current?.id ?? null,
      ),
    );
    setEdges((previous) => buildEdges(model, types, previous, want !== null, marked, drawing));
    if (want?.every((id) => components(model).some((item) => item.id === id))) {
      wanted.current = null;
    }
  }, [model, types, state.issues, locked, state.renamed, marked, learn, drawing]);

  // A block just added or renamed takes the keyboard focus once it is drawn.
  // React Flow shows a node only once it is measured, so focusing is tried for a few frames.
  useEffect(() => {
    const id = focusAfter;
    if (id === null || !nodes.some((node) => node.id === id)) return;
    let tries = 0;
    let frame = 0;
    const done = (element?: HTMLElement) => {
      setFocusAfter(null);
      const landed = landing.current;
      if (landed?.id !== id) return;
      // Its ports were measured while it was still growing.
      whenSettled(element ?? null, () => {
        landing.current = null;
        updateInternals(id);
        if (!landed.joined) return;
        // The blocks that made room may have left the view. In the same frame as that measuring,
        // after it: it must not read a view that glides. A view the user has chosen stays.
        requestAnimationFrame(() => {
          if (glide.isFitted()) void glide.fit(area.current);
        });
      });
    };
    const focus = () => {
      const element = area.current?.querySelector<HTMLElement>(
        `.react-flow__node[data-id="${CSS.escape(id)}"]`,
      );
      element?.focus({ preventScroll: true });
      if (element && document.activeElement === element) done(element);
      else if (tries++ < 30) frame = requestAnimationFrame(focus);
      else done();
    };
    focus();
    return () => cancelAnimationFrame(frame);
  }, [nodes, focusAfter, updateInternals, glide]);

  // On opening, the view fits the whole model once its blocks are measured and it is checked. A
  // slow check is not waited for: the fit then leaves the room the problems list may take.
  const list = settings.panes?.problems ?? {};
  const listRoom = list.collapsed ? 0 : (list.size ?? limitsOf("problems").standard);
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const limit = setTimeout(() => setSlow(true), CHECK_LIMIT_MS);
    return () => clearTimeout(limit);
  }, []);
  const fitted = useFitOnce(
    components(model).length === 0,
    nodes.length > 0 && nodes.every((node) => node.measured) && (slow || !state.checking),
    nodes,
    () => glide.fit(area.current, { list: state.checking ? listRoom : 0, ms: 0 }),
  );
  const notices = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (notices.current === null || area.current === null) return;
    const watch = new ResizeObserver(() => glide.clearNotices(area.current));
    watch.observe(notices.current);
    // The canvas too: the change a notice is about can also give the top bar another line.
    watch.observe(area.current);
    return () => watch.disconnect();
  }, [glide]);

  // Notices go after 8 seconds (or at the next one).
  useEffect(() => {
    if (notice === null) return;
    const timer = setTimeout(() => setNotice(null), NOTICE_MS);
    return () => clearTimeout(timer);
  }, [notice]);

  const choices = experiments(model);
  const chosenExperiment =
    choices.find((item) => item.id === experiment)?.id ??
    choices.find((item) => item.id === "base")?.id ??
    choices[0]?.id ??
    "";

  const selection: Selection = useMemo(
    () => ({
      // Until the drawing catches up, a block renamed by the last write is found by its new id.
      blocks: nodes
        .filter((node) => node.selected)
        .map((node) => own<string>(state.renamed, node.id) ?? node.id),
      connections: edges
        .filter((edge) => edge.selected && edge.type !== "reference")
        .map((edge) => (edge.data as { index: number }).index),
    }),
    [nodes, edges, state.renamed],
  );
  const narrow = useNarrow();
  const sheet = useSheet(
    learning !== null,
    selection.blocks.length + selection.connections.length === 0
      ? ""
      : `${selection.blocks.join(" ")}|${selection.connections.join(" ")}`,
  );
  // "N changes to review" opens the list in the side panel and moves the focus to it.
  const { reveal } = sheet;
  useEffect(() => {
    if (openReview > 0) reveal("review-heading");
  }, [openReview, reveal]);

  const selectBlocks = useCallback((ids: string[]) => {
    // Ids not drawn yet (a block just added or renamed) are selected when they are.
    wanted.current = ids.every((id) => drawn.current.has(id)) ? null : ids;
    setNodes((previous) => previous.map((node) => ({ ...node, selected: ids.includes(node.id) })));
    setEdges((previous) => previous.map((edge) => ({ ...edge, selected: false })));
  }, []);

  /** Sends one action, built from the model shown; refused while a write awaits its answer. */
  /** Whether a change can be made now; while a write awaits its answer, says to wait. */
  const free = useCallback(() => {
    if (session.getState().busy) setNotice(WAIT);
    return session.canWrite();
  }, [session]);

  const send = useCallback(
    (label: string, edits: EditPlan) =>
      (free()
        ? session.write(editsWrite(label, edits))
        : Promise.resolve(null)) as Promise<ApiResult<unknown> | null>,
    [session, free],
  );

  /** The blocks as they are at 100% text, the size their places are for. */
  const boxes = useCallback((): Box[] => {
    const scale = Number.parseFloat(getComputedStyle(document.documentElement).fontSize) / 16 || 1;
    return nodes
      .filter((node) => node.type === "block")
      .map(({ id, position, measured }) => ({
        id,
        ...position,
        width: (measured?.width ?? BLOCK_WIDTH) / scale,
        height: (measured?.height ?? BLOCK_HEIGHT) / scale,
      }));
  }, [nodes]);

  /**
   * Adds a block at its place. It joins the connection it was let go on, and the blocks that
   * are too close make room. The whole model stays in view when it was.
   */
  const add = useCallback(
    (type: string, { at, joins: line, moves }: LandingPlace, byPointer = false) => {
      setPlacing(null);
      if (!free()) return;
      const ports = throughPorts(type, own(types, type));
      let made = "";
      void session
        .write((current) => {
          made = nextId(current, type);
          landing.current = byPointer ? { id: made, joined: line !== null } : null;
          const edits: Edit[] = [
            { edit: "add_component", id: made, type, params: {}, ui: { x: at.x, y: at.y } },
          ];
          if (line !== null && ports !== null) {
            edits.push(
              { edit: "connect", from: line.from, to: `${made}.${ports.input}` },
              { edit: "connect", from: `${made}.${ports.output}`, to: line.to },
              ...movesIn(current, moves),
            );
          }
          return { kind: "edits", label: `add ${made}`, edits };
        })
        .then((result) => {
          if (result?.kind === "ok") {
            selectBlocks([made]);
            setFocusAfter(made);
            if (line !== null && ports !== null) {
              setNotice(`${made} now sits between ${line.from} and ${line.to}.`);
            }
          } else landing.current = null;
        });
    },
    [session, selectBlocks, free, types],
  );

  const addAtCentre = useCallback(
    (type: string) => {
      const box = area.current?.getBoundingClientRect();
      const centre = box
        ? flow.screenToFlowPosition({ x: box.left + box.width / 2, y: box.top + box.height / 2 })
        : { x: 0, y: 0 };
      add(type, { at: freePlace(model, centre), joins: null, moves: new Map() });
    },
    [add, flow, model],
  );

  // The place shown for the block being carried.
  const held = useRef<LandingPlace | null>(null);

  /**
   * Where a block let go at the pointer lands, centred on it; `null` without a usable pointer.
   * On a line it is where there will be room. A line found is kept until the pointer leaves it,
   * and another is looked for only once the lines are drawn as the model has them.
   */
  const placeAt = (type: string, x: number, y: number): LandingPlace | null => {
    const at = flow.screenToFlowPosition({ x, y });
    if (!Number.isFinite(at.x) || !Number.isFinite(at.y)) return null;
    const free = { x: snap(at.x - BLOCK_WIDTH / 2), y: snap(at.y - BLOCK_HEIGHT / 2) };
    const exact = flow.screenToFlowPosition({ x, y }, { snapToGrid: false });
    const over = { at: exact, zoom: flow.getZoom(), nodes, edges };
    const drawn = nodesStore.getState().nodes === nodes;
    let joins = held.current?.joins ?? null;
    if (joins === null || !stillOver(joins, over)) {
      joins = drawn && throughPorts(type, own(types, type)) !== null ? lineAt(over) : null;
    }
    const room = joins === null ? null : lineRoom(joins, free, boxes());
    return { at: room?.at ?? free, joins, moves: room?.moves ?? new Map() };
  };

  const addAtPointer = (type: string, x: number, y: number) => {
    // A carried block goes where it was last shown.
    const place = held.current ?? placeAt(type, x, y);
    if (place === null) addAtCentre(type);
    else add(type, place, true);
  };

  const carry = (at: Carried | null) => {
    if (at !== null) setPlacing(null);
    setCarried(at);
  };
  // Found at each drawing, since the model may change under a pointer that keeps still.
  const place =
    carried !== null && onCanvas(carried.x, carried.y)
      ? placeAt(carried.type, carried.x, carried.y)
      : null;
  useLayoutEffect(() => {
    held.current = place;
  });

  const drop = ({ type, x, y }: Carried) => {
    if (onCanvas(x, y)) addAtPointer(type, x, y);
  };

  const deletePlan = useCallback((): (DeletePlan & { edges: number[] }) | null => {
    const blocks = selection.blocks;
    const removed = new Set(blocks);
    const all = connections(model);
    const own = all.filter(
      (item) =>
        removed.has(splitEnd(item.from)?.[0] ?? "") || removed.has(splitEnd(item.to)?.[0] ?? ""),
    ).length;
    const others = selection.connections.filter((index) => {
      const item = all[index];
      return (
        item !== undefined &&
        !removed.has(splitEnd(item.from)?.[0] ?? "") &&
        !removed.has(splitEnd(item.to)?.[0] ?? "")
      );
    });
    if (blocks.length === 0 && others.length === 0) return null;
    return { blocks, connections: own + others.length, edges: others };
  }, [selection, model]);

  const doDelete = useCallback(
    (plan: DeletePlan & { edges: number[] }) => {
      const all = connections(model);
      const edits: Edit[] = [
        ...plan.blocks.map((id): Edit => ({ edit: "remove_component", id })),
        ...plan.edges
          .map((index) => all[index])
          .filter((item) => item !== undefined)
          .map((item): Edit => ({ edit: "disconnect", from: item.from })),
      ];
      const label =
        plan.blocks.length > 0
          ? `delete ${plan.blocks.join(", ")}`
          : `disconnect ${plan.edges.map((index) => all[index]?.from).join(", ")}`;
      const order = components(model).map((item) => item.id);
      const next = order.find(
        (id, index) =>
          !plan.blocks.includes(id) && index > order.indexOf(plan.blocks[0] ?? order[0] ?? ""),
      );
      void send(label, edits).then((result) => {
        if (result?.kind !== "ok") return;
        if (plan.blocks.length > 0) {
          setNotice(
            `Deleted ${plan.blocks.join(", ")} and ${plural(plan.connections, "connection")}. Undo (Ctrl+Z).`,
          );
        }
        selectBlocks([]);
        if (next !== undefined) setFocusAfter(next);
        else area.current?.focus();
      });
    },
    [model, send, selectBlocks],
  );

  const requestDelete = useCallback(() => {
    if (readOnly || !free()) return;
    const plan = deletePlan();
    if (plan === null) return;
    if (plan.blocks.length > 0 && settings.interface.ask_before_deleting) setDeleting(plan);
    else doDelete(plan);
  }, [readOnly, free, deletePlan, settings.interface.ask_before_deleting, doDelete]);

  const confirmDelete = (dontAskAgain: boolean) => {
    const plan = deleting;
    setDeleting(null);
    if (plan === null) return;
    if (dontAskAgain) {
      void save({ interface: { ...settings.interface, ask_before_deleting: false } });
    }
    doDelete(plan);
  };

  /**
   * Arrow keys: each press is a move from where the model has the block, sent at once;
   * presses close together are one undo step (the session). A press while a write awaits
   * its answer is not taken.
   */
  const moveSelection = (dx: number, dy: number) => {
    const all = components(model);
    const positions = new Map<string, Point>();
    for (const node of nodes) {
      const index = all.findIndex((item) => item.id === node.id);
      const component = all[index];
      if (!node.selected || component === undefined) continue;
      const from = positionOf(component, index);
      positions.set(node.id, { x: from.x + dx, y: from.y + dy });
    }
    void session.move(positions, true);
  };

  const onNodesChange = useCallback((changes: NodeChangeset<CanvasNode>) => {
    setNodes((previous) => changes.applyTo(previous));
  }, []);

  const onEdgesChange = useCallback((changes: EdgeChangeset) => {
    setEdges((previous) => changes.applyTo(previous));
  }, []);

  const onNodeDragStop = useCallback(
    (_event: unknown, _node: Node, dragged: Node[]) => {
      const positions = new Map<string, Point>();
      for (const node of dragged) {
        const component = components(model).find((item) => item.id === node.id);
        const at = { x: snap(node.position.x), y: snap(node.position.y) };
        const was = component ? positionOf(component, components(model).indexOf(component)) : null;
        if (component && (was?.x !== at.x || was?.y !== at.y || component.ui === undefined)) {
          positions.set(component.id, at);
        }
      }
      if (positions.size > 0 && free()) void session.move(positions);
    },
    [model, session, free],
  );

  /** `connect`; when it replaces a connection, a notice says so (canvas-interactions.md). */
  const connectEnds = useCallback(
    (from: string, to: string) => {
      const was = connections(model).find((item) => item.from === from)?.to;
      void send(`connect ${from} to ${to}`, [{ edit: "connect", from, to }]).then((result) => {
        if (result?.kind === "ok") setDrawing({ from, to, onDrawn: () => setDrawing(null) });
        if (result?.kind === "ok" && was !== undefined && was !== to) {
          setNotice(`${from} now goes to ${to} (was ${was}).`);
        }
      });
    },
    [model, send],
  );

  const onConnect = useCallback(
    (connection: FlowConnection) => {
      if (!connection.sourceHandle || !connection.targetHandle) return;
      connectEnds(
        `${connection.source}.${connection.sourceHandle}`,
        `${connection.target}.${connection.targetHandle}`,
      );
    },
    [connectEnds],
  );

  const isValidConnection = useCallback(
    (connection: Edge | FlowConnection) =>
      connection.sourceHandle !== "ref-out" &&
      connection.targetHandle !== "ref-in" &&
      Boolean(connection.sourceHandle) &&
      Boolean(connection.targetHandle),
    [],
  );

  const onPaneClick = (event: ReactMouseEvent) => {
    if (placing === null || locked) return;
    addAtPointer(placing, event.clientX, event.clientY);
  };

  // While a block is held over a line, the others are drawn where they will make room for it.
  const shownNodes = useMemo(() => {
    const moves = place?.moves;
    if (moves === undefined || moves.size === 0) return nodes;
    return nodes.map((node) => ({ ...node, position: moves.get(node.id) ?? node.position }));
  }, [nodes, place]);

  const joined = place?.joins?.edge;
  const shownEdges = useMemo(
    () =>
      joined === undefined
        ? edges
        : edges.map((edge) => (edge.id === joined ? { ...edge, className: "joined" } : edge)),
    [edges, joined],
  );

  const onCanvasKey = (event: ReactKeyboardEvent) => {
    if (isTyping(event.target)) return;
    const control = event.ctrlKey || event.metaKey;
    const key = event.key;
    if (key === "Delete" || key === "Backspace") {
      event.preventDefault();
      requestDelete();
    } else if (key.startsWith("Arrow") && !control) {
      event.preventDefault();
      event.stopPropagation();
      const step = event.shiftKey ? 40 : 8;
      const dx = key === "ArrowLeft" ? -1 : key === "ArrowRight" ? 1 : 0;
      const dy = key === "ArrowUp" ? -1 : key === "ArrowDown" ? 1 : 0;
      if (selection.blocks.length > 0 && !locked) moveSelection(dx * step, dy * step);
      else glide.pan(-dx * 40, -dy * 40);
    } else if ((key === "c" || key === "C") && !control && !event.altKey) {
      if (selection.blocks.length === 1 && !locked) {
        event.preventDefault();
        setConnecting(selection.blocks[0] ?? null);
      }
    } else if (key === "F2") {
      if (selection.blocks.length === 1) {
        event.preventDefault();
        reveal("block-id");
      }
    } else if (control && (key === "a" || key === "A")) {
      event.preventDefault();
      selectBlocks(components(model).map((item) => item.id));
    } else if (key === "Escape") {
      if (placing !== null) setPlacing(null);
      else selectBlocks([]);
    } else if (control && (key === "=" || key === "+")) {
      event.preventDefault();
      glide.zoomIn();
    } else if (control && key === "-") {
      event.preventDefault();
      glide.zoomOut();
    } else if (control && key === "0") {
      event.preventDefault();
      void glide.fit(area.current);
    } else if (control && key === "1") {
      event.preventDefault();
      glide.zoomTo(1);
    }
  };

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

  const run = useRun(session, project.id, chosenExperiment === "" ? null : chosenExperiment, onGo);

  const undo = useCallback(() => {
    if (!locked) void session.undo();
  }, [session, locked]);
  const redo = useCallback(() => {
    if (!locked) void session.redo();
  }, [session, locked]);

  // Undo, redo and Run work from anywhere on the screen, except while typing in a field.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && placing !== null) {
        setPlacing(null);
        return;
      }
      if (!(event.ctrlKey || event.metaKey) || isTyping(event.target)) return;
      if (document.querySelector(".scrim:not(.leaving)") !== null) return;
      const key = event.key.toLowerCase();
      if (key === "z" && !event.shiftKey) {
        event.preventDefault();
        undo();
      } else if ((key === "z" && event.shiftKey) || key === "y") {
        event.preventDefault();
        redo();
      } else if (key === "enter") {
        event.preventDefault();
        run();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [undo, redo, run, placing]);

  /** Selects a block and centres the view on it. */
  const centreOn = (component: string) => {
    selectBlocks([component]);
    const node = flow.getNode(component);
    if (node) {
      const width = node.measured?.width ?? BLOCK_WIDTH;
      const height = node.measured?.height ?? BLOCK_HEIGHT;
      glide.centre(node.position.x + width / 2, node.position.y + height / 2);
    }
  };

  // Each Learn step selects its block, once the opening view is settled, and centres the view on
  // it only when it is not in clear view: the lesson then keeps the whole model shown.
  const centred = useRef<string | null>(null);
  const stepKey = learning ? `${learning.step}:${learnTarget}` : null;
  const targetNode = nodes.find((node) => node.id === learnTarget);
  const targetReady = targetNode?.measured !== undefined;
  // biome-ignore lint/correctness/useExhaustiveDependencies: centreOn reads the latest nodes
  useEffect(() => {
    if (stepKey === null) {
      centred.current = null;
      return;
    }
    if (learnTarget === null || !targetReady || !fitted || centred.current === stepKey) return;
    const frame = requestAnimationFrame(() => {
      centred.current = stepKey;
      if (glide.shows(area.current, learnTarget)) selectBlocks([learnTarget]);
      else centreOn(learnTarget);
    });
    return () => cancelAnimationFrame(frame);
  }, [stepKey, learnTarget, targetReady, fitted]);

  // The parameter of the problem last chosen, which the side panel turns to.
  const [asked, setAsked] = useState<AskedParameter | null>(null);
  const chooseProblem = (issue: Issue, component: string | null) => {
    if (component !== null && components(model).some((item) => item.id === component)) {
      centreOn(component);
      reveal();
    } else if (issue.path.startsWith("/experiments")) {
      onGo({ screen: "experiment", projectId: project.id });
    } else {
      selectBlocks([]);
      const parameter = issueParameter(issue);
      if (parameter !== null) setAsked({ id: parameter });
      reveal(parameter === null ? undefined : issueField(issue, parameter));
    }
  };

  const review: ReviewActions = useMemo(
    () => ({
      accept: (key) => {
        if (free()) session.accept(key);
      },
      reject: (key) => {
        if (free()) void session.reject(key);
      },
      acceptAll: () => {
        if (free()) session.acceptAll();
      },
      rejectAll: () => {
        if (free()) void session.rejectAll();
      },
      readOnly,
    }),
    [free, session, readOnly],
  );

  /** A row of the changes list selects its block, when the change is a block's. */
  const showChange = (item: Change) => {
    const { ref } = item;
    const id = ref.kind === "list" && ref.key === "components" ? ref.id : null;
    if (id !== null && components(model).some((component) => component.id === id)) centreOn(id);
  };

  const actions: PanelActions = {
    commit: (change) => session.commit(change),
    send: async (label, edits) => {
      const result = await send(label, edits);
      if (result !== null && result.kind !== "ok") shownLocally.current = result;
      return result;
    },
    edit: (label, edits) => {
      void send(label, edits);
    },
    select: selectBlocks,
    remove: requestDelete,
    connect: connectEnds,
    tryChange: {
      experiment: chosenExperiment === "" ? null : chosenExperiment,
      send: (label, edits) => send(label, edits),
      say: setNotice,
    },
  };

  const connectingBlock =
    connecting === null ? undefined : components(model).find((item) => item.id === connecting);
  const inputEnds = components(model).flatMap((component) =>
    portsOf(component, own(types, component.type)).inputs.map((port) => `${component.id}.${port}`),
  );

  const tools = (
    <div className="canvas-tools">
      <SaveState
        state={state}
        reason={
          <RunReason
            state={state}
            onErrors={() => {
              setPane("problems", expanded);
              problems.current?.focus();
            }}
          />
        }
      />
      {narrow && !sheet.open ? <ShowPanel onShow={() => sheet.setOpen(true)} /> : null}
      <ReviewCount
        count={marks.length}
        onOpen={() => {
          selectBlocks([]);
          setOpenReview((count) => count + 1);
        }}
      />
      <button
        type="button"
        className="secondary tool"
        aria-label={state.undoLabel ? `Undo: ${state.undoLabel}` : "Undo"}
        title={state.undoLabel ? `Undo: ${state.undoLabel} (Ctrl+Z)` : "Nothing to undo"}
        disabled={state.undoLabel === null || readOnly}
        aria-disabled={busy || undefined}
        onClick={undo}
      >
        <ArrowUUpLeftIcon aria-hidden="true" size={16} />
        Undo
      </button>
      <button
        type="button"
        className="secondary tool"
        aria-label={state.redoLabel ? `Redo: ${state.redoLabel}` : "Redo"}
        title={state.redoLabel ? `Redo: ${state.redoLabel} (Ctrl+Shift+Z)` : "Nothing to redo"}
        disabled={state.redoLabel === null || readOnly}
        aria-disabled={busy || undefined}
        onClick={redo}
      >
        <ArrowUUpRightIcon aria-hidden="true" size={16} />
        Redo
      </button>
      <label className="experiment-picker">
        <span className="muted small">Experiment</span>
        <select
          className="mono"
          value={chosenExperiment}
          onChange={(event) => setExperiment(event.target.value)}
        >
          {choices.map((item) => (
            <option key={item.id} value={item.id}>
              {item.id}
            </option>
          ))}
        </select>
      </label>
      <label className="experiment-picker">
        <span className="muted small">Fidelity</span>
        <select
          value={fidelity}
          disabled={readOnly}
          aria-disabled={busy || undefined}
          onChange={(event) => chooseFidelity(event.target.value)}
        >
          {Object.hasOwn(FIDELITIES, fidelity) ? null : (
            <option value={fidelity}>{fidelity}</option>
          )}
          {Object.entries(FIDELITIES).map(([value, words]) => (
            <option key={value} value={value}>
              {words}
            </option>
          ))}
        </select>
      </label>
      <RunButton state={state} onRun={run} />
    </div>
  );

  const refusal = state.refusal !== shownLocally.current ? state.refusal : null;
  const panel = (
    <SidePanel
      client={client}
      model={model}
      keys={state.rowKeys.components}
      selection={selection}
      types={types}
      issues={state.issues}
      readOnly={readOnly}
      actions={actions}
      marks={marks}
      onShowChange={showChange}
      parameter={asked}
    />
  );

  return (
    <Saving state={state} session={session}>
      <RevisionContext.Provider value={state.revision}>
        <ReviewContext.Provider value={review}>
          <div
            className={`canvas-screen${placing !== null ? " placing" : ""}${narrow ? " narrow" : ""}`}
            aria-busy={busy}
          >
            {toolbar ? createPortal(tools, toolbar) : tools}
            <h1 className="visually-hidden">Canvas</h1>
            <Palette
              types={types}
              domain={notationOf(model.domain).domain}
              counts={typeCounts}
              placing={placing}
              carrying={carried?.type ?? null}
              readOnly={readOnly}
              onPlace={setPlacing}
              onCarry={carry}
              onDrop={drop}
              onAdd={addAtCentre}
            />
            <div className="canvas-centre">
              <div ref={notices} className="canvas-notices" aria-live="polite">
                {state.failing ? (
                  <Notice kind="error">Not saved: the service is not answering. Retrying.</Notice>
                ) : null}
                {state.eventsClosed !== null ? <Notice kind="error">{LOST_CONTACT}</Notice> : null}
                <Presence>
                  {state.outside !== null && state.outside.seq !== dismissed ? (
                    <OutsideNotice
                      outside={state.outside}
                      clients={clientsOf(state)}
                      onDismiss={() => setDismissed(state.outside?.seq ?? 0)}
                    />
                  ) : null}
                </Presence>
                <ReviewNotice notice={state.reviewNotice} session={session} />
                <UnsavedNotices state={state} session={session} />
                <ServiceProblem result={refusal} />
                <Presence>
                  {notice !== null ? (
                    <Notice onDismiss={() => setNotice(null)}>{notice}</Notice>
                  ) : null}
                </Presence>
              </div>
              <section
                ref={area}
                className="canvas-flow"
                data-region="canvas"
                data-fitted={fitted}
                aria-label="Canvas"
                tabIndex={-1}
                onKeyDownCapture={onCanvasKey}
              >
                {components(model).length === 0 ? <BlankCanvas /> : null}
                <ReactFlow
                  nodes={shownNodes}
                  edges={shownEdges}
                  nodeTypes={nodeTypes}
                  edgeTypes={edgeTypes}
                  onNodesChange={onNodesChange}
                  onEdgesChange={onEdgesChange}
                  onNodeDragStop={onNodeDragStop}
                  onConnect={onConnect}
                  isValidConnection={isValidConnection}
                  onPaneClick={onPaneClick}
                  onEdgeClick={onPaneClick}
                  minZoom={MIN_ZOOM}
                  maxZoom={MAX_ZOOM}
                  snapToGrid
                  snapGrid={[8, 8]}
                  deleteKeyCode={null}
                  onlyRenderVisibleElements
                  nodesDraggable={!locked}
                  nodesConnectable={!locked}
                  elementsSelectable
                  // A selected line stays under the blocks it passes, as every line does.
                  elevateEdgesOnSelect={false}
                  connectOnClick
                >
                  <Background variant={BackgroundVariant.Dots} gap={16} />
                  {carried !== null ? (
                    <Landing
                      carried={carried}
                      place={place}
                      nodes={nodes}
                      edges={edges}
                      onRedrawn={findPlaceAgain}
                    />
                  ) : null}
                  <ZoomControls glide={glide} onFit={() => void glide.fit(area.current)} />
                  <MiniMap pannable zoomable ariaLabel="Overview of the model" />
                </ReactFlow>
              </section>
              <ProblemsList
                ref={problems}
                model={model}
                issues={state.issues}
                checking={state.checking}
                onChoose={chooseProblem}
              />
            </div>
            <SideSheet narrow={narrow} open={sheet.open} onClose={() => sheet.setOpen(false)}>
              {learning ? (
                <div className="side-column">
                  <StepCard
                    learning={learning}
                    model={model}
                    state={state}
                    session={session}
                    present={components(model).some((item) => item.id === learnTarget)}
                    what="block"
                    onGo={onGo}
                  />
                  {panel}
                </div>
              ) : (
                panel
              )}
            </SideSheet>
            <Presence>
              {deleting !== null ? (
                <DeleteDialog
                  plan={deleting}
                  onCancel={() => setDeleting(null)}
                  onDelete={confirmDelete}
                />
              ) : null}
            </Presence>
            <Presence>
              {connectingBlock !== undefined ? (
                <ConnectDialog
                  block={connectingBlock.id}
                  outputs={portsOf(connectingBlock, own(types, connectingBlock.type)).outputs}
                  inputs={inputEnds}
                  current={(port) =>
                    connections(model).find((item) => item.from === `${connectingBlock.id}.${port}`)
                      ?.to
                  }
                  onCancel={() => setConnecting(null)}
                  onConnect={(from, to) => {
                    setConnecting(null);
                    connectEnds(from, to);
                  }}
                />
              ) : null}
            </Presence>
          </div>
        </ReviewContext.Provider>
      </RevisionContext.Provider>
    </Saving>
  );
}

/**
 * The blank canvas's guide (#95; owner decision 188, option A): what to do first, over the
 * empty canvas, without taking a drop or a click from it.
 */
function BlankCanvas() {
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
