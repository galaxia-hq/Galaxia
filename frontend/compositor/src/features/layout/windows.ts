// AN ITEM IN A WINDOW OF ITS OWN (DESIGN.md, step 29): in the desktop app, an actor's pane or an app's panel taken out
// of the window that shows it into a window of the app's own, holding it alone; closing that window closes it there,
// as its × would. The desktop app opens the window (its preload's `agApp.openWindow`, frontend/desktop/src/main.ts's
// openWindow: the one place every kind of window of the app is opened); in a browser there is none, and nothing here
// offers it.
//
// - OPENED (`openInWindow`): from the panel's menu ("Open in new window", moves.ts), or the panel dragged out of the
//   window and let go there (moves.ts's carried drops: a pane by its head; an item's row of the Sidebar's, an app's
//   panel having no head) -- what it shows told the desktop app as a spec (core/model/layout-window.ts: the item, its
//   task, the view its pane shows), with where its content goes on the screen: under the pointer as it was let go, as
//   big as the panel was; from the menu, over the panel, a little down and right. Once the desktop app has made the
//   window, the panel is closed here, as its × closes it (its actor, its app, go on: the list opens them again).
// - THE WINDOW'S PAGE (`windowHere`, `startWindow`): the platform's own page, its address saying what it shows
//   (`?window=<spec>`): its layout one screen tab of that item's task with that item alone open in it, kept in the
//   window's own storage (core/store/layout.ts) -- never the main window's; no top bar, list or tab bar (page.css's
//   :root[data-window]); no screen's own places (the Sidebar, Notifications: the main window's) nor notifications of
//   its own; named after its item. Its item closed -- its ×, Close Tab (⌘W) -- the window closes.
// Another kind -- a link opened in a window of its own, a screen tab dragged out -- is a kind of spec more, opened here
// the same way.
import { appItem, isApp, parse as parseKey, taskNumber } from "@galaxia/ui/home/keys";
import { isAppItem, specIn, type WindowSpec } from "../../core/model/layout-window";
import { followLayout } from "../../core/store/layout";
import { state } from "../../core/page/state";
import { closeAppPane, instCache } from "./app-panels";
import { appActor } from "./app-hooks";
import { frames, gathererNamed, snap } from "./common";
import * as H from "./home";
import { allPanes, appPaneTask, isAway, taskKey } from "./open";
import { closeHerePane, closePane } from "./render";
import { workClosed } from "./work-area";
import type { AppPanel, Pane } from "./types";
import * as appHost from "../apps/host";

/** Where a window's content goes, in this page's own pixels (its viewport's): the desktop app puts it on the screen. */
export interface WindowPlace {
  x: number;
  y: number;
  w: number;
  h: number;
}
/** What the desktop app's preload gives the page for windows of its own (frontend/desktop/src/preload.cts). */
interface Desktop {
  openWindow?: (spec: WindowSpec, at: WindowPlace) => Promise<boolean> | boolean;
  closeWindow?: () => void;
}
const desktop = (): Desktop | null => {
  try {
    return (window as unknown as { agApp?: Desktop }).agApp ?? null;
  } catch {
    return null;
  }
};

/** What this page shows, if it is the page of a window of its own (its address says). */
export const windowHere: WindowSpec | null = (() => {
  try {
    return specIn(location.search);
  } catch {
    return null;
  }
})();

/** Whether a panel can be taken into a window of its own here: the desktop app's, and this page its main window's. */
export const canOpenWindows = (): boolean => !snap() && !windowHere && typeof desktop()?.openWindow === "function";

/** A panel's spec, and how it is closed here (as its × closes it). */
interface Taken {
  spec: WindowSpec;
  close: () => void;
}
const actorName = (g: string, c: string): string => appActor(g, c)?.name?.text || "";
/** Actor `c`'s pane `p` of group `g`, as a window's spec. */
function paneTaken(p: Pane, g: string, c: string): Taken | null {
  const task = taskKey(g, c);
  if (!task) return null;
  const spec: WindowSpec = { kind: "item", group: g, item: c, task };
  if (p.view) spec.view = p.view;
  const name = actorName(g, c);
  if (name) spec.name = name;
  return { spec, close: () => void (p === frames.here ? closeHerePane() : closePane(p)) };
}
/** The lead actor of task `task` (its key), if it is a task of several items with one: kept out of sight in a window
 * showing an app of it, its panel alone. */
function leadOf(task: string): string | null {
  const { group, id } = parseKey(task),
    n = taskNumber(id),
    gg = gathererNamed(group);
  return n !== null && gg ? (H.taskLead(gg, n)?.channel ?? null) : null;
}
/** App panel `p`, as a window's spec. */
function panelTaken(p: AppPanel): Taken | null {
  const task = appPaneTask(p);
  if (!task) return null;
  const spec: WindowSpec = { kind: "item", group: p.g, item: appItem(p.instance.id), task, app: p.app.name };
  const shut = leadOf(task);
  if (shut) spec.shut = shut;
  const name = appHost.paneName(p.app, p.instance);
  if (name) spec.name = name;
  return {
    spec,
    close: () => {
      workClosed(p.node);
      closeAppPane(p);
    },
  };
}

