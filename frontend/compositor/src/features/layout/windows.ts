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
// - A SCREEN TAB (29.2: `openTabInWindow`): from its menu, or dragged off the bar and let go out of the window -- the
//   tab, kept as it is, and its tasks' records (core/model/layout-window.ts's tabSpec): the window shows that screen,
//   its tasks laid out as they were. The tab is closed here once the window is made, as its × closes it.
// - DRAGGED OUT AS CHROME'S TABS ARE (29.2: `dragOutStart`, `dragOutEnd`): as a pane, an item's row or a tab starts
//   being dragged, the desktop app is told what it would open, the part of the page to picture and where the pointer
//   holds it -- it has a snapshot of it follow the pointer once it is out of the window, and the window load out of
//   sight meanwhile; let go out there, the window is shown where the snapshot is. However the drag ends, it is told.
//   The page is pictured with the move's mark of the panel out of it (place.css's :root[data-shooting]).
// - THE WINDOW'S PAGE (`windowHere`, `startWindow`): the platform's own page, its address saying what it shows
//   (`?window=<spec>`): its layout one screen tab -- an item's task with that item alone open in it, or the tab taken
//   out -- kept in the window's own storage (core/store/layout.ts), never the main window's; no top bar, list or tab
//   bar (page.css's :root[data-window]); no screen's own places (the Sidebar, Notifications: the main window's) nor
//   notifications of its own; named after what it shows. That closed -- its ×, Close Tab (⌘W), a tab's last task --
//   the window closes.
// Another kind -- a link opened in a window of its own -- is a kind of spec more, opened here the same way.
import { appItem, isApp, parse as parseKey, taskNumber } from "@galaxia/ui/home/keys";
import { isAppItem, tabSpec, type WindowSpec } from "../../core/model/layout-window";
import { shownTab } from "../../core/model/layout";
import { windowSpecHere } from "../../core/page/window";
import { followLayout, layout } from "../../core/store/layout";
import { state } from "../../core/page/state";
import { closeAppPane, instCache } from "./app-panels";
import { appActor } from "./app-hooks";
import { frames, gathererNamed, snap } from "./common";
import * as H from "./home";
import { allPanes, appPaneTask, isAway, taskKey } from "./open";
import { closeHerePane, closePane } from "./render";
import { workClosed, workPlacer } from "./work-area";
import type { AppPanel, Pane } from "./types";
import * as appHost from "../apps/host";

/** Where a window's content goes, in this page's own pixels (its viewport's): the desktop app puts it on the screen. */
export interface WindowPlace {
  x: number;
  y: number;
  w: number;
  h: number;
}
/** A point of the page's own pixels; a size. */
type Point = { x: number; y: number };
type Size = { w: number; h: number };
/** What the desktop app's preload gives the page for windows of its own (frontend/desktop/src/preload.cts). */
interface Desktop {
  openWindow?: (spec: WindowSpec, at: WindowPlace) => Promise<boolean> | boolean;
  closeWindow?: () => void;
  dragOut?: (spec: WindowSpec, shot: WindowPlace | null, hold: Point, size: Size) => Promise<boolean> | boolean;
  dragOutEnd?: () => void;
}
const desktop = (): Desktop | null => {
  try {
    return (window as unknown as { agApp?: Desktop }).agApp ?? null;
  } catch {
    return null;
  }
};

/** What this page shows, if it is the page of a window of its own (its address says). */
export const windowHere: WindowSpec | null = windowSpecHere;

/** Whether a panel can be taken into a window of its own here: the desktop app's, and this page its main window's. */
export const canOpenWindows = (): boolean => !snap() && !windowHere && typeof desktop()?.openWindow === "function";

