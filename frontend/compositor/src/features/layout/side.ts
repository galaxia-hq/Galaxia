// THE LIST'S COLUMN (`.side`): the Sidebar's frame in it (slots.ts: the side slot's app, the list of actors), the page's
// its place -- its shape, kept in this browser: "list", or folded to a rail ("folded": the Sidebar's mode "compact",
// ui.set_mode asks it, ui.mode tells it); its width, and the rail's, dragged at its edge; and HIDDEN, whatever its shape,
// sliding out when wanted. Every actor full screen is the Monitor (apps/monitor: the overlay slot's app), opened and
// closed by the top bar's button (or Esc, or an actor picked there) -- whether it was open kept with the list's shape, so
// a reload opens it again. Under it, the panes stay as they are: their terminals not resized, nor typed into.
import { holdWhileMoving } from "../../core/page/held-frames";
import { followPress } from "../../core/page/press-drag";
import * as prefs from "../../core/prefs";
import * as store from "../../core/store/layout";
import { snap } from "./common";
import { carriedRow } from "./moves";
import { drawFullButton, drawHideButton } from "./SideButtons";
import { closeOverlay, openOverlay, overlayShown, placeSlots, sideShaped } from "./slots";
import * as native from "../apps/native";

const LIST_KEY = "ag-platform-list";
type Mode = "list" | "folded";
// (the list's shape and whether it is hidden: the layout's store's `list`)
const listMode = (): Mode => store.layoutState().list.mode;
const listHidden = (): boolean => store.layoutState().list.hidden;
const setList = (s: Partial<{ mode: Mode; hidden: boolean }>) =>
  store.setLayoutState({ list: { ...store.layoutState().list, ...s } });
function setListMode(to: string | null | undefined, keep = true): void {
  setList({ mode: to === "folded" ? "folded" : "list" });
  document.documentElement.classList.toggle("list-folded", listMode() === "folded");
  sideShaped(listMode() === "folded"); // (the Sidebar's frame told its shape)
  if (keep) keepShape();
}
/** The list's shape (the Sidebar's mode: "folded", its "compact"). */
export const listShape = (): Mode => listMode();
/** The list's shape set, as the Sidebar's frame asks it (ui.set_mode), and kept -> the shape it is in now. */
export function setListShape(to: string): Mode {
  setListMode(to);
  return listMode();
}
// THE MONITOR (apps/monitor), every actor full screen: the overlay's app (slots.ts), shown and closed by the top bar's
// button; whether it is open kept with the list's shape ({mode: "full", from: the shape}). Pressed before its panel is
// placed (the page just opened): shown once it is.
const MONITOR = "monitor";
const monitorOpen = (): boolean => overlayShown() === MONITOR;
const keepShape = () => prefs.keep(LIST_KEY, { mode: monitorOpen() ? "full" : listMode(), from: listMode() });
function showMonitor(): void {
  if (openOverlay(MONITOR)) return;
  void placeSlots().then(() => openOverlay(MONITOR));
}
const setFull = (full: boolean) => (full ? showMonitor() : closeOverlay());
// A column's width, dragged at its edge (grip): set as node's prop, at least min (its most: the stylesheet's max), kept
// under key; at(x) is the width the pointer at x gives. A double click: the stylesheet's width again.
function widthGrip(
  grip: HTMLElement,
  key: string,
  node: HTMLElement,
  prop: string,
  min: number,
  at: (x: number) => number,
) {
  const set = (w: number) =>
    w > 0 ? node.style.setProperty(prop, `${Math.round(Math.max(min, w))}px`) : node.style.removeProperty(prop);
  set(Number(prefs.text(key)));
  grip.addEventListener("pointerdown", (ev) => {
    if (ev.button !== 0) return;
    ev.preventDefault();
    const box = document.getElementById("panes")!;
    grip.classList.add("on");
    box.classList.add("resizing"); // the frames let the pointer by while it drags
    // the list's frame and the work area's keep their sizes while the pointer moves, each taking its box's once it
    // rests or the drag is over (core/page/held-frames.ts)
    const frames = holdWhileMoving(() => document.querySelectorAll<HTMLIFrameElement>(".layout iframe"));
    // (over however the drag ends: followPress)
    followPress(grip, ev, {
      move: (e) => {
        frames.moving();
        set(at(e.clientX));
      },
      end: () => {
        frames.end();
        grip.classList.remove("on");
        box.classList.remove("resizing");
        prefs.setText(key, String(parseInt(node.style.getPropertyValue(prop)) || ""));
      },
    });
  });
  grip.addEventListener("dblclick", () => {
    set(0);
    prefs.drop(key);
  });
}
// its buttons: hidden (or kept open), over the frame's top right corner (its fold the Sidebar's own); and every actor
// over the whole page (or back), in the top bar
/** What the hide button covers of the Sidebar's frame's top right, the list whole: 16px in from its right edge, 28px wide
 * (slots.css: where the page's own list had it, at the end of its head's row of buttons) -- the frame told it as its
 * corner (the kit's --ag-corner), so the head's buttons end right before it. Folded, the rail: it sits from the column's
 * middle, the frame's fold up to there (slots.css, apps/sidebar's frame.css), told no corner. */
