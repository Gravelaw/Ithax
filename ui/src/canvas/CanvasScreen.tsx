import { ReactFlowProvider } from "@xyflow/react";
import { useEffect } from "react";
import type { ApiClient } from "../api/client";
import type { Project } from "../api/types";
import type { Route } from "../app/router";
import { ServiceProblem } from "../components/ServiceProblem";
import { Waiting } from "../components/Waiting";
import { IssueModel } from "../issues/IssueText";
import { useSettings } from "../settings/SettingsContext";
import { GraphCanvas } from "./graph/GraphCanvas";
import { useSchema } from "./ModelFrame";
import { agentsGraph } from "./notations/agents/graph";
import { FleetScreen } from "./notations/fleet/FleetScreen";
import { PlanScreen } from "./notations/plan/PlanScreen";
import { processGraph } from "./notations/process/graph";
import { notationOf } from "./notations/registry";
import { stockFlowGraph } from "./notations/stockflow/graph";
import { OutlineScreen } from "./outline/OutlineScreen";
import { undoSteps, useSession } from "./useSession";

export { NOTICE_MS, runBlocked, WAIT } from "./Toolbar";

type CanvasProps = {
  client: ApiClient;
  project: Project | null;
  /** The top bar's slot for the save state, undo, redo and Run. */
  toolbar: HTMLElement | null;
  onGo: (route: Route) => void;
  /** Whether a graph starts with the model's facts and parameters shown. */
  showsModel?: boolean;
};

/** The graphs, by the registry's kinds that are drawn as one. */
export const GRAPHS = { blocks: processGraph, "stock-flow": stockFlowGraph, agents: agentsGraph };

export function CanvasScreen(props: CanvasProps) {
  if (props.project === null) {
    return (
      <p className="canvas-message" role="status">
        Opening the project…
      </p>
    );
  }
  return (
    <ReactFlowProvider key={props.project.id}>
      <ProjectCanvas {...props} project={props.project} />
    </ReactFlowProvider>
  );
}

function ProjectCanvas({
  client,
  project,
  toolbar,
  onGo,
  showsModel = false,
}: CanvasProps & { project: Project }) {
  const { settings } = useSettings();
  const [state, session] = useSession(client, project.id, undoSteps(settings));
  const schema = useSchema(client);
  // The review reads a block's rename from these types (issue 263; review of pull request 505).
  useEffect(() => {
    if (schema?.kind === "ok") session?.setTypes(schema.data["x-component-types"] ?? null);
  }, [session, schema]);

  if (state.status === "unavailable") {
    return (
      <div className="canvas-message">
        <ServiceProblem result={state.loadProblem} />
      </div>
    );
  }
  if (schema !== null && schema.kind !== "ok") {
    return (
      <div className="canvas-message">
        <ServiceProblem result={schema} />
      </div>
    );
  }
  if (state.model === null || schema === null || session === null) {
    return (
      <Waiting className="canvas-message" why="A large model takes a few seconds.">
        Loading the model…
      </Waiting>
    );
  }
  const { canvas } = notationOf(state.model.domain);
  if (canvas === "plan") {
    return (
      <IssueModel.Provider value={state.model}>
        <PlanScreen
          client={client}
          project={project}
          toolbar={toolbar}
          onGo={onGo}
          state={state}
          model={state.model}
          session={session}
        />
      </IssueModel.Provider>
    );
  }
  if (canvas === "fleet") {
    return (
      <FleetScreen
        client={client}
        project={project}
        toolbar={toolbar}
        onGo={onGo}
        state={state}
        model={state.model}
        session={session}
      />
    );
  }
  const types = schema.data["x-component-types"] ?? {};
  if (canvas === "outline") {
    return (
      <OutlineScreen
        client={client}
        project={project}
        toolbar={toolbar}
        onGo={onGo}
        state={state}
        model={state.model}
        session={session}
        types={types}
      />
    );
  }
  return (
    <IssueModel.Provider value={state.model}>
      <GraphCanvas
        key={canvas}
        graph={GRAPHS[canvas]}
        client={client}
        project={project}
        toolbar={toolbar}
        onGo={onGo}
        state={state}
        model={state.model}
        session={session}
        types={types}
        showsModel={showsModel}
      />
    </IssueModel.Provider>
  );
}
