// The monitor: every actor of the gatherers not hidden, a column for each group of the list that has any, side by side,
// Saved and Closed folded to a strip until opened, each column's fold kept in this browser -- and in each, a card for
// each actor (Monitor.tsx, from monitor-model.ts's model). It reaches the server through the page's `galaxia` alone, as
// it will in a frame of its own (DESIGN.md, "The end", step 8): the home followed with the system tier's home.watch --
// the fields it reads alone (MON_TOPICS), not the page's stream's home -- and what each card's turn did read with
// home.monitor, for the cards in view, again when the actor changes (monSig), at most every MON_GAP ms. What the page
// around it does for it are the page's own system calls, answered here as the page answers a frame's: a card picked
// shown as a click on its row shows it (layout.show), what could not be done said (notify.say), what is shown -- to mark
// the cards open -- read as layout.watch tells it. A card is drawn again only where it changed, so an actor at work goes
// on as it was (its stage, its glyphs: on the page's clock).
import { applyHomePatch, PatchError } from "../../core/api/home-patch";
import type { HomeChange } from "../../core/api/types";
import { galaxia, layout, list, type Keys } from "../../core/features";
import { key } from "../../core/model/keys";
import * as prefs from "../../core/prefs";
import { L, inPane, snap } from "./link";
import { LIST_HOST } from "./list-host";
import { listMode, leaveFull } from "./modes";
import { drawMonitor, forget } from "./modes-mount";
import type { MonitorHost } from "./Monitor";
import { buildMonitor, type MonData } from "./monitor-model";
import { everySeen } from "./seen-model";
import { statusOf } from "./status";
import type { Actor, ListCtx, ListHome } from "./types";

/** The home's fields the monitor reads (home.watch's `topics`): the groups and their actors; the reader's choices of
 * them -- hidden, named, saved, filed in folders --; what the reader has seen (an actor's Finished); the harnesses'
 * names and marks. */
export const MON_TOPICS = ["gatherers", "hiding", "titles", "saved", "folders", "seen", "harness_info"];
const MON_FOLD_KEY = "ag-dashboard-monitor-folded",
  MON_GAP = 1000,
  MON_BATCH = 24;
const monFolded = new Set((prefs.list(MON_FOLD_KEY) as string[] | null) || ["Saved", "Closed"]);
const mon = {
  /** the home as home.watch has made it (null: none yet), and its version */
  home: null as ListHome | null,
  v: null as unknown,
  watching: false,
  got: new Map<string, { sig: string; data: MonData | null }>(),
  visible: new Set<string>(),
  timer: undefined as ReturnType<typeof setTimeout> | undefined,
  busy: false,
  last: -Infinity,
  seen: null as IntersectionObserver | null,
};
// What the monitor's derivations read: its own home (home.watch's); what the reader has seen of it, the home's `seen`
// (before any dashboard kept a look, every actor taken as seen); no turn opened ahead of ag (Chat's own, not the home's).
let seenFor: { home: ListHome | null; at: Record<string, number> } = { home: null, at: {} };
function seenOf(home: ListHome): Record<string, number> {
  if (seenFor.home === home) return seenFor.at;
  const at: Record<string, number> = {};
  for (const [g, chs] of Object.entries(home.seen || {}))
    for (const [c, last] of Object.entries(chs)) at[key(g, c)] = last;
  seenFor = { home, at: home.seen === null ? everySeen(home, at) : at };
  return seenFor.at;
}
const MON_CTX: ListCtx = {
  get home() {
    return mon.home!;
  },
  get snapshot() {
    return snap();
  },
  now: () => Date.now() / 1000,
  get seenAt() {
    return seenOf(mon.home!);
  },
  opened: () => false,
  apps: () => [],
};
const monSig = (a: Actor) => `${a.last}|${a.events}|${statusOf(MON_CTX, a)[0]}`;

/** Each actor of a home given its key (one no change reached: the one keyed before). */
function keyed(home: ListHome): ListHome {
  for (const g of home.gatherers || []) for (const a of g.agents || []) a.key ??= key(g.name, a.channel);
  return home;
}
/** The home followed from now on (none in a snapshot, nor in a pane's page): home.watch's items -- the home whole, then
 * its changes -- each drawn while the monitor is shown. Changes that don't fit: the stream opened again. */
