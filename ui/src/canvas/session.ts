/**
 * The open model of one project, as the Canvas edits it (spec 3 "Canvas behaviour";
 * `docs/design/canvas-interactions.md`).
 *
 * - **Single source.** The model shown is the last one the service returned; every change
 *   is a write to the service (`POST .../model/edits`, or `PUT .../model` for undo, redo and
 *   clearing), and the response is the truth.
 * - **One write at a time, and nothing else meanwhile.** While a write, or a reload, awaits
 *   its answer the session is `busy` and refuses every other change (`null`), so every
 *   action is computed from the model actually shown, which holds every accepted write.
 *   On a local service the wait is a few milliseconds (review of PR #45: actions computed
 *   against a model that queued writes would still change gave seven findings in three
 *   rounds; the queue was removed). A write that gets no usable answer is retried every 2
 *   seconds, and the canvas is read-only meanwhile. Only what is typed in a field, and a
 *   choice given in a plan's Table view, in the Parameters panel or of a unit, waits its turn
 *   (`commit`, `waiting.ts`; issues 795 and 872): it is built from the model at its turn, and
 *   told by field and value when it is not saved.
 * - **Undo and redo** keep the whole model before and after each write; undo writes the
 *   earlier model with `PUT .../model?base_revision=N`, redo the later one. The number of
 *   steps kept is set by the caller (Settings, `undo_steps`). A move of the same blocks
 *   less than half a second after the previous move joins that move's step, so a burst of
 *   arrow presses is one step.
 * - **Validation** runs half a second after the last write; a result for an older write
 *   is dropped.
 * - **Other clients.** A `model` event whose revision is newer than the canvas's own, once
 *   its write has answered, reloads the model and clears undo and redo; a 409 with E181
 *   does the same. The model shown before the first outside change not yet reviewed is
 *   kept as the baseline, with the user's own writes folded in; the marks are always the
 *   comparison of the baseline with the model shown (`review.ts`, AKS-137). Accept puts
 *   the item as shown into the baseline and writes nothing; Reject writes the model shown
 *   with the item as in the baseline, Reject all writes the baseline, each a whole model
 *   like undo and one undo step. Each step records the baseline at both ends, and undo
 *   and redo restore it item by item (`replayedBaseline`; issue 511), so no undo moves an
 *   outside change into the baseline. All are changes like any other: refused while busy.
 */

import type { ApiClient, ApiResult, EventSocket } from "../api/client";
import { roundedIn } from "../api/exact";
import type {
  Edit,
  Issue,
  Model,
  ModelWriteBody,
  ProjectEvent,
  Rename,
  RunTarget,
  StartedRun,
} from "../api/types";
import { plural } from "../components/counts";
import { RequestOrder } from "../components/requestOrder";
import { foundIn } from "../issues/issueWords";
import { components, movesIn, type Point, readNumber } from "./model";
import { record } from "./own";
import {
  absorb,
  addedName,
  adoptAll,
  brokenBaselineText,
  builtOn,
  type Change,
  changeSubject,
  changesBetween,
  missingNames,
  nameKey,
  putItem,
  type Rejecting,
  type RenameTypes,
  refusedText,
  renameBackEdits,
  renamedModel,
  replayedBaseline,
  restore,
  reviewChanges,
  sameValue,
  suppliedIn,
  takenInText,
  toldAfter,
  touchedBy,
  withoutRename,
} from "./review";
import { movedKeys, NO_ROWS, type Places, type RowKeys, rowPlaces, undone } from "./rows";
import { RunTried } from "./toFillIn";
import { heard, isOver, NOTHING_TOLD, stillTold, type Told, toldAt, toldFrom, upTo } from "./told";
import {
  type Commit,
  type Given,
  OUTSIDE_WHY,
  refusedWhy,
  stillUnsaved,
  UNREAD_WHY,
  type Unsaved,
  unsaved,
} from "./waiting";

export const RETRY_MS = 2000;
export const VALIDATE_MS = 500;
/** Moves of the same blocks less than this apart are one undo step (a burst of arrows). */
export const MOVE_BURST_MS = 500;

/** One undo step: the model before and after one write. */
export interface Step {
  label: string;
  before: Model;
  after: Model;
  /** Where its edits took each row, read backwards by its undo; `null` for a whole model. */
  places: Places | null;
  /** For a move: the blocks it moved, so a following move of them can join it. */
  moved?: string;
  /** The baseline at each end of the step (the model where nothing was marked), so that its
   * undo and redo restore the review marks rather than infer them (issue 511; reviews of
   * pull request 639, `replayedBaseline`). */
  baselines: { before: Model; after: Model };
  /** The renames told of at each end, for the same reason (`toldAfter`). */
  told: { before: readonly Rename[]; after: readonly Rename[] };
}

/** What one user action writes: edits, or a whole model; `reject` for a Reject (`absorb`). */
export type Write = (
  | { kind: "edits"; label: string; edits: Edit[] }
  | { kind: "model"; label: string; model: Model }
) & { reject?: Exclude<Rejecting, false> };

/** Builds the write from the model shown; `null` sends nothing. */
export type Plan = (model: Model) => Write | null;

/** The last outside change: the revisions it spans, and whether a write of ours was refused. */
export interface Outside {
  /** The revision shown before the reload, and the one read. */
  from: number;
  to: number;
  /** The canvas's own write was refused with 409 E181. */
  conflict: boolean;
  /** Counts outside changes, so a notice dismissed for one shows again for the next. */
  seq: number;
}

