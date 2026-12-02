// THE RENDERER: the page made to match a plan (plan.ts) -- the layout's store first (the tab's tasks, the panes beside,
// the apps' panels, the task of apps alone, this page's own pane out of sight or not), then the page: its own pane given
// its actor (the list's select), the panes and panels opened and closed to match (renderPanes, app-panels.ts's
// renderApps), what is in focus. And THE PANES BESIDE this page's own, which follow the store's `frames.others`: what opens
// or closes one says so to the store (show.ts's openBeside, closePane, closeHere) and renderPanes makes them match --
// each wanted one opened at its place, each open one no longer wanted gone.
import { frameGone, framesChanged } from "./chat-frames";
import { renderApps } from "./app-panels";
import { NARROW, drawWho, topRow, watchTop, whoGone } from "./heads";
import { isAt, maxPanes, frames, renderAgents, snap, state } from "./common";
import * as model from "../../core/model/layout";
import { newPane } from "./pane";
import { heldGone, paneBack, paneFrame, paneGone, paneHeld } from "../../core/page/frames";
import { keptToDrop, tabHolding } from "./kept";
import { KEPT_TABS, keptFor } from "./app-panels";
import {
  keyNow,
  actorPanes,
  allPanes,
  appSelected,
  backInSight,
  focusPane,
  focusedPane,
  isAway,
  markSelected,
  openNow,
  putAway,
  selectAppPane,
  setAppsOnly,
  setTaskNow,
  shownPanels,
  taskKey,
  tasksLaidOut,
} from "./open";
import { herePlan, type Plan } from "./plan";
import { rememberTask } from "./remember";
import * as store from "../../core/store/layout";
import { setViewHere } from "./show";
import type { OtherPane, Pane } from "./types";
import { placeWork, workClosed, workPlacer } from "./work-area";
import * as I from "./items";
import * as mainView from "./main-view";

/** A plan being rendered: a task of apps alone shown by it, its panels still opening, is not left (appsOnlyLeft). */
export let laying = false;
/** `plan` rendered -> this page's own pane's actor loading, if it was given another. `firstKept`: the first task's actor
 * in this page's own pane already (the page opened on it). */
export function renderLayout(plan: Plan, firstKept = false): Promise<unknown> | null {
  laying = true;
  try {
    return layOut(plan, firstKept);
  } finally {
    laying = false;
  }
}
function layOut(plan: Plan, firstKept: boolean): Promise<unknown> | null {
  plan.order.forEach((k, i) => {
    if (i || !firstKept) store.update(model.open, k, i > 0);
  });
  for (const k of plan.order) tasksLaidOut.add(k);
  if (plan.order.length) setTaskNow(plan.order[0]);
  const was = store.layout().apps || [];
  store.update(
    model.keptApps,
    plan.apps.map((a) => {
      const w = was.find((x) => x.instance === a.id),
        size = Number(a.size || w?.size) || 0;
      return { app: a.app, instance: a.id, g: a.g, ...(size > 0 ? { size } : {}) };
    }),
  );
  store.update(
    model.setPanes,
    plan.others.map((o) => {
      const held = heldPane(o.g, o.c); // (held for this tab: shown again as it is, its id and width its own)
      return { ...(held ? { id: held.id, size: held.size } : {}), g: o.g, c: o.c, ...(o.view ? { view: o.view } : {}) };
    }),
  );
  // this page's own pane out of sight, or in sight again, before anything is placed: a panel placed in sight is put in
  // its task's arrangement (work.ts)
  const h = plan.here;
  let loading: Promise<unknown> | null = null;
  if (!h && plan.away && state.selected) putAway(state.selected);
  if (h && h.shut) putAway([h.g, h.c], true);
  else if (h && store.layout().away) backInSight();
  setAppsOnly(plan.appsOnly);
  if (h) {
    if (h.size) frames.here.size = h.size;
    if (!h.keep && !isAt(state.selected, h.g, h.c)) {
      if (h.view) setViewHere(h.view);
      loading = I.select(h.g, h.c);
      loading.catch(() => {});
    }
  }
  renderPanes();
  renderApps();
  const f = plan.focus;
  if (f && "app" in f) selectAppPane(frames.apps.find((q) => !q.held && q.instance.id === f.app));
  else if (f)
    focusPane(
      isAt(state.selected, f.g, f.c)
        ? frames.here
        : actorPanes().find((q) => isAt([q.g, q.c], f.g, f.c)) || frames.here,
    );
  markSelected();
  placeWork();
  if (state.home) renderAgents();
  return loading;
}

const wantedPanes = () => store.layout().panes?.others || [];
/** The panes beside this page's own made to match the store's: each wanted one opened at its place (its frame loaded),
 * each open one no longer wanted gone. */
