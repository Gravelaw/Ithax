/**
 * The interface's only way to the engine service (spec 3 "API": no private channel).
 *
 * Every request goes to a documented `/v1` path on the service that served the page, with
 * `Authorization: Bearer <token>` and `X-Client: ui` (spec 3 "Service rules"); every
 * WebSocket sends `{"token": ...}` as its first message. Nothing else in the interface
 * calls `fetch` or `WebSocket`.
 *
 * Results are data, never exceptions: a request gives an `ApiResult`, which is
 * - `ok`: the response body, typed;
 * - `refused`: the service's error body, its spec 1 issue objects shown as they are (the
 *   interface never writes its own text for a model problem);
 * - `failed`: no usable answer (the service is unreachable, or answered something that is
 *   not its JSON), which the interface reports as lost contact.
 */

import { noteRounded } from "./exact";
import { withOptionNames } from "./optionNames";
import type {
  Calculated,
  Calculator,
  ChangeProject,
  ComponentType,
  CopyWay,
  CreateProject,
  DataFile,
  Edit,
  Engine,
  ErrorBody,
  ExportContents,
  FileColumns,
  FirstRows,
  FitBody,
  ImportedFile,
  Issue,
  LicencedPart,
  Licences,
  Model,
  ModelBody,
  ModelWriteBody,
  ProblemReport,
  Project,
  ProjectEvent,
  ReadAs,
  RemoteCheck,
  RemoteHost,
  Run,
  RunEvent,
  RunTarget,
  SchemaBody,
  SettingsBody,
  SettingsChange,
  StartedRun,
  SummaryBody,
  SystemInfo,
  TablePart,
  TableRow,
  Template,
  TemplateBody,
  ValidateBody,
} from "./types";

export type ApiResult<T> =
  | { kind: "ok"; status: number; data: T }
  | {
      kind: "refused";
      status: number;
      error: ErrorBody["error"];
      issues: Issue[];
      /** A refused upload's worksheets, when the refusal names them (spec 3; issue 260). */
      sheets?: string[];
    }
  | { kind: "failed"; status: number; reason: "unreachable" | "not-json" };

export type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

/** A file the service sent (a table as CSV, the project zip), with its media type. */
export interface Download {
  blob: Blob;
  type: string;
}

/** One request the client sent, for a request log (the M9 end-to-end test, AKS-121). */
export interface SentRequest {
  method: Method;
  path: string;
}

export interface WebSocketLike {
  readonly readyState: number;
  onopen: ((event: Event) => void) | null;
  onmessage: ((event: MessageEvent) => void) | null;
  onclose: ((event: CloseEvent) => void) | null;
  onerror: ((event: Event) => void) | null;
  send(data: string): void;
  close(code?: number, reason?: string): void;
}

export type WebSocketFactory = (url: string) => WebSocketLike;

/** The bytes of a form sent so far, of its whole size (issue 117). */
export type UploadProgress = (sent: number, total: number) => void;

/**
 * Sends a form and reports its progress, which `fetch` cannot (issue 117;
 * `docs/research/m21-data-import.md` 6): the answer as a `Response`, or a rejection when
 * the service cannot be reached.
 */
export type Uploader = (
  url: string,
  init: { method: Method; headers: Record<string, string>; body: FormData },
  onProgress: UploadProgress,
) => Promise<Response>;

/** The browser's uploader: `XMLHttpRequest`, whose `upload` reports the bytes sent. */
export const xhrUpload: Uploader = (url, init, onProgress) =>
  new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open(init.method, url);
    for (const [name, value] of Object.entries(init.headers)) {
      request.setRequestHeader(name, value);
    }
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded, event.total);
    };
    request.onload = () =>
      resolve(
        new Response(request.responseText, {
          status: request.status,
          headers: { "Content-Type": request.getResponseHeader("Content-Type") ?? "" },
        }),
      );
    request.onerror = () => reject(new TypeError("The service could not be reached."));
    request.onabort = request.onerror;
    request.send(init.body);
  });

