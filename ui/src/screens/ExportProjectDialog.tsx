/**
 * "Export project" (issue 825; spec 3 `GET /v1/projects/{pid}/export`): says what the zip holds
 * before it is made, and lets the imported data and the past runs be left out, since either may
 * be about people. Opened from Home, for any project, and from Results.
 */
import { type FormEvent, useEffect, useRef, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import { type DataFile, FINAL_STATES, type Project, type Run } from "../api/types";
import { plural } from "../components/counts";
import { Dialog } from "../components/Dialog";
import { ServiceProblem } from "../components/ServiceProblem";
import { usePendingRequest } from "../components/usePendingRequest";
import { fileName, saveFile } from "../results/save";

const hasEnded = ({ state }: Run) => FINAL_STATES.includes(state);

/** The files named in the dialog; more are counted. */
const NAMED = 3;

function filesText(files: readonly DataFile[]): string {
  const named = files.slice(0, NAMED).map(({ name }) => name);
  const more = files.length - named.length;
  return more > 0 ? `${named.join(", ")} and ${plural(more, "more", "more")}` : named.join(", ");
}

export function ExportProjectDialog({
  client,
  project,
  onClose,
}: {
  client: ApiClient;
  project: Project;
  onClose: () => void;
}) {
  // `undefined` until the service has answered, `null` when it could not say.
  const [files, setFiles] = useState<readonly DataFile[] | null>();
  const [runs, setRuns] = useState<number | null>();
  const [withData, setWithData] = useState(true);
  const [withRuns, setWithRuns] = useState(true);
  const [problem, setProblem] = useState<ApiResult<unknown> | null>(null);
  const { busy, run } = usePendingRequest();
  /** Has the focus first: a box may be missing, and comes once the service has answered. */
  const make = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    let open = true;
    void client.listData(project.id).then((listed) => {
      if (open) setFiles(listed.kind === "ok" ? listed.data : null);
    });
    void client.listRuns(project.id).then((listed) => {
      const ended = listed.kind !== "ok" ? null : listed.data.filter(hasEnded).length;
      if (open) setRuns(ended);
    });
    return () => {
      open = false;
    };
  }, [client, project.id]);

  const isRead = files !== undefined && runs !== undefined;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!isRead) return;
    setProblem(null);
    void run(
      () => client.exportProject(project.id, { data: withData, runs: withRuns }),
      (result) => {
        if (result.kind !== "ok") {
          setProblem(result);
          return;
        }
        saveFile(result.data.blob, `${fileName(project)}.zip`);
        onClose();
      },
    );
  };

  const hasData = isRead && (files === null || files.length > 0);
  const hasRuns = isRead && (runs === null || runs > 0);
  return (
    <Dialog
      labelledBy="export-project-heading"
      initialFocus={make}
      onEscape={busy ? undefined : onClose}
    >
      <form onSubmit={submit}>
        <h1 id="export-project-heading" className="heading">
          Export project
        </h1>
        <p>
          The zip of <strong>{project.name ?? "this project"}</strong> holds the model
          {hasData || hasRuns ? " and what is ticked here" : ""}. Anyone you give it to can read all
          of it.
        </p>
        <div className="choices">
          {hasData ? (
            <label className="choice">
              <input
                type="checkbox"
                checked={withData}
                onChange={(event) => setWithData(event.target.checked)}
              />
              <span>
                <strong>Imported data</strong>
                <span className="hint">{files === null ? "" : filesText(files)}</span>
              </span>
            </label>
          ) : null}
          {hasRuns ? (
            <label className="choice">
              <input
                type="checkbox"
                checked={withRuns}
                onChange={(event) => setWithRuns(event.target.checked)}
              />
              <span>
                <strong>Past runs</strong>
                <span className="hint">
                  {runs === null ? "" : `${plural(runs, "run")}, with the results`}
                </span>
              </span>
            </label>
          ) : null}
        </div>
        {hasData && !withData ? (
          <p className="hint" role="status">
            {hasRuns && withRuns
              ? "Each past run still holds the columns of the data that it used. Leave the runs out too to send no data."
              : "A model that uses the data runs again once its files are imported again."}
          </p>
        ) : null}
        <ServiceProblem result={problem} />
        <div className="dialog-actions">
          <button
            type="button"
            className="secondary"
            onClick={busy ? undefined : onClose}
            aria-disabled={busy ? "true" : undefined}
          >
            Cancel
          </button>
          <button
            type="submit"
            className="primary"
            ref={make}
            aria-disabled={busy || !isRead ? "true" : undefined}
          >
            Export
          </button>
        </div>
      </form>
    </Dialog>
  );
}
