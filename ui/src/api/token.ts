/**
 * How the page gets the service's token (spec 3 "Service rules", Interface page).
 *
 * The launcher opens `http://127.0.0.1:<port>/v1/ui/#code=<code>` in a browser, whose command
 * line every user of the computer can read, so the address holds a code that counts once and
 * the page gives it back for the token (issue 832). The desktop shell, and a person given the
 * address in a terminal, open `#token=<token>`. A fragment is never
 * sent to the service, so neither appears in a request line or a log. The page
 * takes it, removes the fragment from the address bar (and so from the history entry), and
 * keeps it in the tab's session storage, so reloading the tab still works. Another start of
 * the service has another port, so another origin, whose storage is empty.
 */

export const TOKEN_KEY = "ithax.token";

const FRAGMENT = /^#(token|code)=([A-Za-z0-9_-]+)$/;
/** How long the service may take to answer with the token. */
const TAKE_MS = 10_000;

export interface TokenSources {
  location: Pick<Location, "hash" | "pathname" | "search">;
  history: Pick<History, "replaceState">;
  /** The tab's storage, reached lazily: reading `window.sessionStorage` itself throws a
   * `SecurityError` when the browser denies storage (review of PR #44). */
  storage: () => Pick<Storage, "getItem" | "setItem">;
  fetch: typeof globalThis.fetch;
}

/** The token; `refused` when the page had a code and the service did not take it. */
export type Taken = { token: string } | { token: null; refused: boolean };

/** The token that the service gives for `code`, or null when it does not take it. */
async function tokenFor(code: string, fetch: TokenSources["fetch"]): Promise<string | null> {
  try {
    const answer = await fetch("/v1/page-codes/take", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Client": "ui" },
      body: JSON.stringify({ code }),
      signal: AbortSignal.timeout(TAKE_MS),
    });
    const body: { token?: unknown } = await answer.json();
    return answer.ok && typeof body.token === "string" ? body.token : null;
  } catch {
    return null;
  }
}

/** The token from the address's fragment, then removed from it; else the stored one. */
export async function takeToken(sources: TokenSources): Promise<Taken> {
  const { location, history, storage, fetch } = sources;
  const match = FRAGMENT.exec(location.hash);
  if (match?.[2] !== undefined) {
    history.replaceState(null, "", `${location.pathname}${location.search}`);
    const token = match[1] === "token" ? match[2] : await tokenFor(match[2], fetch);
    if (token === null) return { token, refused: true };
    try {
      storage().setItem(TOKEN_KEY, token);
    } catch {
      // Storage denied or refused: the page works until it is reloaded.
    }
    return { token };
  }
  try {
    const token = storage().getItem(TOKEN_KEY);
    return token === null ? { token, refused: false } : { token };
  } catch {
    return { token: null, refused: false };
  }
}
