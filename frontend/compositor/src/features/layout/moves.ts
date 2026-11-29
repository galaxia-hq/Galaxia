// A PANEL MOVED: its head dragged -- an actor's pane's, its Chat bar's grip (the head put there), a task's strip -- picks
// it up (none from a press on a button in it, nor one with nowhere to go); let go, it is put down (work.ts). Right-clicked:
// what it can be moved to, as a menu (move-choices.ts). An app's panel has no head: its row in the list, right-clicked,
// opens that menu for it (appPanelMenu).
import { firstLine } from "@galaxia/ui/format";
import { APP, appItem } from "@galaxia/ui/home/keys";
import { appShown } from "@galaxia/ui/home/tasks";
import { ITEM_DRAG, ITEM_TYPE } from "../../core/features/contributions";
import { closeAppPane } from "./app-panels";
import { appActor } from "./app-hooks";
import { frames, snap } from "./common";
import { moveChoices, moveHead, short, type MoveChoice } from "./move-choices";
import { allPanes } from "./open";
import { openPop, popMenu, type PopItem } from "./popups";
import type { AppItem } from "./types";
import { workClosed, workPlacer } from "./work-area";
import * as dom from "../../core/page/dom";

const MOVE_FROM = "#panes > .pane > .pane-top, .pane .fl-grip, .lay-strip";
let movePress: EventTarget | null = null; // what the last press was on: a drag starting from a button is none
export function moveStart(node: HTMLElement | null): boolean {
  return !!workPlacer && !!node && workPlacer.startMove(node);
}
/** A panel's drag ended (a drop the list took, too). */
export function moveEnd(): void {
  workPlacer?.endMove();
}

/** A drag a panel's frame carries (an agent pane's, Chat's: its pointer kept by its frame while pressed -- ui.move),
 * played over the page as the browser's own drag over it is: its events sent to what is under the pointer, so the
 * page's drops (the work area's cover, the tabs' bar) take it as they take a head's. Where it is now, and what it
 * carries. */
let carrying: { node: HTMLElement; at: Element | null; data: DataTransfer | null } | null = null;
function dragged(type: string, on: Element, x: number, y: number, alt: boolean, related: Element | null): boolean {
  const init = {
    bubbles: true,
    cancelable: true,
    composed: true,
    clientX: x,
    clientY: y,
    altKey: alt,
    relatedTarget: related,
    dataTransfer: carrying?.data ?? null,
  };
  const ev = typeof DragEvent === "function" ? new DragEvent(type, init) : new MouseEvent(type, init);
  on.dispatchEvent(ev);
  return ev.defaultPrevented;
}
function carriedTo(x: number, y: number, alt: boolean): void {
  if (!carrying) return;
  const under = document.elementFromPoint(x, y);
  if (under !== carrying.at) {
    if (carrying.at) dragged("dragleave", carrying.at, x, y, alt, under);
    if (under) dragged("dragenter", under, x, y, alt, carrying.at);
    carrying.at = under;
  }
  if (under) dragged("dragover", under, x, y, alt, null);
}
/** Panel `node`'s carried drag (its frame's: `what` "start", "over", "drop", "end", at (x, y) of the page's, ⌥ `alt`)
 * -> started: whether it can go anywhere; dropped: whether a drop took it. */
export function carried(node: HTMLElement, what: string, x: number, y: number, alt: boolean): boolean {
  if (what === "start") {
    carrying = null;
    if (!moveStart(node)) return false;
    let data: DataTransfer | null = null;
    try {
      data = new DataTransfer();
      data.effectAllowed = "move";
      data.setData("application/x-ag-panel", "1");
      // (step 11) an actor's pane: its actor, for the side slot's panel alone (the Sidebar's: onto a folder's name)
      const p = allPanes().find((q) => q.node === node);
      if (p && p.g && p.c) {
        const label = appActor(p.g, p.c)?.name?.text || p.c;
        data.setData(ITEM_TYPE, JSON.stringify({ kind: "actor", channel: p.c, group: p.g, label }));
        document.documentElement.setAttribute(ITEM_DRAG, "side");
      }
    } catch {
      /* none made here: the drops read what is held, not what is carried */
    }
    carrying = { node, at: null, data };
    return true;
  }
  if (!carrying || carrying.node !== node) return false;
  if (what === "over") {
    carriedTo(x, y, alt);
    return true;
  }
  let took = false;
  if (what === "drop") {
    carriedTo(x, y, alt);
    if (carrying?.at) took = dragged("drop", carrying.at, x, y, alt, null);
  } else if (carrying.at) dragged("dragleave", carrying.at, x, y, alt, null);
  carrying = null;
  document.documentElement.removeAttribute(ITEM_DRAG);
  moveEnd();
  return took;
}

