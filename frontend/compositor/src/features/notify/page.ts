// The page's side of what wants the reader (notify.ts works it out and says it, from the home it follows itself):
//
//   - its host here: what the page shows (the layout's), the reader's choices (kept in this browser, HEED_KEY: the
//     settings' "Notifications"), an app's notification opened, an actor shown, the computer's notification (the page's
//     own: it needs the reader's leave once, in a browser -- the desktop app gives it -- asked from the settings,
//     Leave.tsx), a word said, and the pop-ups in a box of the page's (#pops, a mount of the page's root);
//   - an app's notification opened (`openNotice`: the system tier's notify.open, a card's click): the app's panel shown
//     (selected, as its row's click does) and handed where it said (its galaxia.notices.onOpen);
//   - one dismissed by the reader from the list (`dismissNotice`: a card's ×), gone from the list at once (`dropGone`)
//     and settled (notify.settle).
//
// An app's notification is listed until the reader looks at the app (features/list/seen.ts: its panel shown, the page
// in front), the app clears it, or the reader dismisses it. What it asks of the list, the panes, the apps' host and the
// page's shell: their parts of the page's core (core/features/).
import { failure } from "@galaxia/protocol";
import { galaxia, layout, list, shell } from "../../core/features";
import * as prefs from "../../core/prefs";
import { SNAPSHOT, panes, state } from "../../core/page/state";
import type { AppNotice, PageHome } from "../../core/page/types";
import { mountIn } from "../../core/ui/mounts";
import { drawLeave } from "./Leave";
import { startNotify, type Heed } from "./notify";

const HEED_KEY = "ag-dashboard-notify";
const heed = (() => {
  const v: Heed = { actors: true, system: true };
  const k = (prefs.json(HEED_KEY) || {}) as Record<string, unknown>;
  for (const n of Object.keys(v) as (keyof Heed)[]) if (typeof k[n] === "boolean") v[n] = k[n] as boolean;
  return v;
})();
const canSay = () => "Notification" in window && Notification.permission === "granted";

/** One of an app's notifications open in the page's home (its id, or its key). */
function noticeOf(g: string, id: string, which: string): AppNotice | null {
  const group = state.home?.gatherers.find((x) => x.name === g);
  const open = ((group?.apps || {})[id]?.notices || []) as AppNotice[];
  return open.find((x) => x.id === which) || open.find((x) => x.key === which) || null;
}

/** An app's notification opened: the app's panel shown (selected, as its row's click does) and handed where it said. */
export async function openNotice(gname: string, id: string, n: AppNotice): Promise<void> {
  let o = list.appInfo(gname, id);
  if (!o) {
    await list.readApps(gname, true);
    o = list.appInfo(gname, id);
  }
  if (!o) return layout.paneNote("That app is closed");
  await list.selectApp(gname, o);
  const p = panes.apps.find((q) => q.instance.id === id);
  if (p) p.panel.intent("notice", { id: n.id, where: n.where === undefined ? null : n.where });
}
/** The notification `which` (its id, or its key) of instance `id` opened; refused (not_found) where the home has none
 * such open (the system tier's notify.open). */
export async function openNoticeOf(g: string, id: string, which: string): Promise<void> {
  const n = noticeOf(g, id, which);
  if (!n) throw failure("not_found", `${which}: no such notification open of ${id}`);
  await openNotice(g, id, n);
}

// Each group's apps' notifications as a home had them: those dismissed here taken out of them. A home made from the
// stream's changes has the apps no change reached as the home before had them (core/store/home.ts): what was taken out
// of them is still the server's.
const goneNotices = new Set<string>(); // dismissed here: left out of the homes until the server has it so
const droppedFrom = new WeakMap<object, Set<string>>();
/** `home`'s notifications without those dismissed here (`gone`: a home read before the server had it so); those it no
 * longer has, forgotten from `gone`. */
