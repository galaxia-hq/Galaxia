// The desktop app's link handed to the apps (application_layer/server/app_host.py's `native_link`, desktop.py; the
// desktop app's DESIGN.md, "The app link"): once the desktop app is connected (connections/http/'s /api/desktop, its
// token checked), the link is handed to each app that asks `native_view` -- its backend started for it, a stream both
// ways (backend.ts's `native`), over which the app drives its native pages with the Chrome DevTools Protocol, the
// desktop app playing the browser -- each message the app sends tagged with its name ("app"), so the desktop app keeps
// each app's pages apart; each message from the desktop app given to the app it names (naming none, as a desktop app
// from before apps did: the only such app). An app that fails to take it goes without its native pages.
import type { Manifest } from "@galaxia/protocol";
import type { Backend } from "./backend.ts";

export interface NativeHost {
  /** the apps found, by name */
  manifests(): [string, Manifest][];
  hasBackend(name: string): boolean;
  backend(name: string): Promise<Backend>;
}

/** The link handed to the apps (module doc) -> what takes each message from the desktop app (null: the link gone). */
export async function nativeLink(
  host: NativeHost,
  send: (text: string) => void,
): Promise<(text: string | null) => void> {
  const takers = new Map<string, (text: string | null) => void>();
  for (const [name, m] of host.manifests().sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))) {
    if (!m.capabilities.native_view || !host.hasBackend(name)) continue;
    let took: ((text: string | null) => void) | null;
    try {
      took = await (await host.backend(name)).native((text) => send(tagged(text, name)));
    } catch {
      took = null;
    }
    if (took) takers.set(name, took);
  }
  return (text: string | null) => {
    if (text === null) {
      for (const take of takers.values()) take(null);
      return;
    }
    let name: unknown;
    try {
      name = (JSON.parse(text) as Record<string, unknown>).app;
    } catch {
      return;
    }
    if ((name === undefined || name === null) && takers.size === 1) name = [...takers.keys()][0];
    takers.get(name as string)?.(text);
  };
}

/** A message of an app's to the desktop app, its name on it ("app"). */
export function tagged(text: string, app: string): string {
  let m: unknown;
  try {
    m = JSON.parse(text);
  } catch {
    return text;
  }
  return m && typeof m === "object" && !Array.isArray(m) ? JSON.stringify({ ...m, app }) : text;
}