/** A ROW OF THE SIDEBAR'S dragged (its ui.drag from the side slot: the list's column is its frame) -- its items, of its
 * group -- carried over the page as a row of the page's own list is: the work area's frames shielded from it, its task
 * offered beside the ones shown (work-area.ts reads it as it reads the list's), the cover's drops placing it; a panel
 * that takes drops given the actor (features/apps/drag.ts's capture of ITEM_TYPE). */
let row: { g: string; cs: string[]; offered?: boolean } | null = null;
/** The Sidebar's row being dragged over the page, if one is: as the work area reads the list's own (its listDrag). */
export const carriedRow = (): { g: string; cs: string[]; offered?: boolean } | null => row;
const pageEvent = (type: string) => {
  const init = { bubbles: true, cancelable: true, dataTransfer: carrying?.data ?? null };
  document.body.dispatchEvent(typeof DragEvent === "function" ? new DragEvent(type, init) : new MouseEvent(type, init));
};
/** A row of the Sidebar's carried (`what` "start", "over", "drop", "end", at (x, y) of the page's) -> started: whether
 * it is one (its `items`, of its `group`); dropped: whether a drop took it. */
export function carriedRowDrag(what: string, item: Record<string, unknown>, x: number, y: number): boolean {
  if (what === "start") {
    const cs = Array.isArray(item.items) ? item.items.map(String) : [];
    if (!cs.length || typeof item.group !== "string") return false;
    if (row) carriedRowDrag("end", item, x, y);
    row = { g: item.group, cs };
    let data: DataTransfer | null = null;
    try {
      data = new DataTransfer();
      data.effectAllowed = "move";
      data.setData("text/plain", cs.join(","));
      const actor = cs.find((c) => !c.startsWith("app:"));
      if (actor) {
        data.setData(ITEM_TYPE, JSON.stringify({ kind: "actor", channel: actor, group: row.g, label: item.label }));
        document.documentElement.setAttribute(ITEM_DRAG, "");
      }
    } catch {
      /* none made here: the work area reads what is carried, not what it carries */
    }
    carrying = { node: document.body, at: null, data };
    pageEvent("dragstart"); // (the work area's frames shielded, as for a drag of its own)
    return true;
  }
  if (!row || !carrying || carrying.node !== document.body) return false;
  if (what === "over") {
    carriedTo(x, y, false);
    return true;
  }
  let took = false;
  if (what === "drop") {
    carriedTo(x, y, false);
    if (carrying.at) took = dragged("drop", carrying.at, x, y, false, null);
  } else if (carrying.at) dragged("dragleave", carrying.at, x, y, false, null);
  pageEvent("dragend"); // (the shield down)
  const was = row;
  row = null;
  carrying = null;
  document.documentElement.removeAttribute(ITEM_DRAG);
  if (was.offered) moveEnd(); // (offered the work area: its cover put away)
  return took;
}

/** What a menu of a panel of its own adds to its moves: its heading, its items. */
interface More {
  head: (m: unknown) => string;
  items: (mark: (t: string) => Node) => PopItem[];
}
/** The menu a panel's head right-clicked opens at (x, y): which side of its task's block it goes along, or whose place it
 * takes. None for a panel with no other of its task shown -- unless `more` gives it items of its own. (A task's strip, or
 * the head of its only panel shown: the task moved among the tasks shown -- or, others shown with it, to another screen
 * tab, or a new one.) */