export interface ClientOptions {
  /** The service's origin, such as `http://127.0.0.1:8765`: the page's own. */
  origin: string;
  token: string;
  fetch?: typeof fetch;
  /** Sends a form with its progress; `xhrUpload` unless `fetch` is given, then `fetch`. */
  upload?: Uploader;
  webSocket?: WebSocketFactory;
  /** Called for every request before it is sent. */
  onRequest?: (request: SentRequest) => void;
}

export interface SocketHandlers<E> {
  onEvent: (event: E) => void;
  /** The socket closed: `code` and `reason` as the service sent them (1008 with `E185`). */
  onClose?: (code: number, reason: string) => void;
}

export interface EventSocket {
  close(): void;
}

/** A refusal from an error body, with the worksheets it names when it names them. */
function refusal(status: number, body: ErrorBody): ApiResult<never> {
  const sheets = (body as { sheets?: unknown }).sheets;
  const named =
    Array.isArray(sheets) && sheets.every((item) => typeof item === "string")
      ? { sheets: sheets as string[] }
      : {};
  return { kind: "refused", status, error: body.error, issues: body.issues, ...named };
}

function isErrorBody(body: unknown): body is ErrorBody {
  if (typeof body !== "object" || body === null) return false;
  const candidate = body as Partial<ErrorBody>;
  return (
    typeof candidate.error === "object" &&
    candidate.error !== null &&
    typeof candidate.error.code === "string" &&
    typeof candidate.error.message === "string" &&
    Array.isArray(candidate.issues)
  );
}

export class ApiClient {
  readonly origin: string;
  private readonly token: string;
  private readonly fetcher: typeof fetch;
  private readonly uploader: Uploader;
  /** The whole numbers of the models read that this browser holds as another (`exact.ts`). */
  readonly rounded = new Map<number, string>();
  private readonly openSocket: WebSocketFactory;
  private readonly onRequest: ((request: SentRequest) => void) | undefined;

  constructor(options: ClientOptions) {
    this.origin = options.origin.replace(/\/$/, "");
    this.token = options.token;
    this.fetcher = options.fetch ?? ((input, init) => globalThis.fetch(input, init));
    // A client given its own `fetch` (a test's) sends forms through it too, reporting the
    // whole form as sent once it is answered.
    this.uploader =
      options.upload ??
      (options.fetch === undefined
        ? xhrUpload
        : async (url, init, onProgress) => {
            const response = await this.fetcher(url, { ...init, cache: "no-store" });
            onProgress(1, 1);
            return response;
          });
    this.openSocket = options.webSocket ?? ((url) => new WebSocket(url));
    this.onRequest = options.onRequest;
  }

