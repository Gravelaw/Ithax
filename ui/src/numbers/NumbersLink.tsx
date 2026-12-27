/**
 * "Your numbers" in the Model screen's top bar (spec 3 "Screens", Your numbers; issue 599), while
 * the model holds every place that the inputs of its template name.
 */
import { ListNumbersIcon } from "@phosphor-icons/react";
import type { ApiClient } from "../api/client";
import type { Model, Project } from "../api/types";
import { type Route, SCREEN_WORDS } from "../app/router";
import { heldAt } from "./inputs";
import { useTemplate } from "./useInputs";

export function NumbersLink({
  client,
  project,
  model,
  onGo,
}: {
  client: ApiClient;
  project: Project;
  model: Model;
  onGo: (route: Route) => void;
}) {
  const read = useTemplate(client, project);
  const body = read?.kind === "ok" ? read.data : null;
  const inputs = body?.template.inputs ?? [];
  if (body === null || inputs.length === 0) return null;
  if (inputs.some((input) => heldAt(model, body.model, input) === null)) return null;
  return (
    <button
      type="button"
      className="secondary tool"
      onClick={() => onGo({ screen: "numbers", projectId: project.id })}
    >
      <ListNumbersIcon aria-hidden="true" size={16} />
      {SCREEN_WORDS.numbers}
    </button>
  );
}