export function moveMenu(node: HTMLElement, x: number, y: number, more: More | null = null): boolean {
  const m = workPlacer && node ? workPlacer.moves(node) : null;
  if (!m && !more) return false;
  let at = document.getElementById("lay-anchor"); // what the menu hangs from: the point pressed
  if (!at) {
    at = dom.el("span", { id: "lay-anchor", class: "lay-anchor", "data-pop": "lay-move", "aria-hidden": "true" });
    document.body.append(at);
  }
  at.style.left = `${Math.round(x)}px`;
  at.style.top = `${Math.round(y)}px`;
  const mark = (t: string) => dom.el("span", { class: "lay-mark", "aria-hidden": "true", text: t });
  const w = workPlacer!;
  const choices: MoveChoice[] = m
    ? moveChoices(m, panelName, {
        toSide: (side) => w.toSide(node, side),
        swapWith: (o) => w.swapWith(node, o),
        toTab: (id) => w.toTab(node, id),
        toNewTab: () => w.toNewTab(node),
        toScreenTab: (id) => w.toScreenTab(node, id),
      })
    : [];
  const moves: PopItem[] = choices.map((c) => ({ mark: mark(c.mark), text: c.text, run: c.run }));
  openPop("lay-move", at, popMenu(more ? more.head(m) : moveHead(m), [...moves, ...(more ? more.items(mark) : [])]));
  return true;
}
/** An app's row in the list, or its row in its task's card, right-clicked: its panel's menu, as a head's -- where the
 * panel can be moved, and the panel closed, the app left open (its row, or its task, opens it again). Its panel not
 * shown: the browser's own menu. */
export function appPanelMenu(gname: string, o: AppItem, ev: MouseEvent): void {
  if (!panelMenuAt(gname, appItem(o.id), ev.clientX, ev.clientY)) return;
  ev.preventDefault();
  ev.stopPropagation();
}
/** Item `item`'s panel's menu (an app's instance, "app:<id>": an app's panel has no head) opened at (x, y) of the page,
 * as its row's right click opens it -- the Sidebar's (layout.panel_menu) -> whether a panel of it is in sight. */
export function panelMenuAt(gname: string, item: string, x: number, y: number): boolean {
  if (snap() || !item.startsWith(APP)) return false;
  const id = item.slice(APP.length);
  const p = frames.apps.find((q) => q.g === gname && q.instance.id === id && !q.held && !q.node.hidden);
  if (!p) return false;
  const name = appShown({ ...p.instance, app: p.app, group: gname } as unknown as Parameters<typeof appShown>[0]);
  moveMenu(p.node, x, y, {
    head: (m) => (!m ? name : (m as { task: boolean }).task ? `Move ${name}'s task` : `Move ${name}`),
    items: (mark) => [
      {
        mark: mark("×"),
        text: "Close panel (app stays open)",
        run: () => {
          workClosed(p.node);
          closeAppPane(p);
        },
      },
    ],
  });
  return true;
}
/** What a panel is called in the menu: an app's as its head names it, an actor's as the list does. */
function panelName(node: HTMLElement): string {
  if (node.matches(".lay-strip")) return node.dataset.name || "this task";
  const app = frames.apps.find((p) => p.node === node);
  if (app) return short(app.instance.name || app.instance.title || app.app.label);
  const q = allPanes().find((p) => p.node === node);
  if (!q || !q.g || !q.c) return "this pane";
  const a = appActor(q.g, q.c);
  return short(a ? a.name?.text || firstLine(a.last_user_message || "", 60) || q.c : q.c);
}

/** Panels picked up by their heads, and their menus, from now on: once, as the page starts. */
export function startMoves(): void {
  const head = document.querySelector<HTMLElement>("#pane-here > .pane-top");
  if (head) head.draggable = true;
  const from = (ev: Event) => (ev.target instanceof Element ? ev.target.closest<HTMLElement>(MOVE_FROM) : null);
  const panel = (f: HTMLElement) => (f.matches(".lay-strip") ? f : f.closest<HTMLElement>("#panes > .pane")); // a strip: its task
  const busy = () =>
    movePress instanceof Element && !!movePress.closest("button, input, textarea, select, a, [contenteditable]");
  document.addEventListener(
    "pointerdown",
    (ev) => {
      movePress = ev.target;
    },
    true,
  );
  document.addEventListener("dragstart", (ev) => {
    const f = from(ev);
    if (!f) return;
    if (busy() || !moveStart(panel(f))) {
      ev.preventDefault();
      return;
    }
    if (!ev.dataTransfer) return;
    ev.dataTransfer.effectAllowed = "move";
    ev.dataTransfer.setData("application/x-ag-panel", "1");
  });
  document.addEventListener("dragend", (ev) => {
    if (from(ev)) moveEnd();
  });
  document.addEventListener("contextmenu", (ev) => {
    const f = from(ev);
    if (!f || (ev.target instanceof Element && ev.target.closest("input, textarea, [contenteditable]"))) return;
    const p = panel(f);
    if (p && moveMenu(p, ev.clientX, ev.clientY)) ev.preventDefault();
  });
}
