/** The numbers the project's template asks for (`GET /v1/templates/{tid}`; issue 599). */
import { useEffect, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { Project, TemplateBody } from "../api/types";

/** The project's template: `null` until it is read, or where the project has none. */
export function useTemplate(
  client: ApiClient,
  project: Project | null,
): ApiResult<TemplateBody> | null {
  const id = project?.template ?? null;
  const [read, setRead] = useState<{ id: string; body: ApiResult<TemplateBody> } | null>(null);
  useEffect(() => {
    if (id === null) return;
    let live = true;
    void client.getTemplate(id).then((body) => {
      if (live) setRead({ id, body });
    });
    return () => {
      live = false;
    };
  }, [client, id]);
  return read !== null && read.id === id ? read.body : null;
}
