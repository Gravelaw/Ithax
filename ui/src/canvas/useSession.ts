/**
 * The React side of `CanvasSession`: one session per open project, its state read with
 * `useSyncExternalStore`, and its undo depth from Settings (`undo_steps`; `null` takes the
 * tier's recommendation: 200 on low, 500 on mid, 1,000 on high; spec 3 `GET /v1/settings`).
 *
 * The app shell holds the open project's session (`ProjectSession`; issue 266, M9-66), so
 * the Canvas, Data and Experiment screens share one: one load of the model, one events
 * socket, and an undo history that goes with the user from screen to screen. A screen
 * outside such a shell (a test that renders it alone) opens a session of its own.
 */
import {
  createContext,
  createElement,
  type ReactNode,
  useContext,
  useEffect,
  useState,
  useSyncExternalStore,
} from "react";
import type { ApiClient } from "../api/client";
import type { Settings } from "../api/types";
import { CanvasSession, INITIAL_STATE, type SessionState } from "./session";

export const RECOMMENDED_UNDO_STEPS = { low: 200, mid: 500, high: 1000 } as const;

export function undoSteps(settings: Settings): number {
  return settings.interface.undo_steps ?? RECOMMENDED_UNDO_STEPS[settings.tier];
}

const NONE: SessionState = INITIAL_STATE;

const nothing = () => () => undefined;
const none = () => NONE;

/** The open project's session, as the shell holds it. */
interface Shared {
  client: ApiClient;
  pid: string;
  session: CanvasSession | null;
}

const SharedSession = createContext<Shared | null>(null);

/** A session of `pid`, opened when `open`, stopped when it changes or on leaving. */
function useOwnSession(
  client: ApiClient,
  pid: string | null,
  undoLimit: number,
): CanvasSession | null {
  const [session, setSession] = useState<CanvasSession | null>(null);
  // The limit when the session starts; later changes go through setUndoLimit.
  const [startLimit] = useState(undoLimit);

  useEffect(() => {
    if (pid === null) {
      setSession(null);
      return;
    }
    const opened = new CanvasSession(client, pid, { undoLimit: startLimit });
    setSession(opened);
    opened.start();
    return () => opened.stop();
  }, [client, pid, startLimit]);

  useEffect(() => {
    session?.setUndoLimit(undoLimit);
  }, [session, undoLimit]);
  return session;
}

/**
 * Holds one session of the open project `pid` (`null` for none) for every screen below it
 * that asks `useSession` for the same project; a new project starts a new session.
 */
export function ProjectSession({
  client,
  pid,
  undoLimit,
  children,
}: {
  client: ApiClient;
  pid: string | null;
  undoLimit: number;
  children: ReactNode;
}) {
  const session = useOwnSession(client, pid, undoLimit);
  const value = pid === null ? null : { client, pid, session };
  return createElement(SharedSession.Provider, { value }, children);
}

/**
 * What the project's events say of its runs and its model: a number that grows at each `run`
 * event; whether the events were lost, after which nothing more is heard of a run; and the
 * model's revision, `null` until it is known. From the shell's session where it holds one for
 * `pid`, else from a socket of its own (Home, Settings), so a project has one socket.
 */
export function useRunFeed(
  client: ApiClient,
  pid: string,
): { changes: number; isLost: boolean; revision: number | null } {
  const shared = useContext(SharedSession);
  const held = shared?.client === client && shared.pid === pid;
  const session = held ? shared.session : null;
  const seen = useSyncExternalStore(
    session?.subscribe ?? nothing,
    () => session?.getState().runChanges ?? 0,
  );
  // A session holds 0 until it has read the model.
  const heldRevision = useSyncExternalStore(
    session?.subscribe ?? nothing,
    () => session?.getState().revision || null,
  );
  const isClosed = useSyncExternalStore(
    session?.subscribe ?? nothing,
    () => (session?.getState().eventsClosed ?? null) !== null,
  );
  const [own, setOwn] = useState(0);
  const [isOwnClosed, setIsOwnClosed] = useState(false);
  const [ownRevision, setOwnRevision] = useState<number | null>(null);
  useEffect(() => {
    setIsOwnClosed(false);
    if (held) return;
    const socket = client.projectEvents(pid, {
      onEvent: (event) => {
        if (event.type === "run") setOwn((count) => count + 1);
        else if (event.type === "model") setOwnRevision(event.revision);
      },
      onClose: (code) => {
        if (code !== 1000) setIsOwnClosed(true);
      },
    });
    return () => socket.close();
  }, [held, client, pid]);
  return {
    changes: seen + own,
    isLost: isClosed || isOwnClosed,
    revision: held ? heldRevision : ownRevision,
  };
}

export function useSession(
  client: ApiClient,
  pid: string,
  undoLimit: number,
): [SessionState, CanvasSession | null] {
  const shared = useContext(SharedSession);
  const sharing = shared !== null && shared.client === client && shared.pid === pid;
  // A session of its own only where the shell holds none for this project.
  const own = useOwnSession(client, sharing ? null : pid, undoLimit);
  const session = sharing ? shared.session : own;
  const state = useSyncExternalStore(
    session?.subscribe ?? nothing,
    session?.getState ?? none,
    session?.getState ?? none,
  );
  return [state, session];
}