/** What panel `node` -- an actor's pane, an app's panel -- shows, as a window's spec; none for any other. */
export function takenOf(node: HTMLElement): Taken | null {
  const pane = allPanes().find((p) => p.node === node);
  if (pane) return pane.g && pane.c ? paneTaken(pane, pane.g, pane.c) : null;
  const panel = frames.apps.find((p) => p.node === node);
  return panel ? panelTaken(panel) : null;
}

/** Item `c` of group `g` -- an actor's channel, an app's "app:<id>" -- as a window's spec: its panel's, if one shows it
 * here (closed here once it is in its window), else as the list has it (nothing closed here). */
export function itemTaken(g: string, c: string): Taken | null {
  if (isApp(c)) {
    const id = c.slice("app:".length);
    const panel = frames.apps.find((p) => p.g === g && p.instance.id === id && !p.held);
    if (panel) return panelTaken(panel);
    const inst = instCache.get(id);
    const task = taskKey(g, c);
    if (!inst || !task) return null;
    const spec: WindowSpec = { kind: "item", group: g, item: c, task, app: inst.app };
    const shut = leadOf(task);
    if (shut) spec.shut = shut;
    return { spec, close: () => {} };
  }
  const pane = allPanes().find((p) => p.g === g && p.c === c && !(p === frames.here && isAway()));
  if (pane) return paneTaken(pane, g, c);
  const task = taskKey(g, c);
  if (!task) return null;
  const spec: WindowSpec = { kind: "item", group: g, item: c, task };
  const name = actorName(g, c);
  if (name) spec.name = name;
  return { spec, close: () => {} };
}

/** `taken` opened in a window of its own, its content at `at` -> whether the desktop app made it: the panel closed here
 * then. */
async function opened(taken: Taken | null, at: WindowPlace): Promise<boolean> {
  const d = desktop();
  if (!taken || !canOpenWindows() || !d?.openWindow) return false;
  let ok = false;
  try {
    ok = (await d.openWindow(taken.spec, at)) === true;
  } catch (err) {
    console.error(`a window of its own not opened: ${(err as Error).message}`);
  }
  if (ok) taken.close();
  return ok;
}

/** Panel `node` (an actor's pane, an app's panel) in a window of its own -- its content at `at`, else over the panel,
 * a little down and right -> whether it was. */
export function openInWindow(node: HTMLElement, at?: WindowPlace): Promise<boolean> {
  const r = node.getBoundingClientRect();
  return opened(takenOf(node), at ?? { x: r.left + 24, y: r.top + 24, w: r.width, h: r.height });
}
/** Item `c` of group `g` in a window of its own, its content at `at` -> whether it was. */
export function openItemInWindow(g: string, c: string, at: WindowPlace): Promise<boolean> {
  return opened(itemTaken(g, c), at);
}

/** Whether (x, y), of this page's, is outside its window: a drag let go there. */
export const outsideWindow = (x: number, y: number): boolean =>
  x < 0 || y < 0 || x >= window.innerWidth || y >= window.innerHeight;

/** Whether this window's item is shown in it now: its actor's pane, or its app's panel. */
function itemShown(spec: WindowSpec): boolean {
  if (isAppItem(spec)) {
    const id = spec.item.slice("app:".length);
    return frames.apps.some((p) => p.instance.id === id && !p.held);
  }
  return allPanes().some(
    (p) => p.c === spec.item && p.g === spec.group && !(p === frames.here && (isAway() || !state.selected)),
  );
}

/** This window closed: by the desktop app, else as a page closes its own window. */
function closeWindow(): void {
  const d = desktop();
  if (d?.closeWindow) d.closeWindow();
  else window.close();
}

let started = false;
/** The page of a window of its own started (once, as the page starts: app/start.ts): drawn as one, named after its
 * item, and closed once its item, shown, is closed. */
export function startWindow(): void {
  const spec = windowHere;
  if (!spec || started) return;
  started = true;
  document.documentElement.dataset.window = spec.kind;
  if (spec.name) document.title = spec.name;
  let seen = false;
  let due = false;
  const look = () => {
    due = false;
    if (itemShown(spec)) seen = true;
    else if (seen) closeWindow(); // (shown, then closed: its ×, Close Tab)
  };
  // after each change of the layout, once the page has drawn it (its panes and panels made to match it)
  followLayout(() => {
    if (due) return;
    due = true;
    requestAnimationFrame(() => setTimeout(look, 0));
  });
}
