/**
 * "New empty project" asks a name and Process or Plan (owner design review, "API additions
 * and the open gap"; spec 3 `POST /v1/projects` with `domain`). The service checks the
 * name; its issues are shown as they come. While Create is pending the dialog sends nothing
 * more and cannot be dismissed, and once it is gone it reports nothing (review of PR #44).
 */
import { type FormEvent, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { Project } from "../api/types";
import type { ProjectApi, RunProjects } from "../app/projectActions";
import { useSchema } from "../canvas/ModelFrame";
import { offeredDomains } from "../canvas/notations/registry";
import { Dialog } from "../components/Dialog";
import { ServiceProblem } from "../components/ServiceProblem";
import { useMounted } from "../components/useMounted";
import { usePendingRequest } from "../components/usePendingRequest";

export function NewProjectDialog({
  client,
  projects,
  onCreated,
  onCancel,
}: {
  client: ApiClient;
  /** App's queue of project actions (review of pull request 201). */
  projects: RunProjects;
  /** Opens the project, inside the same action. */
  onCreated: (api: ProjectApi, project: Project) => Promise<void>;
  onCancel: () => void;
}) {
  const [name, setName] = useState("");
  // The domains of installed extensions come with the schema; the others are there at once.
  const schema = useSchema(client);
  const unread = schema !== null && schema.kind !== "ok";
  const offered = offeredDomains();
  const [domain, setDomain] = useState(offered[0]?.domain);
  const { busy, run } = usePendingRequest();
  const mounted = useMounted();
  const [refused, setRefused] = useState<ApiResult<Project> | null>(null);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run(
      () =>
        projects(async (api) => {
          const result = await api.create({ name, domain });
          // A dialog closed meanwhile opens nothing.
          if (result.kind === "ok" && mounted.current) await onCreated(api, result.data);
          return result;
        }),
      (result) => {
        if (result.kind !== "ok") setRefused(result);
      },
    );
  };

  return (
    <Dialog labelledBy="new-project-heading" onEscape={busy ? undefined : onCancel}>
      <form onSubmit={submit}>
        <h1 id="new-project-heading" className="heading">
          New empty project
        </h1>
        <label className="field">
          <span>Name</span>
          <input value={name} onChange={(event) => setName(event.target.value)} />
        </label>
        <fieldset className="choices">
          <legend>What will you model?</legend>
          {offered.map((choice) => (
            <label key={choice.domain} className="choice">
              <input
                type="radio"
                name="domain"
                value={choice.domain}
                checked={domain === choice.domain}
                onChange={() => setDomain(choice.domain)}
              />
              <span>
                <strong>{choice.label}</strong>
                <span className="hint">{choice.hint}</span>
              </span>
            </label>
          ))}
        </fieldset>
        {unread ? (
          <p className="hint" role="status">
            The kinds of model that extensions add could not be read, so they are not listed.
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
            Create
          </button>
        </div>
      </form>
    </Dialog>
  );
}
