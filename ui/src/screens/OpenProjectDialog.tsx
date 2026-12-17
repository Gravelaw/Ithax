/**
 * "Open a project folder" (`docs/design/flows.md` "Shared start" step 4; spec 3
 * `POST /v1/projects/open`). The folder is typed as a full path, or, in the desktop shell,
 * chosen with its native folder picker ("Choose folder…", #271). The service checks the
 * path; its issues are shown.
 * While Open is pending the dialog sends nothing more and cannot be dismissed, and once it
 * is gone it reports nothing (review of PR #44).
 */
import { type FormEvent, useState } from "react";
import type { ApiResult } from "../api/client";
import type { Project } from "../api/types";
import { type PickFolder, shellPicker } from "../app/folderPicker";
import type { ProjectApi, RunProjects } from "../app/projectActions";
import { Dialog } from "../components/Dialog";
import { ServiceProblem } from "../components/ServiceProblem";
import { useMounted } from "../components/useMounted";
import { usePendingRequest } from "../components/usePendingRequest";

export function OpenProjectDialog({
  projects,
  onOpened,
  onCancel,
  pickFolder = shellPicker(),
}: {
  /** App's queue of project actions (review of pull request 201). */
  projects: RunProjects;
  /** Opens the project, inside the same action. */
  onOpened: (api: ProjectApi, project: Project) => Promise<void>;
  onCancel: () => void;
  /** The shell's folder picker; `null` in a browser, where the folder is typed. */
  pickFolder?: PickFolder | null;
}) {
  const [path, setPath] = useState("");
  const [pickProblem, setPickProblem] = useState(false);
  const pick = async () => {
    if (pickFolder === null || busy) return;
    setPickProblem(false);
    const chosen = await pickFolder().catch(() => {
      if (mounted.current) setPickProblem(true);
      return null;
    });
    if (chosen !== null && mounted.current) setPath(chosen);
  };
  const { busy, run } = usePendingRequest();
  const mounted = useMounted();
  const [refused, setRefused] = useState<ApiResult<Project> | null>(null);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run(
      () =>
        projects(async (api) => {
          const result = await api.openFolder(path);
          // A dialog closed meanwhile opens nothing.
          if (result.kind === "ok" && mounted.current) await onOpened(api, result.data);
          return result;
        }),
      (result) => {
        if (result.kind !== "ok") setRefused(result);
      },
    );
  };

  return (
    <Dialog labelledBy="open-project-heading" onEscape={busy ? undefined : onCancel}>
      <form onSubmit={submit}>
        <h1 id="open-project-heading" className="heading">
          Open a project folder
        </h1>
        <label className="field">
          <span>Folder</span>
          <input
            className="mono"
            value={path}
            onChange={(event) => setPath(event.target.value)}
            aria-describedby="open-project-hint"
          />
        </label>
        {pickFolder === null ? null : (
          <button
            type="button"
            className="secondary"
            aria-disabled={busy ? "true" : undefined}
            onClick={() => void pick()}
          >
            Choose folder…
          </button>
        )}
        <p id="open-project-hint" className="hint">
          The full path of a folder that holds a project.json.
        </p>
        {pickProblem ? (
          <p className="hint" role="status">
            The folder picker could not open. Type the folder's path instead.
          </p>
        ) : null}
        <ServiceProblem result={refused} />
        <div className="dialog-actions">
          <button
            type="button"
            className="secondary"
            onClick={busy ? undefined : onCancel}
            aria-disabled={busy ? "true" : undefined}
          >
            Cancel
          </button>
          <button type="submit" className="primary" aria-disabled={busy ? "true" : undefined}>
            Open
          </button>
        </div>
      </form>
    </Dialog>
  );
}
