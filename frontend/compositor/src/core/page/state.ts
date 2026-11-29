// The page's state, which its modules share: its own fields in a store (core/store/page.ts), read and set as
// `state.<field>`; the panes open side by side.
import { usePage } from "../store/page";
import type { PageFields, PageState, Panes, Snapshot } from "./types";

/** A snapshot's data (index.html), or none. */
export const SNAPSHOT: Snapshot | null = (window as unknown as { AG_SNAPSHOT?: Snapshot | null }).AG_SNAPSHOT ?? null;
/** The server pushes each change (/api/stream); this is only how often the "ago" texts are redrawn. */
export const AGO_MS = 30000;

// The actors open side by side: this page's own pane (`here`, its actor state.selected), the first, and the others
// (`others`), each a pane of this page too, its actor its own (the one in focus: the layout model's, panes.js's
// focusedPane); the apps' panels above them (`apps`, panes.js's). `checked`: the panes kept in this browser opened again.
// `top`: the panes' heads' height.
export const MAX_PANES = 4;
export const panes: Panes = { here: null, others: [], apps: [], checked: false, top: null };

const field = <K extends keyof PageFields>(k: K) => ({
  get: (): PageFields[K] => usePage.getState()[k],
  set: (v: PageFields[K]) => usePage.setState({ [k]: v } as Pick<PageFields, K>),
  enumerable: true,
});
const fields: (keyof PageFields)[] = ["home", "selected", "paused", "stream"];

/** The page's state: each of its own fields the store's (core/store/page.ts). */
export const state = Object.defineProperties({} as PageState, Object.fromEntries(fields.map((k) => [k, field(k)])));
