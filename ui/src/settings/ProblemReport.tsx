/**
 * "Save a problem report" (spec 3 "Settings"; issue 829): the report the service makes, shown
 * as it is saved, with one run of one project when the user chooses it. Saving writes the text
 * on the screen to a file; nothing is sent.
 */
import { useEffect, useId, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { Project, ProblemReport as Report, Run } from "../api/types";
import { ServiceProblem } from "../components/ServiceProblem";
import { runNames } from "../monitor/runNames";
import { saveFile } from "../results/save";
import "./problem-report.css";

/** What `ask` answers, `null` until it does and while it is `null`; asked again when it changes,
 * and an answer to an earlier question is dropped. */
function useAnswer<T>(ask: (() => Promise<ApiResult<T>>) | null, about: string | null) {
  const [answer, setAnswer] = useState<ApiResult<T> | null>(null);
  // biome-ignore lint/correctness/useExhaustiveDependencies: `about` says when `ask` is another
  useEffect(() => {
    let wanted = true;
    setAnswer(null);
    void ask?.().then((result) => {
      if (wanted) setAnswer(result);
    });
    return () => {
      wanted = false;
    };
  }, [about]);
  return answer;
}

export function ProblemReport({ client }: { client: ApiClient }) {
  const id = useId();
  const [pid, setPid] = useState("");
  const [rid, setRid] = useState("");
  const [saved, setSaved] = useState<string | null>(null);
  const projects = useAnswer<Project[]>(() => client.listProjects(), null);
  const runs = useAnswer<Run[]>(pid === "" ? null : () => client.listRuns(pid), pid);
  const report = useAnswer<Report>(() => client.getProblemReport(rid === "" ? null : rid), rid);

  const listed = runs?.kind === "ok" ? runs.data : [];
  const names = runNames(listed);
  const choose = (project: string, run: string) => {
    setPid(project);
    setRid(run);
    setSaved(null);
  };
  return (
    <section className="problem-report" aria-label="Problem report">
      <div className="settings-fields">
        <label className="settings-field">
          <span>Add a run of the project</span>
          <select value={pid} onChange={(event) => choose(event.target.value, "")}>
            <option value="">No run</option>
            {(projects?.kind === "ok" ? projects.data : [])
              .filter((project) => project.available)
              .map((project) => (
                <option key={project.id} value={project.id}>
                  {project.name ?? project.path}
                </option>
              ))}
          </select>
        </label>
        {pid === "" ? null : (
          <label className="settings-field">
            <span>Run</span>
            <select value={rid} onChange={(event) => choose(pid, event.target.value)}>
              <option value="">
                {runs?.kind === "ok" && listed.length === 0
                  ? "This project has no run"
                  : "Choose a run"}
              </option>
              {[...listed].reverse().map((run) => (
                <option key={run.run_id} value={run.run_id}>
                  {names.get(run.run_id)}, {run.state}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      <ServiceProblem result={projects} />
      <ServiceProblem result={runs} />
      <ServiceProblem result={report} />
      {report === null ? <p role="status">Making the report…</p> : null}
      {report?.kind === "ok" ? (
        <>
          <p id={id}>This is all that the file will hold. Read it before you save it.</p>
          {/* biome-ignore lint/a11y/noNoninteractiveTabindex: a region that scrolls takes the focus (WCAG 2.1.1) */}
          <section aria-describedby={id} aria-label="The report" tabIndex={0}>
            <pre>{report.data.text}</pre>
          </section>
          <div>
            <button
              type="button"
              className="primary"
              onClick={() => {
                const { name, text } = report.data;
                saveFile(new Blob([text], { type: "text/plain;charset=utf-8" }), name);
                setSaved(name);
              }}
            >
              Save the file
            </button>
          </div>
        </>
      ) : null}
      <p role="status">{saved === null ? "" : `Your browser saves it as ${saved}.`}</p>
    </section>
  );
}
