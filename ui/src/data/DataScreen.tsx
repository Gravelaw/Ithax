/**
 * The Data screen (spec 3 "Screens" 3; `docs/design/flows.md` B5b to B7b;
 * `docs/design/wireframes/03-data.svg`).
 *
 * - **Files.** Import a CSV, Excel or Parquet file, picked with the button or dropped on the
 *   screen (issue 715), with `POST .../data` (multipart), list them (`GET .../data`) and remove one (`DELETE .../data/{file}`). A number column's time unit
 *   is chosen in the columns table; choosing one changes it in the column index
 *   (`PATCH .../data/{file}`; issue 261), the file not imported again, and the change can
 *   be undone. The preview is the import's answer, so it is shown for files imported in
 *   this window. A CSV's encoding and delimiter, as the service read them, are beside the
 *   preview ("Read as"; issue 260): choosing another imports the file again with it, which
 *   needs the file picked in this window, and a CSV whose content was refused can be read
 *   again with a choice. A workbook's worksheet is chosen the same way, from the worksheets
 *   its import or its refusal named.
 * - **Fit.** `POST .../data/{file}/fit` lists the candidates best first with "how well it
 *   fits" (the Kolmogorov–Smirnov statistic, 0 best); a histogram of the column (the fit's
 *   `histogram`) draws the chosen candidate's curve, with the same numbers as a table.
 * - **Use for.** A block's distribution setting takes the chosen candidate, or the column
 *   itself as an `empirical` `data` reference, with one `set_setting` through the same
 *   session and rules as the Canvas (`ModelFrame.tsx`). Before a column becomes a service
 *   or process time (a server's `service`, a delay's `time`) the screen asks "Does this
 *   column include time spent waiting?" (flows B7b): No sets it; Yes or Not sure shows the
 *   warning, and only "Use it anyway" sets it. What was set is said beside the button.
 *
 * - **Other windows.** A `data` event on the project's events (an import, a removal or a
 *   unit change anywhere; issue 266) reads the listing again, so it shows without a reload.
 *
 * Problems are the service's issue objects (E184, E185, E189), shown as it wrote them.
 * One data request at a time: its controls are unavailable until it is answered.
 */

