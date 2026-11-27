// A NEW TAB (work.ts's `blank` hook): what a tab showing nothing shows -- one made by "+" on the tabs' bar or the new-tab
// key, or the last tab closed -- is the Launcher's page (apps/launcher, the screen's new_tab slot: slots.ts places its
// panel): a message box for a new actor, where it starts, the apps to open in the tab instead. The page puts the
// Launcher's frame in the tab's box -- once, never taken out: Settings' page hides it -- and tells it which tab it
// draws for and what is typed there, the tab's DRAFT (layout.new_tab, layout.set_draft: tabs.ts keeps it with the tab), the
// keyboard given it as the tab comes in sight or the new-tab key is pressed on it (`focus`), the actor the list has
// selected, whose keys these are, and this browser's START PICK. What the Launcher opens goes in this tab
// (shell-calls.ts: layout.show from the new_tab slot is the tab's page `filling` it).
// The start pick: where this browser starts things next -- the place last picked on a new tab or started in from any of
// the page's start boxes (the Launcher's, the list's "+", the rail's), and the harness last started on -- kept by the
// page, in its own storage, for all of them (an app's frame has its own origin's storage: the Launcher sets it with
// layout.set_start, and is given it in layout.new_tab's `start`, as kept: it works out from the home whether it is
// still there, @galaxia/ui/start-rules). For the page's own starts, where things go: the place kept, else the group of
// the actor last shown, else the latest active group.
// KEYS for the screen tabs: the new-tab key opens a new tab (its box in focus), the close key closes the tab shown
// (tabs.ts's closeShown). In the ag app, ⌘T and ⌘W (its menu: frontend/desktop/src/menu.ts); in a browser, which keeps
// those for its own tabs, ⌃T and ⌃W -- on a Mac only, where they are no one else's. Not in a terminal: there ⌃W deletes
// a word, and ⌃T is a harness's own key. A Browser panel's page keeps the app's ⌘T and ⌘W for its own tabs, as in
// Chrome. From the Launcher's frame they come as the panel kit hands a frame's keys to the page (its `_key`).
import * as prefs from "../../core/prefs";
import { L, snap, state } from "./link";
import { drawSettingsPage, keepIn, SETTINGS } from "./settings-page";
import { newTabNow, newTabSlot } from "./slots";
import { startable } from "./starts";
import type { Gatherer } from "./types";
import { workPlacer } from "./work-area";

const START_PLACE_KEY = "ag-dashboard-start-place";
export const START_HARNESS_KEY = "ag-dashboard-start-harness";
/** A place things start in: a group (and a folder of it), or on its own. */
export type Place = { alone: true } | { alone?: false; g: string; folder: number | null };

export const keptValue = (k: string): unknown => prefs.json(k);
const keepValue = (k: string, v: unknown) => {
  prefs.keep(k, v);
};
export const realGroups = (): Gatherer[] => (state.home ? state.home.gatherers.filter((g) => !g.alone) : []);
const canAlone = (): boolean => !!(state.home?.merged && startable().length && L.groupMoves.aloneUnder());
/** A place as it is now: its group still there, its folder still in it and not closed (else the group's top); on its
 * own, while an actor can be started so. null: none. */
function placeNow(p: unknown): Place | null {
  if (!p || typeof p !== "object" || !state.home) return null;
  const q = p as { alone?: boolean; g?: string; folder?: number | null };
  if (q.alone) return canAlone() ? { alone: true } : null;
  const g = realGroups().find((x) => x.name === q.g);
  if (!g) return null;
  const f = L.list.folderById(g.name, q.folder);
  return { g: g.name, folder: f && !L.list.shownClosed(g, f) ? f.id : null };
}
/** Where the page starts things: the place kept, else the group of the actor shown, else the latest active group. */
export function startPlace(): Place | null {
  const kept = placeNow(keptValue(START_PLACE_KEY));
  if (kept) return kept;
  const gs = realGroups(),
    shown = state.selected && gs.find((g) => g.name === state.selected![0]);
  const g = shown || [...gs].sort((x, y) => (y.last || 0) - (x.last || 0))[0];
  return g ? { g: g.name, folder: null } : null;
}
/** Something started in group `gname` -- in the folder aimed at (the list's startIn), or `folder` -- or on its own: kept,
 * where the page starts things next. */