/** A panel's spec, and how it is closed here (as its × closes it) -- and the panel showing it here, if one does. */
interface Taken {
  spec: WindowSpec;
  close: () => void;
  node?: HTMLElement;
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
  return { spec, node: p.node, close: () => void (p === frames.here ? closeHerePane() : closePane(p)) };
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
    node: p.node,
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
async function opened(taken: { spec: WindowSpec; close: () => unknown } | null, at: WindowPlace): Promise<boolean> {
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

/** Screen tab `id` (its id: tabs.ts's) as a window's spec, and its closing here; none for a tab of no task. */
function tabTaken(id: string): { spec: WindowSpec; close: () => Promise<void> } | null {
  const t = workPlacer?.tabs.takenOut(id);
  return t ? { spec: tabSpec(t.layout, t.tab, t.name), close: t.close } : null;
}
/** Where a tab's window's content goes -- the work area's size -- its top left at (x, y) of the page's (none: over the
 * work area, a little down and right). */
function tabPlace(at?: Point): WindowPlace {
  const r = document.querySelector(".work")?.getBoundingClientRect();
  const w = r?.width || window.innerWidth,
    h = r?.height || window.innerHeight;
  return at ? { x: at.x, y: at.y, w, h } : { x: (r?.left ?? 0) + 24, y: (r?.top ?? 0) + 24, w, h };
}
/** Screen tab `id` in a window of its own, its content's top left at `at` (none: over the work area) -> whether it was:
 * the tab closed here then. */
export function openTabInWindow(id: string, at?: Point): Promise<boolean> {
  return opened(tabTaken(id), tabPlace(at));
}
/** Where the pointer holds a window's content dragged out with nothing of it under the pointer (an item's row, a tab):
 * a little in from its top left, as a window is held by its title. */
export const HELD: Point = { x: 40, y: 12 };

// ---- dragged out (29.2: module doc) --------------------------------------------------------------------------------

let draggingOut = false;
/** A drag begun that may end in a window of its own showing `spec`: the desktop app told -- `shot` the part of the page
 * to picture (none: a plain box), `hold` where the pointer holds the window's content from its top left, `size` that
 * content's. Nothing outside it. */
export function dragOutStart(spec: WindowSpec, shot: WindowPlace | null, hold: Point, size: Size): void {
  const d = desktop();
  if (!canOpenWindows() || !d?.dragOut) return;
  if (draggingOut) dragOutEnd();
  draggingOut = true;
  const root = document.documentElement;
  root.dataset.shooting = "";
  const shot_ = shot && shot.w > 0 && shot.h > 0 ? shot : null;
  void Promise.resolve(d.dragOut(spec, shot_, hold, size))
    .catch(() => false)
    .finally(() => delete root.dataset.shooting);
}
/** That drag over -- let go (after any window it opened), or given up: the desktop app told. */
export function dragOutEnd(): void {
  if (!draggingOut) return;
  draggingOut = false;
  try {
    desktop()?.dragOutEnd?.();
  } catch {
    /* (the desktop app's own trouble) */
  }
}
/** Panel `node`'s drag begun, the pointer at (x, y) of the page's: the panel pictured, held where it is pressed. */
export function panelDragOut(node: HTMLElement, x: number, y: number): void {
  const taken = takenOf(node);
  if (!taken) return;
  const r = node.getBoundingClientRect();
  const shot = { x: r.left, y: r.top, w: r.width, h: r.height };
  dragOutStart(taken.spec, shot, { x: x - r.left, y: y - r.top }, { w: r.width, h: r.height });
}
/** Item `c` of group `g`'s row dragged: its panel pictured if one shows it here, at its size (none: `size`). */
export function rowDragOut(g: string, c: string, size: Size): void {
  const taken = itemTaken(g, c);
  if (!taken) return;
  const r = taken.node && !taken.node.hidden ? taken.node.getBoundingClientRect() : null;
  const shot = r && r.width > 0 && r.height > 0 ? { x: r.left, y: r.top, w: r.width, h: r.height } : null;
  dragOutStart(taken.spec, shot, HELD, shot ? { w: shot.w, h: shot.h } : size);
}
/** Where an item's row's window goes, let go at (x, y): its panel's size if one shows it here (none: `size`). */
export function rowPlace(g: string, c: string, x: number, y: number, size: Size): WindowPlace {
  const node = itemTaken(g, c)?.node;
  const r = node && !node.hidden ? node.getBoundingClientRect() : null;
  const s = r && r.width > 0 && r.height > 0 ? { w: r.width, h: r.height } : size;
  return { x: x - HELD.x, y: y - HELD.y, ...s };
}
/** The tabs' bar's drags (tabs.ts's `windows`): a tab dragged -- pictured if it is the tab shown -- and let go out of
 * the window with nothing in the page taking it, in a window of its own there. */
export const tabWindows = {
  start(id: string): void {
    if (!canOpenWindows()) return;
    const t = tabTaken(id);
    if (!t) return;
    const r = document.querySelector(".work")?.getBoundingClientRect(),
      shown = workPlacer?.tabs.shownTab().id === id;
    const size = { w: r?.width || window.innerWidth, h: r?.height || window.innerHeight };
    dragOutStart(t.spec, shown && r ? { x: r.left, y: r.top, ...size } : null, HELD, size);
  },
  end(id: string, x: number, y: number, none: boolean): void {
    if (none && outsideWindow(x, y) && canOpenWindows())
      void openTabInWindow(id, { x: x - HELD.x, y: y - HELD.y }).finally(dragOutEnd);
    else dragOutEnd();
  },
};

/** Whether (x, y), of this page's, is outside its window: a drag let go there. */
export const outsideWindow = (x: number, y: number): boolean =>
  x < 0 || y < 0 || x >= window.innerWidth || y >= window.innerHeight;

/** Whether this window's item is shown in it now: its actor's pane, or its app's panel -- a tab's: some task of it. */
function itemShown(spec: WindowSpec): boolean {
  if (spec.kind === "tab")
    return (
      shownTab(layout()).tasks.length > 0 &&
      (frames.apps.some((p) => !p.held) || allPanes().some((p) => !!p.c && !(p === frames.here && isAway())))
    );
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
