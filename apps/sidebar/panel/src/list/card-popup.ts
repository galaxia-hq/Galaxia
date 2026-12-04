// THE HOVER CARD'S POPUP (the manifest's [panel] popups "card"): the Sidebar's page again in a frame the page places
// beside the list's column -- outside the Sidebar's frame, which is only as wide as the column -- hung from a point on
// the column's right edge, level with the row it is of: below a point at the row's top where the row is in the frame's
// upper half, else above one at its bottom (the page turns it to the other side where there is no room). A popup hangs
// where it opened: another row hovered, the card is a popup anew at that row's place (the page keeps a frame of the
// popup's page loaded and waiting, so one opens at once); the same row's card drawn again, it is handed what it draws
// now, as it stays. What it draws is made here (CardWire: the home as the card reads it -- its group's alone -- and the
// answers to what it asks of the panel), and what the reader does in it comes back the same way (CardSaid): the card
// host's call of that name, its arguments by id, run here as a press on the card in the panel's own page ran it.
import type { GalaxiaPopup } from "@galaxia/kit/galaxia";
import { appItem, key, taskId } from "@galaxia/ui/home/keys";
import { galaxia } from "../frame/features";
import { appsFound } from "../frame/apps";
import { appInfo } from "./apps";
import type { CardSaid, CardWire, Keys, WhatWire } from "./card-wire";
import type { CardEdit, CardHost, CardModel, CardWhat } from "./CardParts";
import { folderById } from "./folders";
import type { AddItem } from "./host";
import { cardGone, cardHovered, cardRelease } from "./hover-card";
import { S } from "./link";
import { CTX } from "./list";
import { htmlOf, type Hung } from "./menu-popup";
import { appTaskOf, taskApps, taskLead, taskOf } from "./tasks";
import type { Gatherer } from "./types";

/** The card's width (the page's card's), and its popup's box's edge either side. */
const CARD_W = 300,
  EDGE = 1;
/** A popup's distance from its anchor (the page's: features/apps/popups.ts's GAP). */
const GAP = 6;

/** What the card's page says of it now: whether it is one to use (`live`), the pointer on it, the focus in it, a menu
 * of it open. */
export const cardState = { live: false, hovered: false, focused: false, menu: false };

/** The card asked for: where it hangs (`at`: its row and place), and what it draws. */
let want: {
  at: string;
  anchor: { x: number; y: number; w: number; h: number };
  place: "below" | "above";
  wire: CardWire;
} | null = null;
let popup: GalaxiaPopup | null = null,
  popupAt = "",
  opening = false;
let host: CardHost | null = null;
/** Where the page placed the card open (its side of its anchor, its height: onPlace). */
let placedAs: { side: "above" | "below"; h: number } | null = null;
/** The card's top left, in the panel's own coordinates, as the page placed it (placePopup: at its anchor's left). */
function cardAt(): { x: number; y: number } | null {
  if (!want || !placedAs) return null;
  const a = want.anchor;
  return { x: a.x, y: placedAs.side === "below" ? a.y + a.h + GAP : a.y - GAP - placedAs.h };
}
/** The task card's "+": what its menu holds as it was last handed the card (its items run by their index). */
let adding: AddItem[] = [];

/** Whether a card is shown (or opening). */
export const cardShown = (): boolean => !!want;

/** The keys `TabLine` asks of the card, by its kind (Card.tsx's, CardTask.tsx's). */
function tabKeys(w: CardWhat): string[] {
  const g = w.g.name;
  if (w.kind === "actor") {
    const t = taskOf(CTX, g, w.a);
    return [key(g, t === null ? w.a.channel : taskId(t))];
  }
  if (w.kind === "task") return [key(g, taskId(w.t.id))];
  if (w.kind === "app") {
    const t = appTaskOf(CTX, g, w.o.id);
    return [key(g, t === null ? appItem(w.o.id) : taskId(t))];
  }
  return [];
}
/** The task card's "+": on its lead, else its first app (CardTask.tsx's TaskCard). */
function firstOf(g: Gatherer, id: number): string | null {
  const lead = taskLead(CTX, g, id),
    apps = taskApps(CTX, g, id);
  return lead ? lead.channel : apps.length ? appItem(apps[0].id) : null;
}
const whatWire = (w: CardWhat): WhatWire =>
  w.kind === "actor"
    ? { kind: "actor", a: w.a.channel, shown: w.shown }
    : w.kind === "task"
      ? { kind: "task", t: w.t.id }
      : w.kind === "app"
        ? { kind: "app", o: w.o.id }
        : w.kind === "folder"
          ? { kind: "folder", f: w.f.id, live: w.live, opened: [...w.opened], asking: w.asking, here: w.here }
          : { kind: "gatherer", here: w.here, folded: w.folded };