export const HIDE_CORNER = 44;
function drawButtons() {
  const box = document.getElementById("list-btns");
  if (box) drawHideButton(box, listHidden(), setListHidden);
  const full = document.getElementById("top-full");
  if (full && !snap()) drawFullButton(full, monitorOpen(), setFull); // (a snapshot: no apps)
}
// THE LIST HIDDEN (its button; kept in this browser), whatever its shape (the list, the rail): out of the way at once,
// the panes the page's whole width, a thin edge at the page's left. The pointer on that edge, or on the top bar's counts
// (#top-totals: what the list is for), it slides out over the panes, and stays while the pointer is on it -- still or
// moving -- or on those counts, a popup of the Sidebar's (its menus, its card) or a row dragged from it;
// it slides back a moment after the pointer has left (the counts too: a moment to get from them down to the list, though
// the rail is narrower than where they sit). Where the pointer is, is asked of the page at its last place
// (elementFromPoint): a list slid in under a still pointer is under it, though the browser's own hover may not say so
// till it moves -- and a pointer over a frame (the Sidebar's own) moves unseen.
// Out over the panes, it floats over them (class "floats": features/apps/native.ts). In the ag app, a Browser's own page
// there is drawn over everything of the platform's, the list too, till the app has put it out of sight under a picture
// of it. So the list slides out once the pages under where it goes are out of sight (COVER_WAIT at the most), and they
// stay so till it has slid back (SLIDE_MS: its slide's time, features/layout/page.css). `peekAt`: "in"; "covering"
// (floating, the pages being put out of sight, it not out yet); "out" (list-peek); "back" (sliding back, the pages
// under it still covered).
const HIDE_KEY = "ag-platform-list-hidden",
  UNPEEK_MS = 300,
  SLIDE_MS = 160,
  COVER_WAIT = 400;
let peekTimer: ReturnType<typeof setTimeout> | undefined;
let peekAt: "in" | "covering" | "out" | "back" = "in",
  peekCancel = () => {},
  backTimer: ReturnType<typeof setTimeout> | undefined;
