/**
 * Starting the page: the settings first (`GET /v1/settings`), since every screen reads
 * them, then the app. While they load the page says it is connecting; if the service does
 * not answer it says so, with Try again (`docs/design/flows.md` "Error and edge paths").
 */
import { useCallback, useEffect, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type { SettingsBody } from "../api/types";
import { ServiceProblem } from "../components/ServiceProblem";
import { LearnProvider } from "../learn/LearnContext";
import { applyPreferences } from "../settings/preferences";
import { SettingsProvider } from "../settings/SettingsContext";
import { App } from "./App";
import { TitleProvider } from "./title";

export const CONNECTING = "Connecting to the engine service…";
export const NOT_ANSWERING = "The engine service did not answer.";
export const NO_TOKEN =
  "This page needs the engine service's token. Open the interface with the launcher: python -m ithax.launcher";

/** The page's one-time code was not taken: late, taken before, or sent by what the service takes
 * for another user. An address with the token, opened by hand, needs no code. */
export const CODE_REFUSED =
  "Ithax did not let this page in: it was opened too late, or its address was used before, perhaps by another user of this computer. Open Ithax again. If that does not help, run ithax-launcher --print-url in a terminal (ithax --print-url if you installed the Python package), copy the address that it prints and paste it into the address bar of your browser.";

export function Boot({ client, root }: { client: ApiClient; root: HTMLElement }) {
  const [loaded, setLoaded] = useState<ApiResult<SettingsBody> | null>(null);

  const load = useCallback(async () => {
    setLoaded(null);
    const result = await client.getSettings();
    if (result.kind === "ok") applyPreferences(root, result.data.settings.interface);
    setLoaded(result);
  }, [client, root]);

  useEffect(() => {
    void load();
  }, [load]);

  if (loaded === null) {
    return (
      <p className="splash" role="status">
        {CONNECTING}
      </p>
    );
  }
  if (loaded.kind !== "ok") {
    return (
      <div className="splash">
        {loaded.kind === "failed" ? <p role="alert">{NOT_ANSWERING}</p> : null}
        <ServiceProblem result={loaded.kind === "refused" ? loaded : null} />
        <button type="button" className="primary" onClick={() => void load()}>
          Try again
        </button>
      </div>
    );
  }
  return (
    <SettingsProvider
      client={client}
      initial={loaded.data.settings}
      initialIssues={loaded.data.issues}
      root={root}
    >
      <LearnProvider>
        <TitleProvider>
          <App client={client} />
        </TitleProvider>
      </LearnProvider>
    </SettingsProvider>
  );
}

export function NoToken({ refused = false }: { refused?: boolean }) {
  return (
    <p className="splash" role="alert">
      {refused ? CODE_REFUSED : NO_TOKEN}
    </p>
  );
}
