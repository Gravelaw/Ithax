/**
 * The settings the interface holds are the latest the service committed, whatever the order
 * in which the service answers (CI and reviews of pull request 200: ticking "Never" while
 * Settings read the settings showed the old value; a read sent during a write, or two
 * overlapping writes answered out of order, could leave an older value shown). Every read
 * and write goes through one queue in the provider, so only one is in flight.
 */
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { ApiClient } from "../api/client";
import type { Settings, SettingsChange } from "../api/types";
import { ORIGIN, SETTINGS, TOKEN } from "../test/fakes";
import { SettingsProvider, useSettings } from "./SettingsContext";

type Policy = "oldest first" | "newest first";

/**
 * A service that answers the requests in flight only when the test says, in the order of
 * `policy`, committing each write when it answers it, as a service that takes requests in
 * any order would.
 */
function service(policy: Policy) {
  let stored: Settings = structuredClone(SETTINGS);
  const waiting: { method: string; body: unknown; answer: (response: Response) => void }[] = [];
  let mostAtOnce = 0;
  let writes = 0;
  const sent: SettingsChange[] = [];
  const fetch = (_input: RequestInfo | URL, init?: RequestInit): Promise<Response> =>
    new Promise<Response>((answer) => {
      const body = typeof init?.body === "string" ? JSON.parse(init.body) : undefined;
      waiting.push({ method: init?.method ?? "GET", body, answer });
      mostAtOnce = Math.max(mostAtOnce, waiting.length);
    });
  /** Answers one request in flight, if any. */
  const answerOne = () => {
    const request = policy === "oldest first" ? waiting.shift() : waiting.pop();
    if (request === undefined) return;
    if (request.method === "PUT") writes += 1;
    if (request.method === "PUT") {
      // The service merges the panes by name (spec 3 "Endpoints"), and `null` removes them all.
      const change = request.body as SettingsChange;
      const panes = change.panes === null ? {} : { ...stored.panes, ...change.panes };
      stored = { ...stored, ...(change as Partial<Settings>), panes };
      sent.push(change);
    }
    const json = JSON.stringify({ settings: stored, issues: [] });
    request.answer(new Response(json, { headers: { "Content-Type": "application/json" } }));
  };
  const client = new ApiClient({
    origin: ORIGIN,
    token: TOKEN,
    fetch,
    webSocket: () => {
      throw new Error("no sockets here");
    },
  });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <SettingsProvider client={client} initial={SETTINGS} root={document.documentElement}>
      {children}
    </SettingsProvider>
  );
  return {
    wrapper,
    answerOne,
    mostAtOnce: () => mostAtOnce,
    stored: () => stored,
    written: () => writes,
    sent: () => sent,
    elsewhere: (change: Partial<Settings>) => {
      stored = { ...stored, ...change };
    },
  };
}

/** Answers requests until `pending` have all settled, each queued one sent in its turn. */
async function answerAll(answerOne: () => void, pending: Promise<unknown>[]): Promise<void> {
  let settled = false;
  const all = Promise.all(pending).then(() => {
    settled = true;
  });
  for (let turn = 0; turn < 50 && !settled; turn += 1) {
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 0));
      answerOne();
    });
  }
  await act(async () => {
    await all;
  });
}