export interface SessionState {
  status: "loading" | "ready" | "unavailable";
  /** The schema's component types, a rename is read from (`setTypes`); one copy for all. */
  types: RenameTypes | null;
  /** Why the model could not be loaded, as the service said it. */
  loadProblem: ApiResult<unknown> | null;
  model: Model | null;
  /** The key of each of its rows, which stays the row's own (`rows.ts`; issue 795). */
  rowKeys: RowKeys;
  revision: number;
  /** The issues of the last validation of the current revision. */
  issues: Issue[];
  /** A validation is waiting for its half second or for its answer. */
  checking: boolean;
  /** A write is waiting for its answer. */
  saving: boolean;
  /** A write, a reload or a run's start is waiting for its answer: no other change is taken. */
  busy: boolean;
  /** `POST .../runs` is waiting for its answer (AKS-138). */
  starting: boolean;
  /** A write got no usable answer: the canvas is read-only and the write is retried. */
  failing: boolean;
  /** The service refused the last write (400 E180, 409 E181, ...); cleared by the next. */
  refusal: ApiResult<unknown> | null;
  /** The values typed that were not saved, one a field, until dismissed or saved (`commit`). */
  unsaved: readonly Unsaved[];
  undoLabel: string | null;
  redoLabel: string | null;
  /** How many times another client's change reloaded the model. */
  reloads: number;
  /**
   * The model before the first outside change not yet reviewed, with the user's own writes
   * since folded in; `null` when nothing is to be reviewed. The marks compare it with
   * `model`.
   */
  baseline: Model | null;
  /** The last outside change, for its notice; `null` until one happens. */
  outside: Outside | null;
  /**
   * The review's last notice: renames taken in, a refusal (gone with the next success), or
   * a Reject all's broken baseline (pull request 505); dismissed for every screen at once.
   */
  reviewNotice: { text: string; seq: number; refusal: boolean } | null;
  /** The client of each `model` event the notice may need, by revision. */
  writers: Readonly<Record<number, string | null>>;
  /** The renames of the writes since the baseline, as their events come (issue 506). */
  hearing: Told;
  /** The renames the service told of, from the baseline's names to those shown; none where a
   * write between the two was not announced, and the comparison alone says (`review.ts`). */
  told: readonly Rename[];
  /** The events socket closed with this reason (lost contact). */
  eventsClosed: string | null;
  /**
   * The renames the last accepted write made, old id to new, given with its model so the
   * selection and the side panel follow a renamed block in the same drawing.
   */
  renamed: Readonly<Record<string, string>>;
  /**
   * How many `data` events the project's events have sent (issue 266): a screen that
   * shows the project's data reads it again when this changes, whoever changed it.
   */
  dataChanges: number;
  /** How many `run` events of the project came, so that who shows its runs reads them again. */
  runChanges: number;
}

export interface SessionOptions {
  undoLimit: number;
  setTimer?: (callback: () => void, ms: number) => unknown;
  clearTimer?: (handle: unknown) => void;
  now?: () => number;
}

export const INITIAL_STATE: SessionState = {
  status: "loading",
  types: null,
  loadProblem: null,
  model: null,
  rowKeys: NO_ROWS,
  revision: 0,
  issues: [],
  checking: true,
  saving: false,
  busy: false,
  starting: false,
  failing: false,
  refusal: null,
  unsaved: [],
  undoLabel: null,
  redoLabel: null,
  reloads: 0,
  baseline: null,
  outside: null,
  reviewNotice: null,
  writers: {},
  hearing: NOTHING_TOLD,
  told: NOTHING_TOLD.renames,
  eventsClosed: null,
  renamed: {},
  dataChanges: 0,
  runChanges: 0,
};

/** What `hearing` tells of the model of revision `shown`. */
function tellsOf(hearing: Told, shown: number): Pick<SessionState, "hearing" | "told"> {
  return { hearing, told: toldAt(hearing, shown) };
}

/** `hearing` after a write of the user's own: its renames are no outside change. */
function ownWrite(hearing: Told, revision: number): Told {
  return heard(hearing, revision, [], revision);
}

/** The clients named in the notice of the last outside change, in revision order. */
export function clientsOf(state: SessionState): string[] {
  const outside = state.outside;
  if (outside === null) return [];
  const found: string[] = [];
  for (const [revision, client] of Object.entries(state.writers)) {
    const at = Number(revision);
    if (at > outside.from && at <= outside.to && client !== null && !found.includes(client)) {
      found.push(client);
    }
  }
  return found;
}

/** The baseline, or `null` once nothing differs from `model`. */
function settle(baseline: Model, model: Model): Model | null {
  return changesBetween(baseline, model).length === 0 ? null : baseline;
}

/** The review marks of a state: its baseline against the model shown, by `types` (issue 263). */
export function marksOf(
  state: Pick<SessionState, "baseline" | "model" | "types" | "told">,
): Change[] {
  return state.baseline === null || state.model === null
    ? []
    : reviewChanges(state.baseline, state.model, state.types, state.told);
}

/** `merge` is a move that joins the previous move's undo step. */
type History = "do" | "merge" | "undo" | "redo";

