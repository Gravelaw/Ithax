/**
 * The app frame (`docs/design/design-system.md` "Spacing and layout"): the navigation
 * rail, the top bar and the current screen, and the first-start notice until it has been
 * seen.
 */
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { ApiClient, ApiResult } from "../api/client";
import type { Project, SettingsBody } from "../api/types";
import { CalculatorsScreen, NOTHING_KEPT } from "../calculators/CalculatorsScreen";
import { CanvasLoader } from "../canvas/CanvasLoader";
import { ProjectSession, undoSteps } from "../canvas/useSession";
import { Presence } from "../components/Presence";
import { ServiceProblem } from "../components/ServiceProblem";
import { useCurrent } from "../components/useCurrent";
import { DataScreen, type Filling } from "../data/DataScreen";
import { ExperimentScreen } from "../experiment/ExperimentScreen";
import { newLearning, useLearning } from "../learn/LearnContext";
import { RunMonitor } from "../monitor/RunMonitor";
import { NumbersScreen } from "../numbers/NumbersScreen";
import { ResultsScreen } from "../results/ResultsScreen";
import { BuildForm } from "../screens/BuildForm";
import { FirstStartNotice } from "../screens/FirstStartNotice";
import { Home } from "../screens/Home";
import { HelpScreen } from "../settings/HelpScreen";
import { useSettings } from "../settings/SettingsContext";
import { SettingsScreen } from "../settings/SettingsScreen";
import { ScreenBoundary } from "./ErrorBoundary";
import { NavRail } from "./NavRail";
import type { ProjectActions, ProjectApi, RunProjects } from "./projectActions";
import { RunChip } from "./RunChip";
import { cycleRegion } from "./regions";
import { HOME, SCREEN_WORDS, useRoute } from "./router";
import { Title } from "./title";
import { type KeepWrite, UnsavedWrites, useUnsaved } from "./unsaved";
import { useProjectQueue } from "./useProjectQueue";
import { WideNotice } from "./WideNotice";

/** Said when the place reached in a lesson could not be saved. */
export const STEP_UNSAVED = "Your place in the lesson was not saved.";
/** Said when the time a project was opened could not be saved. */
export const OPENED_UNSAVED = "The time this project was opened was not saved.";

