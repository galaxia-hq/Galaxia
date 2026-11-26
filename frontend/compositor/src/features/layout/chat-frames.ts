// EACH AGENT PANE, CHAT'S PANEL: the pane's view drawn by the app whose manifest's [panel] slot is "agent" (apps/chat:
// Galaxia's first party Chat) in a frame of its own, in place of the page's own drawing of it. The pane stays the
// layout's item -- its actor (`group\0channel`), in its task, its tab, its arrangement, its view kept -- and the frame is
// the pane's: one for each pane (the page's own one too, which shows the actor the list picks: the frame told it, not
// made anew), bound to no instance of the app's, told by the page which agent it shows and how (host.ts's AppPane:
// ui.pane), minimized by the layout's rules as any panel is (its own small form: ui.mode, ui.compact_height). What the
// panel asks of the page -- its pane closed, minimized, its view picked, a link opened, the keyboard -- comes back here.
//
// Not yet every pane's: while the page's own agent pane is still there (DESIGN.md, "The end", step 4c), this is the
// page's when it is asked for (`?chat-frame`, or localStorage `ag-chat-frame` "1") and the app is there.
import * as prefs from "../../core/prefs";
import { usePage } from "../../core/store/page";
import { appsSelection } from "./app-panels";
import { frameHooks } from "./app-hooks";
import { L, panes, snap } from "./link";
import { allPanes, focusedPane, focusPane } from "./open";
import { linkClicked } from "./pane-links";
import { pressedAway } from "./popups";
import { canMinimize, chatMin, setChatMin } from "./top";
import { closeHerePane, closePane, savePanes } from "./render";
import type { AppFrame, AppManifest, Instance, Pane } from "./types";

const FLAG = "ag-chat-frame";
const asked = (() => {
  try {
    return new URLSearchParams(location.search).has("chat-frame") || prefs.text(FLAG) === "1";
  } catch {
    return false;
  }
})();

/** The app that draws every agent's pane: the one in the agent slot (Chat), if the host found it whole. */
export const agentApp = (): AppManifest | null =>
  (L.appHost.found() as AppManifest[]).find((a) => a.slot === "agent" && !a.failed) || null;
/** Whether the agent panes are Chat's panels. */
export const framed = (): boolean => asked && !snap() && !!agentApp();

const frames = new Map<Pane, AppFrame>();

/** What an agent pane's panel is told of its pane (ui.pane's item). */
const paneSaid = (p: Pane) => ({
  group: p.g || null,
  channel: p.c || null,
  view: p.view || null,
  minimizable: canMinimize(p),
  alone: p === panes.here && !panes.others.length,
  focused: focusedPane() === p,
});

/** Its pane closed, as its × did: the page's own (its actor out of sight, the next pane's moved in), or one beside it. */
function closeOf(p: Pane): void {
  if (p === panes.here) void closeHerePane();
  else closePane(p);
}

/** Pane `p`'s panel: made the first time (its frame in the pane, over its own parts), and kept with the pane. */
function frameOf(p: Pane): AppFrame | null {
  const had = frames.get(p);
  if (had) return had;
  const app = agentApp();
  if (!app) return null;
  const instance = { id: "", app: app.name, gatherer: "", folder: null, title: "", data: {}, name: "" } as Instance;
  const base = frameHooks();
  const panel = L.newPanel(app, instance, {
    ...base,
    close: () => closeOf(p),
    openLink: (href) => {
      if (linkClicked(href, null, false, p)) return;
      window.open(href, "_blank", "noopener"); // a web page no app here takes: a tab of its own
    },
    selection: () => appsSelection(),
    pressed: () => {
      focusPane(p);
      pressedAway();
    },
    setMin: (on: boolean) => {
      setChatMin(p, on);
      return chatMin(p);
    },
    pane: () => paneSaid(p),
    setView: (view: string) => {
      p.view = view;
      if (p === panes.here) prefs.setText(L.views.CHAT_VIEW_KEY, view);
      else savePanes();
    },
    say: (text: string) => L.data.setLive(text),
    appsSaid: () =>
      (L.appHost.found() as AppManifest[]).map((a) => ({
        name: a.name,
        label: a.label,
        mark: a.mark ? `${location.origin}/apps/mark/${encodeURIComponent(a.name)}.svg` : null,
        asked: (a as { asked?: unknown }).asked || null,
      })),
  });
  p.node.classList.add("framed");
  p.node.append(panel.node);
  frames.set(p, panel);
  return panel;
}

/** Pane `p` drawn by its panel, if the agent panes are Chat's: its frame made if it has none, and told the pane as it
 * is now -> whether it was (the page draws nothing of its own in it then). */
export function framedPane(p: Pane): boolean {
  if (!framed()) return false;
  const panel = frameOf(p);
  if (!panel) return false;
  panel.paneChanged();
  return true;
}
/** Pane `p` minimized or whole again, as the layout says: its panel told (its mode; whether it can be). */
export function framedMin(p: Pane): void {
  const panel = frames.get(p);
  if (panel) panel.minimized(chatMin(p), canMinimize(p));
}
/** The panes' panels told what changed of them (the pane in focus, another pane beside one). */
export function framesChanged(): void {
  for (const [p, panel] of frames) {
    if (!allPanes().includes(p)) continue;
    panel.paneChanged();
  }
}
/** A pane gone: its panel with it. */
export function frameGone(p: Pane): void {
  const panel = frames.get(p);
  if (!panel) return;
  frames.delete(p);
  panel.destroy();
  panel.node.remove();
}
/** The panes' panels told the actors changed (every group's: whom a message between actors names). */
export function framesActors(): void {
  for (const panel of frames.values()) panel.actorsChanged();
}
/** The pane `p`'s panel's frame given the keyboard (its message box, inside, takes it): what focusing its box was. */
export function focusFramed(p: Pane): boolean {
  const panel = frames.get(p);
  if (!panel) return false;
  panel.frame.focus();
  return true;
}
/** The message box of pane `p` focused: its panel's frame given the keys (the box inside takes them), else its own. */
export function focusBoxOf(p: Pane | null): void {
  if (!p) return;
  if (!focusFramed(p)) L.paneView.paneBox(p)?.focus();
}

// The page's own pane aimed at another actor (the list's pick: the page's selection): its panel told at once, in the
// task that picked it -- not with the page's draw, a frame later, which its panel's own draw would come a frame after.
usePage.subscribe((now, was) => {
  if (now.selected === was.selected) return;
  const p = panes.here,
    panel = p && frames.get(p);
  if (panel) panel.paneChanged();
});
