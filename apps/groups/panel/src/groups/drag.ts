// DRAGGING IN MANAGE GROUPS: a row -- an actor's (with its task, which moves whole), a folder's, a group's -- dragged
// onto another (into that folder, or that group's top) or onto "Outside every group" (over the panel's top line while a
// row is dragged), as the list's rows are dragged (the page's features/list/drag.ts, the Sidebar's), by the same rules
// (model/rules.ts): what changes who shares context asked first (ask.ts), what doesn't done at once. Each row is drawn
// by its key, so the row dragged stays the same element as Manage groups is drawn again meanwhile; a folder held over
// for DROP_OPEN_MS opens.
import type { DragEvent } from "react";
import { CTX } from "./ctx";
import * as A from "./ask";
import * as H from "./model/home";
import * as R from "./model/rules";
import type { Actor, Folder, Gatherer } from "./model/types";

interface Dragging extends R.Drag {
  spring: ReturnType<typeof setTimeout> | undefined;
}
let dragging: Dragging | null = null;
const DROP_OPEN_MS = 700;
const named = (gname: string): Gatherer | null => H.gathererNamed(CTX, gname);
/** The dialog the rows are in (Manage groups'), whichever document it is drawn in. */
const box = (): ParentNode => document.querySelector("dialog.mg-dialog") || document;

/** `what` of group `g` dragged from its row (`ev`): actors and apps (`cs`), a group (`gs`), or a folder. */
export function startDrag(ev: DragEvent, g: Gatherer, what: { cs?: string[]; gs?: string[]; folder?: number }): void {
  if (dragging) endDrag();
  ev.stopPropagation();
  dragging = { g: g.name, cs: what.cs || null, gs: what.gs || null, folder: what.folder ?? null, spring: undefined };
  ev.currentTarget.addEventListener("dragend", endDrag, { once: true });
  ev.dataTransfer.effectAllowed = "move";
  ev.dataTransfer.setData(
    "text/plain",
    what.cs ? what.cs.join(",") : what.gs ? what.gs.join(",") : `folder:${what.folder}`,
  );
  markDragged();
  setTimeout(showOutside, 0); // after dragstart: nothing moved under the pointer till then
}
/** An actor's row dragged: it, or -- one of a task -- every item of its task, which are in one place. */
export function dragActor(ev: DragEvent, g: Gatherer, a: Actor): void {
  const t = H.taskOf(CTX, g.name, a);
  startDrag(ev, g, { cs: t === null ? [a.channel] : H.taskItems(CTX, g, t) });
}
export const dragFolder = (ev: DragEvent, g: Gatherer, f: Folder): void => startDrag(ev, g, { folder: f.id });
export const dragGroup = (ev: DragEvent, g: Gatherer): void => startDrag(ev, g, { gs: [g.name] });

/** What is dragged, shown so -- again after Manage groups is drawn mid-drag. */
export function markDragged(): void {
  const d = dragging;
  if (!d) return;
  const keys = d.cs ? d.cs.map((c) => `${d.g}/${c}`) : d.gs ? d.gs : [`${d.g}/folder:${d.folder}`];
  for (const k of keys)
    for (const n of box().querySelectorAll(`[data-key="${CSS.escape(k)}"]`)) n.classList.add("dragging");
}
export function endDrag(): void {
  const d = dragging;
  if (!d) return;
  dragging = null;
  clearTimeout(d.spring);
  document.body.classList.remove("drag-out");
  for (const n of box().querySelectorAll(":is(.dragging, .drop-on)"))
    n.classList.remove("dragging", "drop-on", "drop-across");
}

const canDrop = (g: Gatherer, id: number | null) => R.canDrop(A.RULES, dragging, g, id);
/** What is dragged over a row (`ev.currentTarget`) of folder `id` of group `g` (null: its top): lit if it may go there
 * -- into another group, marked so (asked first) -- and `open` what opens once it is held there a moment. */
export function dropEnter(ev: DragEvent, g: Gatherer, id: number | null, open: () => void): void {
  if (!canDrop(g, id)) return;
  const n = ev.currentTarget as Element,
    d = dragging!;
  ev.preventDefault();
  n.classList.add("drop-on");
  n.classList.toggle("drop-across", d.g !== g.name);
  clearTimeout(d.spring);
  d.spring = setTimeout(() => {
    if (dragging && canDrop(g, id)) open();
  }, DROP_OPEN_MS);
}
export function dropOver(ev: DragEvent, g: Gatherer, id: number | null): void {
  if (!canDrop(g, id)) return;
  ev.preventDefault();
  ev.dataTransfer.dropEffect = "move";
}
export function dropLeave(ev: DragEvent): void {
  const n = ev.currentTarget as Element;
  if (n.contains(ev.relatedTarget as Node | null)) return;
  n.classList.remove("drop-on", "drop-across");
  if (dragging) clearTimeout(dragging.spring);
}
/** What is dragged let go on a row of folder `id` of `g`: what the rules say a drop there does. */
export function dropDone(ev: DragEvent, g: Gatherer, id: number | null): void {
  if (!canDrop(g, id)) return;
  ev.preventDefault();
  const d = dragging!,
    now = named(g.name) || g;
  const a = R.dropOf(A.RULES, d, g, id);
  endDrag();
  switch (a.do) {
    case "place":
      void A.placeGroup(a.name, a.to, a.id);
      return;
    case "merge":
      void A.askMerge(a.name, now, a.id);
      return;
    case "move":
      void A.askMove(d, g, a.id);
      return;
    case "folder":
      void A.moveFolder(g.name, a.folder, a.id);
      return;
    case "file":
      void A.fileItems(g.name, a.items, a.id);
      return;
  }
}

// ---- outside every group: a folder dropped there made a group of its own, an actor on its own
export const canOutside = (): boolean => R.canOutside(A.RULES, dragging);
/** The place shown while what is dragged may go there, saying what it does. */
export function showOutside(): void {
  const can = canOutside();
  document.body.classList.toggle("drag-out", can);
  if (can)
    for (const n of box().querySelectorAll(".outside-drop"))
      n.textContent =
        dragging!.folder !== null || dragging!.gs
          ? "Outside every group: a group of its own"
          : "Outside every group: on its own";
}
export function outsideDropped(): void {
  const d = dragging!;
  endDrag();
  switch (R.outsideOf(d)) {
    case "place-group":
      void A.placeGroup(d.gs![0], "", null); // nothing anyone shares changes: no question
      return;
    case "split": {
      const from = named(d.g),
        f = from && H.folderById(CTX, d.g, d.folder);
      if (from && f) A.askOwn(from, f, false);
      return;
    }
    case "place-alone":
      void A.placeGroup(d.g, "", null);
      return;
    case "alone":
      A.askAlone(d);
  }
}
