import { describe, expect, it, vi } from "vitest";
import { TOKEN_KEY, takeToken } from "./token";

const noAnswer = () => Promise.reject(new Error("the service is not asked"));

function answering(status: number, body: unknown) {
  return vi.fn<typeof fetch>(() => Promise.resolve(Response.json(body, { status })));
}

function sources(
  hash: string,
  stored: string | null = null,
  fetch: typeof globalThis.fetch = noAnswer,
) {
  const store = new Map<string, string>();
  if (stored !== null) store.set(TOKEN_KEY, stored);
  return {
    location: { hash, pathname: "/v1/ui/", search: "" },
    history: { replaceState: vi.fn() },
    storage: () => ({
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => store.set(key, value),
    }),
    store,
    fetch,
  };
}

describe("takeToken", () => {
  it("takes the token from the fragment, removes it and keeps it for the tab", async () => {
    const given = sources("#token=abc_DEF-123");
    expect(await takeToken(given)).toEqual({ token: "abc_DEF-123" });
    expect(given.history.replaceState).toHaveBeenCalledWith(null, "", "/v1/ui/");
    expect(given.store.get(TOKEN_KEY)).toBe("abc_DEF-123");
  });

  it("uses the stored token after a reload", async () => {
    const given = sources("#/canvas/p", "kept");
    expect(await takeToken(given)).toEqual({ token: "kept" });
    expect(given.history.replaceState).not.toHaveBeenCalled();
  });

  it("has no token without a fragment or a stored one", async () => {
    expect(await takeToken(sources(""))).toEqual({ token: null, refused: false });
    expect(await takeToken(sources("#token=has space"))).toEqual({ token: null, refused: false });
  });

  it("works when storage refuses", async () => {
    const refusing = () => ({
      getItem: () => {
        throw new Error("refused");
      },
      setItem: () => {
        throw new Error("refused");
      },
    });
    const given = { ...sources("#token=t1"), storage: refusing };
    expect(await takeToken(given)).toEqual({ token: "t1" });
    expect(await takeToken({ ...given, location: { ...given.location, hash: "" } })).toEqual({
      token: null,
      refused: false,
    });
  });

  it("takes the fragment's token when reaching storage itself throws", async () => {
    // Reading window.sessionStorage throws a SecurityError when the browser denies storage.
    const denied = () => {
      throw new DOMException("denied", "SecurityError");
    };
    const given = { ...sources("#token=t2"), storage: denied };
    expect(await takeToken(given)).toEqual({ token: "t2" });
    expect(given.history.replaceState).toHaveBeenCalledOnce();
    expect(await takeToken({ ...given, location: { ...given.location, hash: "" } })).toEqual({
      token: null,
      refused: false,
    });
  });

  it("gives a code back for the token, once, and keeps the token for a reload", async () => {
    const fetch = answering(200, { token: "t3" });
    const given = sources("#code=once_-1", null, fetch);
    expect(await takeToken(given)).toEqual({ token: "t3" });
    expect(given.history.replaceState).toHaveBeenCalledWith(null, "", "/v1/ui/");
    expect(fetch).toHaveBeenCalledOnce();
    const [address, request] = fetch.mock.calls[0] ?? [];
    expect(address).toBe("/v1/page-codes/take");
    expect(request?.body).toBe('{"code":"once_-1"}');
    expect(await takeToken({ ...given, location: { ...given.location, hash: "" } })).toEqual({
      token: "t3",
    });
    expect(fetch).toHaveBeenCalledOnce();
  });

  it.each([
    ["a code taken before", answering(401, { error: { code: "E182", message: "used" } })],
    ["an answer without a token", answering(200, {})],
    ["a service that does not answer", noAnswer],
  ])("says that the code was refused: %s", async (_name, fetch) => {
    const given = sources("#code=c", null, fetch);
    expect(await takeToken(given)).toEqual({ token: null, refused: true });
    expect(given.store.size).toBe(0);
  });
});