export function App({ client }: { client: ApiClient }) {
  const [route, go] = useRoute();
  const { settings, save } = useSettings();
  const { start: startLesson, exit: exitLesson, learning } = useLearning();
  // A completion after an await reads the lesson as it is then (review of pull request 201).
  const currentLearning = useCurrent(learning);
  // Every read and write of project state, one action at a time (review of pull request 201).
  const { run, busy } = useProjectQueue(client);
  // Background writes that were not saved, shown with "Try again" (review of pull request 201).
  const [unsaved, keep, forgetWrites] = useUnsaved();
  // Projects removed in this session: a background write or retry queued before a removal
  // checks this when it runs, so nothing is sent to a removed project (review of pull
  // request 201). Opening a project, as from its folder again, takes it off.
  const removed = useRef(new Set<string>());
  const lessonSteps = useLessonStep(run, keep, learning?.projectId ?? null, learning?.step ?? null);
  const [noticeOpen, setNoticeOpen] = useState(!settings.interface.first_start_seen);
  const [saveProblem, setSaveProblem] = useState<ApiResult<SettingsBody> | null>(null);
  const [project, setProject] = useState<Project | null>(null);
  const [calculators, setCalculators] = useState(NOTHING_KEPT);
  // The project whose numbers were last shown: its Canvas starts on the model's parameters.
  const [built, setBuilt] = useState<string | null>(null);
  const shown = useRef(route.screen);
  useEffect(() => {
    if (shown.current === "canvas" && route.screen !== "canvas") setBuilt(null);
    shown.current = route.screen;
  }, [route.screen]);
  // The setting the Data screen is asked to fill for "Your numbers", and the project that the
  // Build form was told has a file for one of them.
  const [filling, setFilling] = useState<{ pid: string; of: Filling } | null>(null);
  const [hasFile, setHasFile] = useState<string | null>(null);
  useEffect(() => {
    if (route.screen !== "data") setFilling(null);
  }, [route.screen]);
  // The top bar's slot where a screen puts its own tools (the Canvas: save state, undo, Run).
  const [tools, setTools] = useState<HTMLDivElement | null>(null);

  // The top bar's slot for the run chip, which reads the session below.
  const [runs, setRuns] = useState<HTMLDivElement | null>(null);

  // A route that names a project (after a reload) finds it in the project list.
  useEffect(() => {
    const wanted = route.projectId;
    if (wanted === null || project?.id === wanted) return;
    let current = true;
    void run((api) => api.list()).then((listed) => {
      if (!current) return;
      const found = listed.kind === "ok" ? listed.data.find((item) => item.id === wanted) : null;
      if (found) setProject(found);
      else go(HOME);
    });
    return () => {
      current = false;
    };
  }, [run, route.projectId, project, go]);

  // Before the first paint, so F6 works as soon as the frame is visible.
  useLayoutEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "F6") return;
      event.preventDefault();
      cycleRegion(document, event.shiftKey);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  /**
   * Every way a project is opened goes through here or `built`, which note the time so
   * Recent projects lists it first (#97; review of pull request 201).
   */
  const open = async (
    api: ProjectApi,
    opened: Project,
    screen: "canvas" | "numbers" = "canvas",
  ) => {
    removed.current.delete(opened.id);
    setProject(opened);
    go({ screen, projectId: opened.id });
    await noteOpened(api, opened.id);
  };

  /** Notes the time a project was opened, so Recent projects lists it first. */
  const noteOpened = async (api: ProjectApi, pid: string) => {
    if (removed.current.has(pid)) return;
    const answer = await api.change(pid, { opened: true });
    keep(pid, "opened", OPENED_UNSAVED, answer, () => {
      void run((again) => noteOpened(again, pid));
    });
  };

  /**
   * Every change Home makes to a project, so the open project and its lesson follow it
   * (review of pull request 201): renaming the open project renames it here, removing it
   * closes it and its lesson.
   */
  const projects: ProjectActions = {
    run,
    busy,
    open: (api, opened) => {
      // An ordinary open shows the model without a lesson (spec 4).
      exitLesson();
      setBuilt(null);
      return open(api, opened);
    },
    lesson: (api, made, { template, model }, lesson, step, after) => {
      if (after !== undefined) lessonSteps.clear(after);
      startLesson({ ...newLearning(made.id, template, lesson, model), step });
      return open(api, made);
    },
    rename: async (api, target, name) => {
      const answer = await api.change(target.id, { name });
      if (answer.kind === "ok") {
        setProject((current) => (current?.id === target.id ? answer.data : current));
      }
      return answer;
    },
    remove: async (api, target) => {
      const answer = await api.remove(target.id);
      if (answer.kind === "ok") {
        removed.current.add(target.id);
        setProject((current) => (current?.id === target.id ? null : current));
        // Nothing more is written to, or tried again for, the project the service no longer
        // lists, whichever lesson is open (review of pull request 201).
        lessonSteps.forget(target.id);
        forgetWrites(target.id);
        if (currentLearning()?.projectId === target.id) exitLesson();
      }
      return answer;
    },
  };

  const continueFromNotice = async () => {
    setNoticeOpen(false);
    const result = await save({ interface: { ...settings.interface, first_start_seen: true } });
    setSaveProblem(result.kind === "ok" ? null : result);
  };

  // "Reload this screen" after a screen failed draws it afresh (issue 535).
  const [reloads, setReloads] = useState(0);
  const shownProject = route.projectId !== null && project?.id === route.projectId ? project : null;
  const title = shownProject?.name ?? SCREEN_WORDS[route.screen];

  return (
    <div className="frame">
      <NavRail route={route} projectId={project?.id ?? null} onGo={go} />
      <header className="topbar" data-region="top" tabIndex={-1}>
        <Title>{title}</Title>
        <div className="topbar-runs" ref={setRuns} />
        <div className="topbar-tools" ref={setTools} />
        <div className="topbar-notices">
          <ServiceProblem result={saveProblem} />
          <UnsavedWrites unsaved={unsaved} />
          <WideNotice screen={route.screen} />
        </div>
      </header>
      <main
        className={route.screen === "canvas" ? "main main-canvas" : "main"}
        data-region="main"
        tabIndex={-1}
      >
        <ProjectSession
          client={client}
          pid={shownProject?.id ?? null}
          undoLimit={undoSteps(settings)}
        >
          {project !== null && runs !== null
            ? createPortal(
                <RunChip
                  key={project.id}
                  client={client}
                  pid={project.id}
                  route={route}
                  onGo={go}
                />,
                runs,
              )
            : null}
          <ScreenBoundary
            name={SCREEN_WORDS[route.screen]}
            screenKey={`${route.screen}/${route.projectId ?? ""}/${"runId" in route ? (route.runId ?? "") : ""}`}
            attempt={reloads}
            onReload={() => setReloads((count) => count + 1)}
          >
            {route.screen === "home" ? (
              <Home
                client={client}
                projects={projects}
                onBuild={() => go({ screen: "build", projectId: null })}
              />
            ) : null}
            {route.screen === "build" ? (
              <BuildForm
                client={client}
                run={run}
                onCreated={(api, made, data) => {
                  exitLesson();
                  setHasFile(data ? made.id : null);
                  return open(api, made, "numbers");
                }}
                onBack={() => go(HOME)}
              />
            ) : null}
            {route.screen === "canvas" ? (
              <CanvasLoader
                client={client}
                project={shownProject}
                toolbar={tools}
                onGo={go}
                showsModel={shownProject !== null && shownProject.id === built}
              />
            ) : null}
            {route.screen === "numbers" ? (
              <NumbersScreen
                client={client}
                project={shownProject}
                toolbar={tools}
                onGo={(next) => {
                  if (next.screen === "canvas") setBuilt(next.projectId);
                  go(next);
                }}
                hasFile={hasFile !== null && hasFile === shownProject?.id}
                onFill={(next) => {
                  setHasFile(null);
                  if (next === null || shownProject === null) return;
                  setFilling({ pid: shownProject.id, of: next });
                  go({ screen: "data", projectId: shownProject.id });
                }}
              />
            ) : null}
            {route.screen === "data" ? (
              <DataScreen
                client={client}
                project={shownProject}
                toolbar={tools}
                onGo={go}
                filling={filling !== null && filling.pid === shownProject?.id ? filling.of : null}
              />
            ) : null}
            {route.screen === "experiment" ? (
              <ExperimentScreen client={client} project={shownProject} toolbar={tools} onGo={go} />
            ) : null}
            {route.screen === "monitor" ? (
              <RunMonitor client={client} project={shownProject} runId={route.runId} onGo={go} />
            ) : null}
            {route.screen === "results" ? (
              <ResultsScreen
                client={client}
                projects={projects}
                project={shownProject}
                runId={route.runId}
                onGo={go}
              />
            ) : null}
            {route.screen === "calculators" ? (
              <CalculatorsScreen client={client} kept={calculators} onKeep={setCalculators} />
            ) : null}
            {route.screen === "settings" ? <SettingsScreen client={client} /> : null}
            {route.screen === "help" ? <HelpScreen client={client} /> : null}
          </ScreenBoundary>
        </ProjectSession>
      </main>
      <Presence>
        {noticeOpen ? <FirstStartNotice onContinue={() => void continueFromNotice()} /> : null}
      </Presence>
    </div>
  );
}