export class CanvasSession {
  private state: SessionState = INITIAL_STATE;
  private readonly listeners = new Set<() => void>();
  private undoStack: Step[] = [];
  private redoStack: Step[] = [];
  /** The write or reload in flight, if any. */
  private current: Promise<unknown> = Promise.resolve();
  /** The fields' changes to send after it, in the order they were made. */
  private waiting: Commit[] = [];
  /** The writes, reloads and run starts, one at a time, and the validation they set aside. */
  private readonly order = new RequestOrder();
  private readonly tried = new RunTried();
  private validateTimer: unknown = null;
  private socket: EventSocket | null = null;
  private stopped = false;
  /** The last move: which blocks, and when it was asked for. */
  private lastMove: { moved: string; at: number } | null = null;
  /** The newest revision another client announced while the session was busy. */
  private announced = 0;
  private undoLimit: number;
  private readonly setTimer: (callback: () => void, ms: number) => unknown;
  private readonly clearTimer: (handle: unknown) => void;
  private readonly now: () => number;

  constructor(
    private readonly client: ApiClient,
    private readonly pid: string,
    options: SessionOptions,
  ) {
    this.undoLimit = options.undoLimit;
    this.setTimer = options.setTimer ?? ((callback, ms) => setTimeout(callback, ms));
    this.clearTimer =
      options.clearTimer ?? ((handle) => clearTimeout(handle as ReturnType<typeof setTimeout>));
    this.now = options.now ?? (() => Date.now());
  }

  readonly subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  readonly getState = (): SessionState => this.state;

  /** Updates the state; after `stop`, the write in flight keeps it current, unannounced. */
  private set(change: Partial<SessionState>): void {
    if (change.busy === true) this.order.begin();
    this.state = {
      ...this.state,
      ...change,
      undoLabel: this.undoStack.at(-1)?.label ?? null,
      redoLabel: this.redoStack.at(-1)?.label ?? null,
    };
    if (!this.stopped) for (const listener of this.listeners) listener();
    if (change.busy === false) this.order.end();
  }

  /** Loads the model, opens the project's events and validates. */
  start(): void {
    this.client.rounded.clear(); // Those of the project that was open before.
    this.current = (async () => {
      const loaded = await this.client.getModel(this.pid);
      if (this.stopped) return;
      if (loaded.kind !== "ok") {
        this.set({ status: "unavailable", loadProblem: loaded, checking: false });
        return;
      }
      const { model, revision } = loaded.data;
      const hearing = toldFrom(NOTHING_TOLD, revision);
      this.set({ status: "ready", ...this.shows(model, null), revision, hearing });
      this.socket = this.client.projectEvents(this.pid, {
        onEvent: (event) => this.onEvent(event),
        onClose: (code, reason) => {
          if (code !== 1000) this.set({ eventsClosed: reason });
        },
      });
      this.scheduleValidate(0);
    })();
  }

  /** Stops: the write in flight is still answered once (no retries), then the socket closes. */
  stop(): void {
    if (this.stopped) return;
    this.stopped = true;
    this.order.drop();
    if (this.validateTimer !== null) this.clearTimer(this.validateTimer);
    void this.current.finally(() => this.socket?.close());
  }

  setUndoLimit(limit: number): void {
    this.undoLimit = limit;
    this.trim();
    this.set({});
  }

  /** Whether a change would be taken now. */
  canWrite(): boolean {
    return (
      this.state.status === "ready" && !this.state.busy && !this.state.failing && !this.stopped
    );
  }

  /** Sends one user action; `null` when it is not taken (busy, read-only, not loaded). */
  write(plan: Plan): Promise<ApiResult<ModelWriteBody> | null> {
    if (!this.canWrite()) return Promise.resolve(null);
    this.lastMove = null;
    return this.send("do", plan);
  }

  /**
   * Saves what was typed or chosen in a field: now, or after the write, reload or run's start
   * under way; where it cannot be made any more it is told. `false` when nothing is saved for it, and
   * its field shows the saved value again.
   */
  commit(change: Commit): boolean {
    const why = this.gone(change);
    if (why !== null) {
      this.lose([change], why);
      return false;
    }
    if (this.canWrite()) return this.sendCommit(change);
    this.waiting.push(change);
    return true;
  }

  private sendCommit(change: Commit): boolean {
    const before = this.state.model;
    const write = before === null ? null : change.plan(before, this.state.rowKeys);
    if (before === null || write === null) return false;
    const why = this.roundedWhy(write, readNumber(change.typed));
    if (why !== null) {
      this.lose([change], why);
      return false;
    }
    this.lastMove = null;
    this.post("do", before, write, undefined, change).catch((error: unknown) => {
      this.lose([change], UNREAD_WHY);
      console.error(error); // No caller waits for a field's change, so its error is told here.
    });
    return true;
  }

  /** Sends the next change that waits, if any. */
  private next(): void {
    for (let change = this.waiting.shift(); change; change = this.waiting.shift()) {
      if (this.sendCommit(change)) return;
    }
  }

  /** Tells the fields and values of `changes`, which were not saved. */
  lose(changes: readonly Given[], why: string): void {
    if (changes.length === 0) return;
    let told = this.state.unsaved;
    for (const change of changes) {
      const notice = unsaved(change.field, change.typed, why);
      const place = change.field.place;
      // The last value given in a field is the one told, and one notice says it (issue 872).
      told = told.some((item) => item.field.place === place)
        ? told.map((item) => (item.field.place === place ? notice : item))
        : [...stillUnsaved(change, told, this.state.rowKeys), notice];
    }
    this.set({ unsaved: told });
  }

  /** The model holds what was typed in a field, so nothing is sent: a notice of it goes. */
  settle(given: Given): void {
    const left = stillUnsaved(given, this.state.unsaved, this.state.rowKeys);
    if (left.length < this.state.unsaved.length) this.set({ unsaved: left });
  }

  /** Dismisses the notice of a value that was not saved, on every screen. */
  dismissUnsaved(place: string): void {
    this.set({ unsaved: this.state.unsaved.filter((item) => item.field.place !== place) });
  }

