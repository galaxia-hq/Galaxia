// ------------------------------------------------------------------ data
// The page's data and its draws: the home (read once, then as the stream sends it: stream.ts); and the page drawn from
// it -- the list and each pane (its panel told what it shows: Chat's draws the rest), only where what it draws from
// changed (render), and the page's state said in the settings panel (setLive). What it draws is the features' (link.ts:
// the list, the panes).
import { SNAPSHOT, panes, state } from "../../core/page/state";
import { clock } from "@galaxia/ui/format";
import { signature } from "../../core/page/dom";
import type { PageHome, Pane } from "../../core/page/types";
import { fitBox } from "./box";
import { link } from "./link";
import { startLook } from "./look";
import { drawPane } from "./main-view";
import { allPanes, paneSel } from "./pane-view";

let hidingMoved = false;
/** The home: read once by the page (every pane draws from it), then as the stream sends it. */
export async function loadHome(): Promise<void> {
  let home = SNAPSHOT ? SNAPSHOT.home : null;
  if (!home) {
    const r = await fetch("/api/home", { cache: "no-store" });
    if (!r.ok) throw new Error(`/api/home: ${r.status}`);
    home = (await r.json()) as PageHome;
  }
  link.list.takeHome(home);
  if (!hidingMoved) {
    hidingMoved = true;
    await link.list.moveHidingToServer();
  }
}
/** What was last drawn, so an update that brings nothing new draws nothing: no flash, and an open table, a scrolled list
 * or a tooltip stays as it is -- the list's here, each pane's in its record (`drawn`: pane-view.ts). */
export const drawn: { agents: string | null } = { agents: null };
/** What the list draws from: kept as `drawn.agents` by renderAgents whoever calls it -- a home, or the reader's own
 * action, which draws at once -- so a home that only confirms that action draws nothing anew (a row drawn again under
 * the pointer as the reader presses it to drag starts no drag). Not the clock: its "ago" texts count where they are, as
 * every `data-ago` does (@galaxia/ui's clocks.ts), and a redraw for them alone would take the keyboard's place in the list
 * away every 30 s -- only what the time decides, the groups hidden for being inactive (`staleNames`). */
export const listSignature = (): string => {
  const h = state.home as PageHome;
  return signature([
    h.gatherers,
    h.hook_servers,
    h.hiding,
    h.titles,
    h.saved,
    h.folders,
    h.gatherer_folders,
    h.places,
    h.tasks,
    h.seen,
    h.harnesses,
    link.layout.paneSig(),
    link.list.staleNames(),
  ]);
};
/** The list drawn again only if what it draws from changed since: after an action's answer, which mostly says what the
 * page guessed and drew already -- a list drawn anew for nothing, as a drag begins, loses its row. */
export const redrawList = (): void => {
  if (listSignature() !== drawn.agents) link.list.renderAgents();
};
/** The home and the page's own pane's actor loaded again, and drawn (`userAction`: dimmed while it loads, and drawn
 * whole). */
export async function refresh(userAction = false): Promise<void> {
  const main = document.getElementById("main") as HTMLElement;
  if (userAction) main.classList.add("stale"); // dimmed only while what the reader asked for loads
  try {
    await loadHome();
    const home = state.home as PageHome;
    if (!panes.checked) link.layout.restorePanes();
    if (!state.selected) {
      const first =
        home.gatherers.find((g) => g.agents.length && !link.list.isHidden(g)) ||
        home.gatherers.find((g) => g.agents.length);
      if (first) {
        state.selected = [first.name, link.list.firstAgent(first)!.channel];
        link.layout.setAutoShown(link.layout.taskKey(...state.selected)); // shown by itself: the tab's as if empty (features/layout/panes.js's viaTabs)
      }
    }
    if (state.selected) link.layout.showActorsApp(...state.selected); // an app's actor (features/apps/app-actors.ts): its panel above
    link.layout.startTabs(); // the tab shown as it was left (features/layout/panes.js)
    render(userAction);
  } catch (err) {
    setLive(`Not updated: ${(err as Error).message}`);
  } finally {
    main.classList.remove("stale");
  }
}
// Draw what changed since the last draw (everything, for what the reader asked for). An update that comes while the
// reader types in a box of the page's own (the list's, a new tab's) waits TYPING_MS after a key.
const TYPING_MS = 300;
let lastKey = 0,
  heldDraw: ReturnType<typeof setTimeout> | null = null;
export function render(userAction = false): void {
  if (!state.home) return;
  const since = performance.now() - lastKey;
  if (!userAction && since < TYPING_MS) {
    if (!heldDraw)
      heldDraw = setTimeout(
        () => {
          heldDraw = null;
          render();
        },
        TYPING_MS - since + 10,
      );
    return;
  }
  // not while a form in the list is open, which a redraw would empty
  if ((userAction || listSignature() !== drawn.agents) && !((state.adding || state.renaming) && !userAction))
    link.list.renderAgents();
  for (const p of allPanes()) {
    // each pane, drawn again if what it shows changed
    if (userAction || mainSignature(p) !== p.drawn.main) drawPane(p);
    link.layout.drawWho(p);
  }
  setLive(
    SNAPSHOT
      ? `Snapshot · ${clock(state.home.now, true)}`
      : state.paused
        ? "Paused"
        : !state.stream
          ? "Connecting…"
          : state.stream.readyState === EventSource.OPEN
            ? `Live · updated ${clock(Date.now() / 1000)}`
            : "Reconnecting…",
  );
}
/** What a pane shows, as its panel is told it: drawn again (told again) only when it changed -- its actor, its view,
 * minimized or not, able to be or not, which pane is in focus (Chat's panel draws the rest itself, from its own). */
export const mainSignature = (p: Pane): string => {
  const { layout } = link;
  return signature([paneSel(p), p.view, layout.chatMin(p), layout.canMinimize(p), layout.focusedPane() === p]);
};
/** The page's state, in the settings panel: its dot green while live, amber paused, red on an error; the logo's title
 * says it. */
export const setLive = (text: string): void => {
  (document.getElementById("live") as HTMLElement).textContent = text;
  const st = /^Live/.test(text) ? "live" : text === "Paused" ? "paused" : /^Not /.test(text) ? "error" : "";
  for (const n of document.querySelectorAll<HTMLElement>(".state-dot")) n.dataset.state = st; // the settings panel's
  (document.getElementById("about-btn") as HTMLElement).title = `Settings · ${text}`;
};
/** What this module did as the page's script ran, in that order: app/start.ts runs it once every module is loaded. */
export function start(): void {
  document.addEventListener(
    "input",
    (ev) => {
      // a box of the page's own (a new tab's): the page's draws held while it is typed in (render)
      const box = ev.target as HTMLTextAreaElement | null;
      if (box && box.id === "composer-text") lastKey = performance.now();
    },
    true,
  );
  startLook(); // the page's look, as kept, and the settings panel's buttons
}

export { fitBox };
export { earlierTurns, setAbout, setAvatarMode, setEarlierTurns, setTheme } from "./look";
