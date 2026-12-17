/**
 * Sending a form with its progress (issue 117): `xhrUpload` reports the bytes sent and
 * answers as a `Response`; a client sends a form with `onProgress` through its uploader.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { errorBody, FakeService, ORIGIN, TOKEN } from "../test/fakes";
import { ApiClient, type Uploader, xhrUpload } from "./client";

/** A stand-in for `XMLHttpRequest`: records what was sent; the test answers or fails it. */
class FakeXhr {
  static made: FakeXhr[] = [];
  method = "";
  url = "";
  headers: Record<string, string> = {};
  body: unknown = null;
  status = 0;
  responseText = "";
  upload: { onprogress: ((event: ProgressEvent) => void) | null } = { onprogress: null };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onabort: (() => void) | null = null;
  constructor() {
    FakeXhr.made.push(this);
  }
  open(method: string, url: string) {
    this.method = method;
    this.url = url;
  }
  setRequestHeader(name: string, value: string) {
    this.headers[name] = value;
  }
  getResponseHeader(name: string) {
    return name === "Content-Type" ? "application/json" : null;
  }
  send(body: unknown) {
    this.body = body;
  }
  progress(loaded: number, total: number, lengthComputable = true) {
    this.upload.onprogress?.({ loaded, total, lengthComputable } as ProgressEvent);
  }
}

afterEach(() => {
  vi.unstubAllGlobals();
  FakeXhr.made = [];
});

describe("xhrUpload", () => {
  it("sends the form with its headers, reports the bytes sent and answers as a Response", async () => {
    vi.stubGlobal("XMLHttpRequest", FakeXhr);
    const seen: [number, number][] = [];
    const form = new FormData();
    const answer = xhrUpload(
      `${ORIGIN}/v1/projects/p/data`,
      { method: "POST", headers: { Authorization: "Bearer t" }, body: form },
      (sent, total) => seen.push([sent, total]),
    );
    const request = FakeXhr.made[0] as FakeXhr;
    expect([request.method, request.url, request.body]).toEqual([
      "POST",
      `${ORIGIN}/v1/projects/p/data`,
      form,
    ]);
    expect(request.headers).toEqual({ Authorization: "Bearer t" });
    request.progress(50, 200);
    request.progress(10, 0, false); // a size it does not know is not reported
    request.progress(200, 200);
    expect(seen).toEqual([
      [50, 200],
      [200, 200],
    ]);
    request.status = 400;
    request.responseText = JSON.stringify(errorBody("E189", "Bad."));
    request.onload?.();
    const response = await answer;
    expect(response.status).toBe(400);
    expect(await response.json()).toEqual(errorBody("E189", "Bad."));
  });

  it("rejects when the service cannot be reached", async () => {
    vi.stubGlobal("XMLHttpRequest", FakeXhr);
    const answer = xhrUpload(
      `${ORIGIN}/v1/x`,
      { method: "POST", headers: {}, body: new FormData() },
      () => undefined,
    );
    (FakeXhr.made[0] as FakeXhr).onerror?.();
    await expect(answer).rejects.toThrow(TypeError);
  });
});

describe("a client sending a form with its progress", () => {
  it("uses its uploader only when progress is asked for, and reads the answer", async () => {
    const fake = new FakeService().answer("POST /v1/projects/p/data", { name: "a.csv" });
    const upload = vi.fn<Uploader>(async (url, init, onProgress) => {
      onProgress(3, 6);
      return fake.fetch(url, init);
    });
    const client = new ApiClient({ origin: ORIGIN, token: TOKEN, fetch: fake.fetch, upload });
    const seen: number[] = [];
    const result = await client.importData(
      "p",
      new Blob(["x\n1\n"]),
      "a.csv",
      undefined,
      {},
      (sent) => seen.push(sent),
    );
    expect(result).toEqual({ kind: "ok", status: 200, data: { name: "a.csv" } });
    expect(seen).toEqual([3]);
    const [, init] = upload.mock.calls[0] ?? [];
    expect(init?.headers).toMatchObject({ Authorization: `Bearer ${TOKEN}`, "X-Client": "ui" });
    // Without progress, the form goes through fetch.
    await client.importData("p", new Blob(["x\n1\n"]), "a.csv");
    expect(upload).toHaveBeenCalledTimes(1);
    expect(fake.requested("POST", "/v1/projects/p/data")).toHaveLength(2);
  });

  it("is unreachable when its uploader rejects, and a test client reports the form sent", async () => {
    const failing = new ApiClient({
      origin: ORIGIN,
      token: TOKEN,
      fetch: new FakeService().fetch,
      upload: () => Promise.reject(new TypeError("gone")),
    });
    expect(
      await failing.importData("p", new Blob(["x"]), "a.csv", undefined, {}, () => undefined),
    ).toEqual({ kind: "failed", status: 0, reason: "unreachable" });
    const fake = new FakeService().answer("POST /v1/projects/p/data", { name: "a.csv" });
    const seen: [number, number][] = [];
    await fake
      .client()
      .importData("p", new Blob(["x"]), "a.csv", undefined, {}, (sent, total) =>
        seen.push([sent, total]),
      );
    expect(seen).toEqual([[1, 1]]);
  });
});