const pointerAt = { x: -1, y: -1 };
function setListHidden(on: boolean, keep = true): void {
  setList({ hidden: !!on });
  document.documentElement.classList.toggle("list-hidden", listHidden());
  peekList(false); // pressed to hide it: hidden now, out again at the edge
  drawButtons();
  if (keep) prefs.setText(HIDE_KEY, listHidden() ? "1" : "");
}
function peekList(on: boolean) {
  const root = document.documentElement,
    side = document.querySelector<HTMLElement>(".side")!;
  if (on && listHidden()) {
    if (peekAt === "covering") return; // (its way back kept: the pointer gone before it is out)
    clearTimeout(peekTimer);
    if (peekAt === "out") return;
    clearTimeout(backTimer);
    side.classList.add("floats");
    if (peekAt === "back") {
      peekAt = "out"; // (the pages under it covered still)
      root.classList.add("list-peek");
    } else {
      peekAt = "covering";
      peekCancel = native.onceUncovered(side, COVER_WAIT, () => {
        peekAt = "out";
        root.classList.add("list-peek");
      });
    }
    unpeekSoon(); // (left again at once, never come onto it: back too)
    return;
  }
  clearTimeout(peekTimer);
  peekCancel();
  root.classList.remove("list-peek");
  clearTimeout(backTimer);
  if (peekAt === "out" && listHidden()) {
    peekAt = "back";
    backTimer = setTimeout(() => {
      side.classList.remove("floats");
      peekAt = "in";
    }, SLIDE_MS);
  } else {
    side.classList.remove("floats");
    peekAt = "in";
  }
}
// in use: the pointer on it, a popup of the Sidebar's open (its card, a menu, a start box), a row dragged from it (the
// page carrying it: moves.ts's carriedRow) -- not the keys in its frame, which stay there once a row is pressed
function listInUse() {
  if (carriedRow() || document.querySelector(".app-popup[data-app=sidebar]:not(.waiting)")) return true;
  const at = pointerAt.x < 0 ? null : document.elementFromPoint(pointerAt.x, pointerAt.y);
  return !!(at && at.closest(".side, .list-edge, #top-totals, .app-popup"));
}
function unpeekSoon() {
  clearTimeout(peekTimer);
  peekTimer = setTimeout(() => {
    if (listInUse()) unpeekSoon();
    else peekList(false);
  }, UNPEEK_MS);
}
/** Once, as the page starts: the grips, the hidden list's edge and the counts that slide it out, its shape as left. */
export function start(): void {
  const side = document.querySelector<HTMLElement>(".side")!,
    root = document.documentElement;
  widthGrip(
    document.getElementById("side-grip")!,
    "ag-platform-side-width",
    root,
    "--side-w",
    200,
    (x) => x - side.getBoundingClientRect().left,
  );
  // the folded rail's own width (--rail-w), its right edge dragged as the list's is: 76px at the least, 360px at the most
  // (its grip, and the hidden list's edge, as the page's build drew them: app/Chrome.tsx)
  const railGrip = side.querySelector<HTMLElement>(":scope > .rail-grip")!;
  widthGrip(railGrip, "ag-platform-rail-width", root, "--rail-w", 76, (x) =>
    Math.min(360, x - side.getBoundingClientRect().left),
  );
  if (!snap()) {
    const edge = side.nextElementSibling as HTMLElement; // (.list-edge)
    const at = (ev: PointerEvent) => {
      pointerAt.x = ev.clientX;
      pointerAt.y = ev.clientY;
    };
    document.addEventListener("pointermove", at, { capture: true, passive: true });
    edge.addEventListener("pointerenter", (ev) => {
      at(ev);
      peekList(true);
    });
    edge.addEventListener("pointermove", (ev) => {
      at(ev);
      if (!root.classList.contains("list-peek")) peekList(true);
    });
    side.addEventListener("pointerleave", (ev) => {
      at(ev);
      if (listHidden()) unpeekSoon(); // (onto a frame: its last place)
    });
    side.addEventListener("focusin", () => peekList(true));
    side.addEventListener("focusout", () => {
      if (listHidden()) unpeekSoon();
    });
    // the counts at the top: out as at the edge (over the whole page, there is nothing to slide out)
    const totals = document.getElementById("top-totals")!;
    const peekHere = (ev: PointerEvent) => {
      at(ev);
      if (listHidden() && !overlayShown() && !root.classList.contains("list-peek")) peekList(true);
    };
    totals.addEventListener("pointerenter", peekHere);
    totals.addEventListener("pointermove", peekHere);
    totals.addEventListener("pointerleave", (ev) => {
      at(ev);
      if (listHidden()) unpeekSoon();
    });
    setList({ hidden: prefs.flag(HIDE_KEY) });
    root.classList.add("list-still"); // the page opened with it hidden: hidden, not sliding away
    root.classList.toggle("list-hidden", listHidden());
    requestAnimationFrame(() => requestAnimationFrame(() => root.classList.remove("list-still")));
  }
  // as the reader left it: its shape, and the Monitor over it if it was open (once its panel is placed)
  const v = prefs.json(LIST_KEY) as { mode?: string; from?: string } | null;
  setListMode(v && v.mode === "full" ? v.from : v && v.mode, false);
  drawButtons();
  window.addEventListener("ag-overlay", () => {
    drawButtons();
    keepShape();
  });
  if (v && v.mode === "full" && !snap()) showMonitor();
}
