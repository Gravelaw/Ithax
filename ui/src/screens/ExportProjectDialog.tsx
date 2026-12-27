/**
 * "Export project" (issue 825; spec 3 `GET /v1/projects/{pid}/export`): says what the zip holds
 * before it is made, as the service finds it in the project's folder, and lets the data and the
 * past runs be left out, since either may be about people. What else is there is named. Opened from Home, for any project, and from Results.
 */
import { type FormEvent, useEffect, useRef, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { ExportContents, NamedFiles, Project } from "../api/types";
import { plural } from "../components/counts";
import { Dialog } from "../components/Dialog";
import { ServiceProblem } from "../components/ServiceProblem";
import { usePendingRequest } from "../components/usePendingRequest";
import { fileName, saveFile } from "../results/save";

/** The files named in the dialog; more are counted. */
const NAMED = 3;

function filesText({ count, names }: NamedFiles): string {
  const named = names.slice(0, NAMED);
  const more = count - named.length;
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
  const [contents, setContents] = useState<ExportContents | null>();
  const [withData, setWithData] = useState(true);
  const [withRuns, setWithRuns] = useState(true);
  const [problem, setProblem] = useState<ApiResult<unknown> | null>(null);
  const { busy, run } = usePendingRequest();
  /** Has the focus first: a box may be missing, and comes once the service has answered. */
  const make = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    let open = true;
    void client.exportContents(project.id).then((read) => {
      if (open) setContents(read.kind === "ok" ? read.data : null);
    });
    return () => {
      open = false;
    };
  }, [client, project.id]);

  const isRead = contents !== undefined;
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

  const hasData = isRead && (contents === null || contents.data.count > 0);
  const hasRuns = isRead && (contents === null || contents.runs > 0);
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
                <strong>Data files</strong>
                <span className="hint">{contents ? filesText(contents.data) : ""}</span>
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
                  {contents ? `${plural(contents.runs, "run")}, with the results` : ""}
                </span>
              </span>
            </label>
          ) : null}
        </div>
        {contents === null ? (
          <p className="hint">
            The service could not list what is in the project's folder. Whatever else is in it is
            sent too.
          </p>
        ) : null}
        {contents && contents.other.count > 0 ? (
          <p>
            The project's folder holds other files too, which are sent as well:{" "}
            {filesText(contents.other)}.
          </p>
        ) : null}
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