/**
 * Keeps the step a lesson reached with its project (`lesson_step`, #97), so Home can resume
 * it after a reload; leaving the lesson clears it.
 */
function useLessonStep(
  run: RunProjects,
  keep: KeepWrite,
  projectId: string | null,
  step: number | null,
): { clear: (pid: string) => void; forget: (pid: string) => void } {
  // The project whose step was last kept, and the step wanted for each project. Each write
  // is an action of App's queue and sends the step wanted when it runs, not when it was
  // queued, so a write queued earlier, or "Try again" on one that failed, never saves an
  // older step or undoes Exit's clearing (reviews of pull request 201).
  const last = useRef<string | null>(null);
  const wanted = useRef<Record<string, number | null>>({});
  const write = useCallback(
    (pid: string) =>
      void run(async (api) => {
        if (!(pid in wanted.current)) return;
        const answer = await api.change(pid, { lesson_step: wanted.current[pid] ?? null });
        // A refused write is shown with "Try again", never taken as saved.
        keep(pid, "step", STEP_UNSAVED, answer, () => write(pid));
      }),
    [run, keep],
  );
  const send = useCallback(
    (pid: string, value: number | null) => {
      wanted.current[pid] = value;
      write(pid);
    },
    [write],
  );
  useEffect(() => {
    if (projectId !== null && step !== null) {
      send(projectId, step);
      last.current = projectId;
    } else if (last.current !== null) {
      send(last.current, null);
      last.current = null;
    }
  }, [send, projectId, step]);
  return {
    clear: (pid) => send(pid, null),
    // A removed project's step is not cleared, nor tried again: the service no longer lists it.
    forget: (pid) => {
      if (last.current === pid) last.current = null;
      delete wanted.current[pid];
    },
  };
}