export function dropGoneIn(home: PageHome | null, gone: Set<string>): void {
  if (!home || !gone.size) return;
  const still = new Set<string>();
  for (const g of home.gatherers) {
    const apps = g.apps || {};
    const dropped = droppedFrom.get(apps) || new Set<string>();
    droppedFrom.set(apps, dropped);
    for (const k of dropped) if (gone.has(k)) still.add(k);
    for (const [id, got] of Object.entries(apps)) {
      for (const n of got.notices || [])
        if (gone.has(n.id)) {
          still.add(n.id);
          dropped.add(n.id);
        }
      got.notices = (got.notices || []).filter((n) => !gone.has(n.id));
      if (!got.notices.length) delete apps[id];
      else got.last = Math.max(...got.notices.map((n) => n.at || 0)) || null;
    }
  }
  for (const k of [...gone]) if (!still.has(k)) gone.delete(k);
}
/** A home's notifications without those dismissed here (a home read before the server had it so). */
export const dropGone = (home: PageHome | null): void => dropGoneIn(home, goneNotices);
/** One dismissed by the reader: gone from the list at once, and settled on the server (its `app_notice_settled`). */
export async function dismissNotice(gname: string, id: string, n: AppNotice): Promise<void> {
  goneNotices.add(n.id);
  dropGone(state.home);
  list.changed();
  try {
    await galaxia.system.notify.settle(gname, id, n.id);
  } catch (err) {
    goneNotices.delete(n.id);
    shell.setLive(`Not dismissed: ${(err as Error).message}`);
  }
}

// The settings' "Notifications": actors' pop-ups on or off, the computer's too or not -- and, in a browser that has not
// given its leave, a button asking for it (Leave.tsx)
function setHeed(what: keyof Heed, on: boolean, keep = true) {
  heed[what] = on;
  if (keep) prefs.keep(HEED_KEY, heed);
  drawHeed();
}
function drawHeed() {
  for (const b of document.querySelectorAll<HTMLElement>("[data-heed]")) {
    const [what, v] = (b.dataset.heed as string).split(":");
    b.setAttribute("aria-pressed", String(heed[what as keyof Heed] === (v === "on")));
  }
  drawLeave(heed.system);
}

/** A notification on the computer: the page's own, with the reader's leave. */
function sayOnComputer(title: string, body: string, tag: string, clicked: () => void) {
  if (!canSay()) return;
  try {
    const n = new Notification(title, { body, tag });
    n.onclick = () => {
      n.close();
      window.focus();
      const app = (window as unknown as { agApp?: { raise?: () => void } }).agApp;
      if (app && app.raise) app.raise();
      clicked();
    };
  } catch {
    /* this browser says none from a page */
  }
}

/** What this module did as the page's script ran, in that order: app/start.ts runs it once every module is loaded. */
export function start(): void {
  if (SNAPSHOT) return;
  for (const id of ["notify-actors", "notify-system"])
    document.getElementById(id)?.addEventListener("click", (ev) => {
      const b = (ev.target as Element).closest<HTMLElement>("[data-heed]");
      if (!b) return;
      const [what, v] = (b.dataset.heed as string).split(":");
      setHeed(what as keyof Heed, v === "on");
    });
  drawHeed();
  window.addEventListener("focus", () => {
    if (state.home) list.markSeen(); // the page in front: what its panels show, seen
  });
  const box = document.createElement("div");
  document.body.append(box);
  const mount = mountIn(box);
  startNotify({
    galaxia,
    origin: "",
    followShown: (fn) => {
      fn(layout.shown());
      return layout.onShown(() => fn(layout.shown()));
    },
    heed: () => heed,
    openNotice: openNoticeOf,
    showActor: async (g, c) => layout.pick(g, c), // as a plain click: where its task is open
    sayOnComputer,
    say: (text) => layout.paneNote(text),
    pops: { box, render: (element) => mount.render(element) },
  });
}
