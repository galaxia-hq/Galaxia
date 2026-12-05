// A WINDOW OF ITS OWN (DESIGN.md, step 29): what a window of the desktop app opened for one thing shows -- its `spec`,
// read from the page's address (`?window=<the spec as JSON>`) -- and the layout the page there starts from. One kind
// for now, an ITEM: an actor's pane or an app's panel, taken out of the window that showed it. The spec is the one
// shape every opener hands the desktop app (a panel dragged out of the window, "Open in new window" in its menu) and
// the desktop app hands the window's page back, so another kind -- a link opened in a window of its own (a file in
// Files), a screen tab dragged out -- is one more case here, its layout one more case of `windowLayout`.
// Pure: no DOM, no storage, no clock but `now` given.
import type { Layout, Left } from "./layout";

/** An item of a group's, in a window of its own: an actor's pane (`item` its channel; `view`, the view its pane showed)
 * or an app's panel (`item` "app:<its instance's id>", `app` the app's name) -- `task` the key of the task it is in, as
 * the page that opened the window read it (`group\0channel`, `group\0app:<id>`, `group\0t<n>`); `name` what the
 * window is called meanwhile, till its page has the home. */
export interface WindowItem {
  kind: "item";
  group: string;
  item: string;
  task: string;
  view?: string;
  app?: string;
  /** an app's panel's: an actor of its task, kept out of sight with it (as its pane's × leaves it), so the panel is
   * shown alone -- none: a task of apps alone */
  shut?: string;
  name?: string;
}
/** What a window of its own shows. */
export type WindowSpec = WindowItem;

/** The query's name the spec goes under in a window's address. */
export const WINDOW_PARAM = "window";
const APP = "app:";
const MAX = 2000; // characters a spec's string may have, at most: a key, a name

const str = (v: unknown): string | null => (typeof v === "string" && v.length <= MAX ? v : null);

/** `raw` as a spec, if it is one (each field checked: what came over a window's address, or the desktop app). */
export function specOf(raw: unknown): WindowSpec | null {
  if (!raw || typeof raw !== "object") return null;
  const r = raw as Record<string, unknown>;
  if (r.kind !== "item") return null;
  const group = str(r.group),
    item = str(r.item),
    task = str(r.task);
  if (!group || !item || !task) return null;
  const app = str(r.app);
  if (item.startsWith(APP) && (!app || item.length === APP.length)) return null; // (an app's: its app named)
  const spec: WindowItem = { kind: "item", group, item, task };
  const view = str(r.view),
    name = str(r.name);
  if (view && !item.startsWith(APP)) spec.view = view;
  if (app && item.startsWith(APP)) spec.app = app;
  const shut = str(r.shut);
  if (shut && item.startsWith(APP) && !shut.startsWith(APP)) spec.shut = shut;
  if (name) spec.name = name;
  return spec;
}

/** The spec a page's address carries (its query, `location.search`), if one does: a page of a window of its own. */
export function specIn(search: string): WindowSpec | null {
  const v = new URLSearchParams(search).get(WINDOW_PARAM);
  if (!v) return null;
  try {
    return specOf(JSON.parse(v));
  } catch {
    return null;
  }
}

/** The query of a window's address for `spec` (with no "?"). */
export const queryOf = (spec: WindowSpec): string =>
  new URLSearchParams({ [WINDOW_PARAM]: JSON.stringify(spec) }).toString();

/** Whether `spec` is of an app's panel (else an actor's pane). */
export const isAppItem = (spec: WindowSpec): boolean => spec.item.startsWith(APP);

/** The layout a window of its own starts from: one screen tab showing the item's task -- with that item alone open
 * in it, as a task left so is opened again (remember.ts, facts.ts): an actor's pane, the page's own (in the view it
 * showed); or an app's panel, its task's actor out of sight (`shut`: its pane closed by the reader, its apps alone). */
export function windowLayout(spec: WindowSpec, now: number, id = "w"): Layout {
  const app = isAppItem(spec);
  const instance = spec.item.slice(APP.length);
  const left: Left = {
    actors: app ? [] : [spec.item],
    apps: app ? [{ app: spec.app || "", id: instance }] : [],
    focus: app ? null : spec.item,
    focusApp: app ? instance : null,
    views: !app && spec.view ? { [spec.item]: spec.view } : {},
    shut: app ? (spec.shut ?? null) : null,
    at: now,
  };
  return {
    tabs: [{ id, name: "", tasks: [spec.task], screen: null, focus: spec.task }],
    current: id,
    tasks: { [spec.task]: { left, at: now } },
    panes: { here: app ? null : [spec.group, spec.item], others: [] },
    apps: app ? [{ app: spec.app || "", instance, g: spec.group }] : [],
  };
}