  private gone(change: Commit): string | null {
    return this.state.model === null ? null : change.gone(this.state.model, this.state.rowKeys);
  }

  /** After a write of the canvas's own: tells the waiting changes whose row has gone. */
  private loseGone(): void {
    const waiting = this.waiting.map((change) => ({ change, why: this.gone(change) }));
    this.waiting = waiting.flatMap(({ change, why }) => (why === null ? change : []));
    for (const { change, why } of waiting) if (why !== null) this.lose([change], why);
  }

  /** Where a write takes each row; `null` when only the rows' ids can say. */
  private placesOf(
    history: History,
    replayed: Step | undefined,
    write: Write,
    before: Model,
    after: Model,
  ): Places | null {
    if (replayed === undefined)
      return write.kind === "edits" ? rowPlaces(before, after, write.edits) : null;
    return history === "undo" && replayed.places !== null
      ? undone(replayed.places, before)
      : replayed.places;
  }

  /** The state that shows `model`, its rows at `places` or, `null`, where their ids say. */
  private shows(model: Model, places: Places | null): Pick<SessionState, "model" | "rowKeys"> {
    const to = places ?? rowPlaces(this.state.model, model, null);
    return { model, rowKeys: movedKeys(this.state.rowKeys, to, model, this.state.model) };
  }

  /**
   * Moves blocks to `positions`. With `burst` (arrow keys), a move of the same blocks less
   * than `MOVE_BURST_MS` after the previous one joins that move's undo step.
   */
  move(
    positions: ReadonlyMap<string, Point>,
    burst = false,
    /** How the notation of the model's domain writes places, and calls what moved. */
    { moves = movesIn, words }: { moves?: typeof movesIn; words?: string } = {},
  ): Promise<ApiResult<ModelWriteBody> | null> {
    if (!this.canWrite() || positions.size === 0) return Promise.resolve(null);
    const ids = [...positions.keys()];
    const moved = [...ids].sort().join(" ");
    const now = this.now();
    const joins = burst && this.lastMove?.moved === moved && now - this.lastMove.at < MOVE_BURST_MS;
    this.lastMove = burst ? { moved, at: now } : null;
    const label = `move ${words ?? (ids.length === 1 ? ids[0] : plural(ids.length, "block"))}`;
    return this.send(
      joins ? "merge" : "do",
      (model) => {
        const edits = moves(model, positions);
        return edits.length === 0 ? null : { kind: "edits", label, edits };
      },
      moved,
    );
  }

  undo(): Promise<ApiResult<ModelWriteBody> | null> {
    if (!this.canWrite()) return Promise.resolve(null);
    this.lastMove = null;
    return this.send("undo", () => {
      const step = this.undoStack.at(-1);
      return step ? { kind: "model", label: step.label, model: step.before } : null;
    });
  }

  redo(): Promise<ApiResult<ModelWriteBody> | null> {
    if (!this.canWrite()) return Promise.resolve(null);
    this.lastMove = null;
    return this.send("redo", () => {
      const step = this.redoStack.at(-1);
      return step ? { kind: "model", label: step.label, model: step.after } : null;
    });
  }

  /**
   * Starts a run of the model as saved (spec 3 "Run monitor, Results and Settings"): one
   * request under the Save rule, so nothing else is taken while it awaits its answer. A
   * refusal is the session's `refusal`, shown like a refused write; a start clears it.
   * `null` when it is not taken (busy, read-only, not loaded).
   */
  startRun(
    experimentId: string | null,
    target: RunTarget | null = null,
  ): Promise<ApiResult<StartedRun> | null> {
    if (!this.canWrite()) return Promise.resolve(null);
    this.set({ busy: true, starting: true });
    const job = (async () => {
      const result = await this.client.startRun(this.pid, experimentId, target);
      this.set({ busy: false, starting: false, refusal: result.kind === "ok" ? null : result });
      this.afterBusy();
      return result;
    })().catch((error: unknown) => {
      this.release();
      throw error;
    });
    this.current = job.catch(() => undefined);
    return job;
  }

  /** Run was pressed while settings are to fill in: they are shown as errors from now on. */
  tryRun(): void {
    this.set({ issues: this.tried.press(this.state.issues, this.state.model) });
  }

  private isFirstWanted = false;

  /** The Model screen is to open at the first setting to fill in (`takeFirst`). */
  wantFirst(): void {
    this.isFirstWanted = true;
  }

  /** Whether it was asked to, once. */
  takeFirst(): boolean {
    const isWanted = this.isFirstWanted;
    this.isFirstWanted = false;
    return isWanted;
  }

  /** The issues of the last validation. */
  private found(issues: Issue[]): void {
    const { model } = this.state;
    this.set({ issues: this.tried.mark(foundIn(model, issues), model), checking: false });
  }

  private send(
    history: History,
    plan: Plan,
    moved?: string,
  ): Promise<ApiResult<ModelWriteBody> | null> {
    const before = this.state.model;
    const write = before === null ? null : plan(before);
    if (before === null || write === null) return Promise.resolve(null);
    const why = this.roundedWhy(write);
    if (why !== null) {
      this.set(this.reviewNotice(`Nothing was changed. ${why}`, true));
      return Promise.resolve(null);
    }
    return this.post(history, before, write, moved);
  }