import { CheckCircleIcon, TrashIcon, UploadSimpleIcon } from "@phosphor-icons/react";
import {
  type ChangeEvent,
  type Ref,
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type {
  ComponentType,
  DataFile,
  FitBody,
  ImportedFile,
  Issue,
  Model,
  Project,
  ReadAs,
} from "../api/types";
import { useFileDrop } from "../app/fileDrop";
import type { Route } from "../app/router";
import { lock, useBusy } from "../canvas/busy";
import { distributionSlots } from "../canvas/distributionSlots";
import { ModelScreen, type ModelWrites, useDraft, useSchema } from "../canvas/ModelFrame";
import {
  components,
  issueComponent,
  issueSetting,
  settingEdit,
  settingPlaceWords,
  TIME_UNITS,
  valueAt,
} from "../canvas/model";
import { own } from "../canvas/own";
import { sameValue } from "../canvas/review";
import { FieldIssues } from "../canvas/SettingFields";
import type { CanvasSession } from "../canvas/session";
import { Chart } from "../charts/Chart";
import { fieldsText, histogramData, histogramOption, rounded } from "../charts/histogram";
import { useRowLight } from "../charts/RowLight";
import { counted, plural } from "../components/counts";
import { Dialog } from "../components/Dialog";
import { Presence } from "../components/Presence";
import { ServiceProblem } from "../components/ServiceProblem";
import { useMounted } from "../components/useMounted";
import { usePendingRequest } from "../components/usePendingRequest";
import { Pane } from "../panes/Pane";
import { unitWords } from "../results/display";
import { dropRefusal, FILE_TYPES } from "./dropped";
import { useFileDraft, useFileDraftMap } from "./fileDraft";
import { DELIMITERS, ENCODINGS } from "./readAs";

/** The settings that are a service or process time: the question of flows B7b is asked. */
export const WORK_TIMES: readonly (readonly [string, string])[] = [
  ["server", "service"],
  ["delay", "time"],
];

export const WAITING_QUESTION = "Does this column include time spent waiting?";
export const WAITING_WARNING =
  "Service time must not include waiting, or the model counts the wait twice. Use a column that measures only the work, or estimate it.";

/** A block's distribution setting the column can be used for. */
export interface Target {
  key: string;
  id: string;
  /** The setting in words, `placeWords` (issue 264): "service", "duration of preventive". */
  setting: string;
  /** The setting's path in the block's `params`: one name, or a nested one such as a
   * failure's `preventive` `duration` (review of PR 388). */
  path: string[];
  /** A service or process time: the waiting question is asked. */
  work: boolean;
  /** The setting's dimension, from the service's catalogue: "time", or "dimensionless"
   * for plain numbers (issue 358). */
  dimension: string;
}

/** Whether a column fits a target: one with a time unit fits a time, one of plain numbers
 * a dimensionless setting, as the service's check of a data reference (E162) says. */
export function columnFits(target: Target, unit: string | null): boolean {
  return (unit === null) === (target.dimension === "dimensionless");
}

/** Every distribution slot of the model's blocks, in model order: a block's own, one
 * inside an object setting the block holds (a failure's `preventive` `duration`) and each
 * of a source's `attributes` (issue 358), through the one walk `distributionSlots`. */
export function targetsOf(model: Model, types: Record<string, ComponentType>): Target[] {
  const found: Target[] = [];
  for (const component of components(model)) {
    const settings = own<ComponentType>(types, component.type)?.settings ?? [];
    for (const { path, setting } of distributionSlots(settings, component.params ?? {})) {
      found.push({
        key: `${component.id}/${path.join("/")}`,
        id: component.id,
        setting: settingPlaceWords(component.params ?? {}, path),
        path,
        work: WORK_TIMES.some(([type, name]) => type === component.type && name === path[0]),
        dimension: setting.dimension ?? "time",
      });
    }
  }
  return found;
}

/**
 * The confirmation of "Use for": `column` the data used as it is, or `distribution` in words. Led
 * by a verb, so a key a user named keeps its form (review of pull request 521).
 */
export function usedText(
  target: Pick<Target, "id" | "setting">,
  used: { column: string } | string,
): string {
  const place = `${target.setting} of ${target.id}`;
  return typeof used === "string"
    ? `Set ${place} to ${used}.`
    : `Set ${place} to use the data of ${used.column} as it is.`;
}

/** What "Use for" writes: the candidate, or the column itself as `empirical` `data`. */
export function usedValue(
  choice: "fitted" | "data",
  fit: Pick<FitBody, "file" | "column">,
  distribution: Readonly<Record<string, unknown>> | null,
): Record<string, unknown> | null {
  if (choice === "data") {
    return { dist: "empirical", data: { file: fit.file, column: fit.column } };
  }
  return distribution === null ? null : structuredClone({ ...distribution });
}

export function DataScreen({
  client,
  project,
  toolbar,
  onGo,
}: {
  client: ApiClient;
  project: Project | null;
  toolbar: HTMLElement | null;
  onGo: (route: Route) => void;
}) {
  const schema = useSchema(client);
  const types = schema?.kind === "ok" ? (schema.data["x-component-types"] ?? {}) : {};
  return (
    <ModelScreen client={client} project={project} toolbar={toolbar} heading="Data">
      {({ state, model, session, writes }) =>
        project === null ? null : (
          <DataParts
            client={client}
            pid={project.id}
            model={model}
            issues={state.issues}
            dataChanges={state.dataChanges}
            readOnly={state.failing}
            session={session}
            writes={writes}
            types={types}
            onCanvas={() => onGo({ screen: "canvas", projectId: project.id })}
          />
        )
      }
    </ModelScreen>
  );
}

/**
 * A fit and the listing it was computed from. It belongs to that listing alone: any change
 * of the listing (an import, which may change a unit while the bytes and their hash stay
 * the same, or a removal) is a new listing, so the fit is no longer shown or usable until
 * the column is fitted again (review of PR #47).
 */
interface FitShown {
  listing: DataFile[];
  body: FitBody;
}

function DataParts({
  client,
  pid,
  model,
  issues,
  dataChanges,
  readOnly,
  session,
  writes,
  types,
  onCanvas,
}: {
  client: ApiClient;
  pid: string;
  model: Model;
  issues: Issue[];
  dataChanges: number;
  readOnly: boolean;
  session: CanvasSession;
  writes: ModelWrites;
  types: Record<string, ComponentType>;
  onCanvas: () => void;
}) {
  const pending = usePendingRequest();
  const [files, setFiles] = useState<DataFile[] | null>(null);
  const [listProblem, setListProblem] = useState<ApiResult<unknown> | null>(null);
  const [problem, setProblem] = useState<FileProblem | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [column, setColumn] = useState<string | null>(null);
  const [fit, setFit] = useState<FitShown | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);
  // What this window's own import of each file gave: the file picked, so it can be read
  // again another way (issue 260), the first rows, and a workbook's worksheets. It stays
  // only while the listing shows that import (`fileDraft.ts`; review of pull request 534).
  const ownImports = useFileDraftMap<OwnImport>();
  // A file whose read was refused, kept so it can be read again another way (issue 260): a
  // CSV with an encoding or a delimiter chosen, a workbook with one of the worksheets the
  // refusal named; with the choice that was sent. Any other listing of the file clears it
  // (`fileDraft.ts`).
  const offer = useFileDraft<{ picked: File; readAs: ReadAs; sheets: string[] | null }>();
  const unread = offer.draft;
  // The listed file's first "Read as" select (its encoding, or its worksheet), where the
  // focus goes when a read is taken.
  const readAsEncoding = useRef<HTMLSelectElement>(null);
  // The last unit changed, so it can be undone; any other listing of its file (an import,
  // a removal) clears it, so Undo never sends a unit read from an older listing (review of
  // pull request 490; `fileDraft.ts`).
  const undoUnit = useFileDraft<UnitChange>();
  const unitChange = undoUnit.draft?.value ?? null;
  const inputId = useId();
  // Whenever the offer goes while its select has the focus, the focus moves to a control
  // that stays: the listed file's encoding after a read, the import control after a refusal
  // or a failure (WCAG 2.4.3; reviews of pull request 488). The one place it is moved.
  const offerOpen = useRef(false);
  useEffect(() => {
    const was = offerOpen.current;
    offerOpen.current = unread !== null;
    if (!was || unread !== null) return;
    if (document.activeElement !== null && document.activeElement !== document.body) return;
    const target = problem === null ? readAsEncoding.current : null;
    (target ?? document.getElementById(inputId))?.focus();
  }, [unread, problem, inputId]);

  // The listing, read again on every `data` event (issue 266): an import, removal or unit
  // change in another window shows here without a reload. No answer is applied against a state a
  // newer action changed (AGENTS.md "Interface"; review of pull request 496): the listing is
  // asked for only once this window's request is answered, and one that answers after an
  // import, removal or unit change started is set aside and asked for again. `listedAt` is
  // the data event count the listing shown answers; `started` counts this window's actions.
  const started = useRef(0);
  const act = <T,>(request: () => Promise<T>, done: (result: T) => void) => {
    started.current += 1;
    return pending.run(request, done);
  };
  const [listedAt, setListedAt] = useState(-1);
  const [setAside, setSetAside] = useState(0);
  const listing = useRef(false);
  // Set up again under StrictMode, which sets up, cleans up and sets up (review of PR 496).
  const mounted = useMounted();
  // biome-ignore lint/correctness/useExhaustiveDependencies: setAside asks again
  useEffect(() => {
    if (listedAt === dataChanges || pending.busy || listing.current) return;
    const asked = dataChanges;
    const at = started.current;
    listing.current = true;
    void client.listData(pid).then((result) => {
      listing.current = false;
      if (!mounted.current) return;
      if (started.current !== at) {
        setSetAside((count) => count + 1);
        return;
      }
      setListedAt(asked);
      if (result.kind !== "ok") {
        setListProblem(result);
        return;
      }
      setListProblem(null);
      // A listing equal to the one shown is kept as it is: a fit belongs to its listing,
      // and a data event for this window's own import must not drop it (issue 266).
      setFiles((before) => (sameListing(before, result.data) ? before : result.data));
      // A unit's Undo stays while its file is listed as the change left it: another
      // window's import or unit change of the file takes it away (issue 266).
      undoUnit.relisted((name, change) =>
        sameListing(
          [change.entry],
          result.data.filter((item) => item.name === name),
        ),
      );
      // Another window's import of the file (other bytes, or the same imported again) or
      // its removal ends what this window's import gave.
      ownImports.relisted((name, own) =>
        result.data.some(
          (item) =>
            item.name === name && item.sha256 === own.sha256 && item.imported === own.imported,
        ),
      );
    });
  }, [
    client,
    pid,
    dataChanges,
    listedAt,
    pending.busy,
    setAside,
    undoUnit.relisted,
    ownImports.relisted,
  ]);

  const file = files?.find((item) => item.name === selected) ?? files?.[0] ?? null;

  const imported = useCallback(
    (result: ApiResult<ImportedFile>, picked: File, read?: ReadAs) => {
      if (result.kind !== "ok") {
        // A read that sent no choice at all is the units' step of `readAgain`.
        const refused = read === undefined ? "was read without its units" : "was not imported";
        setProblem({ file: picked.name, refused, result });
        // Only a refused read offers to read again, with the choice it sent; a refused
        // unit change is about the units (review of pull request 488).
        if (read !== undefined) {
          if (readsAnotherWay(result, picked)) {
            const sheets = result.kind === "refused" ? (result.sheets ?? null) : null;
            offer.keep(listedName(picked.name), { picked, readAs: read, sheets });
          } else offer.drop();
        }
        return;
      }
      setProblem(null);
      // The file as `GET .../data` lists it: the answer's `preview` and `sheets` are its
      // own, so an equal listing read on the import's data event is kept (review of PR 496).
      const { preview, sheets, ...entry } = result.data;
      offer.listed(entry.name);
      undoUnit.listed(entry.name);
      ownImports.keep(entry.name, {
        picked,
        preview,
        sheets,
        sha256: entry.sha256,
        imported: entry.imported,
      });
      setFiles((before) => {
        const list = before ?? [];
        return list.some((item) => item.name === entry.name)
          ? list.map((item) => (item.name === entry.name ? entry : item))
          : [...list, entry];
      });
      setSelected(entry.name);
      // A data reference to this file is checked again (spec 1 E162).
      session.revalidate();
    },
    [session, offer.keep, offer.listed, offer.drop, undoUnit.listed, ownImports.keep],
  );

  // How far the file being sent has gone (issue 117): a bar while its bytes are sent, then
  // "Reading the file…" until the service answers.
  const [sending, setSending] = useState<Sending | null>(null);
  const progressOf = (picked: File) => {
    setSending({ name: picked.name, sent: 0, total: picked.size });
    return (sent: number, total: number) => setSending({ name: picked.name, sent, total });
  };

  const importPicked = (event: ChangeEvent<HTMLInputElement>) => {
    const picked = event.target.files?.[0];
    event.target.value = "";
    if (picked !== undefined) importFile(picked);
  };

  /** Imports a file, whether it was picked or dropped. */
  const importFile = (picked: File) => {
    const progress = progressOf(picked);
    void act(
      () => client.importData(pid, picked, picked.name, undefined, {}, progress),
      (result) => {
        setSending(null);
        imported(result, picked, {});
      },
    );
  };

  // The whole screen takes a file, by the button's own route (issue 715); not while a request
  // is waited for, when the button is off too.
  const importDropped = (dropped: File[], folders: string[]) => {
    const refusal = dropRefusal(dropped, folders);
    if (refusal !== null) writes.say(refusal);
    else if (dropped[0] !== undefined) importFile(dropped[0]);
  };
  const { over, area, input } = useFileDrop<HTMLDivElement>(pending.busy ? null : importDropped);

  // A unit is changed in the column index alone (issue 261): the file is not imported
  // again, so it need not be picked in this window. The change can be undone.
  const changeUnit = (target: DataFile, name: string, unit: string | null) =>
    void act(
      () => client.changeUnits(pid, target.name, { [name]: unit }),
      (result) => void unitChanged(result, target, name, unit),
    );

  /** Takes the answer of a unit's change; the listing it leaves. `files` is still the one
   * the change was asked against: no other listing is taken while a request is waited for. */
  const unitChanged = (
    result: ApiResult<DataFile>,
    target: DataFile,
    name: string,
    unit: string | null,
  ): DataFile[] | null => {
    if (result.kind !== "ok") {
      setProblem(listedProblem(target.name, `keeps the unit of ${name} it had`, result));
      return files;
    }
    setProblem(null);
    const entry = result.data;
    const listing = (files ?? []).map((item) => (item.name === entry.name ? entry : item));
    setFiles(listing);
    // A new listing of the file: an offer to read it again goes (`fileDraft.ts`).
    offer.listed(entry.name);
    const from = target.columns.find((item) => item.name === name)?.unit ?? null;
    undoUnit.keep(entry.name, { file: entry.name, column: name, from, to: unit, entry });
    // A data reference to this column reads its values with the new unit (spec 1).
    session.revalidate();
    return listing;
  };

  // Reading a file another way imports it again. Its columns may change with it, so it is
  // read without units; when the columns that had units in its listed entry come back as
  // numbers (a byte order mark decides the encoding whatever was chosen), the units are sent
  // again in the same action. Every re-read goes through here: the listed entry is found by
  // the name the service lists, its units are kept only when `picked` is the file that
  // listing was imported from in this window, and each answer is applied, the read's
  // whatever the units' step does (reviews of pull request 488).
  const readAgain = (picked: File, readAs: ReadAs) => {
    const name = listedName(picked.name);
    const before =
      ownImports.get(name)?.picked === picked
        ? files?.find((item) => item.name === name)
        : undefined;
    const progress = progressOf(picked);
    void act(
      async () => {
        const read = await client.importData(pid, picked, picked.name, undefined, readAs, progress);
        const units = read.kind === "ok" && before ? keptUnits(before, read.data) : null;
        const again =
          units === null
            ? null
            : await client.importData(pid, picked, picked.name, units, readAs, progress);
        return { read, again };
      },
      ({ read, again }) => {
        setSending(null);
        imported(read, picked, readAs);
        if (
          read.kind === "ok" &&
          readAs.encoding !== undefined &&
          read.data.encoding !== readAs.encoding
        ) {
          writes.say(
            `${name} starts with a byte order mark, which says how it is encoded; the encoding chosen was not used.`,
          );
        }
        // The units' step: its refusal is shown, and the file stays as read.
        if (again !== null) imported(again, picked);
      },
    );
  };

  const chooseReadAs = (target: DataFile, change: ReadAs) => {
    const picked = ownImports.get(target.name)?.picked;
    if (picked === undefined) {
      setProblem(null);
      writes.say(`To read ${target.name} another way, import it again in this window first.`);
      return;
    }
    readAgain(picked, { ...readAsOf(target), ...change });
  };

  const chooseUnreadAs = (change: ReadAs) => {
    if (unread === null) return;
    const { picked, readAs: sent } = unread.value;
    readAgain(picked, { ...sent, ...change });
  };

  const remove = (name: string) => {
    setRemoving(null);
    void act(
      () => client.deleteData(pid, name),
      (result) => {
        if (result.kind !== "ok") {
          setProblem(listedProblem(name, "was not removed", result));
          return;
        }
        setProblem(null);
        setFiles(result.data);
        offer.listed(name);
        undoUnit.listed(name);
        ownImports.listed(name);
        if (selected === name) setSelected(null);
        session.revalidate();
      },
    );
  };

  /** Shows the answer of a fit asked against `listing`; a later listing does not show it. */
  const fitted = (
    result: ApiResult<FitBody>,
    listing: DataFile[] | null,
    file: string,
    name: string,
  ) => {
    setProblem(result.kind === "ok" ? null : listedProblem(file, `has no fit of ${name}`, result));
    setFit(result.kind === "ok" && listing !== null ? { listing, body: result.data } : null);
  };

  const runFit = (target: DataFile, name: string) =>
    void act(
      () => client.fitData(pid, target.name, name),
      (result) => fitted(result, files, target.name, name),
    );

  /** Changes a column's unit and fits it again, so its fit goes on being shown (issue 694). */
  const refitIn = (target: DataFile, name: string, unit: string) =>
    void act(
      async () => {
        const changed = await client.changeUnits(pid, target.name, { [name]: unit });
        const again = changed.kind === "ok" ? await client.fitData(pid, target.name, name) : null;
        return { changed, again };
      },
      ({ changed, again }) => {
        const listing = unitChanged(changed, target, name, unit);
        if (again !== null) fitted(again, listing, target.name, name);
      },
    );

  const chosen =
    file?.columns.find((item) => item.name === column) ??
    file?.columns.find((item) => item.type === "number" && item.evenly_rising !== true);
  const chosenColumn = chosen?.name ?? null;
  // A fit is shown only with the listing it was computed from, for the column chosen.
  const shownFit =
    fit !== null &&
    fit.listing === files &&
    fit.body.file === file?.name &&
    fit.body.column === chosenColumn
      ? fit.body
      : null;
  const preview = file === null ? undefined : ownImports.get(file.name)?.preview;

  return (
    <div className="screen-body data-screen" {...area}>
      <div className={`drop-cover${over ? " over" : ""}`}>
        <input {...input} />
        {over ? (
          <p className="subheading">
            <UploadSimpleIcon aria-hidden="true" size={20} />
            Drop a CSV, Excel or Parquet file to import it
          </p>
        ) : null}
      </div>
      <nav className="screen-list" aria-labelledby="files-heading" data-region="list">
        <h2 className="heading" id="files-heading">
          Files
        </h2>
        <input
          id={inputId}
          type="file"
          className="file-input"
          accept={`${FILE_TYPES.join(",")},text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`}
          disabled={pending.busy}
          onChange={importPicked}
        />
        <label
          htmlFor={inputId}
          className="primary import-button"
          aria-disabled={pending.busy || undefined}
        >
          <UploadSimpleIcon aria-hidden="true" size={16} />
          Import CSV, Excel or Parquet
        </label>
        {pending.busy ? (
          sending === null ? (
            <p className="hint" role="status">
              Waiting for the service…
            </p>
          ) : (
            <SendingState sending={sending} />
          )
        ) : null}
        <ServiceProblem result={listProblem} />
        {files !== null && files.length === 0 ? (
          <p className="muted">No files imported yet.</p>
        ) : null}
        <ul>
          {(files ?? []).map((item) => (
            <li key={item.name}>
              <button
                type="button"
                className="list-item"
                aria-current={item === file ? "true" : undefined}
                onClick={() => setSelected(item.name)}
              >
                <span className="mono">{item.name}</span>{" "}
                <span className="small">
                  {plural(item.columns.length, "column")} · {plural(item.rows, "row")}
                </span>
              </button>
            </li>
          ))}
        </ul>
        {file !== null ? (
          <button
            type="button"
            className="secondary small-button"
            aria-disabled={pending.busy || undefined}
            onClick={() => {
              if (!pending.busy) setRemoving(file.name);
            }}
          >
            <TrashIcon aria-hidden="true" size={14} />
            Remove {file.name}
          </button>
        ) : null}
      </nav>
      <section className="data-main" aria-labelledby="file-heading">
        <ServiceProblem result={problem?.result ?? null} about={problemWords(problem)} />
        {unread === null ? null : unread.value.sheets !== null ? (
          <SheetChoice
            legend={`Read ${unread.file} from`}
            sheets={unread.value.sheets}
            value={unread.value.readAs.sheet}
            busy={pending.busy}
            onChange={chooseUnreadAs}
          />
        ) : (
          <ReadAsChoice
            legend={`Read ${unread.file} as`}
            value={unread.value.readAs}
            busy={pending.busy}
            onChange={chooseUnreadAs}
          />
        )}
        {file === null ? (
          <p className="muted">Import a file to see its columns and fit a distribution to one.</p>
        ) : (
          <>
            <h2 className="title mono" id="file-heading">
              {file.name}
            </h2>
            <Columns
              file={file}
              chosen={chosenColumn}
              busy={pending.busy}
              onChoose={setColumn}
              onUnit={(name, unit) => changeUnit(file, name, unit)}
            />
            {unitChange !== null && unitChange.file === file.name ? (
              <p className="hint" role="status">
                The unit of <span className="mono">{unitChange.column}</span> is now{" "}
                {unitWordsOr(unitChange.to)}, was {unitWordsOr(unitChange.from)}.{" "}
                <button
                  type="button"
                  className="secondary small-button"
                  aria-disabled={pending.busy || undefined}
                  onClick={() => {
                    if (!pending.busy) changeUnit(file, unitChange.column, unitChange.from);
                  }}
                >
                  Undo
                </button>
              </p>
            ) : null}
            {file.format === "csv" ? (
              <ReadAsChoice
                legend="Read as"
                encodingRef={readAsEncoding}
                value={readAsOf(file)}
                busy={pending.busy}
                onChange={(change) => chooseReadAs(file, change)}
              />
            ) : file.format === "xlsx" ? (
              <ListedSheet
                file={file}
                sheets={ownImports.get(file.name)?.sheets ?? undefined}
                selectRef={readAsEncoding}
                busy={pending.busy}
                onChange={(change) => chooseReadAs(file, change)}
              />
            ) : null}
            <h3 className="heading">Preview (first rows)</h3>
            {preview === undefined ? (
              <p className="muted">
                The first rows are shown after the file is imported in this window.
              </p>
            ) : (
              <section
                className="table-wrap"
                // biome-ignore lint/a11y/noNoninteractiveTabindex: a scrolling region takes the focus, so the keyboard can scroll it (WCAG 2.1.1)
                tabIndex={0}
                aria-label="The file's first rows"
              >
                <table className="data-table">
                  <thead>
                    <tr>
                      {file.columns.map((item) => (
                        <th key={item.name} scope="col" className="mono">
                          {item.name}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {preview.map((row, index) => (
                      // biome-ignore lint/suspicious/noArrayIndexKey: the preview's rows are in file order
                      <tr key={index}>
                        {file.columns.map((item, at) => (
                          <td key={item.name} className="mono">
                            {row[at] === null || row[at] === undefined ? "" : String(row[at])}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
            )}
          </>
        )}
      </section>
      <Pane
        name="data-fit"
        side="right"
        called="the fit pane"
        collapses={false}
        as="section"
        className="fit-panel"
        aria-labelledby="fit-heading"
        title={
          <h2 className="heading" id="fit-heading">
            {chosenColumn === null ? "Fit a distribution" : `Fit a distribution to ${chosenColumn}`}
          </h2>
        }
      >
        <button
          type="button"
          className="secondary"
          aria-disabled={pending.busy || file === null || chosenColumn === null || undefined}
          onClick={() => {
            if (!pending.busy && file !== null && chosenColumn !== null) runFit(file, chosenColumn);
          }}
        >
          Fit a distribution
        </button>
        {file !== null && chosenColumn === null ? (
          <p className="hint">Choose a column of numbers in the table first.</p>
        ) : null}
        {chosen?.evenly_rising === true ? (
          <p className="id-warning">
            <span className="mono">{chosen.name}</span> looks like an id: its whole numbers rise by
            the same step from row to row. A distribution of ids says nothing about the process.
          </p>
        ) : null}
        {shownFit !== null && file !== null ? (
          <FitResult
            key={`${shownFit.file} ${shownFit.column}`}
            fit={shownFit}
            model={model}
            issues={issues}
            readOnly={readOnly}
            writes={writes}
            types={types}
            fitting={pending.busy}
            onUnit={(unit) => refitIn(file, shownFit.column, unit)}
          />
        ) : null}
        <button type="button" className="link" onClick={onCanvas}>
          Go to the canvas
        </button>
      </Pane>
      <Presence>
        {removing !== null ? (
          <RemoveDialog name={removing} onCancel={() => setRemoving(null)} onRemove={remove} />
        ) : null}
      </Presence>
    </div>
  );
}

/** Whether two listings of the project's files are the same, entry by entry. */
export function sameListing(before: DataFile[] | null, after: DataFile[]): boolean {
  return before !== null && JSON.stringify(before) === JSON.stringify(after);
}

/**
 * The name the service lists a picked file under: composed (NFC), as it stores it; a
 * decomposed name from a macOS file picker is the same file (review of pull request 488).
 */
function listedName(name: string): string {
  return name.normalize("NFC");
}

/** Whether a picked file is a CSV, which can be read with an encoding and a delimiter. */
function isCsv(name: string): boolean {
  return name.toLowerCase().endsWith(".csv");
}

/** Whether a picked file is a workbook, which can be read from another worksheet. */
function isWorkbook(name: string): boolean {
  return name.toLowerCase().endsWith(".xlsx");
}

/** The largest data file the service takes (spec 3; `MAX_FILE_BYTES` in `data_files.py`). */
const MAX_FILE_BYTES = 64 * 2 ** 20;

/**
 * Whether the refused import of `picked` can be read again another way: a file of at most
 * `MAX_FILE_BYTES` that is a CSV whose content was refused (E189 at /file), or a workbook
 * whose refusal names its worksheets (E189 at /file for a workbook of more than one, E184
 * at /sheet for a worksheet it lacks; spec 3). A refused name, project, request or size is
 * not about how the bytes are read, so no other choice changes it. The one rule for the
 * offer (reviews of pull request 488).
 */
function readsAnotherWay(result: ApiResult<unknown>, picked: File): boolean {
  if (picked.size > MAX_FILE_BYTES || result.kind !== "refused") return false;
  if (isWorkbook(picked.name)) return (result.sheets?.length ?? 0) > 0;
  return (
    isCsv(picked.name) &&
    result.error.code === "E189" &&
    result.issues.some((item) => item.path === "/file")
  );
}

/**
 * The units of `before` to send again with a re-read that came back as `after`: each unit of
 * a column `after` still has as numbers; `null` when there is none to send.
 */
function keptUnits(before: DataFile, after: DataFile): Record<string, string | null> | null {
  const units: Record<string, string | null> = {};
  for (const column of before.columns) {
    const still = after.columns.find((item) => item.name === column.name);
    if (column.unit !== null && still?.type === "number") units[column.name] = column.unit;
  }
  return Object.keys(units).length === 0 ? null : units;
}

/** How a file was read (encoding and delimiter, or worksheet), as a choice to read it again. */
function readAsOf(file: DataFile): ReadAs {
  return {
    ...(file.encoding === null ? {} : { encoding: file.encoding }),
    ...(file.delimiter === null ? {} : { delimiter: file.delimiter }),
    ...(file.sheet === null ? {} : { sheet: file.sheet }),
  };
}

/**
 * A listed workbook's worksheet (issue 260): a choice of the worksheets its import in this
 * window named, or, for one imported elsewhere, the worksheet read and how to choose another.
 */
function ListedSheet({
  file,
  sheets,
  selectRef,
  busy,
  onChange,
}: {
  file: DataFile;
  sheets: string[] | undefined;
  selectRef: Ref<HTMLSelectElement>;
  busy: boolean;
  onChange: (change: ReadAs) => void;
}) {
  if (sheets !== undefined) {
    return (
      <SheetChoice
        legend="Read from"
        selectRef={selectRef}
        sheets={sheets}
        value={file.sheet ?? undefined}
        busy={busy}
        onChange={onChange}
      />
    );
  }
  return (
    <p className="hint">
      Read from the worksheet <span className="mono">{file.sheet}</span>. To read another, import
      the file again in this window.
    </p>
  );
}

/**
 * Which worksheet of a workbook is read (issue 260), from `sheets`; choosing another reads
 * the file again. A worksheet sent that the workbook lacks shows as no choice.
 */
function SheetChoice({
  legend,
  selectRef,
  sheets,
  value,
  busy,
  onChange,
}: {
  legend: string;
  selectRef?: Ref<HTMLSelectElement>;
  sheets: readonly string[];
  value: string | undefined;
  busy: boolean;
  onChange: (change: ReadAs) => void;
}) {
  const id = useId();
  const known = value !== undefined && sheets.includes(value);
  return (
    <fieldset className="read-as">
      <legend className="heading">{legend}</legend>
      <div className="panel-field">
        <label htmlFor={`${id}-sheet`} className="field-label">
          Worksheet
        </label>
        <select
          ref={selectRef}
          id={`${id}-sheet`}
          value={known ? value : ""}
          {...lock(false, busy)}
          onChange={(event) => {
            if (!busy && event.target.value !== "") onChange({ sheet: event.target.value });
          }}
        >
          {known ? null : <option value="">Choose a worksheet</option>}
          {sheets.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
      </div>
      <p className="hint">
        Reading another worksheet imports the file again; choose its units after.
      </p>
    </fieldset>
  );
}

/**
 * How a CSV is read (issue 260): its encoding and its delimiter, each as the service read
 * it, or "Found by the service" before any is chosen. Choosing one reads the file again.
 * A wrong single-byte encoding gives wrong letters, not an error, so the choice sits beside
 * the preview, where they show.
 */
function ReadAsChoice({
  legend,
  encodingRef,
  value,
  busy,
  onChange,
}: {
  legend: string;
  encodingRef?: Ref<HTMLSelectElement>;
  value: ReadAs;
  busy: boolean;
  onChange: (change: ReadAs) => void;
}) {
  const id = useId();
  const choose = (kind: keyof ReadAs) => (event: ChangeEvent<HTMLSelectElement>) => {
    if (!busy && event.target.value !== "") onChange({ [kind]: event.target.value });
  };
  return (
    <fieldset className="read-as">
      <legend className="heading">{legend}</legend>
      <div className="panel-field">
        <label htmlFor={`${id}-encoding`} className="field-label">
          Encoding
        </label>
        <select
          ref={encodingRef}
          id={`${id}-encoding`}
          value={value.encoding ?? ""}
          {...lock(false, busy)}
          onChange={choose("encoding")}
        >
          {value.encoding === undefined ? <option value="">Found by the service</option> : null}
          {ENCODINGS.map(([code, words]) => (
            <option key={code} value={code}>
              {words}
            </option>
          ))}
        </select>
      </div>
      <div className="panel-field">
        <label htmlFor={`${id}-delimiter`} className="field-label">
          Delimiter
        </label>
        <select
          id={`${id}-delimiter`}
          value={value.delimiter ?? ""}
          {...lock(false, busy)}
          onChange={choose("delimiter")}
        >
          {value.delimiter === undefined ? <option value="">Found by the service</option> : null}
          {DELIMITERS.map(([code, words]) => (
            <option key={code} value={code}>
              {words}
            </option>
          ))}
        </select>
      </div>
      <p className="hint">Reading the file another way imports it again; choose its units after.</p>
    </fieldset>
  );
}

/** A unit in words, or that the column holds plain numbers. */
function unitWordsOr(unit: string | null): string {
  return unit === null ? "no unit (plain numbers)" : unitWords(unit);
}

/** A file being sent: its name and the bytes sent of its size. */
interface Sending {
  name: string;
  sent: number;
  total: number;
}

/**
 * A file being sent (issue 117): a progress bar with the share sent while its bytes go,
 * then, once all are sent, that the service is reading it.
 */
function SendingState({ sending }: { sending: Sending }) {
  if (sending.total > 0 && sending.sent >= sending.total) {
    return (
      <p className="hint" role="status">
        Reading {sending.name}…
      </p>
    );
  }
  const share = sending.total > 0 ? Math.floor((100 * sending.sent) / sending.total) : 0;
  // The status says what is happening once, as "Waiting for the service…" did; the share
  // changes too often to be announced, so it stays out of it (review of PR 543).
  return (
    <div className="sending">
      <progress
        max={sending.total > 0 ? sending.total : 1}
        value={sending.sent}
        aria-label={`Sending ${sending.name}`}
      />
      <span className="hint" role="status">
        Sending {sending.name}
      </span>
      <span className="hint">{share}%</span>
    </div>
  );
}

/** A request about a file that the service did not take: the file, what that means for it
 * when the service refused, and the answer (issue 754). */
interface FileProblem {
  file: string;
  refused: string;
  result: ApiResult<unknown>;
}

/** The problem of a request about a file listed here: one the service no longer finds (E185) was
 * removed elsewhere, so `refused` is not true of it (issue 754). */
function listedProblem(file: string, refused: string, result: ApiResult<unknown>): FileProblem {
  const gone = result.kind === "refused" && result.status === 404 && result.error.code === "E185";
  return { file, refused: gone ? "is no longer imported" : refused, result };
}

/** The file a problem is about, first: it may be another than the one shown below it. With no
 * answer, nothing is said of what became of it. */
function problemWords(problem: FileProblem | null): string | undefined {
  if (problem === null) return undefined;
  const { file, refused, result } = problem;
  return result.kind === "refused"
    ? `${file} ${refused}.`
    : `The service did not answer about ${file}.`;
}

/** What this window's own import of a file gave, and the import it was (its hash and time). */
interface OwnImport {
  picked: File;
  preview: (number | string | null)[][];
  sheets: string[] | null;
  sha256: string;
  imported: string;
}

/** A unit changed in the column index: the file, the column, and the units before and after. */
interface UnitChange {
  file: string;
  column: string;
  from: string | null;
  to: string | null;
  /** The file as the change left it listed. */
  entry: DataFile;
}

function RemoveDialog({
  name,
  onCancel,
  onRemove,
}: {
  name: string;
  onCancel: () => void;
  onRemove: (name: string) => void;
}) {
  const cancel = useRef<HTMLButtonElement>(null);
  return (
    <Dialog
      labelledBy="remove-file-title"
      describedBy="remove-file-text"
      onEscape={onCancel}
      initialFocus={cancel}
    >
      <h2 className="subheading" id="remove-file-title">
        Remove {name}?
      </h2>
      <p id="remove-file-text">
        The file is removed from the project. A block that uses its data then shows an error until
        it uses other data.
      </p>
      <div className="dialog-actions">
        <button ref={cancel} type="button" className="secondary" onClick={onCancel}>
          Cancel
        </button>
        <button type="button" className="danger" onClick={() => onRemove(name)}>
          <TrashIcon aria-hidden="true" size={16} />
          Remove
        </button>
      </div>
    </Dialog>
  );
}

function Columns({
  file,
  chosen,
  busy,
  onChoose,
  onUnit,
}: {
  file: DataFile;
  chosen: string | null;
  busy: boolean;
  onChoose: (name: string) => void;
  onUnit: (name: string, unit: string | null) => void;
}) {
  const group = useId();
  return (
    <>
      <h3 className="heading" id={`${group}-heading`}>
        Columns
      </h3>
      <div className="table-wrap">
        <table className="data-table columns-table" aria-labelledby={`${group}-heading`}>
          <thead>
            <tr>
              <th scope="col">Fit</th>
              <th scope="col">Column</th>
              <th scope="col">Type</th>
              <th scope="col">Unit</th>
            </tr>
          </thead>
          <tbody>
            {file.columns.map((item) => (
              <tr
                key={item.name}
                data-selected={item.name === chosen}
                onClick={(event) => {
                  if (!(event.target instanceof HTMLSelectElement)) onChoose(item.name);
                }}
              >
                <td>
                  <input
                    type="radio"
                    name={group}
                    aria-label={`Fit ${item.name}`}
                    checked={item.name === chosen}
                    onChange={() => onChoose(item.name)}
                  />
                </td>
                <th scope="row" className="mono">
                  {item.name}
                </th>
                <td>
                  {item.type === "number" ? "numbers" : item.type === "text" ? "text" : "empty"}
                </td>
                <td>
                  {item.type === "number" ? (
                    <select
                      aria-label={`Unit of ${item.name}`}
                      value={item.unit ?? ""}
                      {...lock(false, busy)}
                      onChange={(event) =>
                        onUnit(item.name, event.target.value === "" ? null : event.target.value)
                      }
                    >
                      <option value="">No unit (plain numbers)</option>
                      {TIME_UNITS.map((unit) => (
                        <option key={unit} value={unit}>
                          {unitWords(unit)}
                        </option>
                      ))}
                    </select>
                  ) : (
                    "—"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

/** What the fit's pane is given, and "Use for" in it. */
interface FitParts {
  fit: FitBody;
  model: Model;
  issues: Issue[];
  readOnly: boolean;
  writes: ModelWrites;
  types: Record<string, ComponentType>;
  /** Whether a data request is waited for. */
  fitting: boolean;
  /** Changes the column's unit and fits it again. */
  onUnit: (unit: string) => void;
}

function FitResult(parts: FitParts) {
  const { fit } = parts;
  const [chosen, setChosen] = useState(0);
  const [table, setTable] = useState(false);
  const light = useRowLight();
  const candidate = fit.candidates[chosen] ?? fit.candidates[0];
  const distribution = candidate?.distribution ?? null;
  const name = typeof distribution?.dist === "string" ? distribution.dist : "distribution";
  const data = useMemo(() => histogramData(fit, distribution), [fit, distribution]);
  const draw = useMemo(
    () =>
      histogramOption(data, { column: fit.column, unit: fit.unit, curveName: `Fitted ${name}` }),
    [data, fit.column, fit.unit, name],
  );
  const group = useId();
  const unit = fit.unit === null ? "" : ` (${unitWords(fit.unit)})`;
  return (
    <>
      <p className="hint">
        {counted(fit.values)} values
        {fit.unit === null ? ", no unit" : `, in ${unitWords(fit.unit)}`}.
      </p>
      {fit.candidates.length === 0 ? (
        <p className="muted">No distribution fits this column.</p>
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <caption className="visually-hidden">Candidate distributions, best first</caption>
            <thead>
              <tr>
                <th scope="col">Use</th>
                <th scope="col">Distribution</th>
                <th scope="col">Fitted fields</th>
                <th
                  scope="col"
                  title="Kolmogorov–Smirnov statistic: 0 is a perfect fit, 1 the worst"
                >
                  How well it fits <span className="hint">(lower is better)</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {fit.candidates.map((item, index) => {
                const dist = String(item.distribution.dist);
                return (
                  <tr key={dist} data-selected={index === chosen}>
                    <td>
                      <input
                        type="radio"
                        name={group}
                        aria-label={`Choose ${dist}`}
                        checked={index === chosen}
                        onChange={() => setChosen(index)}
                      />
                    </td>
                    <th scope="row" className="mono">
                      {dist}
                    </th>
                    <td title={fieldsText(item.distribution, true)}>
                      {fieldsText(item.distribution)}
                    </td>
                    <td title="Kolmogorov–Smirnov statistic: 0 is a perfect fit">
                      {item.score.toFixed(3)}
                      {index === 0 ? " (best)" : ""}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <h3 className="subheading" id={`${group}-chart`}>
        Your data and the fitted {name}
      </h3>
      <Chart
        draw={draw}
        light={light}
        label={`Histogram of ${fit.column} with the fitted ${name} curve. Show as table gives the numbers.`}
      />
      <p className="chart-caption">
        {data.curve.length > 0
          ? `Bars: your data. Line: the fitted ${name}. A good fit follows the bars.`
          : "Bars: your data. This distribution has no curve to draw."}
      </p>
      <button
        type="button"
        className="link"
        aria-expanded={table}
        onClick={() => setTable((open) => !open)}
      >
        {table ? "Hide the table" : "Show as table"}
      </button>
      {table ? (
        <div className="table-wrap">
          <table className="data-table">
            <caption className="visually-hidden">
              The histogram of {fit.column} and the fitted {name}
            </caption>
            <thead>
              <tr>
                <th scope="col">From{unit}</th>
                <th scope="col">To{unit}</th>
                <th scope="col">Values</th>
                <th scope="col">Fitted {name} (at the middle)</th>
              </tr>
            </thead>
            <tbody {...light.body}>
              {data.bins.map((bin, index) => (
                // biome-ignore lint/suspicious/noArrayIndexKey: bins are in order
                <tr key={index} data-row={index}>
                  <td>{rounded(bin.from)}</td>
                  <td>{rounded(bin.to)}</td>
                  <td>{counted(bin.count)}</td>
                  <td>{bin.fitted === null ? "—" : bin.fitted.toFixed(1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      <UseFor {...parts} distribution={distribution} name={name} />
    </>
  );
}

/** Why the settings that take a time are not offered, and the unit that offers them (issue 694). */
function UnitOffer({
  column,
  busy,
  onUnit,
}: {
  column: string;
  busy: boolean;
  onUnit: (unit: string) => void;
}) {
  const id = useId();
  return (
    <div className="panel-field">
      <p>
        <span className="mono">{column}</span> has no unit, so the model's settings that take a time
        are not listed. Say what its numbers are in to use it for one.
      </p>
      <label htmlFor={id} className="field-label">
        What {column} is in
      </label>
      <select
        id={id}
        value=""
        {...lock(false, busy)}
        onChange={(event) => {
          if (!busy) onUnit(event.target.value);
        }}
      >
        <option value="" disabled>
          Choose a unit
        </option>
        {TIME_UNITS.map((unit) => (
          <option key={unit} value={unit}>
            {unitWords(unit)}
          </option>
        ))}
      </select>
    </div>
  );
}

/** What "Use it" set, and the words that say so. */
interface Applied {
  id: string;
  path: string[];
  value: unknown;
  text: string;
}

type Answer = "yes" | "no" | "unsure" | null;

function UseFor({
  fit,
  distribution,
  name,
  model,
  issues,
  readOnly,
  writes,
  types,
  fitting,
  onUnit,
}: FitParts & {
  distribution: Record<string, unknown> | null;
  name: string;
}) {
  const busy = useBusy();
  const all = targetsOf(model, types);
  const targets = all.filter((item) => columnFits(item, fit.unit));
  const picker = useRef<HTMLSelectElement>(null);
  // The offer of a unit goes once one is chosen: the focus moves to what it opened.
  const offered = useRef(false);
  const offers = fit.unit === null && targets.length < all.length;
  useEffect(() => {
    if (offered.current && !offers) picker.current?.focus();
    offered.current = offers;
  }, [offers]);
  // Drafts of this action: they go whenever the model shown changes (rule 3).
  const [targetKey, setTargetKey] = useDraft<string>("");
  const [choice, setChoice] = useDraft<"fitted" | "data">("fitted");
  const [answer, setAnswer] = useDraft<Answer>(null);
  const [applied, setApplied] = useState<Applied | null>(null);
  const target = targets.find((item) => item.key === targetKey) ?? null;
  const ids = useId();
  const value = usedValue(choice, fit, distribution);
  const waiting = target?.work === true;
  const needsAnswer = waiting && answer === null;
  const reason =
    target === null
      ? "Choose a block setting first."
      : value === null
        ? "Choose a distribution first."
        : needsAnswer
          ? "Answer the question about waiting first."
          : null;

  const apply = () => {
    if (reason !== null || target === null || value === null) return;
    const { id, setting, path } = target;
    void writes
      .edit(`use ${fit.column} for ${setting} of ${id}`, (current) => {
        const component = components(current).find((item) => item.id === id);
        return component === undefined ? null : [settingEdit(component, path, value)];
      })
      .then((result) => {
        if (result?.kind !== "ok") return;
        setApplied({
          id,
          path,
          value,
          text: usedText(target, choice === "data" ? { column: fit.column } : fieldsTextOf(value)),
        });
      });
  };
  // Said where Use it was pressed (issue 797), until another setting is chosen, and only
  // while the model holds what was set: Undo, or another change of the setting, takes it away.
  const holder = components(model).find((item) => item.id === applied?.id);
  const done =
    applied !== null &&
    target === null &&
    sameValue(valueAt(holder?.params, applied.path), applied.value)
      ? applied.text
      : null;

  const shownIssues =
    applied === null
      ? []
      : issues.filter(
          (issue) =>
            issueComponent(issue, model) === applied.id &&
            (issueSetting(issue) ?? "").startsWith(`/${applied.path.join("/")}`),
        );

  return (
    <section className="use-for" aria-labelledby={`${ids}-heading`}>
      <h3 className="heading" id={`${ids}-heading`}>
        Use for
      </h3>
      {offers ? (
        <UnitOffer column={fit.column} busy={fitting} onUnit={onUnit} />
      ) : targets.length === 0 ? (
        <p className="muted">
          The model has no block that takes a distribution. Add one on the canvas.
        </p>
      ) : null}
      <div className="panel-field">
        <label htmlFor={`${ids}-target`} className="field-label">
          Block setting
        </label>
        <select
          ref={picker}
          id={`${ids}-target`}
          className="mono"
          value={target?.key ?? ""}
          {...lock(readOnly, busy)}
          onChange={(event) => {
            setTargetKey(event.target.value);
            setAnswer(null);
          }}
        >
          <option value="" disabled>
            Choose a block setting
          </option>
          {targets.map((item) => (
            <option key={item.key} value={item.key}>
              {item.id} · {item.setting}
              {item.work ? " (a service or process time)" : ""}
            </option>
          ))}
        </select>
      </div>
      <fieldset className="stack">
        <legend className="visually-hidden">What to use</legend>
        <label>
          <input
            type="radio"
            name={`${ids}-choice`}
            checked={choice === "fitted"}
            {...lock(readOnly, busy)}
            onChange={() => setChoice("fitted")}
          />
          Use the fitted distribution ({name}
          {distribution ? `, ${fieldsText(distribution)}` : ""})
        </label>
        <label>
          <input
            type="radio"
            name={`${ids}-choice`}
            checked={choice === "data"}
            {...lock(readOnly, busy)}
            onChange={() => setChoice("data")}
          />
          Use the data as it is (empirical, from this column)
        </label>
      </fieldset>
      {waiting ? (
        <fieldset className="waiting-question">
          <legend>{WAITING_QUESTION}</legend>
          <div className="choices-inline">
            {(
              [
                ["yes", "Yes"],
                ["no", "No"],
                ["unsure", "Not sure"],
              ] as const
            ).map(([option, label]) => (
              <label key={option}>
                <input
                  type="radio"
                  name={`${ids}-waiting`}
                  checked={answer === option}
                  {...lock(readOnly, busy)}
                  onChange={() => setAnswer(option)}
                />
                {label}
              </label>
            ))}
          </div>
          {answer === "yes" || answer === "unsure" ? (
            <p className="warning-text" role="alert">
              {WAITING_WARNING}
            </p>
          ) : null}
        </fieldset>
      ) : null}
      <div className="button-row">
        <button
          type="button"
          className="primary"
          {...lock(readOnly, busy || reason !== null)}
          aria-describedby={
            done !== null ? `${ids}-done` : reason !== null ? `${ids}-reason` : undefined
          }
          onClick={apply}
        >
          {waiting && (answer === "yes" || answer === "unsure") ? "Use it anyway" : "Use it"}
        </button>
        {reason !== null && done === null ? (
          <span className="hint" id={`${ids}-reason`}>
            {reason}
          </span>
        ) : null}
        {target !== null ? (
          <button
            type="button"
            className="link"
            onClick={() => {
              setTargetKey("");
              setAnswer(null);
            }}
          >
            Cancel
          </button>
        ) : null}
      </div>
      <p id={`${ids}-done`} className="used" role="status">
        {done === null ? null : (
          <>
            <CheckCircleIcon aria-hidden="true" weight="fill" size={16} />
            <span>{done}</span>
          </>
        )}
      </p>
      <FieldIssues issues={shownIssues} />
    </section>
  );
}

/** A distribution in words, its numbers rounded as the form shows them. */
function fieldsTextOf(value: Record<string, unknown>): string {
  const fields = fieldsText(value);
  return fields === "" ? String(value.dist) : `${String(value.dist)}, ${fields}`;
}