export function keptStart(gname: string, alone = false, folder: number | null | undefined = undefined): void {
  const startIn = L.list.startIn;
  const fid =
    folder !== undefined
      ? folder
      : startIn.g === gname && L.list.folderById(gname, startIn.folder)
        ? startIn.folder
        : null;
  keepValue(START_PLACE_KEY, alone ? { alone: true } : { g: gname, folder: fid });
  tell();
}
export const keptHarness = (h: string): void => {
  keepValue(START_HARNESS_KEY, h);
  tell();
};
/** The start pick as kept (a place of either shape, a harness's name; null: none), whether still there or not: the
 * Launcher's to weigh against the home (layout.new_tab's `start`). */
export function startPick(): { place: Place | null; harness: string | null } {
  const p = keptValue(START_PLACE_KEY) as { alone?: unknown; g?: unknown; folder?: unknown } | null,
    h = keptValue(START_HARNESS_KEY);
  const place: Place | null =
    !p || typeof p !== "object"
      ? null
      : p.alone === true
        ? { alone: true }
        : typeof p.g === "string" && p.g
          ? { g: p.g, folder: typeof p.folder === "number" ? p.folder : null }
          : null;
  return { place, harness: typeof h === "string" && h ? h : null };
}
/** The start pick set (layout.set_start: the Launcher's, a place picked on its page or started in, a harness started
 * on); either left out, kept as it was. */
export function setStart(pick: {
  place?: { alone?: boolean; g?: string; folder?: number | null };
  harness?: string;
}): void {
  const p = pick.place;
  if (p) keepValue(START_PLACE_KEY, p.alone ? { alone: true } : { g: p.g, folder: p.folder ?? null });
  if (pick.harness) keepValue(START_HARNESS_KEY, pick.harness);
  tell();
}
export const ntGroup = (p: { alone?: boolean; g?: string } | null): Gatherer | null =>
  !p ? null : p.alone ? L.groupMoves.aloneUnder() : realGroups().find((g) => g.name === p.g) || null;

// ---------------------------------------------------------------- the new tab, as the Launcher draws it

/** The new tab the Launcher's frame draws for (layout.new_tab's item): the tab's id (null: none in sight), its draft, the
 * keyboard given it, the actor selected, whose keys, the start pick. */
export interface NewTabShown {
  tab: string | null;
  draft: string;
  focus: number;
  selected: { group: string; channel: string } | null;
  desktop: boolean;
  start: { place: Place | null; harness: string | null };
}
let box: HTMLElement | null = null, // the work area's box for a tab showing nothing, as drawNewTab was last given it
  drawnFor = "", // the tab whose new-tab page it shows ("": none, or the Apps page)
  focus = 0;
const told = new Set<() => void>();
const tell = () => {
  for (const fn of told) fn();
};
/** Whether the desktop app runs this page (its keys ⌘T and ⌘W). */
function inApp(): boolean {
  try {
    return !!(window.top as { agApp?: unknown } | null)?.agApp;
  } catch {
    return false; // (not ours)
  }
}
/** Whether a new tab's page is in sight: the box for a tab showing nothing, the Launcher's frame in it. */
export const ntShown = (): boolean =>
  !!box && !box.hidden && box.isConnected && !!drawnFor && newTabSlot()?.parentElement === box;
/** The new tab as the Launcher is told it. */
export function newTabShown(): NewTabShown {
  const tab = ntShown() && workPlacer ? workPlacer.tabs.shownTab() : null;
  const sel = state.selected;
  return {
    tab: tab && tab.id === drawnFor ? tab.id : null,
    draft: tab && tab.id === drawnFor ? tab.draft : "",
    focus,
    selected: sel ? { group: sel[0], channel: sel[1] } : null,
    desktop: inApp(),
    start: startPick(),
  };
}
/** fn() each time the new tab as the Launcher is told it may have changed -> what stops it. */
export function onNewTab(fn: () => void): () => void {
  told.add(fn);
  return () => told.delete(fn);
}
/** What is typed on the new tab's page, kept with the tab it shows (its draft), while it still shows it. */
export function setNewTabDraft(text: string): void {
  if (workPlacer && ntShown()) workPlacer.tabs.setDraft(text, drawnFor);
}
/** The keyboard given the new tab's page: the Launcher's frame focused, and told to focus its box (told the tab
 * shown, whatever is in sight). */
