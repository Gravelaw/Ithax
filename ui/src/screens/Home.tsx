/**
 * Home (spec 3 "Screens" 1; `docs/design/flows.md` "Shared start" step 4;
 * `docs/design/wireframes/02-home.svg` and `02c-new-project.svg`): the Learn and Build
 * entries, the template gallery (`GET /v1/templates`, served since AKS-122), recent projects
 * (`GET /v1/projects`), "New empty project" and "Open a project".
 *
 * Readings (AKS-119, `docs/DECISIONS.md`): recent projects are listed newest registered
 * first, since the service keeps no last-edited time; Learn moves to the gallery, ordered
 * students first. Since AKS-124 each card starts its lesson ("Start the lesson": the
 * template with `GET /v1/templates/{tid}`, then `POST /v1/projects` with `template`), and
 * Build opens the Build form, unavailable with its reason when none of its templates is
 * served (spec 3 "Screens", spec 4 "Learn and Build modes"). The gallery lists only the
 * templates whose model the interface can open (`isDrawn`, issue 537): a system
 * dynamics or agent template is served but not listed until the Canvas draws it (issue 538).
 */
import { FolderOpenIcon, GraduationCapIcon, HammerIcon, PlusIcon } from "@phosphor-icons/react";
import { useCallback, useEffect, useRef, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { Project, Template } from "../api/types";
import type { ProjectActions } from "../app/projectActions";
import { isDrawn } from "../canvas/notations/registry";
import { Presence } from "../components/Presence";
import { ServiceProblem } from "../components/ServiceProblem";
import { useMounted } from "../components/useMounted";
import { BUILD_TEMPLATES } from "./BuildForm";
import { NewProjectDialog } from "./NewProjectDialog";
import { OpenProjectDialog } from "./OpenProjectDialog";
import { RecentProjects } from "./RecentProjects";
import { LESSON_UNREADABLE, lessonProjectIn, useStartLesson } from "./useStartLesson";

export const EMPTY_GALLERY = "No templates are installed yet.";
export { REMOVED_KEEPS_FILES } from "./RecentProjects";
export const NO_PROJECTS = "No projects yet. Create one, or open one from its zip or folder.";
export const BUILD_UNAVAILABLE = "The Build form needs the templates, and none are installed yet.";
/** Said while a project action is pending; the actions that conflict wait (review of pull request 201). */
export const PROJECTS_BUSY =
  "Saving your projects… Opening, renaming and removing wait until it is done.";

const AUDIENCE_ORDER = ["Students", "Both", "Business"];

function audienceRank(template: Template): number {
  const at = AUDIENCE_ORDER.indexOf(String(template.audience ?? ""));
  return at < 0 ? AUDIENCE_ORDER.length : at;
}

type Loaded<T> = ApiResult<T> | null;

export function Home({
  client,
  projects: actions,
  onBuild = () => undefined,
}: {
  client: ApiClient;
  /** Every change to a project goes through the application (review of pull request 201). */
  projects: ProjectActions;
  /** Opens the Build form. */
  onBuild?: () => void;
}) {
  const [projects, setProjects] = useState<Loaded<Project[]>>(null);
  const {
    starting,
    problem: startProblem,
    unreadable,
    start,
  } = useStartLesson(actions, setProjects);
  // An answer that arrives after Home was left neither navigates nor sets state.
  const mounted = useMounted();
  const [templates, setTemplates] = useState<Loaded<Template[]>>(null);
  const [dialog, setDialog] = useState<"new" | "open" | null>(null);
  const [lessonsFirst, setLessonsFirst] = useState(false);
  const gallery = useRef<HTMLHeadingElement>(null);

  const load = useCallback(async () => {
    // The list is read in App's queue, after any action already queued (reviews of pull
    // request 201: a list read during a removal or a step's write showed an older one). The
    // gallery holds no project state and is shown as soon as it arrives.
    await Promise.all([
      client.listTemplates().then((gallery) => {
        if (mounted.current) setTemplates(gallery);
      }),
      actions
        .run((api) => api.list())
        .then((listed) => {
          if (mounted.current) setProjects(listed);
        }),
    ]);
  }, [client, actions.run, mounted]);

  useEffect(() => {
    void load();
  }, [load]);

  const shown =
    templates?.kind === "ok" ? templates.data.filter((template) => isDrawn(template.domain)) : [];
  if (lessonsFirst) shown.sort((a, b) => audienceRank(a) - audienceRank(b));
  const buildable = shown.some((template) => BUILD_TEMPLATES.includes(template.id));

  /** The newest available project made from `template` as listed now, if any. */
  const lessonProject = (template: Template): Project | undefined =>
    projects?.kind === "ok" ? lessonProjectIn(projects.data, template.id) : undefined;

  return (
    <div className="home">
      <section className="home-main" aria-labelledby="home-heading">
        <h1 id="home-heading" className="title">
          What would you like to do?
        </h1>
        <div className="entries">
          <button
            type="button"
            className="entry"
            onClick={() => {
              setLessonsFirst(true);
              gallery.current?.focus();
            }}
          >
            <GraduationCapIcon aria-hidden="true" size={32} weight="duotone" />
            <span className="heading">Learn</span>
            <span className="muted">Start from a worked example</span>
            <span>
              A guided lesson explains each block, then asks you to change something and predict.
            </span>
          </button>
          <div className="entry-wrap">
            <button
              type="button"
              className="entry"
              aria-disabled={buildable ? undefined : "true"}
              aria-describedby={buildable ? undefined : "build-reason"}
              onClick={() => {
                if (buildable) onBuild();
              }}
            >
              <HammerIcon aria-hidden="true" size={32} weight="duotone" />
              <span className="heading">Build</span>
              <span className="muted">Answer a question of your own</span>
              <span>Two questions pick the closest template; your data is optional.</span>
            </button>
            {buildable ? null : (
              <p id="build-reason" className="reason">
                {BUILD_UNAVAILABLE}
              </p>
            )}
          </div>
        </div>

        <h2 ref={gallery} tabIndex={-1} className="heading" id="templates-heading">
          Templates
        </h2>
        {templates === null ? (
          <p className="muted">Loading…</p>
        ) : templates.kind !== "ok" ? (
          <ServiceProblem result={templates} />
        ) : shown.length === 0 ? (
          <p className="empty">{EMPTY_GALLERY}</p>
        ) : (
          <ul className="gallery" aria-labelledby="templates-heading">
            {shown.map((template) => {
              const begun = lessonProject(template);
              return (
                <li key={template.id} className="card">
                  <p className="subheading">{template.title}</p>
                  {template.summary ? <p className="small">{template.summary}</p> : null}
                  <p className="muted small">
                    {[
                      template.audience,
                      template.minutes !== undefined ? `${template.minutes} min` : null,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                  <button
                    type="button"
                    className="secondary"
                    aria-label={`${begun ? "Resume" : "Start"} the lesson ${template.title}`}
                    aria-disabled={starting !== null || actions.busy || undefined}
                    onClick={() => void start(template)}
                  >
                    {begun ? "Resume the lesson" : "Start the lesson"}
                  </button>
                  {begun ? (
                    <div className="links">
                      <button
                        type="button"
                        className="link"
                        aria-label={`Start again the lesson ${template.title}, in a new project`}
                        aria-disabled={starting !== null || actions.busy || undefined}
                        onClick={() => void start(template, { isNew: true })}
                      >
                        Start again
                      </button>
                      <button
                        type="button"
                        className="link"
                        aria-label={`Open without the lesson ${template.title}`}
                        aria-disabled={starting !== null || actions.busy || undefined}
                        onClick={() => {
                          if (starting === null && !actions.busy)
                            void actions.run((api) => actions.open(api, begun));
                        }}
                      >
                        Open without the lesson
                      </button>
                    </div>
                  ) : null}
                  {starting === template.id ? (
                    <p className="muted small" role="status">
                      Starting the lesson…
                    </p>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
        {unreadable ? <p role="alert">{LESSON_UNREADABLE}</p> : null}
        <ServiceProblem result={startProblem} />
      </section>

      <section className="recent" aria-labelledby="recent-heading">
        <h2 id="recent-heading" className="heading">
          Recent projects
        </h2>
        {actions.busy && projects !== null ? (
          <p className="muted small" role="status">
            {PROJECTS_BUSY}
          </p>
        ) : null}
        {projects === null ? (
          <p className="muted">Loading…</p>
        ) : projects.kind !== "ok" ? (
          <>
            <ServiceProblem result={projects} />
            <button type="button" className="secondary" onClick={() => void load()}>
              Try again
            </button>
          </>
        ) : projects.data.length === 0 ? (
          <p className="empty">{NO_PROJECTS}</p>
        ) : (
          <RecentProjects
            client={client}
            projects={projects.data}
            actions={actions}
            onChanged={() => void load()}
          />
        )}
        <div className="links">
          <button type="button" className="link" onClick={() => setDialog("new")}>
            <PlusIcon aria-hidden="true" size={18} />
            New empty project
          </button>
          <button type="button" className="link" onClick={() => setDialog("open")}>
            <FolderOpenIcon aria-hidden="true" size={18} />
            Open a project
          </button>
        </div>
      </section>

      <Presence>
        {dialog === "new" ? (
          <NewProjectDialog
            client={client}
            projects={actions.run}
            onCreated={actions.open}
            onCancel={() => setDialog(null)}
          />
        ) : null}
      </Presence>
      <Presence>
        {dialog === "open" ? (
          <OpenProjectDialog
            projects={actions.run}
            onOpened={actions.open}
            onCancel={() => setDialog(null)}
          />
        ) : null}
      </Presence>
    </div>
  );
}