  /**
   * Why `write` is not sent: it would write back a whole number that the browser holds as another
   * (`api/exact.ts`; issue 873), as Undo and Redo would, with the whole model, and an edit that
   * takes one along. A number alone that is the one `typed` in a field is sent.
   */
  private roundedWhy(write: Write, typed?: unknown): string | null {
    const sent =
      write.kind === "model"
        ? write.model
        : write.edits.flatMap((edit) =>
            Object.values(edit).filter((held) => typeof held !== "number" || held !== typed),
          );
    const written = roundedIn(sent, this.client.rounded);
    return written === null
      ? null
      : `It would write ${written} back as another number: a whole number so large cannot be kept exactly on this screen. Make this change in the model file or with an assistant.`;
  }

  private post(
    history: History,
    before: Model,
    write: Write,
    moved?: string,
    commit?: Commit,
  ): Promise<ApiResult<ModelWriteBody> | null> {
    this.invalidateValidation();
    this.set({ saving: true, busy: true });
    const job = this.answer(history, before, write, moved, commit).catch((error: unknown) => {
      // The write may have been taken before the error: what the service holds is read again.
      this.announced = Math.max(this.announced, this.state.revision + 1);
      this.release();
      throw error;
    });
    this.current = job.catch(() => undefined);
    return job;
  }

  /**
   * Ends the wait of a write, a reload or a run's start whose handling threw: no error
   * leaves the session refusing every later change (review of pull request 757).
   */
  private release(): void {
    this.set({ busy: false, saving: false, starting: false, failing: false });
    this.afterBusy();
    this.scheduleValidate();
  }

