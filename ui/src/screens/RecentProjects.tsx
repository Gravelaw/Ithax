/**
 * Home's recent projects (#97, Reviewer B finding 10): newest used first, by the later of
 * when it was last opened and when its model was last edited (issue 265; a project with neither
 * after the ones with one, newest registered first among them), each with when it was last
 * edited and opened, or made, a rename in place, and "Remove from the list", which keeps the
 * project's folder (`POST /v1/projects/{pid}/remove`; "Open a project" lists it
 * again), and an export of its zip (issue 825). Opening one notes the time (`PATCH /v1/projects/{pid}` `{opened: true}`).
 */
import { DownloadSimpleIcon, PencilSimpleIcon, XIcon } from "@phosphor-icons/react";
import { useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { Project } from "../api/types";
import type { ProjectActions } from "../app/projectActions";
import { Presence } from "../components/Presence";
import { ServiceProblem } from "../components/ServiceProblem";
import { dateText, whenText } from "../results/display";
import { ExportProjectDialog } from "./ExportProjectDialog";

export const REMOVED_KEEPS_FILES =
  "Taken off the list. Its folder and files are kept: open the folder to list it again.";

/** When a project was last used: the later of opened and edited, both ISO 8601 UTC. */
function lastUsed(project: Project): string {
  const opened = project.opened ?? "";
  const edited = project.edited ?? "";
  // biome-ignore lint/complexity/useMathMinMax: these are ISO date strings; Math.max gives NaN.
  return opened > edited ? opened : edited;
}

/** Newest used first, then those never opened or edited, newest registered first. */
export function recentOrder(projects: readonly Project[]): Project[] {
  const registered = [...projects].reverse();
  return registered
    .map((project, index) => ({ project, index }))
    .sort((a, b) => {
      const left = lastUsed(a.project);
      const right = lastUsed(b.project);
      if (left !== right) return left < right ? 1 : -1;
      return a.index - b.index;
    })
    .map(({ project }) => project);
}

/** What is wrong with a project's folder (issue 1028); the others stay usable. */
const PROBLEMS: Record<NonNullable<Project["problem"]>, string> = {
  silent: "Not available: its folder does not answer. Connect its drive again, then reload.",
  missing: "Not available: its folder is not there. It was moved, renamed or removed.",
  damaged: "Not available: its project file is damaged, or another project's.",
  read_only: "Can be read but not changed: its folder is read-only.",
  newer: "Not available: a newer version of Ithax saved it. Update Ithax to open it.",
};

function when(project: Project): string {
  if (project.problem !== null) return PROBLEMS[project.problem];
  if (!project.available) return "Not available";
  const used = [
    ...(project.edited ? [`Edited ${whenText(project.edited)}`] : []),
    ...(project.opened ? [`last opened ${whenText(project.opened)}`] : []),
  ].join(" · ");
  if (used !== "") return used.charAt(0).toUpperCase() + used.slice(1);
  if (project.created === null) return "";
  const date = dateText(project.created);
  return date === project.created ? "" : `Created ${date}`;
}

export function RecentProjects({
  client,
  projects,
  actions,
  onChanged,
}: {
  client: ApiClient;
  projects: readonly Project[];
  /** The application's, which also updates the open project (review of pull request 201). */
  actions: ProjectActions;
  /** Reads the list again after a rename or a removal. */
  onChanged: () => void;
}) {
  const [renaming, setRenaming] = useState<string | null>(null);
  const [problem, setProblem] = useState<ApiResult<unknown> | null>(null);
  const [removed, setRemoved] = useState(false);
  const [exporting, setExporting] = useState<Project | null>(null);

  const rename = async (project: Project, name: string) => {
    setRenaming(null);
    if (name.trim() === "" || name.trim() === project.name) return;
    const answer = await actions.run((api) => actions.rename(api, project, name.trim()));
    setProblem(answer.kind === "ok" ? null : answer);
    onChanged();
  };

  const remove = async (project: Project) => {
    const answer = await actions.run((api) => actions.remove(api, project));
    setProblem(answer.kind === "ok" ? null : answer);
    setRemoved(answer.kind === "ok");
    onChanged();
  };

  return (
    <>
      <ul className="projects">
        {recentOrder(projects).map((project) => {
          const name = project.name ?? project.path;
          return (
            <li key={project.id} className="project-row">
              {renaming === project.id ? (
                <input
                  className="project-rename"
                  aria-label={`New name for ${name}`}
                  defaultValue={project.name ?? ""}
                  // biome-ignore lint/a11y/noAutofocus: the field the Rename button opens
                  autoFocus
                  onKeyDown={(event) => {
                    if (event.key === "Enter") void rename(project, event.currentTarget.value);
                    if (event.key === "Escape") setRenaming(null);
                  }}
                  onBlur={(event) => void rename(project, event.target.value)}
                />
              ) : (
                <button
                  type="button"
                  className="project"
                  aria-disabled={!project.available || actions.busy || undefined}
                  onClick={() => {
                    if (project.available && !actions.busy)
                      void actions.run((api) => actions.open(api, project));
                  }}
                >
                  <span className="subheading">{name}</span>
                  <span className="muted small">{when(project)}</span>
                  <span className="mono small muted">{project.path}</span>
                </button>
              )}
              <span className="project-actions">
                {project.available ? (
                  <button
                    type="button"
                    className="icon-button"
                    aria-label={`Rename ${name}`}
                    title="Rename"
                    aria-disabled={actions.busy || undefined}
                    onClick={() => {
                      if (!actions.busy) setRenaming(project.id);
                    }}
                  >
                    <PencilSimpleIcon aria-hidden="true" size={16} />
                  </button>
                ) : null}
                {project.available ? (
                  <button
                    type="button"
                    className="icon-button"
                    aria-label={`Export ${name}`}
                    title="Export as a zip file"
                    onClick={() => setExporting(project)}
                  >
                    <DownloadSimpleIcon aria-hidden="true" size={16} />
                  </button>
                ) : null}
                <button
                  type="button"
                  className="icon-button"
                  aria-label={`Remove ${name} from the list`}
                  title="Remove from the list (the files are kept)"
                  aria-disabled={actions.busy || undefined}
                  onClick={() => {
                    // Not while another project action is pending (review of pull request 201).
                    if (!actions.busy) void remove(project);
                  }}
                >
                  <XIcon aria-hidden="true" size={16} />
                </button>
              </span>
            </li>
          );
        })}
      </ul>
      {removed ? (
        <p className="muted small" role="status">
          {REMOVED_KEEPS_FILES}
        </p>
      ) : null}
      <ServiceProblem result={problem} />
      <Presence>
        {exporting !== null ? (
          <ExportProjectDialog
            client={client}
            project={exporting}
            onClose={() => setExporting(null)}
          />
        ) : null}
      </Presence>
    </>
  );
}
