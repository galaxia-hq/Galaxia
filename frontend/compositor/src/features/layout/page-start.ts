// ------------------------------------------------------------------ start
// The page started, last of its modules: its Pause, its own pane's ×, the home followed (its first drawn whole), the
// work area placed, the apps read and their panels opened again, the "ago" texts redrawn.
import { AGO_MS, SNAPSHOT, state } from "../../core/page/state";
import { chromeActs, useChrome } from "../../core/store/chrome";
import { frames } from "../../core/page/frames";
import { refresh, render } from "./page-data";
import { connect } from "./page-stream";
import { home as homeCalls, layout } from "./provide";
import { apps } from "../apps/provide";
import { windowHere } from "./windows";

const $ = (id: string) => document.getElementById(id) as HTMLElement;

/** What this module did as the page's script ran, in that order: app/start.ts runs it once every module is loaded. */
export function start(): void {
  chromeActs({
    pause: () => {
      state.paused = !state.paused;
      useChrome.setState({ paused: state.paused }); // (its button says Resume: the App's, app/About.tsx)
      connect(); // (resumed: followed again, its first home drawn whole)
      if (state.paused) render();
    },
  });
  if (SNAPSHOT) useChrome.setState({ snapshot: true }); // (no Pause)
  $("pane-close").addEventListener("click", () => layout.closeHerePane());
  if (SNAPSHOT) $("pane-close").hidden = true; // (a page kept as it was: nothing else placed to show)
  $("pane-here").addEventListener("pointerdown", () => layout.focusPane(frames.here), true);
  layout.watchTop($("pane-head"), "here");
  if (SNAPSHOT) void refresh(true);
  else {
    $("main").classList.add("stale"); // dimmed till the first home has come (data.ts's firstHome)
    connect();
  }
  if (!SNAPSHOT) {
    layout.startPlacing(); // the work area placed from now on (features/layout/panes.js's placeWork)
    apps
      .load()
      .then(() => layout.restoreAppPanes())
      // (1.4: the screen's own places' apps, not waited for -- none in a window of its own: the main window's)
      .then(() => void (windowHere ? undefined : layout.placeSlots()))
      .then(() => {
        if (state.selected) layout.showActorsApp(...state.selected); // an app's actor selected before the apps were known
        if (state.home) homeCalls.renderAgents();
        layout.topChanged(); // the panes' buttons for the apps now known, the row as restored
      });
  }
  if (!SNAPSHOT)
    setInterval(() => {
      if (!state.paused) render();
    }, AGO_MS);
}
