// THE LAYOUT'S STORE (DESIGN.md, step 12's phase 5): one zustand store of what the page lays out -- every part of the
// page reading it as it is (a view in React with its hook) and changing it here alone:
//
// - `layout`: the one layout value (core/model/layout.ts) -- the screen tabs, the tab shown, what each task was left
//   with, the panes beside the page's own (their actors, views and widths) and the apps' panels wanted, the focus --
//   changed only by the model's rules (`update`), kept in this browser under one key (`persist`) -- a window of its own's
//   page (step 29: core/model/layout-window.ts) in that window's own storage instead (`storage`) -- and read by its tasks'
//   keys as they are now (`now`): an item that joined a task since is read as the task, a task that lost items as
//   itself and theirs (the layout's `keysWith`);
// - `selected`: the actor of the page's own pane, `hereView` the view it shows (the page's choice, kept so), `hereSize`
//   its width among the panes;
// - `apps`: the apps' panels open -- shown, or held out of sight (while a tab not shown holds their task, or their agent
//   is at work) -- the panes beside held so (`heldPanes`), and the tabs whose panels are kept so (`tabsLeft`); the
//   instances the page knows (`instances`);
// - `opened`: the actors whose turn a pane's Chat saw opened before ag stored it; `top`, the panes' heads' height;
//   `checked`, the panes kept opened again; `list`, the list's column's shape and whether it is hidden.
//
// Never a node or a frame: those are the frame host's (core/ui/FrameHost.tsx), their records kept by their item's key
// (core/page/frames.ts).
import { create } from "zustand";
import * as M from "../model/layout";
import { windowLayout } from "../model/layout-window";
import { windowSpecHere } from "../page/window";
import type { Instance } from "../model/types";
import type { At } from "../page/types";

/** An app's panel open: its key (its instance's id and a count: the frame host's), its app, its group, its width among
 * the panels; held out of sight, and the tab not shown it is kept for (none: held while its agent is at work). */
export interface AppOpen {
  id: string;
  app: string;
  g: string;
  size: number;
  held: boolean;
  kept: string | null;
}

export interface LayoutState {
  layout: M.Layout;
  selected: At | null;
  hereView: string;
  /** the page's own pane's width among the panes */
  hereSize: number;
  apps: AppOpen[];
  /** the panes beside held out of sight while a tab not shown holds their task (`kept`: that tab), their frames as they
   * are: shown as they were when that tab is */
  heldPanes: (M.PaneKept & { id: string; kept: string })[];
  /** each tab's id -> the order its app panels were last kept in (1, 2, ...), and how many times panels were kept */
  tabsLeft: Record<string, number>;
  keptCount: number;
  instances: Record<string, Instance>;
  /** each pane's id -> the actor (its key) whose turn its Chat saw opened before ag stored it */
  opened: Record<string, string>;
  checked: boolean;
  top: number | null;
  list: { mode: "list" | "folded"; hidden: boolean };
}

const initial = (): LayoutState => ({
  layout: M.empty(),
  selected: null,
  hereView: "files",
  hereSize: 1,
  apps: [],
  heldPanes: [],
  tabsLeft: {},
  keptCount: 0,
  instances: {},
  opened: {},
  checked: false,
  top: null,
  list: { mode: "list", hidden: false },
});

export const useLayout = create<LayoutState>()(initial);

/** The store as it is now. */
export const layoutState = (): LayoutState => useLayout.getState();
/** Some of the store's fields set. */
export const setLayoutState = (s: Partial<Omit<LayoutState, "layout">>): void => useLayout.setState(s);

let started = false;
let persisted = "";
let dragged = false;
const changes = new Set<() => void>();
let telling = false;
let canon: (k: string) => string | null = (k) => k;
let keys: ((k: string) => string[]) | null = null;
let held = false; // (a page older than its platform: features/update/stale.ts) the layout kept no more

type Kept = Pick<Storage, "getItem" | "setItem" | "removeItem">;
/** Where the layout is kept: this browser's storage, under the one key every page of the platform here shares -- or,
 * the page of a window of its own (step 29: its address says what it shows), that window's own storage (sessionStorage:
 * kept through a reload of it, gone with it), first holding the layout its spec makes (`seed`). So a window of its own
 * never writes the layout the platform's main window keeps, nor reads it. */
let storage: () => Kept = () => localStorage;
let seed: string | null = null;
try {
  const spec = windowSpecHere;
  if (spec) {
    storage = () => sessionStorage;
    seed = JSON.stringify(windowLayout(spec, Date.now()));
  }
} catch {
  /* no address to read: kept in this browser */
}
/** The layout's storage read: its key's, else -- the window's own, never written yet -- the layout its spec makes. */
function keptItem(k: string): string | null {
  try {
    return storage().getItem(k) ?? (k === M.KEY ? seed : null);
  } catch {
    return null;
  }
}

