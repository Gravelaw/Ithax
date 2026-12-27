/**
 * "Open a project" (`docs/design/flows.md` "Shared start" step 4; spec 3
 * `POST /v1/projects/import` and `POST /v1/projects/open`): the zip that "Export project" made,
 * or a project's folder, typed as a full path (the desktop shell's folder picker comes with the
 * shell, M11). The service checks what is chosen; its issues are shown. A copy of a project in
 * the list is asked about, and opened as a project of its own or in the place of the other
 * (issue 825).
 *
 * While Open is pending the dialog sends nothing more and cannot be dismissed, and once it
 * is gone it reports nothing (review of PR #44).
 */
import { type FormEvent, useState } from "react";
import type { ApiResult } from "../api/client";
import type { CopyWay, Project } from "../api/types";
import type { ProjectApi, RunProjects } from "../app/projectActions";
import { Dialog } from "../components/Dialog";
import { ServiceProblem } from "../components/ServiceProblem";
import { useMounted } from "../components/useMounted";
import { usePendingRequest } from "../components/usePendingRequest";

/** Whether the service refused because the project is a copy of one in the list. */
function isCopy(result: ApiResult<Project>): boolean {
  return result.kind === "refused" && result.issues.some((issue) => issue.path === "/as");
}

const COPY = "This is a copy of a project in your list.";
const WAYS: readonly { way: CopyWay; label: string; hint: string }[] = [
  {
    way: "copy",
    label: "Open it as a separate copy",
    hint: "Both stay in the list, and a change to one leaves the other as it is.",
  },
  {
    way: "replace",
    label: "Put it in the place of the one in the list",
    hint: "The other leaves the list. Its folder is kept, with everything in it.",
  },
];

export function OpenProjectDialog({
  projects,
  onOpened,
  onCancel,
}: {
  /** App's queue of project actions (review of pull request 201). */
  projects: RunProjects;
  /** Opens the project, inside the same action. */
  onOpened: (api: ProjectApi, project: Project) => Promise<void>;
  onCancel: () => void;
}) {
  const [path, setPath] = useState("");
  const [zip, setZip] = useState<File | null>(null);
  /** What a copy is opened as; `null` until the service says that it is one. */
  const [way, setWay] = useState<CopyWay | null>(null);
  const { busy, run } = usePendingRequest();
  const mounted = useMounted();
  const [refused, setRefused] = useState<ApiResult<Project> | null>(null);

  /** Another file or folder is another question. */
  const choose = (file: File | null, folder: string) => {
    setZip(file);
    setPath(folder);
    setWay(null);
    setRefused(null);
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run(
      () =>
        projects(async (api) => {
          const as = way ?? undefined;
          const result = await (zip === null ? api.openFolder(path, as) : api.openZip(zip, as));
          // A dialog closed meanwhile opens nothing.
          if (result.kind === "ok" && mounted.current) await onOpened(api, result.data);
          return result;
        }),
      (result) => {
        if (result.kind === "ok") return;
        const asked = way === null && isCopy(result);
        setWay(asked ? "copy" : way);
        setRefused(asked ? null : result);
      },
    );
  };

  return (
    <Dialog labelledBy="open-project-heading" onEscape={busy ? undefined : onCancel}>
      <form onSubmit={submit}>
        <h1 id="open-project-heading" className="heading">
          Open a project
        </h1>
        <label className="field">
          <span>Project zip</span>
          <input
            type="file"
            accept=".zip,application/zip"
            disabled={busy}
            // Choosing none in the browser's window keeps the one that was chosen.
            onChange={(event) => choose(event.target.files?.[0] ?? zip, "")}
            aria-describedby="open-zip-hint"
          />
        </label>
        <p id="open-zip-hint" className="hint">
          The file that "Export project" made.
        </p>
        <label className="field">
          <span>Or its folder</span>
          <input
            className="mono"
            value={path}
            readOnly={busy}
            onChange={(event) => choose(null, event.target.value)}
            aria-describedby="open-project-hint"
          />
        </label>
        <p id="open-project-hint" className="hint">
          The full path of a folder that holds a project.json.
        </p>
        <p role="status" className="visually-hidden">
          {way !== null ? COPY : ""}
        </p>
        {way !== null ? (
          <fieldset className="choices">
            <legend>{COPY} How should it open?</legend>
            {WAYS.map((choice) => (
              <label key={choice.way} className="choice">
                <input
                  type="radio"
                  name="way"
                  checked={way === choice.way}
                  onChange={() => setWay(choice.way)}
                />
                <span>
                  <strong>{choice.label}</strong>
                  <span className="hint">{choice.hint}</span>
                </span>
              </label>
            ))}
          </fieldset>
        ) : null}
        {busy ? (
          <p className="hint" role="status">
            Opening the project…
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