/** What the card's page draws for `m` (`h`, the card's host as the panel has it). */
function wireOf(m: CardModel, live: boolean, label: string | null, h: CardHost): CardWire {
  const w = m.what,
    g = w.g;
  const tabs: CardWire["tabs"] = {};
  for (const k of tabKeys(w)) tabs[k] = h.tabAt(k);
  const first = w.kind === "task" ? firstOf(g, w.t.id) : null;
  const add = first !== null ? h.adds(g, first, "Add an agent or an app") : null;
  const menu = first !== null && add ? h.addMenu(g, first) : null;
  adding = menu ? menu.items : [];
  const f = w.kind === "folder" ? w.f : null;
  const starts = w.kind === "folder" || w.kind === "gatherer";
  return {
    home: { ...S().home!, gatherers: [g] },
    g: g.name,
    what: whatWire(w),
    edit: m.edit,
    live,
    label,
    snapshot: h.snapshot,
    besideKey: h.besideKey,
    seenAt: CTX.seenAt as Record<string, number>,
    opened: g.agents.filter((a) => !!a.key && CTX.opened(a)).map((a) => a.key!),
    apps: CTX.apps(g.name),
    found: appsFound(),
    tabs,
    nameNote: w.kind === "actor" ? h.nameNote(g, w.a) : "",
    adds: add,
    addMenu: menu && {
      where: menu.where,
      items: menu.items.map((it) => ({
        html: htmlOf(it.mark || h.icon(it.icon || "app", 16)),
        text: it.text,
        note: it.note,
        ...(it.depth ? { depth: it.depth } : {}),
        ...(it.small ? { small: true } : {}),
      })),
    },
    start: starts ? { new: h.startInfo("new", g, f), more: h.startInfo("more", g, f) } : { new: null, more: null },
    closeAsk: w.kind === "folder" && w.asking && w.live ? h.closeAsk(g, w.f) : null,
  };
}

/** The card for item `k` of the list or the rail (`from`), its row at `row` in the box at `box` (the panel's own
 * coordinates): opened beside the column there, or -- the same row's, open -- handed what it draws now. */
export function showCard(
  from: string,
  k: string,
  row: DOMRect,
  box: DOMRect,
  m: CardModel,
  live: boolean,
  label: string | null,
  h: CardHost,
): void {
  host = h;
  const wire = wireOf(m, live, label, h);
  const below = row.top + row.height / 2 < innerHeight / 2;
  const anchor = { x: Math.round(box.right + 8), y: Math.round(below ? row.top - GAP : row.bottom + GAP), w: 0, h: 0 };
  const at = `${from} ${k} ${anchor.x} ${anchor.y} ${below}`;
  cardState.live = live;
  want = { at, anchor, place: below ? "below" : "above", wire };
  if (popup && !popup.closed && popupAt === at) return void popup.post(wire);
  open();
}

function open(): void {
  if (opening || !want) return;
  const w = want;
  opening = true;
  galaxia.ui
    .popup("card", { anchor: w.anchor, place: w.place, width: CARD_W + 2 * EDGE, height: [40, 1600], close: "press" })
    .then(
      (got) => {
        opening = false;
        popup = got;
        popupAt = w.at;
        cardState.hovered = cardState.focused = cardState.menu = false;
        placedAs = null;
        // (what the reader did in it runs though an act before it put the card away -- its × hides it, then closes
        // the app -- as long as the page has not closed it; what it says of the pointer and the focus, only while
        // it is the card)
        got.onMessage((m) => {
          if (popup === got || (!got.closed && "act" in (m as object))) said(m as CardSaid);
        });
        got.onPlace((p) => {
          if (popup === got) placedAs = { side: p.side, h: p.h };
        });
        got.onClose(() => {
          if (popup !== got) return;
          popup = null;
          popupAt = "";
          if (opening || !want) return; // (closed for the next, or put away here)
          want = null; // the page's: Esc, a press away, another popup opened, the panel out of sight
          cardGone();
        });
        if (!want) return got.close();
        if (want.at !== w.at) return open(); // (another row's meanwhile: that one)
        got.post(want.wire);
      },
      (e: unknown) => {
        opening = false;
        want = null;
        cardGone();
        console.error(`the hover card: ${(e as Error).message || e}`);
      },
    );
}

/** The card put away. */
export function cardShut(): void {
  want = null;
  const p = popup;
  popup = null;
  popupAt = "";
  cardState.hovered = cardState.focused = cardState.menu = false;
  p?.close();
}

/** A press's keys, as the card's host calls take an event. */
const evOf = (k: Keys | undefined) =>
  ({
    altKey: !!k?.alt,
    shiftKey: !!k?.shift,
    ctrlKey: !!k?.ctrl,
    metaKey: !!k?.meta,
    preventDefault() {},
    stopPropagation() {},
  }) as unknown as MouseEvent;
const G = (n: unknown): Gatherer | null => S().home!.gatherers.find((x) => x.name === n) || null;

/** The card's host calls its page makes, run here: each its arguments as the page sent them (a group by its name, an
 * actor by its channel, a folder or a task by its id, an app by its instance's id, a press by its keys). */