/** The layout read once, as the page starts (the one key, else the keys of before; nothing written). */
export function startLayout(get: (k: string) => string | null = keptItem): void {
  if (started) return;
  started = true;
  useLayout.setState({ layout: M.paneIds(M.load(get)) });
}

/** The layout value as it is (its tasks' keys as last read: `now` reads them as they are now). */
export const layout = (): M.Layout => {
  startLayout();
  return useLayout.getState().layout;
};

/** The layout changed by the model's rule `f`, applied to it as its tasks' keys are now -- and those that follow it
 * told, once for the changes of one go (a microtask on: shown.ts's, what the page shows). */
export function update<A extends unknown[]>(f: (l: M.Layout, ...a: A) => M.Layout, ...args: A): void {
  startLayout();
  const was = useLayout.getState().layout;
  const next = f(keyed(was), ...args);
  if (next !== was) useLayout.setState({ layout: next });
  if (changes.size && !telling) {
    telling = true;
    queueMicrotask(() => {
      telling = false;
      for (const fn of [...changes]) fn();
    });
  }
}
/** Hold the Launcher in place before observers see its selected tab fill. */
export function launch(id: string, task: string, actor: string, view: string | null, cover?: () => void): void {
  update((now) => {
    const next = M.launch(now, id, task, actor, view, Date.now());
    if (next !== now && now.current === id && M.shownTab(next).tasks.includes(task)) cover?.();
    return next;
  });
}

/** fn() after the layout changes (`update`), once a go -> what stops it. */
export function followLayout(fn: () => void): () => void {
  changes.add(fn);
  return () => changes.delete(fn);
}
/** How the page reads a key now (tabs.ts's hooks.canon), when no reader of keysWith's is given. */
export function canonWith(c: ((k: string) => string | null) | undefined): void {
  if (c) canon = c;
}
/** How a key the layout holds reads now: the task an item joined since, or -- a task that lost items -- itself and
 * theirs, each a task of its own (remember.ts's keysNow, from the items each task held open). */
export function keysWith(k: (k: string) => string[]): void {
  keys = k;
}
/** A bar between panels being dragged (`on`), or let go: the layout kept in this browser only once it is let go --
 * each move of it would write it all. */
export function dragging(on: boolean): void {
  dragged = on;
}
/** The layout kept no more in this browser, from now on: the page runs a script older than the one its platform now
 * serves, and what it reads of that platform's home it may read wrong (features/update/stale.ts) -- the layout kept as
 * the page of before last wrote it, for the page loaded again. The page's own layout as ever, in it. */
export function holdWrites(): void {
  held = true;
}
/** The layout kept in this browser (M.KEY), if it changed since -- and the keys of before it was made from, dropped.
 * What is this page's alone (the focus, the page's own pane out of sight, the panes' ids, ...) is not kept. */
export function persist(): void {
  startLayout();
  if (dragged || held) return;
  const l = useLayout.getState().layout;
  const kept: Partial<M.Layout> = { ...l };
  for (const k of M.PAGE_ONLY) delete kept[k];
  if (l.tabs.some((tab) => tab.draftPending)) {
    kept.tabs = l.tabs
      .map((tab) => {
        const copy = { ...tab };
        delete copy.draftPending;
        return copy;
      })
      .filter((tab) => tab.id === l.current || M.holds(tab));
  }
  if (l.panes) kept.panes = M.panesToKeep(l.panes);
  const now = JSON.stringify(kept);
  if (now === persisted) return;
  persisted = now;
  try {
    storage().setItem(M.KEY, now);
    for (const k of M.OLD_KEYS) storage().removeItem(k);
  } catch {
    /* this page only */
  }
}
/** The layout as the page reads it: each task by its key now. */
export function now(): M.Layout {
  startLayout();
  const was = useLayout.getState().layout;
  const next = keyed(was);
  if (next !== was) useLayout.setState({ layout: next });
  return next;
}
/** Back to a page not started (the unit tests' each new page). */
export function resetLayout(): void {
  started = false;
  persisted = "";
  dragged = false;
  held = false;
  useLayout.setState(initial());
}

// the layout's tabs as the page reads its keys: each task by its key now (the same value, if none reads otherwise)
function keyed(l: M.Layout): M.Layout {
  const one = (k: string): string[] => {
    if (keys) return keys(k);
    const c = canon(k);
    return c ? [c] : [];
  };
  const now = (ks: string[]) => [...new Set(ks.flatMap(one))];
  let changed = false;
  const tabs = l.tabs.map((t) => {
    const tasks = now(t.tasks);
    if (tasks.length === t.tasks.length && tasks.every((k, i) => k === t.tasks[i])) return t;
    changed = true;
    return { ...t, tasks };
  });
  return changed ? { ...l, tabs } : l;
}