  /**
   * A request to a documented `/v1` path; `body` is sent as JSON when given, or as it is
   * when it is a form (`multipart/form-data`, the browser writes its boundary). A form sent
   * with `onProgress` goes through the uploader, which reports the bytes sent.
   */
  async request<T>(
    method: Method,
    path: string,
    body?: unknown,
    onProgress?: UploadProgress,
  ): Promise<ApiResult<T>> {
    if (!path.startsWith("/v1/")) {
      throw new Error(`'${path}' is not a /v1 path of the service`);
    }
    this.onRequest?.({ method, path });
    const headers: Record<string, string> = {
      Authorization: `Bearer ${this.token}`,
      "X-Client": "ui",
      Accept: "application/json",
    };
    const init: RequestInit = { method, headers, cache: "no-store" };
    if (body instanceof FormData) {
      init.body = body;
    } else if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(body);
    }
    let response: Response;
    try {
      response =
        body instanceof FormData && onProgress !== undefined
          ? await this.uploader(this.origin + path, { method, headers, body }, onProgress)
          : await this.fetcher(this.origin + path, init);
    } catch {
      return { kind: "failed", status: 0, reason: "unreachable" };
    }
    let parsed: unknown;
    try {
      const text = await response.text();
      parsed = JSON.parse(text);
      if (path.includes("/model")) noteRounded(text, this.rounded);
    } catch {
      return { kind: "failed", status: response.status, reason: "not-json" };
    }
    if (response.ok) {
      return { kind: "ok", status: response.status, data: parsed as T };
    }
    if (isErrorBody(parsed)) return refusal(response.status, parsed);
    return { kind: "failed", status: response.status, reason: "not-json" };
  }

  /**
   * A `GET` of a documented `/v1` path that answers with a file rather than JSON (a CSV
   * table, the project zip): `ok` with its bytes; a refusal is the service's JSON error
   * body, as for `request`.
   */
  async download(path: string): Promise<ApiResult<Download>> {
    if (!path.startsWith("/v1/")) {
      throw new Error(`'${path}' is not a /v1 path of the service`);
    }
    this.onRequest?.({ method: "GET", path });
    const headers = { Authorization: `Bearer ${this.token}`, "X-Client": "ui" };
    let response: Response;
    try {
      response = await this.fetcher(this.origin + path, {
        method: "GET",
        headers,
        cache: "no-store",
      });
    } catch {
      return { kind: "failed", status: 0, reason: "unreachable" };
    }
    if (response.ok) {
      try {
        const blob = await response.blob();
        return {
          kind: "ok",
          status: response.status,
          data: { blob, type: response.headers.get("Content-Type") ?? "" },
        };
      } catch {
        return { kind: "failed", status: response.status, reason: "unreachable" };
      }
    }
    let parsed: unknown;
    try {
      parsed = await response.json();
    } catch {
      return { kind: "failed", status: response.status, reason: "not-json" };
    }
    if (isErrorBody(parsed)) return refusal(response.status, parsed);
    return { kind: "failed", status: response.status, reason: "not-json" };
  }

  /** A WebSocket on a documented `/v1` path: the token message first, then each event. */
  socket<E>(path: string, handlers: SocketHandlers<E>): EventSocket {
    if (!path.startsWith("/v1/")) {
      throw new Error(`'${path}' is not a /v1 path of the service`);
    }
    this.onRequest?.({ method: "GET", path });
    const socket = this.openSocket(`${this.origin.replace(/^http/, "ws")}${path}`);
    socket.onopen = () => socket.send(JSON.stringify({ token: this.token }));
    socket.onmessage = (message) => {
      if (typeof message.data !== "string") return;
      let event: unknown;
      try {
        event = JSON.parse(message.data);
      } catch {
        return;
      }
      handlers.onEvent(event as E);
    };
    socket.onclose = (closed) => handlers.onClose?.(closed.code, closed.reason);
    return { close: () => socket.close(1000) };
  }

  getSystem(): Promise<ApiResult<SystemInfo>> {
    return this.request("GET", "/v1/system");
  }

  getSettings(): Promise<ApiResult<SettingsBody>> {
    return this.request("GET", "/v1/settings");
  }

  putSettings(change: SettingsChange): Promise<ApiResult<SettingsBody>> {
    return this.request("PUT", "/v1/settings", change);
  }

  /** `POST /v1/settings/remote/check`: what a host answers, stored or not; up to 30 s. */
  checkRemote(host: Partial<RemoteHost>): Promise<ApiResult<RemoteCheck>> {
    return this.request("POST", "/v1/settings/remote/check", host);
  }

  listProjects(): Promise<ApiResult<Project[]>> {
    return this.request("GET", "/v1/projects");
  }

  createProject(project: CreateProject): Promise<ApiResult<Project>> {
    return this.request("POST", "/v1/projects", project);
  }

  /** Rename a project, note it opened, or keep its lesson's step (#97). */
  changeProject(pid: string, change: ChangeProject): Promise<ApiResult<Project>> {
    return this.request("PATCH", `/v1/projects/${encodeURIComponent(pid)}`, change);
  }

  /** Take a project off the list; its folder is kept (#97). */
  removeProject(pid: string): Promise<ApiResult<{ id: string; path: string }>> {
    return this.request("POST", `/v1/projects/${encodeURIComponent(pid)}/remove`);
  }

  openProject(path: string, as?: CopyWay): Promise<ApiResult<Project>> {
    return this.request("POST", "/v1/projects/open", { path, ...(as === undefined ? {} : { as }) });
  }

  /** `POST /v1/projects/import` (issue 825): opens the project in the zip `file`; a copy of a
   * registered one `as` a project of its own or in the place of the other. */
  importProject(file: Blob, as?: CopyWay): Promise<ApiResult<Project>> {
    const form = new FormData();
    form.append("file", file, "project.zip");
    if (as !== undefined) form.append("as", as);
    return this.request("POST", "/v1/projects/import", form);
  }

  listTemplates(): Promise<ApiResult<Template[]>> {
    return this.request("GET", "/v1/templates");
  }

  /** `GET /v1/templates/{tid}`: one template, its lesson's text and its expected values. */
  getTemplate(tid: string): Promise<ApiResult<TemplateBody>> {
    return this.request("GET", `/v1/templates/${encodeURIComponent(tid)}`);
  }

  getModel(pid: string): Promise<ApiResult<ModelBody>> {
    return this.request("GET", `/v1/projects/${encodeURIComponent(pid)}/model`);
  }

  getSchema(): Promise<ApiResult<SchemaBody>> {
    return this.request("GET", "/v1/schema");
  }

  getComponentType(type: string): Promise<ApiResult<ComponentType>> {
    return this.request("GET", `/v1/schema/components/${encodeURIComponent(type)}`);
  }

  /** A whole model with `?base_revision=N` (spec 3: undo and redo write stored models). */
  putModel(pid: string, model: Model, baseRevision: number): Promise<ApiResult<ModelWriteBody>> {
    return this.request(
      "PUT",
      `/v1/projects/${encodeURIComponent(pid)}/model?base_revision=${baseRevision}`,
      model,
    );
  }

  editModel(pid: string, edits: Edit[], baseRevision: number): Promise<ApiResult<ModelWriteBody>> {
    return this.request("POST", `/v1/projects/${encodeURIComponent(pid)}/model/edits`, {
      edits,
      base_revision: baseRevision,
    });
  }

  validate(pid: string): Promise<ApiResult<ValidateBody>> {
    return this.request("POST", `/v1/projects/${encodeURIComponent(pid)}/validate`);
  }

  /** `GET .../data`: the imported files, in the order first imported. */
  listData(pid: string): Promise<ApiResult<DataFile[]>> {
    return this.request("GET", `/v1/projects/${encodeURIComponent(pid)}/data`);
  }

  /**
   * `POST .../data`: imports a CSV, Excel or Parquet file under `name`, with the time unit of any
   * number column in `units` (`null` for plain numbers), and a CSV read with `readAs`'s
   * encoding and delimiter where given (issue 260; the service finds one left out).
   */
  importData(
    pid: string,
    file: Blob,
    name: string,
    units?: Readonly<Record<string, string | null>>,
    readAs: ReadAs = {},
    onProgress?: UploadProgress,
  ): Promise<ApiResult<ImportedFile>> {
    const form = new FormData();
    form.append("file", file, name);
    if (units !== undefined && Object.keys(units).length > 0) {
      form.append("units", JSON.stringify(units));
    }
    if (readAs.encoding !== undefined) form.append("encoding", readAs.encoding);
    if (readAs.delimiter !== undefined) form.append("delimiter", readAs.delimiter);
    if (readAs.sheet !== undefined) form.append("sheet", readAs.sheet);
    return this.request("POST", `/v1/projects/${encodeURIComponent(pid)}/data`, form, onProgress);
  }

  /**
   * `PATCH .../data/{file}` (issue 261): the units of the columns `units` names changed,
   * the file not imported again; the file as listed.
   */
  changeUnits(
    pid: string,
    name: string,
    units: Readonly<Record<string, string | null>>,
  ): Promise<ApiResult<DataFile>> {
    return this.request(
      "PATCH",
      `/v1/projects/${encodeURIComponent(pid)}/data/${encodeURIComponent(name)}`,
      { units },
    );
  }

  /** `DELETE .../data/{file}`: the files that remain. */
  deleteData(pid: string, name: string): Promise<ApiResult<DataFile[]>> {
    return this.request(
      "DELETE",
      `/v1/projects/${encodeURIComponent(pid)}/data/${encodeURIComponent(name)}`,
    );
  }

  /** `GET .../data/{file}/preview`: the first rows of an imported file (issue 888). */
  previewData(pid: string, name: string): Promise<ApiResult<FirstRows>> {
    return this.request(
      "GET",
      `/v1/projects/${encodeURIComponent(pid)}/data/${encodeURIComponent(name)}/preview`,
    );
  }

  /** `POST .../data/{file}/fit`: the candidates, best first, and the column's histogram. */
  fitData(pid: string, name: string, column: string): Promise<ApiResult<FitBody>> {
    return this.request(
      "POST",
      `/v1/projects/${encodeURIComponent(pid)}/data/${encodeURIComponent(name)}/fit`,
      { column },
    );
  }

  projectEvents(pid: string, handlers: SocketHandlers<ProjectEvent>): EventSocket {
    return this.socket(`/v1/projects/${encodeURIComponent(pid)}/events`, handlers);
  }

  getEngines(): Promise<ApiResult<Engine[]>> {
    return this.request("GET", "/v1/engines");
  }

  /** `GET /v1/engines/problems`: why each engine extension left out was refused (issue 816). */
  getEngineProblems(): Promise<ApiResult<Issue[]>> {
    return this.request("GET", "/v1/engines/problems");
  }

  /** `GET /v1/calculators`: each with its inputs, citation and worked example (issue 783). */
  listCalculators(): Promise<ApiResult<Calculator[]>> {
    return this.request("GET", "/v1/calculators");
  }

  /** The columns of a CSV, Excel or Parquet file, which the service does not keep (issue 951). */
  readColumns(file: File, readAs: ReadAs = {}): Promise<ApiResult<FileColumns>> {
    const form = new FormData();
    form.append("file", file, file.name);
    for (const [name, value] of Object.entries(readAs)) form.append(name, value);
    return this.request("POST", "/v1/calculators/columns", form);
  }

  /** Answers one calculator; inputs it cannot answer come back `ok`, with their issues. */
  calculate(kind: string, inputs: Record<string, unknown>): Promise<ApiResult<Calculated>> {
    return this.request("POST", `/v1/calculators/${encodeURIComponent(kind)}`, { inputs });
  }

  /** `GET /v1/licences`: every package and engine the service runs on (issue 89). */
  getLicences(): Promise<ApiResult<Licences>> {
    return this.request("GET", "/v1/licences");
  }

  /** What a user can send with a report of a problem, with one run when `rid` names it (issue
   * 829). Nothing is stored or sent. */
  getProblemReport(rid: string | null): Promise<ApiResult<ProblemReport>> {
    const query = rid === null ? "" : `?run=${encodeURIComponent(rid)}`;
    return this.request("GET", `/v1/problem-report${query}`);
  }

  /** The interface's own npm packages, which its build lists in `third-party.json`. */
  getInterfacePackages(): Promise<ApiResult<LicencedPart[]>> {
    return this.request("GET", "/v1/ui/third-party.json");
  }

  /**
   * `POST .../runs`: a `process` model's run of `experimentId`; an `optimization` model's
   * with `null`, which sends no `experiment_id` (spec 3). `target` is sent only when it was
   * chosen beside Run (issue 591); without it the model's own is used.
   */
  startRun(
    pid: string,
    experimentId: string | null,
    target: RunTarget | null = null,
  ): Promise<ApiResult<StartedRun>> {
    return this.request("POST", `/v1/projects/${encodeURIComponent(pid)}/runs`, {
      ...(experimentId === null ? {} : { experiment_id: experimentId }),
      ...(target === null ? {} : { target }),
    });
  }

  /** `GET .../runs`: the project's runs in the order accepted. */
  listRuns(pid: string): Promise<ApiResult<Run[]>> {
    return this.request("GET", `/v1/projects/${encodeURIComponent(pid)}/runs`);
  }

  getRun(rid: string): Promise<ApiResult<Run>> {
    return this.request("GET", `/v1/runs/${encodeURIComponent(rid)}`);
  }

  /** `PATCH /v1/runs/{rid}`: keeps a note with a run that has ended (issue 1144). */
  changeRun(rid: string, change: { note: string | null }): Promise<ApiResult<Run>> {
    return this.request("PATCH", `/v1/runs/${encodeURIComponent(rid)}`, change);
  }

  cancelRun(rid: string): Promise<ApiResult<Run>> {
    return this.request("POST", `/v1/runs/${encodeURIComponent(rid)}/cancel`);
  }

  /** `GET /v1/runs/{rid}/events`: the state and the latest progress first, then each change. */
  runEvents(rid: string, handlers: SocketHandlers<RunEvent>): EventSocket {
    return this.socket(`/v1/runs/${encodeURIComponent(rid)}/events`, handlers);
  }

  /** A run's summary and findings; an option whose values its search replaced has the name that
   * says so (`withOptionNames`). Without `values` it holds none of a plan's decisions and limits,
   * which are megabytes for a large one (issue 1120). */
  async getSummary(rid: string, { values = true } = {}): Promise<ApiResult<SummaryBody>> {
    const result = await this.request<SummaryBody>(
      "GET",
      `/v1/runs/${encodeURIComponent(rid)}/summary${values ? "" : "?values=false"}`,
    );
    return result.kind === "ok" ? { ...result, data: withOptionNames(result.data) } : result;
  }

  /** The model as the run read it (issue 270). */
  getRunModel(rid: string): Promise<ApiResult<{ model: Model }>> {
    return this.request("GET", `/v1/runs/${encodeURIComponent(rid)}/model`);
  }

  /** `GET .../tables/{name}?format=json`: one object per row; with `part`, only its rows. */
  getTable(rid: string, name: string, part: TablePart = {}): Promise<ApiResult<TableRow[]>> {
    const query = new URLSearchParams({ format: "json" });
    for (const [key, value] of Object.entries(part)) query.set(key, String(value));
    return this.request(
      "GET",
      `/v1/runs/${encodeURIComponent(rid)}/tables/${encodeURIComponent(name)}?${query}`,
    );
  }

  /** `GET .../tables/{name}?format=csv`. */
  tableCsv(rid: string, name: string): Promise<ApiResult<Download>> {
    return this.download(
      `/v1/runs/${encodeURIComponent(rid)}/tables/${encodeURIComponent(name)}?format=csv`,
    );
  }

  /** What the project's zip would hold besides its model (issue 825). */
  exportContents(pid: string): Promise<ApiResult<ExportContents>> {
    return this.request("GET", `/v1/projects/${encodeURIComponent(pid)}/export/contents`);
  }

  /** `GET .../export`: the project folder as a zip (AKS-138). */
  exportProject(
    pid: string,
    holds: { data: boolean; runs: boolean } = { data: true, runs: true },
  ): Promise<ApiResult<Download>> {
    const without = (["data", "runs"] as const).filter((part) => !holds[part]);
    const query = without.map((part) => `${part}=false`).join("&");
    const path = `/v1/projects/${encodeURIComponent(pid)}/export`;
    return this.download(query === "" ? path : `${path}?${query}`);
  }
}
