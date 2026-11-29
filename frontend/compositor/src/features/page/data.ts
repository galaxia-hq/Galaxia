// ------------------------------------------------------------------ data
// The page's data and its draws: the home (as the page follows it: stream.ts; read now where the page can't wait for
// the follow's next, or a snapshot's); and the page drawn from
// it -- the parts of it that read the home (the top bar's counts, the work area's blocks, the tabs' marks: the layout's
// home-drawn.ts) and each pane (its panel told what it shows: Chat's draws the rest), only where what each draws from
// changed (render), and the page's state said in the settings panel (setLive). What it draws is the features' (./link.ts).
import { galaxia } from "../../core/features";
import { SNAPSHOT, state } from "../../core/page/state";
import { layoutState } from "../../core/store/layout";
import { clock } from "@galaxia/ui/format";
import { signature } from "../../core/page/dom";
import type { PageHome, Pane } from "../../core/page/types";
import { link } from "./link";
import { startLook } from "./look";
import { drawPane } from "./main-view";
import { allPanes, paneSel } from "./pane-view";

let hidingMoved = false;
/** The home taken: the groups this browser hid, kept here before the server kept them, moved there once. */
async function took(home: PageHome): Promise<void> {
  link.home.takeHome(home);
  if (!hidingMoved) {
    hidingMoved = true;
    await link.home.moveHidingToServer();
  }
}
/** The home read now (the system tier's home.read: one made a moment ago, which the follow has not brought yet), and
 * taken; a snapshot's, its own. */
export async function loadHome(): Promise<void> {
  await took(SNAPSHOT ? SNAPSHOT.home : ((await galaxia.system.home.read()) as unknown as PageHome));
}
/** What the home's parts were last drawn from (`drawn.agents`, the layout's home-drawn.ts keeps it), so a home that
 * brings them nothing new draws nothing. Not the clock: only what the time decides, the groups hidden for being
 * inactive (`staleNames`). */
export const drawn: { agents: string | null } = { agents: null };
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
    link.home.staleNames(),
  ]);
};
/** The home and the page's own pane's actor loaded again, and drawn (`userAction`: dimmed while it loads, and drawn
 * whole). */
export async function refresh(userAction = false): Promise<void> {
  const main = document.getElementById("main") as HTMLElement;
  if (userAction) main.classList.add("stale"); // dimmed only while what the reader asked for loads
  try {
    await loadHome();
    shown(userAction);
  } catch (err) {
    setLive(`Not updated: ${(err as Error).message}`);
  } finally {
    main.classList.remove("stale");
  }
}
/** The page's first home (the follow's, stream.ts) taken and drawn whole. */
export function firstHome(home: PageHome): void {
  void took(home);
  shown(true);
  document.getElementById("main")?.classList.remove("stale");
}
/** The home taken drawn: what the page kept restored, the first actor shown if none is, its tab as it was left. */
function shown(userAction: boolean): void {
  const home = state.home as PageHome;
  if (!layoutState().checked) link.layout.restorePanes();
  if (!state.selected) {
    const first =
      home.gatherers.find((g) => g.agents.length && !link.home.isHidden(g)) ||
      home.gatherers.find((g) => g.agents.length);
    if (first) {
      state.selected = [first.name, link.home.firstAgent(first)!.channel];
      link.layout.setAutoShown(link.layout.taskKey(...state.selected)); // shown by itself: the tab's as if empty (features/layout/panes.js's viaTabs)
    }
  }
  if (state.selected) link.layout.showActorsApp(...state.selected); // an app's actor (features/apps/app-actors.ts): its panel above
  link.layout.startTabs(); // the tab shown as it was left (features/layout/panes.js)
  render(userAction);
}
/** What changed since the last draw drawn (everything, for what the reader asked for). */
export function render(userAction = false): void {
  if (!state.home) return;
  if (userAction || listSignature() !== drawn.agents) link.home.renderAgents();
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
  startLook(); // the page's look, as kept, and the settings panel's buttons
}

export { earlierTurns, setAbout, setAvatarMode, setEarlierTurns, setTheme } from "./look";
