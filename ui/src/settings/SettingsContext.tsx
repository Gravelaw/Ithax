/**
 * The settings every screen reads, loaded once from `GET /v1/settings` and saved through
 * `PUT /v1/settings` (spec 3; AKS-119). Browser storage is not used: the page's origin, and
 * with it the storage, changes with the service's port.
 *
 * `issues` are the W220 issues of the finding thresholds as the service last reported
 * them; `refresh` reads both again (the Settings screen, when it opens, AKS-138), so a
 * change made in the file is seen.
 *
 * `setPane` shows a pane's new size at once and writes it when the queue is free, the latest
 * sizes in one write (issue 714). A size that cannot be written holds until the window closes and
 * is sent again with the next one; the screens already say when the service does not answer.
 */
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
} from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type {
  Issue,
  PaneName,
  PaneState,
  Panes,
  Settings,
  SettingsBody,
  SettingsChange,
} from "../api/types";
import { oneAtATime } from "../components/oneAtATime";
import { applyPreferences } from "./preferences";

export interface SettingsState {
  settings: Settings;
  issues: Issue[];
  /** Writes `change`; on success the new settings apply at once. */
  save(change: SettingsChange): Promise<ApiResult<SettingsBody>>;
  /** Reads the settings again; on success they apply at once. */
  refresh(): Promise<ApiResult<SettingsBody>>;
  /** Changes one pane from what it is now; the same object back changes nothing. */
  setPane(name: PaneName, change: (now: PaneState) => PaneState): void;
}

const SettingsContext = createContext<SettingsState | null>(null);

export function SettingsProvider({
  client,
  initial,
  initialIssues = [],
  root,
  children,
}: {
  client: ApiClient;
  initial: Settings;
  initialIssues?: Issue[];
  root: HTMLElement;
  children: ReactNode;
}) {
  const [body, setBody] = useState<SettingsBody>({ settings: initial, issues: initialIssues });
  // Every read and write of the settings waits for the one before (review of pull request
  // 200): with one in flight, each answer is the settings at its turn, so taking every
  // answer in the order they arrive leaves the latest shown.
  const queue = useRef(oneAtATime());
  const panes = useRef<{ now: Panes; unsaved: boolean }>({
    now: initial.panes ?? {},
    unsaved: false,
  });
  const take = useCallback(
    async (start: () => Promise<ApiResult<SettingsBody>>) => {
      const result = await queue.current(start);
      if (result.kind === "ok") {
        const read = result.data.settings;
        // An answer older than the user's last change to a pane does not undo it.
        if (!panes.current.unsaved) panes.current.now = read.panes ?? {};
        setBody({ ...result.data, settings: { ...read, panes: panes.current.now } });
        applyPreferences(root, result.data.settings.interface);
      }
      return result;
    },
    [root],
  );
  const save = useCallback(
    (change: SettingsChange) => {
      if (change.panes !== undefined) panes.current.unsaved = false;
      return take(() => client.putSettings(change));
    },
    [client, take],
  );
  const setPane = useCallback(
    (name: PaneName, change: (now: PaneState) => PaneState) => {
      const before = panes.current.now[name] ?? {};
      const after = change(before);
      if (after.size === before.size && !after.collapsed === !before.collapsed) return;
      const now = { ...panes.current.now, [name]: after };
      panes.current = { now, unsaved: true };
      setBody((body) => ({ ...body, settings: { ...body.settings, panes: now } }));
      void queue.current(async () => {
        if (!panes.current.unsaved) return;
        const sent = panes.current.now;
        const result = await client.putSettings({ panes: sent });
        if (result.kind === "ok" && panes.current.now === sent) panes.current.unsaved = false;
      });
    },
    [client],
  );
  const refresh = useCallback(() => take(() => client.getSettings()), [client, take]);
  const value = useMemo(
    () => ({ settings: body.settings, issues: body.issues, save, refresh, setPane }),
    [body, save, refresh, setPane],
  );
  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>;
}

export function useSettings(): SettingsState {
  const state = useContext(SettingsContext);
  if (state === null) throw new Error("useSettings needs a SettingsProvider");
  return state;
}