export function ntFocus(): void {
  const node = newTabSlot();
  if (node && ntShown()) {
    focus++;
    node.querySelector<HTMLIFrameElement>("iframe")?.focus({ preventScroll: true });
  }
  tell();
}

/** A tab showing nothing (`tab`, its id), drawn into the work area's box for one (`into`): Settings' page, for the tab
 * showing it (settings-page.ts); else the Launcher's frame, given the keyboard -- each frame put in the box once and
 * kept there, hidden while the other shows (a frame moved loads its page again: settings-page.ts's `keepIn`). */
export function drawNewTab(into: HTMLElement, tab: string): void {
  if (snap() || !workPlacer) return;
  box = into;
  if (workPlacer.tabs.shownTab().page === SETTINGS) {
    drawnFor = "";
    tell();
    return drawSettingsPage(into); // Settings' tab
  }
  into.classList.remove("ap", "st");
  const slotted = newTabSlot(); // (1.4: the app in the new_tab slot, the Launcher: slots.ts)
  into.classList.toggle("slotted", !!slotted);
  drawnFor = slotted ? tab : "";
  if (slotted) keepIn(into, slotted);
  else {
    newTabNow(); // (the Launcher placed now, if it was to be once the panels in sight had started: drawn once it is)
    // (no Launcher placed: none found whole, or not yet)
    keepIn(
      into,
      into.querySelector<HTMLElement>(":scope > .nt-wait") ||
        Object.assign(document.createElement("div"), {
          className: "nt-wait",
          textContent: "Or click a task in the list to open it here.",
        }),
    );
  }
  ntFocus(); // (its box given the keyboard as it comes in sight: told the Launcher with the tab)
}
/** The new tab's page drawn again, if a tab showing nothing is in sight: the Launcher's frame placed (slots.ts, as the
 * apps found change). */
export function placeNewTab(): void {
  if (box && workPlacer && !box.hidden && box.isConnected) drawNewTab(box, workPlacer.tabs.shownTab().id);
  else tell();
}
/** The Launcher told the new tab again, if it changed (the list drawn again: the actor selected). */
export const refreshNewTab = (): void => tell();

/** The keys: the page's, or the ag app's menu's. */
function tabKey(what: string): void {
  if (!workPlacer || snap()) return;
  if (what === "closeTab") {
    void workPlacer.tabs.closeShown();
    return;
  }
  if (what !== "newTab") return;
  if (ntShown())
    ntFocus(); // a new tab's page shown: its box
  else void workPlacer.tabs.blank();
}
/** Whether this runs on a Mac (the page's own keys, ⌃T and ⌃W, are a Mac's only). */
const IS_MAC = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");
/** What this module did as the page's script ran, in that order: app/start.ts runs it once every module is loaded. */
export function start(): void {
  if (!snap() && IS_MAC)
    document.addEventListener(
      "keydown",
      (ev) => {
        if (!ev.ctrlKey || ev.metaKey || ev.altKey || ev.shiftKey || ev.defaultPrevented || ev.isComposing) return;
        const k = String(ev.key).toLowerCase();
        if (k !== "t" && k !== "w") return;
        if (ev.target instanceof Element && ev.target.closest(".xterm")) return; // the terminal's own
        ev.preventDefault();
        ev.stopPropagation();
        tabKey(k === "t" ? "newTab" : "closeTab");
      },
      true,
    );
  if (!snap()) {
    try {
      const app = (window as { agApp?: { onKey?: (f: (what: string) => void) => void } }).agApp;
      if (app && app.onKey) app.onKey(tabKey);
    } catch {
      /* not the app */
    }
  }
}
