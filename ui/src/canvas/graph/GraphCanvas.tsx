/**
 * A model drawn as a graph (spec 3 "Canvas behaviour"; `docs/design/canvas-interactions.md`;
 * `docs/design/wireframes/01-canvas.svg`), whatever its domain: a `GraphNotation` (`types.ts`)
 * says how the model is drawn and which edits an action sends, and this is all the rest.
 *
 * The canvas draws the model the service last returned and nothing else. Every action is one
 * batch of model edits (`CanvasSession`), one undo step: add (drag from the palette, click then
 * click, or Enter; onto a line, the item joins it), link (drag or click port to port, the side
 * panel's pickers, or C), move (drag, arrow keys: one step per burst, or the Position fields),
 * delete (with the confirmation), rename, label and settings in the side panel.
 * Undo and redo write whole models. Validation follows each write by half a second; its
 * issues mark the items and fill the problems list. Run waits for a saved, checked model
 * without errors. After another client's write the canvas names the client in a notice and
 * marks what it added, changed or removed (`review.ts`, `ReviewParts.tsx`), each
 * with Accept and Reject; the side panel lists the marks when nothing is selected.
 */
import {
  CornersOutIcon,
  MagnifyingGlassMinusIcon,
  MagnifyingGlassPlusIcon,
  TreeStructureIcon,
} from "@phosphor-icons/react";
import {
  Background,
  BackgroundVariant,
  type Edge,
  type EdgeChangeset,
  type Connection as FlowConnection,
  MiniMap,
  type Node,
  type NodeChangeset,
  ReactFlow,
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
import type { ApiClient, ApiResult } from "../../api/client";
import type { ComponentType, Issue, Model, Project } from "../../api/types";
import { useNarrow } from "../../app/narrow";
import type { Route } from "../../app/router";
import { useTitleButton } from "../../app/title";
import { plural } from "../../components/counts";
import { Presence } from "../../components/Presence";
import { RunCountText, useRunPace } from "../../experiment/RunCount";
import { runsText } from "../../experiment/runCount";
import { useLessonFor } from "../../learn/LearnContext";
import { stepAt, stepsOf } from "../../learn/lesson";
import { StepCard } from "../../learn/StepCard";
import { NumbersLink } from "../../numbers/NumbersLink";
import { expanded, limitsOf } from "../../panes/sizes";
import { scenariosOf } from "../../results/summary";
import { useSettings } from "../../settings/SettingsContext";
import { SETTLE_LIMIT_MS, whenSettled } from "../../theme/motion";
import { type RanMark, ranMarks, ranWords } from "../AfterRun";
import { AnswerCard } from "../AnswerCard";
import { lock } from "../busy";
import type { Carried } from "../carry";
import { DeleteDialog, deleted } from "../Dialogs";
import { experimentShown } from "../ExperimentPicker";
import { roomOf } from "../fit";
import { useFitOnce } from "../fitOnce";
import { ModelContexts, ModelNotices, ModelTools, useFrame } from "../frame";
import { type Glide, useGlide } from "../glide";
import { Landing, type LandingPlace, lineAt, onCanvas, stillOver } from "../Landing";
import { ModelAbout, useLastDone } from "../ModelAbout";
import {
  BLOCK_HEIGHT,
  BLOCK_WIDTH,
  components,
  experiments,
  fieldOf,
  freePlace,
  GRID,
  issueComponent,
  issueParameter,
  issueSetting,
  nextId,
  type Point,
  snap,
} from "../model";
import { notationOf } from "../notations/registry";
import { own, record } from "../own";
import { Palette } from "../Palette";
import { type AskedParameter, issueField } from "../Parameters";
import { ProblemsList } from "../ProblemsList";
import { type EditPlan, editsWrite } from "../plans";
import { NextRun, RunOptions } from "../RunOptions";
import { targetSent, useRunTarget } from "../RunTarget";
import type { Change } from "../review";
import { type Box, lineRoom } from "../room";
import { type PanelActions, type Selection, SidePanel } from "../SidePanel";
import { SideSheet, useSheet } from "../SideSheet";
import { marksOf, type SessionState } from "../session";
import { RunButton, RunReason, useRun, WAIT } from "../Toolbar";
import { byLook } from "../toFillIn";
import type { useSession } from "../useSession";
import { leastZoom, MAX_ZOOM } from "../zoom";
import { useClearItem, useWhenUp } from "./clearItem";
import { useEnds } from "./ends";
import { focusedSelection, useReached } from "./focused";
import { ItemActionsContext } from "./itemActions";
import { useNaming } from "./naming";
import { drawnAt, placeOf, stretchOf, useTextScale } from "./textScale";
import { tidied } from "./tidy";
import type { BlockDelete, Drawing, End, Ends, GraphNotation } from "./types";

/** How long the opening view waits for the first check, so that it has the list's true height. */
const CHECK_LIMIT_MS = 150;

/** `node` with what the last run says of it. */
function withRun(node: Node, ran: RanMark | undefined): Node {
  if (ran === undefined || node.type !== "block") return node;
  const ariaLabel = `${node.ariaLabel ?? node.id}, ${ranWords(ran)}`;
  return { ...node, data: { ...node.data, ran }, ariaLabel };
}

function isTyping(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return (
    target.isContentEditable ||
    ["INPUT", "SELECT", "TEXTAREA"].includes(target.tagName) ||
    target.closest('[role="dialog"]') !== null
  );
}

/** Whether the focus is in the side panel, or on the name that opens it. */
const isInPanel = (target: EventTarget | null): boolean =>
  target instanceof Element && target.closest(".side-sheet, .title-button") !== null;

function ZoomControls({
  glide,
  onFit,
  onTidy,
  onKey,
  readOnly,
  busy,
}: {
  glide: Glide;
  onFit: () => void;
  onTidy: () => void;
  /** The canvas's own keys work here too. */
  onKey: (event: ReactKeyboardEvent) => void;
  readOnly: boolean;
  busy: boolean;
}) {
  const view = useViewport();
  const { zoom } = view;
  const outside = glide.outside(view);
  return (
    <section className="zoom-controls" aria-label="View" onKeyDownCapture={onKey}>
      {outside > 0 ? (
        <button
          type="button"
          className="outside-view link"
          title="Show the whole model (Ctrl+0)"
          onClick={onFit}
        >
          {outside} outside the view
        </button>
      ) : null}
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
        className="icon-button"
        aria-label="Tidy the drawing"
        title="Tidy: put everything in order from left to right"
        {...lock(readOnly, busy)}
        onClick={onTidy}
      >
        <TreeStructureIcon aria-hidden="true" size={18} />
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
    </section>
  );
}

/** The overview, while part of the drawing is outside the view. */
function Overview({ glide }: { glide: Glide }) {
  return glide.outside(useViewport()) > 0 ? (
    <MiniMap pannable zoomable ariaLabel="Overview of the model" />
  ) : null;
}

interface GraphProps {
  /** How the model's domain is drawn and edited. */
  graph: GraphNotation;
  client: ApiClient;
  project: Project;
  toolbar: HTMLElement | null;
  onGo: (route: Route) => void;
  state: SessionState;
  model: Model;
  session: NonNullable<ReturnType<typeof useSession>[1]>;
  types: Record<string, ComponentType>;
  /** Whether it starts with the model's facts and parameters shown. */
  showsModel: boolean;
}

export function GraphCanvas({
  graph,
  client,
  project,
  toolbar,
  onGo,
  state,
  model,
  session,
  types,
  showsModel,
}: GraphProps) {
  const { settings, save, setPane } = useSettings();
  const flow = useReactFlow();
  const { nodesStore } = useReactFlowStoreApi();
  const glide = useGlide();
  const scale = useTextScale();
  const stretch = useMemo(() => stretchOf(scale, graph.spread), [scale, graph]);
  const readOnly = state.failing;
  // While a write (or a reload) awaits its answer no change is taken: every action is
  // computed from the model shown, which then holds every accepted write.
  const busy = state.busy;
  const locked = readOnly || busy;
  const [nodes, setNodes] = useState<Node[]>([]);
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
  const frame = useFrame(session, readOnly, WAIT);
  const { free, say: setNotice } = frame;
  // What the open question would delete, and what stays selected after it.
  const [deleting, setDeleting] = useState<{ plan: BlockDelete; keeps: string[] } | null>(null);
  const reached = useReached();
  // The dialog that asks for the ends of a new item, and the end it starts from.
  const [choosing, setChoosing] = useState<{ from: string | null } | null>(null);
  const [connecting, setConnecting] = useState<string | null>(null);
  const [experiment, setExperiment] = useState<string>("");
  const wanted = useRef<string[] | null>(null);
  // The connection the user has just made, until its line is drawn.
  const [drawing, setDrawing] = useState<Drawing | null>(null);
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
    () => marksOf({ baseline: state.baseline, model, types: state.types, told: state.told }),
    [state.baseline, model, state.types, state.told],
  );
  const marked = useMemo(() => graph.marks(marks), [graph, marks]);
  const places = useMemo(() => graph.places(model, marked), [graph, model, marked]);
  const [openReview, setOpenReview] = useState(0);
  // A Learn lesson on this project: the step card, and the block its step highlights.
  const { learning } = useLessonFor(project.id);
  const lessonStep = learning ? stepAt(learning.lesson, learning.step) : null;
  const learnTarget = lessonStep?.component ?? null;
  // One object for each step, so the side panel turns to its setting once.
  const lessonSetting = useMemo(
    () =>
      lessonStep?.setting == null
        ? null
        : { component: lessonStep.component, path: lessonStep.setting },
    [lessonStep],
  );
  const learnTag = learning
    ? `Step ${learning.step + 1} of ${stepsOf(learning.lesson).length}`
    : "";
  const learn = useMemo(
    () => (learnTarget === null ? null : { id: learnTarget, tag: learnTag }),
    [learnTarget, learnTag],
  );

  const where = useRunTarget(client);
  const { answer, ended } = useLastDone(client, project.id, state.revision);
  const [isRunShown, setIsRunShown] = useState(true);
  const [picked, setPicked] = useState("");
  const last = answer === "none" ? null : answer;
  const options = useMemo(
    () => (last === null ? [] : scenariosOf(last.body.summary).map(({ id }) => id)),
    [last],
  );
  const option = options.includes(picked) ? picked : (options[0] ?? "");
  const found = useMemo(() => (last === null ? null : ranMarks(last, option)), [last, option]);
  const ran = graph.hasRunMarks === true && isRunShown ? found : null;

  // The drawing follows the model, the issues, the review marks and the selection.
  useEffect(() => {
    const want = wanted.current;
    setNodes((previous) =>
      graph
        .nodes(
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
        )
        // One being dragged is where the pointer has it, in the drawing already.
        .map((node) =>
          node.dragging ? node : { ...node, position: drawnAt(node.position, stretch) },
        )
        .map((node) => withRun(node, ran?.get(node.id))),
    );
    setEdges((previous) => graph.edges(model, types, previous, want !== null, marked, drawing));
    if (want?.every((id) => graph.places(model).has(id))) {
      wanted.current = null;
    }
  }, [
    graph,
    model,
    types,
    state.issues,
    locked,
    state.renamed,
    marked,
    learn,
    drawing,
    stretch,
    ran,
  ]);

  const whenUp = useWhenUp();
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
          whenUp(() => void glide.fitAgain(area.current));
        });
      });
    };
    const focus = () => {
      const element =
        area.current?.querySelector<HTMLElement>(
          `.react-flow__node[data-id="${CSS.escape(id)}"]`,
        ) ?? null;
      // One added outside the view is measured and then not mounted: the view goes to it.
      if (element === null && tries === 2) {
        whenUp(() => glide.find(area.current, id));
      }
      element?.focus({ preventScroll: true });
      reached.settle();
      if (element && document.activeElement === element) done(element);
      else if (tries++ < 60) frame = requestAnimationFrame(focus);
      else done();
    };
    focus();
    return () => cancelAnimationFrame(frame);
  }, [nodes, focusAfter, updateInternals, glide, reached, whenUp]);

  // On opening, the view fits the whole model once its blocks are measured and it is checked. A
  // slow check is not waited for: the fit then leaves the room the problems list may take, and is
  // made again when the check has come, unless the user has moved the view.
  const list = settings.panes?.problems ?? {};
  const listRoom = list.collapsed ? 0 : (list.size ?? limitsOf("problems").standard);
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const limit = setTimeout(() => setSlow(true), CHECK_LIMIT_MS);
    return () => clearTimeout(limit);
  }, []);
  const [guessed, setGuessed] = useState(false);
  const opened = useFitOnce(
    components(model).length === 0,
    nodes.length > 0 && nodes.every((node) => node.measured) && (slow || !state.checking),
    nodes,
    () => {
      setGuessed(state.checking);
      return glide.open(area.current, { list: state.checking ? listRoom : 0, ms: 0 });
    },
  );
  const fitted = opened && !guessed;
  useEffect(() => {
    if (!opened || !guessed || state.checking) return;
    let callOff = () => {};
    const again = () => void glide.fitAgain(area.current, 0).then(() => setGuessed(false));
    const frame = requestAnimationFrame(() => {
      callOff = whenUp(again);
    });
    return () => {
      cancelAnimationFrame(frame);
      callOff();
    };
  }, [opened, guessed, state.checking, glide, whenUp]);
  const notices = useRef<HTMLDivElement>(null);
  const palette = useRef<HTMLElement>(null);
  const low = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (notices.current === null || area.current === null) return;
    // A canvas of another size is fitted again, and so is one that something came over a block of.
    const fitAgain = () => void glide.fitAgain(area.current, 0);
    const size = new ResizeObserver(() => whenUp(fitAgain));
    size.observe(area.current);
    const clearOver = () => glide.clearOver(area.current);
    const over = new ResizeObserver(() => whenUp(clearOver));
    for (const part of [notices.current, palette.current, problems.current, low.current]) {
      if (part !== null) over.observe(part);
    }
    return () => {
      size.disconnect();
      over.disconnect();
    };
  }, [glide, whenUp]);

  const choices = experiments(model);
  const chosen = experimentShown(choices, experiment);
  const chosenExperiment = chosen?.id ?? "";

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
  const pace = useRunPace(client, project.id, model, chosen, ended, where.picked);
  const sheet = useSheet(
    learning !== null,
    selection.blocks.length + selection.connections.length === 0
      ? ""
      : `${selection.blocks.join(" ")}|${selection.connections.join(" ")}`,
    showsModel,
  );
  // "N changes to review" opens the list in the side panel and moves the focus to it.
  const { reveal } = sheet;
  useEffect(() => {
    if (openReview > 0) reveal("review-heading");
  }, [openReview, reveal]);

  const selectBlocks = useCallback(
    (ids: string[]) => {
      // Ids not drawn yet (a block just added or renamed) are selected when they are.
      wanted.current = ids.every((id) => drawn.current.has(id)) ? null : ids;
      setNodes((previous) =>
        previous.map((node) => ({ ...node, selected: ids.includes(node.id) })),
      );
      setEdges((previous) => previous.map((edge) => ({ ...edge, selected: false })));
      reached.settle();
    },
    [reached],
  );

  /** Sends one action, built from the model shown; refused while a write awaits its answer. */
  const send = useCallback(
    (label: string, edits: EditPlan) =>
      (free()
        ? session.write(editsWrite(label, edits))
        : Promise.resolve(null)) as Promise<ApiResult<unknown> | null>,
    [session, free],
  );

  /** The blocks in the size their places are for, whole: the browser measures whole pixels. */
  const boxes = useCallback((): Box[] => {
    return nodes
      .filter((node) => node.type === "block")
      .map(({ id, position, measured }) => ({
        id,
        ...placeOf(position, stretch),
        width: measured?.width === undefined ? BLOCK_WIDTH : Math.round(measured.width / stretch.x),
        height:
          measured?.height === undefined ? BLOCK_HEIGHT : Math.round(measured.height / stretch.y),
      }));
  }, [nodes, stretch]);

  /**
   * Adds a block at its place. It joins the connection it was let go on, and the blocks that
   * are too close make room. The whole model stays in view when it was.
   */
  const add = useCallback(
    (type: string, { at, joins: line, moves }: LandingPlace, byPointer = false) => {
      setPlacing(null);
      if (!free()) return;
      const ports = graph.through(type, types);
      let made = "";
      void session
        .write((current) => {
          made = nextId(current, type);
          landing.current = byPointer ? { id: made, joined: line !== null } : null;
          const edits = graph.add(current, made, type, { at, joins: line, moves }, ports);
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
    [graph, session, selectBlocks, free, types, setNotice],
  );

  /** Adds an item that runs between two ends. */
  const addBetween = (ends: Ends) => {
    const { between } = graph;
    if (between === undefined) return;
    const { type } = between;
    setPlacing(null);
    setChoosing(null);
    if (!free()) return;
    let made = "";
    void session
      .write((current) => {
        made = nextId(current, type);
        const edits = between.add(current, made, type, ends, centre());
        return { kind: "edits", label: `add ${made}`, edits };
      })
      .then((result) => {
        if (result?.kind !== "ok") return;
        selectBlocks([made]);
        setFocusAfter(made);
      });
  };

  const moveEnd = (id: string, end: keyof Ends, to: End) => {
    if (graph.between === undefined) return;
    const moved = graph.between.move(model, id, end, to);
    if (moved === null) setNotice(graph.between.refusal);
    else if (moved === "same") setNotice(graph.between.same);
    else if (moved.edits.length > 0) void send(moved.label, moved.edits);
  };

  const letOnto = (from: string, id: string) => {
    const plan = graph.between?.onto?.(model, from, id) ?? null;
    if (plan !== null && plan.edits.length > 0) void send(plan.label, plan.edits);
    return plan !== null;
  };

  /** Adds a part to an item, and selects it. */
  const addPart = useCallback(
    (owner: string | null, at: Point | null) => {
      setPlacing(null);
      const { parts } = graph;
      if (parts === undefined) return;
      const plan = owner === null ? null : parts.add(model, owner, at);
      if (plan === null) {
        setNotice(parts.refusal);
        return;
      }
      void send(plan.label, plan.edits).then((result) => {
        if (result?.kind !== "ok") return;
        selectBlocks([plan.id]);
        setFocusAfter(plan.id);
      });
    },
    [graph, model, send, selectBlocks, setNotice],
  );
  const addPartAt = (x: number, y: number) => {
    const at = placeOf(flow.screenToFlowPosition({ x, y }, { snapToGrid: false }), stretch);
    addPart(graph.parts?.ownerAt(model, at) ?? null, at);
  };

  const centre = useCallback((): Point => {
    const box = area.current?.getBoundingClientRect();
    if (!box) return { x: 0, y: 0 };
    const { left, right } = roomOf(area.current as HTMLElement);
    const middle = { x: box.left + (left + box.width - right) / 2, y: box.top + box.height / 2 };
    return placeOf(flow.screenToFlowPosition(middle), stretch);
  }, [flow, stretch]);

  const addAtCentre = useCallback(
    (type: string) => {
      if (type === graph.between?.type) {
        setPlacing(null);
        setChoosing({ from: null });
        return;
      }
      if (type === graph.parts?.noun) {
        addPart(graph.parts.ownerOf(model, selection.blocks[0] ?? null), null);
        return;
      }
      // What stands inside an item has its place from the item's corner, not on the canvas.
      const taken = nodes.flatMap(({ id, parentId }) =>
        parentId === undefined ? (places.get(id) ?? []) : [],
      );
      const at = freePlace(taken, centre(), graph.sizeOf(type));
      add(type, { at, joins: null, moves: new Map() });
    },
    [add, addPart, centre, places, graph, model, nodes, selection],
  );

  // The place shown for the block being carried.
  const held = useRef<LandingPlace | null>(null);

  /**
   * Where a block let go at the pointer lands, centred on it; `null` without a usable pointer.
   * On a line it is where there will be room. A line found is kept until the pointer leaves it,
   * and another is looked for only once the lines are drawn as the model has them.
   */
  const placeAt = (type: string, x: number, y: number): LandingPlace | null => {
    const at = placeOf(flow.screenToFlowPosition({ x, y }), stretch);
    if (!Number.isFinite(at.x) || !Number.isFinite(at.y)) return null;
    const { width, height } = graph.sizeOf(type);
    const free = { x: snap(at.x - width / 2), y: snap(at.y - height / 2) };
    const exact = flow.screenToFlowPosition({ x, y }, { snapToGrid: false });
    const over = { at: exact, zoom: flow.getZoom(), nodes, edges };
    const drawn = nodesStore.getState().nodes === nodes;
    let joins = held.current?.joins ?? null;
    if (joins === null || !stillOver(joins, over)) {
      joins = drawn && graph.through(type, types) !== null ? lineAt(over) : null;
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
    if (!onCanvas(x, y)) return;
    if (type === graph.parts?.noun) addPartAt(x, y);
    else if (type === graph.between?.type && !graph.between.outside) setChoosing({ from: null });
    else addAtPointer(type, x, y);
  };

  const doDelete = useCallback(
    (plan: BlockDelete, keeps: readonly string[], detach = true) => {
      const { label, edits } = graph.remove(model, plan, detach);
      const gone = new Set([...plan.blocks, ...(plan.also ?? [])]);
      const order = components(model).map((item) => item.id);
      const [first = order[0] ?? ""] = plan.blocks;
      // What stays selected, as the item a part was removed from; else what holds the part.
      const kept = keeps.filter(
        (id) => !gone.has(id) && !gone.has(graph.parts?.ownerOf(model, id) ?? ""),
      );
      const holder = order.includes(first) ? null : (graph.parts?.ownerOf(model, first) ?? null);
      const next =
        kept[0] ??
        holder ??
        order.find((id, index) => !gone.has(id) && index > order.indexOf(first));
      void send(label, edits).then((result) => {
        if (result?.kind !== "ok") return;
        if (plan.blocks.length > 0) {
          setNotice(`Deleted ${deleted(plan)}. Undo (Ctrl+Z).`);
        }
        selectBlocks(kept);
        if (next !== undefined) setFocusAfter(next);
        else area.current?.focus();
      });
    },
    [graph, model, send, selectBlocks, setNotice],
  );

  /** Deletes these, once the user has confirmed what goes; `keeps` stay selected. */
  const deleteItems = (items: Selection, keeps: string[] = []) => {
    if (readOnly || !free()) return;
    const plan = graph.planDelete(model, items);
    if (plan === null) return;
    if (plan.blocks.length > 0 && settings.interface.ask_before_deleting) {
      setDeleting({ plan, keeps });
    } else doDelete(plan, keeps);
  };
  /** Deletes the selection, or the items named. */
  const requestDelete = (items?: string[]) =>
    items === undefined
      ? deleteItems(selection)
      : deleteItems({ blocks: items, connections: [] }, selection.blocks);

  const confirmDelete = (dontAskAgain: boolean, detach: boolean) => {
    const asked = deleting;
    setDeleting(null);
    if (asked === null) return;
    if (dontAskAgain) {
      void save({ interface: { ...settings.interface, ask_before_deleting: false } });
    }
    doDelete(asked.plan, asked.keeps, detach);
  };

  /** Sends new places; the undo step names what moved in the domain's words. */
  const movePlaces = useCallback(
    (positions: ReadonlyMap<string, Point>, burst: boolean) => {
      const [first = ""] = positions.keys();
      const words =
        positions.size === 1
          ? (graph.wordsOf?.(model, first) ?? first)
          : plural(positions.size, graph.noun);
      return session.move(positions, burst, { moves: graph.moves, words });
    },
    [graph, model, session],
  );

  /**
   * Arrow keys: each press is a move from where the model has the block, sent at once;
   * presses close together are one undo step (the session). A press while a write awaits
   * its answer is not taken.
   */
  const moveBlocks = (ids: string[], dx: number, dy: number) => {
    const positions = new Map<string, Point>();
    const moved = new Set(ids);
    for (const { id, parentId } of nodes) {
      // What stands in an item that moves goes with it.
      const isCarried = parentId !== undefined && moved.has(parentId);
      const from = moved.has(id) && !isCarried ? places.get(id) : undefined;
      if (from !== undefined) positions.set(id, { x: from.x + dx, y: from.y + dy });
    }
    void movePlaces(positions, true);
  };

  /** Tidy: one write, so one undo step; the whole drawing is then in view. */
  const tidy = () => {
    if (readOnly || !free()) return;
    const places = tidied(graph, model);
    if (places.size === 0) {
      setNotice("The drawing is already tidy.");
      return;
    }
    void send("tidy the drawing", graph.moves(model, places)).then((result) => {
      if (result?.kind !== "ok") return;
      setNotice("Tidied the drawing. Undo (Ctrl+Z).");
      requestAnimationFrame(() => void glide.fit(area.current));
    });
  };

  const onNodesChange = useCallback((changes: NodeChangeset<Node>) => {
    setNodes((previous) => changes.applyTo(previous));
  }, []);

  const onEdgesChange = useCallback((changes: EdgeChangeset) => {
    setEdges((previous) => changes.applyTo(previous));
  }, []);

  const onNodeDragStop = useCallback(
    (_event: unknown, _node: Node, dragged: Node[]) => {
      const positions = new Map<string, Point>();
      for (const node of dragged) {
        const was = places.get(node.id);
        if (was === undefined) continue;
        const drawn = placeOf(node.position, stretch);
        const at = { x: snap(drawn.x), y: snap(drawn.y) };
        const component = components(model).find((item) => item.id === node.id);
        const isNew = component !== undefined && component.ui === undefined;
        if (was.x !== at.x || was.y !== at.y || isNew) positions.set(node.id, at);
      }
      if (positions.size > 0 && free()) void movePlaces(positions, false);
    },
    [model, places, movePlaces, free, stretch],
  );

  /** `connect`; when it replaces a connection, a notice says so (canvas-interactions.md). */
  const connectEnds = useCallback(
    (from: string, to: string) => {
      if (graph.links === undefined) return;
      const { label, edits, notice: replaced } = graph.links.link(model, from, to);
      void send(label, edits).then((result) => {
        if (result?.kind !== "ok") return;
        setDrawing({ from, to, onDrawn: () => setDrawing(null) });
        if (replaced !== null) setNotice(replaced);
      });
    },
    [graph, model, send, setNotice],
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

  const onPaneClick = (event: ReactMouseEvent) => {
    if (placing === null || locked || placing === graph.between?.type) return;
    if (placing === graph.parts?.noun) addPartAt(event.clientX, event.clientY);
    else addAtPointer(placing, event.clientX, event.clientY);
  };
  /** A part goes inside an item, so the tool that adds one is used on items. */
  const onNodeClick = (event: ReactMouseEvent) => {
    if (placing !== null && placing === graph.parts?.noun) onPaneClick(event);
  };

  const onEdgeClick = (event: ReactMouseEvent, line: Edge) => {
    const opened = placing === null ? (graph.opens?.(model, line) ?? null) : null;
    if (opened === null) onPaneClick(event);
    else {
      selectBlocks([opened.item]);
      reveal(fieldOf(opened.item, [opened.setting]));
    }
  };

  // While a block is held over a line, the others are drawn where they will make room for it.
  const shownNodes = useMemo(() => {
    const moves = place?.moves;
    if (moves === undefined || moves.size === 0) return nodes;
    return nodes.map((node) => {
      const to = moves.get(node.id);
      return to === undefined ? node : { ...node, position: drawnAt(to, stretch) };
    });
  }, [nodes, place, stretch]);

  const joined = place?.joins?.edge;
  const shownEdges = useMemo(
    () =>
      joined === undefined
        ? edges
        : edges.map((edge) => (edge.id === joined ? { ...edge, className: "joined" } : edge)),
    [edges, joined],
  );

  /**
   * The items a key acts on: the item with the focus, which it selects, or the selection. Where
   * nothing is selected a key that changes nothing (`isSafe`) takes any item with the focus.
   */
  const itemsFor = (target: EventTarget, isSafe = false): Selection => {
    const isFree = isSafe && selection.blocks.length + selection.connections.length === 0;
    const focused = reached.isReached() || isFree ? focusedSelection(target, nodes, edges) : null;
    if (focused === null) return selection;
    selectBlocks(focused.blocks);
    const [connection] = focused.connections;
    if (connection !== undefined) {
      setEdges((previous) =>
        previous.map((edge) => ({
          ...edge,
          selected: (edge.data as { index?: number } | undefined)?.index === connection,
        })),
      );
    }
    return focused;
  };

  const onCanvasKey = (event: ReactKeyboardEvent) => {
    if (isTyping(event.target)) return;
    const control = event.ctrlKey || event.metaKey;
    const key = event.key;
    if (key === "Delete" || key === "Backspace") {
      event.preventDefault();
      deleteItems(itemsFor(event.target));
    } else if (key.startsWith("Arrow") && !control) {
      event.preventDefault();
      event.stopPropagation();
      const step = event.shiftKey ? 40 : 8;
      const dx = key === "ArrowLeft" ? -1 : key === "ArrowRight" ? 1 : 0;
      const dy = key === "ArrowUp" ? -1 : key === "ArrowDown" ? 1 : 0;
      const { blocks } = itemsFor(event.target);
      if (blocks.length > 0 && !locked) moveBlocks(blocks, dx * step, dy * step);
      else glide.pan(-dx * 40, -dy * 40);
    } else if ((key === "c" || key === "C") && !control && !event.altKey) {
      const { blocks } = itemsFor(event.target);
      const [from = ""] = blocks;
      if (graph.links !== undefined && blocks.length === 1 && !locked) {
        event.preventDefault();
        setConnecting(from);
      } else if (graph.between !== undefined && blocks.length === 1 && !locked) {
        if (!graph.between.takes(model, from, null)) return;
        event.preventDefault();
        setChoosing({ from });
      }
    } else if (key === "F2") {
      if (itemsFor(event.target, true).blocks.length === 1) {
        event.preventDefault();
        reveal("block-id");
      }
    } else if (control && (key === "a" || key === "A")) {
      event.preventDefault();
      selectBlocks(components(model).map((item) => item.id));
    } else if (key === "Escape") {
      // React Flow, which hears it next, would select the item with the focus again.
      event.stopPropagation();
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

  const run = useRun(
    session,
    project.id,
    chosenExperiment === "" ? null : chosenExperiment,
    onGo,
    targetSent(where, model),
    () => toFirst(),
  );

  // The side panel goes with what it shows, and gives the focus back to where it came from.
  const closePanel = () => {
    const [chosen] = selection.blocks;
    const item = chosen === undefined ? null : `.react-flow__node[data-id="${CSS.escape(chosen)}"]`;
    const back = item ?? (selection.connections.length > 0 ? ".canvas-flow" : ".title-button");
    selectBlocks([]);
    sheet.setOpen(false);
    (document.querySelector<HTMLElement>(back) ?? area.current)?.focus();
  };
  const latestClose = useRef(closePanel);
  latestClose.current = closePanel;
  const isModelShown = sheet.open && selection.blocks.length + selection.connections.length === 0;
  useTitleButton(isModelShown, () => {
    if (isModelShown) closePanel();
    else {
      selectBlocks([]);
      reveal();
    }
  });
  // The one item selected, a block or a line, and where it is: one that moves may go under a pane.
  const chosenNodes = nodes.filter((node) => node.selected);
  const chosenLines = edges.filter((edge) => edge.selected && edge.type !== "reference");
  const [chosenItem = null] =
    chosenNodes.length + chosenLines.length === 1
      ? [...chosenNodes, ...chosenLines].map(({ id }) => id)
      : [];
  const chosenAt = nodes.find((node) => node.id === chosenItem)?.position;
  const chosenPlace = chosenAt === undefined ? "" : `${chosenAt.x},${chosenAt.y}`;
  useClearItem({
    glide,
    canvas: area,
    item: chosenItem,
    place: chosenPlace,
    isOpen: sheet.open,
    isReady: fitted,
    whenUp,
  });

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
      if (event.key === "Escape" && !isTyping(event.target) && isInPanel(event.target)) {
        latestClose.current();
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
    glide.centre(area.current, component);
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
    // "Run it" names no block: the step after it, or Back, then selects its own.
    if (learnTarget === null) centred.current = stepKey;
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

  /** To the first setting to fill in. */
  const toFirst = () => {
    const [first] = byLook(state.issues, model).unset;
    const component = first === undefined ? null : issueComponent(first, model);
    if (first === undefined || component === null) return;
    centreOn(component);
    // The kind of a distribution is chosen in the field of the whole.
    const setting = issueSetting(first)?.replace(/\/dist$/, "") ?? "";
    reveal(`${fieldOf(component, [])}${setting}`);
  };

  // Asked for on another screen, whose Run waits for it.
  // biome-ignore lint/correctness/useExhaustiveDependencies: once, when the drawing is ready
  useEffect(() => {
    if (fitted && session.takeFirst()) toFirst();
  }, [fitted, session]);

  /** A row of the changes list selects its block, when the change is a block's. */
  const showChange = (item: Change) => {
    const { ref } = item;
    const id = ref.kind === "list" && ref.key === "components" ? ref.id : null;
    if (id !== null && components(model).some((component) => component.id === id)) centreOn(id);
  };

  const isChoosing = placing !== null && placing === graph.between?.type;
  const ends = useEnds({
    between: graph.between,
    model,
    stretch,
    choosing: isChoosing,
    locked,
    onAdd: addBetween,
    onMove: moveEnd,
    onOnto: letOnto,
    say: setNotice,
  });
  const naming = useNaming(graph.hasNames && !locked, model, selection.blocks);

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

  const itemActions = useMemo(
    () => ({
      locked,
      addPart: (owner: string) => addPart(owner, null),
      resize: (id: string, size: { width: number; height: number }) =>
        void send(`resize ${id}`, (current) => graph.size?.set(current, id, size) ?? null),
    }),
    [locked, addPart, send, graph],
  );

  const connectingBlock =
    connecting === null ? undefined : components(model).find((item) => item.id === connecting);

  const choice = {
    model,
    experiments: { listed: choices, shown: chosen?.id, onChoose: setExperiment },
    where,
  };
  const tools = (
    <ModelTools
      state={state}
      reason={
        <>
          <RunReason
            state={state}
            onErrors={() => {
              setPane("problems", expanded);
              problems.current?.focus();
            }}
            onUnset={toFirst}
          />
          <NextRun {...choice} />
        </>
      }
      changes={marks.length}
      onReview={() => {
        selectBlocks([]);
        setOpenReview((count) => count + 1);
      }}
      undo={undo}
      redo={redo}
      keys
      link={<NumbersLink {...{ client, project, model, onGo }} />}
    >
      <RunButton
        state={state}
        {...(chosen === undefined ? {} : { what: runsText(model, chosen) })}
        onRun={run}
      />
      <RunOptions {...choice}>
        {graph.Tools === undefined ? null : <graph.Tools {...{ model, readOnly, busy, send }} />}
      </RunOptions>
    </ModelTools>
  );

  const refusal = state.refusal !== shownLocally.current ? state.refusal : null;
  const panel = (
    <SidePanel
      client={client}
      model={model}
      graph={graph}
      places={places}
      keys={state.rowKeys.components}
      renamed={state.renamed}
      selection={selection}
      types={types}
      issues={state.issues}
      readOnly={readOnly}
      actions={actions}
      marks={marks}
      onShowChange={showChange}
      parameter={asked}
      // Where the step card scrolls with the settings, a turn to one would take the card away.
      lesson={narrow ? null : lessonSetting}
      about={
        <>
          <ModelAbout
            model={model}
            fallback={project.name ?? project.id}
            experiment={chosen}
            answer={answer}
            projectId={project.id}
            onGo={onGo}
          />
          {chosen === undefined ? null : (
            <div className="panel-section">
              <RunCountText model={model} experiment={chosen} pace={pace} />
            </div>
          )}
        </>
      }
    />
  );

  return (
    <ModelContexts state={state} session={session} review={frame.review}>
      <div
        className={`canvas-screen canvas-graph${placing !== null ? " placing" : ""}${narrow ? " narrow" : ""}`}
        aria-busy={busy}
      >
        {toolbar ? createPortal(tools, toolbar) : tools}
        <h1 className="visually-hidden">Model</h1>
        <Palette
          ref={palette}
          types={types}
          domain={notationOf(model.domain).domain}
          noun={graph.noun}
          counts={typeCounts}
          placing={placing}
          carrying={carried?.type ?? null}
          readOnly={readOnly}
          onPlace={setPlacing}
          onCarry={carry}
          onDrop={drop}
          onAdd={addAtCentre}
          part={graph.parts ?? null}
          hint={
            isChoosing
              ? `Click where the ${placing} ${ends.hasStart ? "ends" : "starts, then where it ends"}. ${graph.between?.outside ? "Empty canvas is outside the model. " : ""}Escape cancels.`
              : placing !== null && placing === graph.parts?.noun
                ? graph.parts.hint
                : null
          }
        />
        <section
          ref={area}
          className="canvas-flow"
          data-least-text={graph.leastText}
          data-region="canvas"
          // "early" is shown too: the check has not come, and the view may be fitted again.
          data-fitted={opened && guessed ? "early" : fitted}
          aria-label="Canvas"
          tabIndex={-1}
          onKeyDownCapture={onCanvasKey}
          onFocusCapture={reached.onFocusCapture}
          {...ends.handlers}
          onMouseDownCapture={(event) => {
            if (!naming.press(event)) ends.handlers.onMouseDownCapture(event);
          }}
          onClickCapture={naming.click}
        >
          {components(model).length === 0 ? <graph.Blank /> : null}
          <ItemActionsContext value={itemActions}>
            <ReactFlow
              nodes={shownNodes}
              edges={shownEdges}
              nodeTypes={graph.nodeTypes}
              edgeTypes={graph.edgeTypes}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onNodeDragStop={onNodeDragStop}
              onConnect={onConnect}
              isValidConnection={graph.links?.canLink ?? (() => false)}
              onPaneClick={onPaneClick}
              onNodeClick={onNodeClick}
              onEdgeClick={onEdgeClick}
              minZoom={leastZoom(scale)}
              maxZoom={MAX_ZOOM}
              snapToGrid
              snapGrid={[GRID * stretch.x, GRID * stretch.y]}
              deleteKeyCode={null}
              onlyRenderVisibleElements
              nodesDraggable={!locked}
              nodesConnectable={!locked && graph.links !== undefined}
              elementsSelectable
              // A selected line stays under the blocks it passes, as every line does.
              elevateEdgesOnSelect={false}
              connectOnClick
              // Away from the buttons that come at the bottom right.
              attributionPosition="bottom-left"
            >
              <Background variant={BackgroundVariant.Dots} gap={[16 * stretch.x, 16 * stretch.y]} />
              {carried !== null ? (
                <Landing
                  carried={carried}
                  place={place}
                  stretch={stretch}
                  nodes={nodes}
                  edges={edges}
                  onRedrawn={findPlaceAgain}
                  Item={graph.Landing}
                />
              ) : null}
              {ends.line}
            </ReactFlow>
          </ItemActionsContext>
        </section>
        <div className="canvas-centre">
          <div className="canvas-top" data-region-of="canvas">
            <div ref={notices} className="canvas-notices" aria-live="polite">
              <ModelNotices {...{ state, session, frame, refusal }} />
            </div>
            <ZoomControls
              glide={glide}
              onFit={() => void glide.fit(area.current)}
              onTidy={tidy}
              onKey={onCanvasKey}
              readOnly={readOnly}
              busy={busy}
            />
          </div>
          <div ref={low} className="canvas-low" data-region-of="canvas">
            {fitted ? <Overview glide={glide} /> : null}
            {last !== null ? (
              <AnswerCard
                answer={last}
                options={options}
                option={option}
                hasMarks={graph.hasRunMarks === true && found !== null && found.size > 0}
                isShown={isRunShown}
                projectId={project.id}
                onGo={onGo}
                onOption={setPicked}
                onShow={setIsRunShown}
              />
            ) : null}
          </div>
          <ProblemsList
            ref={problems}
            model={model}
            issues={state.issues}
            checking={state.checking}
            onChoose={chooseProblem}
          />
        </div>
        <SideSheet narrow={narrow} open={sheet.open} onClose={closePanel}>
          {learning ? (
            <div className="side-column">
              <StepCard
                learning={learning}
                model={model}
                state={state}
                session={session}
                client={client}
                present={
                  learnTarget === null || components(model).some((item) => item.id === learnTarget)
                }
                what={graph.noun}
                target={targetSent(where, model)}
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
              plan={deleting.plan}
              noun={graph.noun}
              onCancel={() => setDeleting(null)}
              onDelete={confirmDelete}
            />
          ) : null}
        </Presence>
        <Presence>
          {choosing !== null && graph.between !== undefined ? (
            <graph.between.Dialog
              model={model}
              from={choosing.from}
              onCancel={() => setChoosing(null)}
              onAdd={addBetween}
            />
          ) : null}
        </Presence>
        <Presence>
          {connectingBlock !== undefined && graph.links !== undefined ? (
            <graph.links.LinkDialog
              model={model}
              types={types}
              from={connectingBlock}
              onCancel={() => setConnecting(null)}
              onLink={(from, to) => {
                setConnecting(null);
                connectEnds(from, to);
              }}
            />
          ) : null}
        </Presence>
      </div>
    </ModelContexts>
  );
}