describe("the settings held by the interface", () => {
  it.each<Policy>(["oldest first", "newest first"])(
    "are the latest committed after two overlapping writes and a read between them, answered %s",
    async (policy) => {
      const fake = service(policy);
      const { result } = renderHook(() => useSettings(), { wrapper: fake.wrapper });
      let pending: Promise<unknown>[] = [];
      act(() => {
        pending = [
          result.current.save({ idle_timeout_minutes: 45 }),
          result.current.refresh(),
          result.current.save({ idle_timeout_minutes: 0 }),
        ];
      });
      await answerAll(fake.answerOne, pending);
      expect(fake.mostAtOnce()).toBe(1);
      expect(fake.stored().idle_timeout_minutes).toBe(0);
      expect(result.current.settings.idle_timeout_minutes).toBe(0);
    },
  );

  it.each<Policy>(["oldest first", "newest first"])(
    "are not taken back by a read sent before a write, answered %s",
    async (policy) => {
      const fake = service(policy);
      const { result } = renderHook(() => useSettings(), { wrapper: fake.wrapper });
      let pending: Promise<unknown>[] = [];
      act(() => {
        pending = [result.current.refresh(), result.current.save({ idle_timeout_minutes: 0 })];
      });
      await answerAll(fake.answerOne, pending);
      expect(fake.mostAtOnce()).toBe(1);
      expect(result.current.settings.idle_timeout_minutes).toBe(0);
    },
  );

  it("take a read sent after a write, with another client's change", async () => {
    const fake = service("oldest first");
    const { result } = renderHook(() => useSettings(), { wrapper: fake.wrapper });
    let pending: Promise<unknown>[] = [];
    act(() => {
      pending = [result.current.save({ idle_timeout_minutes: 45 })];
    });
    await answerAll(fake.answerOne, pending);
    fake.elsewhere({ idle_timeout_minutes: 0 });
    act(() => {
      pending = [result.current.refresh()];
    });
    await answerAll(fake.answerOne, pending);
    expect(result.current.settings.idle_timeout_minutes).toBe(0);
  });
});

describe("the panes' sizes (#714)", () => {
  it("show at once, are written together when the queue is free, and are reset", async () => {
    const fake = service("oldest first");
    const { result } = renderHook(() => useSettings(), { wrapper: fake.wrapper });
    act(() => {
      for (const size of [14, 15, 16]) result.current.setPane("palette", () => ({ size }));
      result.current.setPane("problems", () => ({ collapsed: true }));
    });
    const wanted = { palette: { size: 16 }, problems: { collapsed: true } };
    expect(result.current.settings.panes).toEqual(wanted);
    // The queue's next turn comes after every write of a pane.
    let after: Promise<unknown> = Promise.resolve();
    act(() => {
      after = result.current.refresh();
    });
    await answerAll(fake.answerOne, [after]);
    expect(result.current.settings.panes).toEqual(wanted);
    expect(fake.stored().panes).toEqual(wanted);
    expect(fake.written()).toBe(1);
    // "Reset layout".
    act(() => {
      after = result.current.save({ panes: null });
    });
    await answerAll(fake.answerOne, [after]);
    expect(result.current.settings.panes).toEqual({});
  });

  it("stay when an older answer comes after them", async () => {
    const fake = service("oldest first");
    const { result } = renderHook(() => useSettings(), { wrapper: fake.wrapper });
    let read: Promise<unknown> = Promise.resolve();
    act(() => {
      read = result.current.refresh();
      result.current.setPane("palette", () => ({ size: 16 }));
    });
    await answerAll(fake.answerOne, [read]);
    expect(result.current.settings.panes).toEqual({ palette: { size: 16 } });
  });

  it("of another window are kept: only the panes changed here are written", async () => {
    const fake = service("oldest first");
    const { result } = renderHook(() => useSettings(), { wrapper: fake.wrapper });
    fake.elsewhere({ panes: { problems: { size: 8 }, palette: { size: 12 } } });
    let after: Promise<unknown> = Promise.resolve();
    act(() => result.current.setPane("palette", () => ({ size: 16 })));
    await answerAll(fake.answerOne, []);
    act(() => {
      result.current.setPane("side-panel", () => ({ collapsed: true }));
      after = result.current.refresh();
    });
    await answerAll(fake.answerOne, [after]);
    const wanted = {
      problems: { size: 8 },
      palette: { size: 16 },
      "side-panel": { collapsed: true },
    };
    expect(fake.stored().panes).toEqual(wanted);
    expect(result.current.settings.panes).toEqual(wanted);
    // One written already is not sent again: the other window may have changed it since.
    expect(fake.sent().at(-1)).toEqual({ panes: { "side-panel": { collapsed: true } } });
  });
});