export function renderPanes(): void {
  if (snap()) return;
  const want = wantedPanes();
  let changed = false;
  for (const p of [...frames.others])
    if (!want.some((o) => o.id === p.id)) {
      dropPane(p);
      changed = true;
    }
  want.forEach((o, i) => {
    if (!o.id || frames.others.some((p) => p.id === o.id)) return;
    const held = frames.held.find((p) => p.id === o.id);
    if (held) backPane(held, Math.min(i, frames.others.length));
    else addPane(o.id, Math.min(i, frames.others.length));
    changed = true;
  });
  if (changed) {
    layout();
    savePanes();
    if (state.home) renderAgents();
  }
}
/** A pane of its own for an actor (pane.ts), put at `at` among the others, and drawn: its actor's calls and view loaded
 * from the page's own (its home followed: connect). Nothing else on the page is moved: an app's frame moved is a frame
 * loaded again. */
function addPane(id: string, at: number): OtherPane {
  // made in the panes' box, after the others, and kept there: its place among them its `order` (layout); its actor,
  // view and width its entry's in the store
  const p = paneFrame(id, newPane(document.getElementById("panes")!), at) as OtherPane;
  p.close.addEventListener("click", () => {
    workClosed(p.node);
    closePane(p);
  });
  p.node.addEventListener("pointerdown", () => focusPane(p), true);
  p.top.draggable = true; // dragged by its head (moves.ts's MOVE_FROM)
  watchTop(p.head, p);
  framesChanged(); // (the others' told: one beside them now)
  void paneGiven(p);
  return p;
}
/** Pane `p` given its actor (opened, or another actor shown in it): its panel told (Chat's: it draws what it shows,
 * "Loading…" till that has come). */
export async function paneGiven(p: Pane): Promise<void> {
  p.drawn.who = null;
  mainView.drawPane(p);
  drawWho(p);
}
/** The store told task `k` is closed here once none of its panels is left. */
export function goneHere(k: string | null): void {
  if (k && !shownPanels().some((s) => s.key === k)) store.update(model.closeHere, k);
}
// its frame gone (its page, and its terminal's stream; the session stays) -- or, a tab not shown holding its task (the
// tab just left), held out of sight with its frame as it is, as an app's panel is (keepPaneForTab); the focus, if it had
// it, to the pane before
function dropPane(p: OtherPane): void {
  const i = frames.others.indexOf(p);
  if (i < 0) return;
  queueMicrotask(() => goneHere(state.home ? taskKey(p.g, p.c) : null));
  const tab = keepingTab(p);
  if (tab) {
    paneHeld(p, tab); // (its entry the store's held panes')
    p.node.classList.add("lay-held");
    keptFor(tab);
    queueMicrotask(sweepHeldPanes); // (the cap: a tab left before the latest ones, its panes closed)
  } else {
    paneGone(p);
    frameGone(p); // (its Chat panel's)
    paneOut(p);
  }
  framesChanged(); // (the others' told: alone now, maybe)
  p.watch?.disconnect();
  topRow(p, null);
  if (focusedPane() === p) focusPane(frames.others[i - 1] || frames.here);
}
// A PANE BESIDE KEPT FOR ITS TAB, as an app's panel is (app-panels.ts's keepForTab): no longer wanted in the tab shown,
// its task held by a tab not shown -- the tab just left -- it is held out of sight, its Chat's frame as it is (where the
// reader left its conversation), and shown as it is when that tab is shown again (renderPanes: the plan wants its actor
// beside again, given its id). Held for the KEPT_TABS tabs left latest, as the apps' panels are; one whose task no tab
// not shown holds any longer closed (sweepHeldPanes).
const keepingTab = (p: OtherPane): string | null => {
  if (snap() || !workPlacer || !state.home) return null;
  const l = store.now();
  return tabHolding(l.tabs, l.current, taskKey(p.g, p.c), keyNow);
};
/** The pane held for actor `c` of `g`, if one is. */
const heldPane = (g: string, c: string): OtherPane | undefined => frames.held.find((p) => isAt([p.g, p.c], g, c));
// a pane held out of sight shown again at place `at` among the panes beside: placed first, then shown (place.ts)
function backPane(p: OtherPane, at: number): void {
  paneBack(p, at); // (its element where it is, never moved: its place among the others its `order`, layout)
  p.node.classList.add("lay-away");
  p.node.classList.remove("lay-held");
  watchTop(p.head, p);
  framesChanged(); // (it and the others told: beside each other again)
  void paneGiven(p);
}
/** The panes held for a tab that no longer holds their task, or for a tab left before the KEPT_TABS left latest: closed. */
export function sweepHeldPanes(): void {
  const held = frames.held;
  if (!held.length || !workPlacer || workPlacer.tabs.busy()) return; // (a tab being shown: swept once it is)
  const drop = new Set(
    keptToDrop(
      held.map((p) => ({ id: p.id, tab: keepingTab(p) })),
      new Map(Object.entries(store.layoutState().tabsLeft)),
      KEPT_TABS,
    ),
  );
  for (const p of [...held])
    if (drop.has(p.id)) {
      paneGone(p);
      heldGone(p.id);
      frameGone(p);
      paneOut(p);
    }
}
// a pane closed: its element out of the page (the frame host's), and what React drew in its head with it
function paneOut(p: OtherPane): void {
  whoGone(p);
  p.held.release();
}
/** An actor's pane closed (its ×, its task left, a tab cleared): no longer wanted. */
export function closePane(p: Pane): void {
  if (!frames.others.includes(p as OtherPane)) return;
  store.update(model.unwantPanes, (o) => o.id === p.id);
  renderPanes();
}
/** This page's own pane closed: the next pane's actor -- and view -- moves into it, its frame gone (herePlan). */
export async function closeHere(): Promise<unknown> {
  if (!actorPanes().length) return;
  return renderLayout(herePlan(openNow()));
}
/** This page's own pane closed by its × -- its head's, its Chat bar's, its minimized box's -- as an app's panel's ×
 * closes it: out of its task's tab shown (workClosed); the next pane's actor moved into it, or, none, it out of sight
 * (away) and what else is shown taking its room (nothing: the tab's new-tab page) -- an app of its task selected. Its
 * actor, or terminal, goes on; a click on it in the list shows it again. Its task remembered so (rememberTask's `shut`):
 * left and opened again, its apps alone. At a phone's width, none placed, there is nothing to show instead: it stays. */