  private async answer(
    history: History,
    before: Model,
    write: Write,
    moved?: string,
    commit?: Commit,
  ): Promise<ApiResult<ModelWriteBody> | null> {
    const base = this.state.revision;
    const request = () =>
      write.kind === "edits"
        ? this.client.editModel(this.pid, write.edits, base)
        : this.client.putModel(this.pid, write.model, base);
    let result = await request();
    while (result.kind === "failed" && !this.stopped) {
      this.set({ failing: true });
      await this.sleep(RETRY_MS);
      if (this.stopped) break;
      result = await request();
    }
    const done = { saving: false, busy: false, failing: false };
    if (result.kind === "ok") {
      const replayed =
        history === "undo"
          ? this.undoStack.at(-1)
          : history === "redo"
            ? this.redoStack.at(-1)
            : undefined;
      const rejecting = replayed === undefined ? write.reject : undefined;
      const renamed = record<string>();
      if (write.kind === "edits") {
        for (const edit of write.edits) {
          if (edit.edit === "rename_component") renamed[edit.id] = edit.new_id;
        }
      }
      for (const [id, to] of Object.entries(commit?.renames?.() ?? {})) renamed[id] = to;
      // The user's own change goes into the baseline; a rename (B) or an added block
      // (issue 512) it builds on first. An undo or a redo restores the baseline its step
      // recorded instead.
      const taken =
        this.state.baseline === null || rejecting || replayed !== undefined
          ? []
          : builtOn(
              this.state.baseline,
              before,
              result.data.model,
              this.state.types,
              this.state.told,
            );
      const baseline =
        this.state.baseline && adoptAll(this.state.baseline, taken, this.state.types);
      const kept =
        replayed === undefined
          ? this.keptBaseline(rejecting, baseline, before, result.data.model)
          : this.suppliedAfterReplay(
              this.replayed(history === "undo", replayed, before, result.data.model),
              result.data.model,
              history === "undo" ? replayed.told.before : replayed.told.after,
            );
      const places = this.placesOf(history, replayed, write, before, result.data.model);
      this.record(history, write, before, result.data.model, places, moved, {
        before: this.state.baseline ?? before,
        after: kept ?? result.data.model,
      });
      const hearing = this.hearingAfter(history, replayed, before, result.data.model, kept);
      const renames = taken.flatMap((mark) => mark.renamed ?? []);
      // Named in the model's own order, not the order the take-in found them.
      const order = components(before).map((item) => item.id);
      const added = taken
        .flatMap((mark) => addedName(mark) ?? [])
        .sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id));
      // The model and the end of the wait in one change, so the screen never draws the
      // new model while still refusing changes, nor the reverse.
      this.set({
        ...done,
        refusal: null,
        renamed,
        ...this.shows(result.data.model, places),
        revision: result.data.revision,
        baseline: kept,
        ...tellsOf(ownWrite(hearing, result.data.revision), result.data.revision),
        ...this.refusalGone(),
        ...(taken.length === 0 ? {} : this.reviewNotice(takenInText(renames, added))),
        writers: this.keptWriters(result.data.revision),
        unsaved: commit
          ? stillUnsaved(commit, this.state.unsaved, this.state.rowKeys)
          : this.state.unsaved,
      });
      this.loseGone();
      commit?.saved?.();
    } else if (result.kind === "refused" && result.error.code === "E181") {
      this.set({ failing: false, refusal: result });
      if (commit) this.lose([commit], OUTSIDE_WHY);
      await this.reload(true);
      this.set(done);
    } else {
      this.set({ ...done, refusal: result });
      if (commit) this.lose([commit], refusedWhy(result));
    }
    this.afterBusy();
    this.scheduleValidate();
    return result;
  }

  /** The renames told of after a write: an undo or a redo has those that its step recorded. */
  private hearingAfter(
    history: History,
    replayed: Step | undefined,
    before: Model,
    after: Model,
    kept: Model | null,
  ): Told {
    const { baseline, hearing, types } = this.state;
    if (replayed !== undefined) {
      const { told } = replayed;
      return { ...hearing, renames: history === "undo" ? told.before : told.after };
    }
    const renames = toldAfter(
      hearing.renames,
      { baseline: baseline ?? before, model: before },
      { baseline: kept ?? after, model: after },
      types,
    );
    const step = this.undoStack.at(-1);
    if (step !== undefined) step.told.after = renames;
    return { ...hearing, renames };
  }

  /** The baseline after a new write: it takes in what the write changed (`absorb`). */
  private keptBaseline(
    rejecting: Exclude<Rejecting, false> | undefined,
    baseline: Model | null,
    before: Model,
    after: Model,
  ): Model | null {
    return baseline === null
      ? null
      : settle(absorb(baseline, before, after, rejecting ?? false), after);
  }

  /** The baseline after the undo (or redo) of `step`, from `before` to `after`: restored
   * item by item from the baselines the step recorded, which it records afresh for an item
   * decided since (`replayedBaseline`; issue 511). */
  private replayed(undo: boolean, step: Step, before: Model, after: Model): Model | null {
    const { baselines } = step;
    const [from, to] = undo
      ? [baselines.after, baselines.before]
      : [baselines.before, baselines.after];
    const touched = touchedBy([step.before, step.after], [baselines.before, baselines.after]);
    const replay = replayedBaseline(this.state.baseline ?? before, from, to, touched, after);
    step.baselines = undo
      ? { before: replay.to, after: replay.from }
      : { before: replay.from, after: replay.to };
    return settle(replay.baseline, after);
  }

  private record(
    history: History,
    write: Write,
    before: Model,
    after: Model,
    places: Places | null,
    moved: string | undefined,
    baselines: Step["baselines"],
  ): void {
    const top = this.undoStack.at(-1);
    if (history === "merge" && top !== undefined && top.moved === moved) {
      // The burst's step keeps the model and baseline from before its first move.
      top.after = after;
      top.baselines.after = baselines.after;
      this.redoStack = [];
    } else if (history === "do" || history === "merge") {
      const { renames } = this.state.hearing;
      const told = { before: renames, after: renames };
      const step: Step = { label: write.label, before, after, places, baselines, told };
      if (moved !== undefined) step.moved = moved;
      this.undoStack.push(step);
      this.redoStack = [];
      this.trim();
    } else if (history === "undo") {
      const step = this.undoStack.pop();
      if (step) this.redoStack.push(step);
    } else {
      const step = this.redoStack.pop();
      if (step) this.undoStack.push(step);
    }
  }

  private trim(): void {
    while (this.undoStack.length > this.undoLimit) this.undoStack.shift();
    while (this.redoStack.length > this.undoLimit) this.redoStack.shift();
  }

  /**
   * A `model` event: one for a revision newer than the canvas's reloads the model; one
   * that arrives while a write is waiting is judged once it has answered, since it may be
   * that write's own.
   */
  private onEvent(event: ProjectEvent): void {
    if (this.stopped) return;
    if (event.type === "data") {
      // The column index changed: a `data` reference may now be met, or no longer.
      this.set({ dataChanges: this.state.dataChanges + 1 });
      this.revalidate();
      return;
    }
    if (event.type === "run") this.set({ runChanges: this.state.runChanges + 1 });
    if (event.type !== "model") return;
    this.announced = Math.max(this.announced, event.revision);
    if (event.revision > this.state.revision || this.inOutside(event.revision)) {
      const { hearing, revision, writers } = this.state;
      this.set({
        writers: { ...writers, [event.revision]: event.client },
        // The event of a change read already (after a 409) can come late.
        ...tellsOf(heard(hearing, event.revision, event.renames ?? [], revision), revision),
      });
    }
    if (!this.state.busy) this.afterBusy();
  }

  private afterBusy(): void {
    if (this.stopped) {
      this.next(); // What was typed before the project was left is still sent, once each.
      return;
    }
    if (this.state.status !== "ready") return;
    if (this.announced > this.state.revision) {
      this.set({ busy: true });
      this.current = this.reload().then(
        () => {
          this.set({ busy: false, reloads: this.state.reloads + 1 });
          this.afterBusy();
        },
        (error: unknown) => {
          // Not asked again before another client's next change, or it would ask for ever.
          this.announced = this.state.revision;
          this.release();
          console.error(error); // No caller waits for a reload, so its error is told here.
        },
      );
    } else {
      this.next();
    }
  }

  private inOutside(revision: number): boolean {
    const outside = this.state.outside;
    return outside !== null && revision > outside.from && revision <= outside.to;
  }

  /** The renames told of up to the revision `to`, just read, after `from`, the one shown. */
  private heardSince(from: number, to: number): Pick<SessionState, "hearing" | "told"> {
    const { baseline, hearing, model } = this.state;
    const isNew = baseline === null || model === null;
    const start = isNew
      ? toldFrom(hearing, from)
      : hearing.revision === from
        ? stillTold(hearing, baseline, model)
        : hearing;
    return tellsOf(upTo(start, to, start.revision === from ? model : null), to);
  }

  /** The writers still needed: the last outside change's, and any newer than `revision`. */
  private keptWriters(revision: number): Record<number, string | null> {
    const kept: Record<number, string | null> = {};
    for (const [at, client] of Object.entries(this.state.writers)) {
      if (Number(at) > revision || this.inOutside(Number(at))) kept[Number(at)] = client;
    }
    return kept;
  }

  /** Reads the model again and clears undo and redo (another client changed it). */
  private async reload(conflict = false): Promise<void> {
    const before = this.announced;
    let loaded = await this.client.getModel(this.pid);
    while (loaded.kind === "failed" && !this.stopped) {
      this.set({ failing: true });
      await this.sleep(RETRY_MS);
      loaded = await this.client.getModel(this.pid);
    }
    this.undoStack = [];
    this.redoStack = [];
    this.lastMove = null;
    if (loaded.kind === "ok") {
      // A revision announced while the reload was under way, newer than the one read, is
      // read next; otherwise the service's revision is the truth (an announcement it does
      // not bear out is not chased again).
      this.announced =
        this.announced > before
          ? Math.max(this.announced, loaded.data.revision)
          : loaded.data.revision;
      const shown = this.state.model;
      const from = this.state.revision;
      const fresh = shown === null ? [] : changesBetween(shown, loaded.data.model);
      // The baseline stays the model before the first outside change not yet reviewed.
      const base = this.state.baseline ?? shown;
      const baseline = base === null ? null : settle(base, loaded.data.model);
      const moved = loaded.data.revision !== from || fresh.length > 0;
      const outside: Outside | null = moved
        ? { from, to: loaded.data.revision, conflict, seq: (this.state.outside?.seq ?? 0) + 1 }
        : this.state.outside;
      const hearing = this.heardSince(from, loaded.data.revision);
      const { told } = hearing;
      const marks = marksOf(this.state);
      const writers: Record<number, string | null> = {};
      for (const [at, client] of Object.entries(this.state.writers)) {
        if (Number(at) > from) writers[Number(at)] = client;
      }
      this.set({
        failing: false,
        renamed: {},
        ...this.shows(loaded.data.model, null),
        revision: loaded.data.revision,
        baseline,
        outside,
        writers,
        ...hearing,
        ...(sameValue(marks, marksOf({ ...this.state, baseline, told, model: loaded.data.model }))
          ? {}
          : this.refusalGone()),
      });
      // They were made on the model shown before, so they are not made on another client's.
      if (moved) this.lose(this.waiting.splice(0), OUTSIDE_WHY);
    } else {
      this.announced = this.state.revision;
      this.set({ failing: false, refusal: loaded });
      this.lose(this.waiting.splice(0), refusedWhy(loaded));
    }
    this.scheduleValidate();
  }

  /** The review marks: the baseline compared with the model shown. */
  marks(): Change[] {
    return marksOf(this.state);
  }

  /** The component types the schema describes, for the review's renames (`SessionState`). */
  setTypes(types: RenameTypes | null): void {
    if (this.state.types !== types) this.set({ types });
  }

  /** Takes one marked item as shown into the baseline; writes nothing. */
  accept(key: string): boolean {
    if (!this.canWrite()) return false;
    const { baseline, model } = this.state;
    const marks = this.marks();
    const item = marks.find((mark) => mark.key === key);
    if (baseline === null || model === null || item === undefined) return true;
    // A rename brings its references along, as B's take-in does (judge's decision
    // (owner-delegated), 2026-12-20); any other item is adopted as shown.
    const next = adoptAll(baseline, [item], this.state.types);
    const refused = this.refused(next, [model, baseline], item, true);
    if (refused !== null) {
      this.set(this.reviewNotice(refused, true));
      return true;
    }
    this.renameSteps(item);
    this.set({
      baseline: settle(next, model),
      ...this.toldAfterAccept(baseline, next, model, item.renamed),
      ...this.refusalGone(),
    });
    return true;
  }

  /** The renames told of after an Accept: it is no step, so the steps forget those it ended too, and
   * where the model of a step's end still has the name from before the rename `accepted`, that end
   * shows the baseline's new name renamed back to it (review). */
  private toldAfterAccept(before: Model, after: Model, model: Model, accepted?: Rename) {
    const { hearing, revision, types } = this.state;
    const ends = [
      { baseline: before, model },
      { baseline: after, model },
    ] as const;
    const renames = toldAfter(hearing.renames, ...ends, types);
    const gone = new Set(hearing.renames.filter((one) => !renames.includes(one)));
    const kept = (told: readonly Rename[], at: Model) => {
      const still = told.filter((one) => !gone.has(one));
      if (accepted === undefined) return still;
      const back = { ...accepted, from: accepted.to, to: accepted.from };
      return isOver(at, back) ? [...still, back] : still;
    };
    for (const step of [...this.undoStack, ...this.redoStack])
      step.told = {
        before: kept(step.told.before, step.before),
        after: kept(step.told.after, step.after),
      };
    return tellsOf({ ...hearing, renames }, revision);
  }

  /** A replayed baseline with what it names but no longer has taken in (`suppliedIn`). */
  private suppliedAfterReplay(
    kept: Model | null,
    shown: Model,
    told: readonly Rename[],
  ): Model | null {
    if (kept === null) return null;
    const { baseline, types } = this.state;
    const held = baseline ?? shown;
    const already = new Set(missingNames(held, types).map(nameKey));
    return suppliedIn(kept, shown, types, already, told);
  }

  /**
   * After an Accept takes a rename in, the baselines the undo and redo steps recorded take
   * it too: an Accept is no step, so no undo takes it back, and a step's baselines must name
   * the blocks the baseline now has (review r641b; issue 511's `replayedBaseline`).
   */
  private renameSteps(item: Change): void {
    const { types } = this.state;
    const renamed = item.renamed;
    if (renamed === undefined || types === null) return;
    // With what else its write changed in it, or a replay would take the block for one decided on
    // its own, and leave the baseline without it (review).
    const rename = (model: Model) => {
      const made = renamedModel(model, renamed, types);
      return item.besides !== undefined && isOver(made, renamed)
        ? putItem(made, item.ref, item.after)
        : made;
    };
    for (const step of [...this.undoStack, ...this.redoStack]) {
      step.baselines = {
        before: rename(step.baselines.before),
        after: rename(step.baselines.after),
      };
    }
  }

  /** Takes the model shown as the baseline: no marks remain. */
  acceptAll(): boolean {
    if (!this.canWrite()) return false;
    this.set({ baseline: null, ...this.refusalGone() });
    return true;
  }

  /** Why writing `next` is refused: a block it names missing that `already` does not (C). */
  private refused(next: Model, already: Model[], item: Change, accepting = false): string | null {
    const { types } = this.state;
    const known = new Set(already.flatMap((one) => missingNames(one, types).map(nameKey)));
    const missing = missingNames(next, types).find((named) => !known.has(nameKey(named)));
    if (missing === undefined) return null;
    const renames = this.marks().flatMap((mark) =>
      mark.key === item.key || mark.renamed?.kind !== missing.kind ? [] : [mark.renamed],
    );
    return refusedText(missing.id, renames, accepting);
  }

  /** The state that shows `text` as the review's notice. */
  private reviewNotice(text: string, refusal = false): Pick<SessionState, "reviewNotice"> {
    return { reviewNotice: { text, seq: (this.state.reviewNotice?.seq ?? 0) + 1, refusal } };
  }

  /** Without a refusal's notice: a write or review action succeeded, or the marks changed. */
  private refusalGone(): Partial<Pick<SessionState, "reviewNotice">> {
    return this.state.reviewNotice?.refusal ? { reviewNotice: null } : {};
  }

  /** Dismisses the review's notice, on every screen. */
  dismissReviewNotice(): void {
    this.set({ reviewNotice: null });
  }

  /**
   * Writes the model shown with one marked item as in the baseline: one undo step. A
   * rename is taken back by the service's own rename (`renameBackEdits`), which renames every
   * reference it finds, so the interface never writes references it found itself; a
   * refusal (E180) writes nothing (owner-delegated decision on issue 498).
   */
  reject(key: string): Promise<ApiResult<ModelWriteBody> | null> {
    const domain = this.state.model?.domain;
    return this.write((model) => {
      const baseline = this.state.baseline;
      const marks =
        baseline === null ? [] : reviewChanges(baseline, model, this.state.types, this.state.told);
      const item = marks.find((mark) => mark.key === key);
      if (item === undefined) return null;
      const { renamed } = item;
      const restored = renamed === undefined ? restore(model, item) : this.renamedBack(model, item);
      // Refused, writing nothing, if it names a block or parameter missing (judge's decision C);
      // a rename alone never is.
      const isAlone = renamed !== undefined && item.besides === undefined;
      const refused = isAlone ? null : this.refused(restored, [model], item);
      if (refused !== null) {
        this.set(this.reviewNotice(refused, true));
        return null;
      }
      if (renamed !== undefined) {
        const { kind, from, to } = renamed;
        const edits = renameBackEdits(item);
        return {
          ...(edits === null
            ? { kind: "model" as const, model: restored }
            : { kind: "edits" as const, edits }),
          label: `reject the rename of ${from} to ${to}`,
          reject: { kind, from: to, to: from },
        };
      }
      return {
        kind: "model",
        label: `reject the change to ${changeSubject(item, domain)}`,
        model: restored,
        reject: true,
      };
    });
  }

  /** `model` with the rename `item` taken back, and what else its write changed in it. */
  private renamedBack(model: Model, item: Change): Model {
    const { types } = this.state;
    return types === null ? restore(model, item) : withoutRename(model, item, types);
  }

  /** Writes the baseline: every marked item as it was, in one write and one undo step. */
  async rejectAll(): Promise<ApiResult<ModelWriteBody> | null> {
    let missing: ReturnType<typeof missingNames> = [];
    const result = await this.write(() => {
      const baseline = this.state.baseline;
      if (baseline === null) return null;
      // Never refused, and written exactly; a baseline naming a missing block is said so.
      missing = missingNames(baseline, this.state.types);
      return { kind: "model", label: "reject every change", model: baseline, reject: true };
    });
    if (result?.kind === "ok" && missing.length > 0)
      this.set(this.reviewNotice(brokenBaselineText(missing)));
    return result;
  }

  /**
   * Validates the model shown again, at once: what validation reads besides the model
   * changed (a data file imported, removed or with its units changed, which `empirical`
   * `data` references name).
   */
  revalidate(): void {
    if (this.stopped || this.state.status !== "ready") return;
    this.scheduleValidate(0);
  }

  private invalidateValidation(): void {
    this.order.drop();
    if (this.validateTimer !== null) this.clearTimer(this.validateTimer);
    this.validateTimer = null;
    this.set({ checking: true });
  }

  private scheduleValidate(delay = VALIDATE_MS): void {
    this.invalidateValidation();
    this.validateTimer = this.setTimer(() => {
      this.validateTimer = null;
      this.runValidate();
    }, delay);
  }

  private runValidate(): void {
    if (this.stopped) return;
    this.order.read(
      () => this.client.validate(this.pid),
      (result) => {
        if (result.kind === "ok") {
          if (result.data.revision !== this.state.revision) {
            // Another write landed between; its own validation follows.
            this.scheduleValidate();
            return;
          }
          this.found(result.data.issues);
        } else if (result.kind === "refused") {
          this.found(result.issues);
        } else {
          this.scheduleValidate(RETRY_MS);
        }
      },
    );
  }

  private sleep(ms: number): Promise<void> {
    return new Promise((resolve) => {
      this.setTimer(resolve, ms);
    });
  }
}
