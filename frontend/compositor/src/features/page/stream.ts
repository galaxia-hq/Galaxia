// The server's stream of the home: `home` at once, then each time it changes (the server is woken by ag's
// notifications) -- as `home-patch`, the changes to the one before, made into the whole home here (core/store/home.ts),
// or, where they can't be, the stream opened again for the home whole. It reconnects by itself, as an EventSource
// does, and a new stream starts with both again, so nothing is missed while it was down. Closed while paused. It goes
// on the page's one WebSocket with its other streams (src/core/api/stream.ts), not on one of the six connections a
// browser keeps open to a server. The home alone (`agent=0`): what an actor's pane shows -- its conversation (Chat's
// backend's), what ag recorded of its calls (agents.view) -- Chat's panel follows itself (apps/chat), so the stream is
// the same whichever actors the panes show, and is not opened again as they change.
import { stream } from "../../core/api/stream";
import { SyncedHome } from "../../core/store";
import { SNAPSHOT, panes, state } from "../../core/page/state";
import type { PageHome } from "../../core/page/types";
import { render, setLive } from "./data";
import { link } from "./link";

/** The page's stream opened (again: `fresh`, the home asked for whole), if it is not open (none while paused). */
export function connect(fresh = false): void {
  if (state.stream && !fresh && !state.paused) return; // (the home alone: whatever the panes show)
  if (state.stream) {
    state.stream.close();
    state.stream = null;
  }
  if (SNAPSHOT || state.paused) return;
  const es = stream("/api/stream?agent=0");
  state.stream = es;
  const mine = () => state.stream === es;
  const data = (ev: Event) => (ev as MessageEvent<string>).data;
  const synced = new SyncedHome(); // the home as this stream sent it
  es.addEventListener("home", (ev) => {
    if (mine()) streamTake("home", data(ev), mine, synced);
  });
  es.addEventListener("home-patch", (ev) => {
    if (mine()) streamTake("home-patch", data(ev), mine, synced);
  });
  es.addEventListener("open", () => {
    if (mine()) render();
  });
  es.addEventListener("error", () => {
    if (mine() && !state.paused) setLive("Reconnecting…");
  });
}

// What the stream says, one message at a time, in order: the home, whole or its changes made into it by `synced`.
let streamQueue = Promise.resolve();
export function streamTake(
  name: string,
  data: unknown,
  mine: () => boolean = () => true,
  synced: SyncedHome | null = null,
): void {
  streamQueue = streamQueue.then(async () => {
    if (!mine() || state.paused) return;
    try {
      const got = typeof data === "string" ? JSON.parse(data) : data;
      if (name !== "home" && name !== "home-patch") return;
      const made = name === "home-patch" ? synced && synced.patch(got) : synced ? synced.whole(got) : got;
      if (!made) {
        connect(true); // not made from the home this stream sent: the stream again, for the home whole
        return;
      }
      const home = made as PageHome;
      link.home.takeHome(home);
      if (!panes.checked) link.layout.restorePanes(); // (come before refresh's answer: what the page kept, first)
      if (!state.selected) {
        // the first agent to appear: shown
        const first = home.gatherers.find((g) => g.agents.length);
        if (first) {
          state.selected = [first.name, link.home.firstAgent(first)!.channel];
          link.layout.setAutoShown(link.layout.taskKey(...state.selected)); // shown by itself: the tab's as if empty (features/layout/panes.js's viaTabs)
          link.layout.showActorsApp(...state.selected); // an app's actor: its panel above (features/apps/app-actors.ts)
          render(true);
        }
      }
      link.layout.startTabs(); // the tab shown as it was left (features/layout/panes.js)
      render();
    } catch (err) {
      setLive(`Not updated: ${(err as Error).message}`);
    }
  });
}