export function followHome(): void {
  if (mon.watching || snap() || inPane()) return;
  mon.watching = true;
  const open = () => {
    let mine = false;
    const s = galaxia.system.home.watch({ topics: MON_TOPICS }, (item) => {
      const it = item as { home?: ListHome; v?: unknown; base?: unknown; changes?: HomeChange[] };
      if (it.home) mon.home = keyed(it.home);
      else {
        if (!mon.home || !it.changes || it.base !== mon.v) return void ((mine = true), s.close());
        try {
          mon.home = keyed(applyHomePatch(mon.home, it.changes));
        } catch (e) {
          if (!(e instanceof PatchError)) throw e;
          return void ((mine = true), s.close());
        }
      }
      mon.v = it.v;
      renderMonitor();
    });
    void s.done.then((e) => setTimeout(open, mine && !e ? 0 : 1000));
  };
  open();
}
/** Left: nothing in view; what was read stays, for coming back. */
export function monForget(): void {
  forget(document.getElementById("monitor")!);
  if (mon.seen) mon.seen.disconnect();
  mon.seen = null;
  mon.visible.clear();
}
function foldSection(name: string) {
  if (monFolded.has(name)) monFolded.delete(name);
  else monFolded.add(name);
  prefs.keep(MON_FOLD_KEY, [...monFolded]);
  renderMonitor();
}
const keysOf = (ev: { altKey: boolean; shiftKey: boolean; ctrlKey: boolean; metaKey: boolean }): Keys => ({
  alt: ev.altKey,
  shift: ev.shiftKey,
  ctrl: ev.ctrlKey,
  meta: ev.metaKey,
});
/** A card's actor shown as a click on its row shows it (layout.show, as the page answers it), the monitor left first;
 * not shown (gone since), said (notify.say's). */
function show(g: string, c: string, keys: Keys) {
  leaveFull();
  list.showItem(g, c, keys, null).catch((e: Error) => layout.paneNote(`Not shown: ${e.message}`));
}
// what the monitor calls of the page (Monitor.tsx's MonitorHost): made once, so its cards are drawn again only when what
// they show changes
let monHost: MonitorHost | null = null;
const MON_HOST = (): MonitorHost =>
  (monHost ??= {
    ...LIST_HOST,
    ctx: MON_CTX,
    folderIcon: L.helpers.ICONS.folder,
    observe: (n) => {
      if (mon.seen) mon.seen.observe(n);
    },
    unobserve: (n, k) => {
      if (mon.seen) mon.seen.unobserve(n);
      mon.visible.delete(k);
    },
    foldSection,
    show: (g, a, ev) => show(g.name, a.channel, keysOf(ev)),
    // a Mac's Ctrl+click (a right click, no click after it): beside the one shown, as the list's rows open it
    showBeside: (g, a, ev) => {
      if (!L.helpers.MAC || !ev.ctrlKey || snap()) return;
      ev.preventDefault();
      show(g.name, a.channel, { ctrl: true });
    },
    avatarMode: () => L.helpers.avatarMode,
    permissionVerb: (asking) => L.chat.permissionVerb(asking),
    taskKind: (k) => (L.chat.TASK_KINDS[k as string] || k) as string,
    fileKinds: L.files.FILE_KINDS,
  });
/** What the page shows, as layout.watch tells it: the actor in focus, and those open in a pane. */
function viewNow(): { focused: [string, string] | null; open: [string, string][] } {
  const s = layout.shown().shown;
  const f = s.find((i) => i.focus);
  return { focused: f ? [f.group, f.item] : null, open: s.map((i): [string, string] => [i.group, i.item]) };
}
export function renderMonitor(): void {
  if (listMode !== "full") return;
  followHome();
  if (!mon.home) return;
  if (!snap() && !mon.seen && "IntersectionObserver" in window)
    mon.seen = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          const k = (e.target as HTMLElement).dataset.key!;
          if (e.isIntersecting) mon.visible.add(k);
          else mon.visible.delete(k);
        }
        monFetch();
      },
      { rootMargin: "200px 0px" }, // the page's: each column scrolls on its own
    );
  drawMonitor(
    document.getElementById("monitor")!,
    buildMonitor(MON_CTX, viewNow(), { folded: monFolded, got: mon.got, avatarMode: L.helpers.avatarMode }),
    MON_HOST(),
  );
  monFetch();
}
// What each card in view shows of its actor's turn, read for those changed since (MON_BATCH at a time).
function monFetch(soon = 150) {
  if (snap() || listMode !== "full" || mon.timer || mon.busy) return;
  mon.timer = setTimeout(monLoad, Math.max(soon, MON_GAP - (performance.now() - mon.last)));
}
async function monLoad() {
  mon.timer = undefined;
  const home = mon.home;
  if (listMode !== "full" || !home) return;
  const stale: { k: string; sig: string; ask: [string, string, string | null] }[] = [];
  for (const g of home.gatherers)
    for (const a of g.agents) {
      const k = key(g.name, a.channel),
        had = mon.got.get(k);
      if (mon.visible.has(k) && (!had || had.sig !== monSig(a)))
        stale.push({ k, sig: monSig(a), ask: [g.name, a.channel, a.cwd || null] });
    }
  if (!stale.length) return;
  const batch = stale.slice(0, MON_BATCH);
  mon.busy = true;
  mon.last = performance.now();
  try {
    const got = (await galaxia.system.home.monitor(batch.map((b) => b.ask))) as { actors?: MonData[] };
    batch.forEach((b, i) => {
      const d = (got.actors || [])[i];
      mon.got.set(b.k, { sig: b.sig, data: d && !d.error ? d : null });
    });
  } catch {
    for (const b of batch) mon.got.set(b.k, { sig: b.sig, data: (mon.got.get(b.k) || { data: null }).data || null }); // tried again once it changes
  } finally {
    mon.busy = false;
  }
  renderMonitor();
  if (stale.length > batch.length) monFetch(0);
}