export async function closeHerePane(): Promise<unknown> {
  if (!state.selected || isAway()) return;
  const hk = taskKey(...state.selected);
  queueMicrotask(() => goneHere(hk));
  if (actorPanes().length) {
    workClosed(frames.here.node);
    return closeHere();
  }
  if (NARROW.matches) return;
  workClosed(frames.here.node);
  const k = taskKey(...state.selected);
  void renderLayout(herePlan(openNow())); // out of sight, closed by the reader; an app of its task selected
  if (k && tasksLaidOut.has(k)) rememberTask(k);
}
/** The panes' widths (each its share, `size`) and order (each one's element kept where it was made, in the order made:
 * CSS's `order` puts them in the page's, where its stylesheet lays them out), which is in focus, and whether the page is
 * split at all: split, each pane's head says whose it is, and has its ×. Placed so (placeWork). */
export function layout(): void {
  const split = frames.others.length > 0;
  document.getElementById("panes")!.classList.toggle("split", split);
  for (const p of allPanes()) {
    p.node.style.flexGrow = split ? String(p.size) : "";
    p.node.classList.toggle("focused", p === focusedPane() && !appSelected());
  }
  frames.others.forEach((p, i) => (p.node.style.order = String(i + 1)));
  placeWork();
  for (const p of allPanes()) {
    p.drawn.who = null;
    drawWho(p);
  }
}
/** Which panes are open, their views and widths (each one's the store's already), and the one in focus, kept in this
 * browser (the store's `panes`). */
export function savePanes(): void {
  if (snap()) return;
  store.update(model.panesNoted, state.selected, frames.here.size, frames.others.indexOf(focusedPane() as OtherPane));
  store.persist();
}
/** The panes kept, opened again once the home is known: those whose actors are still in it. */
export function restorePanes(): void {
  store.setLayoutState({ checked: true });
  if (snap() || !state.home) return;
  const kept = store.now().panes;
  if (!kept || !Array.isArray(kept.others) || !kept.others.length) return; // none beside: the tab's tasks say (tabs.ts's
  // start), its own pane closed staying so
  const home = state.home;
  const exists = (g: string, c: string) =>
    home.gatherers.some((x) => x.name === g && x.agents.some((a) => a.channel === c));
  if (!state.selected && Array.isArray(kept.here) && exists(...kept.here)) state.selected = kept.here;
  if (!state.selected) return;
  frames.here.size = Number(kept.size) || 1;
  let room = maxPanes() - 1; // those still in the home, not this page's own, as many as fit
  store.update(model.unwantPanes, (o) => !o || !exists(o.g, o.c) || isAt(state.selected, o.g, o.c) || room-- <= 0);
  renderPanes();
  focusPane(frames.others[kept.focus ?? -1] || frames.here);
  layout();
}
