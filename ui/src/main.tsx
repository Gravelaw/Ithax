/**
 * The interface's entry point: take the token from the launcher's address, install the
 * design tokens and the bundled fonts, and start (spec 3 "Service rules", Interface page).
 */
import "@fontsource-variable/atkinson-hyperlegible-next";
import "@fontsource-variable/bricolage-grotesque";
import "@fontsource-variable/jetbrains-mono";
import "./theme/global.css";
import "./theme/states.css";
import "./theme/motion.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { ApiClient } from "./api/client";
import { type Taken, takeToken } from "./api/token";
import { Boot, NoToken } from "./app/Boot";
import { RootBoundary } from "./app/ErrorBoundary";
import { ignoreDroppedFiles } from "./app/fileDrop";
import { watchPointer } from "./theme/motion";
import { installTheme } from "./theme/tokens";

installTheme(document);
ignoreDroppedFiles(window);
watchPointer(window);
const container = document.getElementById("root");
if (container === null) throw new Error("index.html has no #root");
// An error no boundary catches is logged; the root's boundary catches every other one, so
// a failure shows a message, never a blank page (issue 535).
const root = createRoot(container, {
  onUncaughtError: (error, info) => {
    console.error("Ithax: an error no boundary caught.", error, info.componentStack);
  },
});
function start(taken: Taken) {
  root.render(
    <StrictMode>
      <RootBoundary reload={() => location.reload()}>
        {taken.token === null ? (
          <NoToken refused={taken.refused} />
        ) : (
          <Boot
            client={new ApiClient({ origin: location.origin, token: taken.token })}
            root={document.documentElement}
          />
        )}
      </RootBoundary>
    </StrictMode>,
  );
}
// Not awaited here: a module that waits keeps the build from splitting the start's chunks.
void takeToken({
  location,
  history,
  storage: () => window.sessionStorage,
  fetch: (input, init) => window.fetch(input, init),
}).then(start);