const ACTS: Record<string, (h: CardHost, ...a: never[]) => void> = {
  pick: (h, g: string, c: string, k: Keys) => h.pick(g, c, evOf(k)),
  selectApp: (h, g: string, id: string, k: Keys) => {
    const o = appInfo(g, id);
    if (o) h.selectApp(g, o, evOf(k));
  },
  appPanelMenu: (h, g: string, id: string, x: number, y: number) => {
    const o = appInfo(g, id),
      at = cardAt();
    if (!o || !at) return;
    // (the point in the card's page, in the panel's: the card put away after, as its row's right click does)
    h.appPanelMenu(g, o, { ...evOf(undefined), clientX: at.x + EDGE + x, clientY: at.y + EDGE + y } as never);
  },
  closeApp: (h, g: string, id: string) => {
    const o = appInfo(g, id);
    if (o) h.closeApp(g, o);
  },
  setSaved: (h, g: string, c: string, on: boolean) => {
    const a = G(g)?.agents.find((x) => x.channel === c);
    if (a) h.setSaved(g, a, on);
  },
  hideCrew: (h, g: string, c: string) => {
    const gg = G(g),
      a = gg?.agents.find((x) => x.channel === c);
    if (gg && a) h.hideCrew(gg, a);
  },
  closeActor: (h, g: string, c: string, how: "close" | "discard") => {
    const gg = G(g),
      a = gg?.agents.find((x) => x.channel === c);
    if (gg && a) h.closeActor(gg, a, how);
  },
  togglePick: (h, g: string, c: string) => {
    const gg = G(g),
      a = gg?.agents.find((x) => x.channel === c);
    if (gg && a) h.togglePick(gg, a);
  },
  cardHide: (h) => h.cardHide(),
  takeOut: (h, g: string, k: string) => h.takeOut(g, k),
  openNotice: (h, g: string, id: string, n: object) => h.openNotice(g, id, n),
  dismissNotice: (h, g: string, id: string, n: object) => h.dismissNotice(g, id, n),
  addRun: (_h, i: number) => adding[i]?.run(),
  addClosed: (h) => h.addClosed(),
  editIn: (h, e: Omit<CardEdit, "n" | "value">) => h.editIn(e),
  editTyped: (h, v: string) => h.editTyped(v),
  editEnd: (h, keep: boolean) => h.editEnd(keep),
  editBlur: (h, n: number) => h.editBlur({ n } as CardEdit),
  deleteFolder: (h, g: string, id: number) => h.deleteFolder(g, id),
  reopenFolder: (h, g: string, id: number) => h.reopenFolder(g, id),
  pressClose: (h, g: string, id: number) => {
    const gg = G(g),
      f = folderById(g, id);
    if (gg && f) h.pressClose(gg, f);
  },
  setHidden: (h, g: string, hide: boolean) => {
    const gg = G(g);
    if (gg) h.setHidden(gg, hide);
  },
  railDrill: (h, at: { g: string; f: number | null }) => h.railDrill(at),
  openInRail: (h, g: string, id: number) => h.openInRail(g, id),
  treeToggle: (h, id: number) => h.treeToggle(id),
  closeGo: (h, g: string, id: number) => {
    const gg = G(g),
      f = folderById(g, id);
    if (gg && f) h.closeGo(gg, f);
  },
  closeCancel: (h) => h.closeCancel(),
  askFocus: (h, which: string) => h.askFocus(which),
  askOut: (h) => h.askOut(null as unknown as FocusEvent),
  // a start button: what it opens hung where the card does (the card gone as it opens: one popup at a time)
  startPress: (h, which: "new" | "more", g: string, id: number | null) => {
    const gg = G(g);
    if (gg) h.startPress(which, gg, id === null ? null : folderById(g, id), hungHere());
  },
  // (step 25.3) an agent's executor: the picker of where it runs, hung where the card does
  executorPress: (h, g: string, c: string) => {
    const gg = G(g),
      a = gg?.agents.find((x) => x.channel === c);
    if (gg && a) h.executorPress(gg, a, hungHere());
  },
};
/** Where a popup opened from the card hangs: where the card does. */
const hungHere = (): Hung =>
  want
    ? { anchor: { ...want.anchor }, place: want.place }
    : { anchor: { x: innerWidth, y: 0, w: 0, h: 0 }, place: "below" };

/** What the reader did in the card. */
function said(m: CardSaid): void {
  if ("hover" in m) {
    cardState.hovered = m.hover;
    cardHovered(m.hover);
  } else if ("focus" in m) cardState.focused = m.focus;
  else if ("menu" in m) {
    cardState.menu = m.menu;
    if (!m.menu) cardRelease();
  } else if ("act" in m && host && ACTS[m.act]) {
    try {
      (ACTS[m.act] as (h: CardHost, ...a: unknown[]) => void)(host, ...(m.args || []));
    } catch (e) {
      console.error(`the hover card's ${m.act}:`, e);
    }
  }
}
