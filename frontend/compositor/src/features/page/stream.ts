// The server's stream of the home: `home` at once, then each time it changes (the server is woken by ag's
// notifications) -- as `home-patch`, the changes to the one before,
// made into the whole home here (core/store/home.ts), or, where they can't be, the stream opened again for the home
// whole. It reconnects by itself, as an EventSource does, and a new stream starts with both again, so nothing is
// missed while it was down. Reopened when the selection changes; closed while paused. A message for an agent no
// longer selected is dropped. It goes on the page's one WebSocket with its other streams (src/core/api/stream.ts), not
// on one of the six connections a browser keeps open to a server. What the actors the page shows are at is not on it:
// what Chat shows of each (`chat=0`) Chat follows itself through the page's `galaxia` (features/chat/watch.ts:
// agents.view), and what ag recorded of each actor's calls (`agent=0`) Details does (features/details/agent.ts), for
// the actors of the page's panes, handed to the panes showing it as it comes (agentCame).
import { stream } from "../../core/api/stream";
import { key, parse as parseKey } from "../../core/model/keys";
import { SyncedHome } from "../../core/store";
import { SNAPSHOT, panes, state } from "../../core/page/state";
import type { At, PageHome, Pane } from "../../core/page/types";
import { loadAgent, loadChat, render, setLive, takeAgent } from "./data";
import { link } from "./link";
import { allPanes } from "./pane-view";

/** The page's stream opened again: for the actor of its own pane and the other panes' (none while paused). */
export function connect(): void {
  if (state.stream) {
    state.stream.close();
    state.stream = null;
  }
  const sel = state.selected,
    also = SNAPSHOT || state.paused ? [] : link.layout.actorPanes(),
    framed = link.layout.framed(); // (Chat's panels follow their own agents)
  // each actor's calls, followed through the page's `galaxia` while the stream follows the home (none while paused) --
  // once what Chat shows of the actor picked has come and been drawn (Chat's own stream of it), or LOAD_WAIT_MS on: so
  // that the Chat of an actor just picked waits on no read of its calls
  const actors = framed ? [] : [...(sel ? [sel] : []), ...also.map((p) => [p.g, p.c])].map(([g, c]) => key(g!, c!));
  let followed = false;
  const follow = () => {
    if (!followed && (state.stream === es || !state.stream)) link.details.followAgents(actors, agentCame);
    followed = true;
  };
  if (SNAPSHOT || state.paused) {
    link.details.followAgents([], agentCame);
    return;
  }
  const q = [
    ...(sel ? [`gatherer=${encodeURIComponent(sel[0])}`, `channel=${encodeURIComponent(sel[1])}`] : []),
    ...(also.length ? [`also=${encodeURIComponent(JSON.stringify(also.map((p) => [p.g, p.c])))}`] : []),
    "chat=0",
    "agent=0",
  ];
  const es = stream("/api/stream?" + q.join("&"));
  state.stream = es;
  const mine = () => state.stream === es;
  const data = (ev: Event) => (ev as MessageEvent<string>).data;
  const synced = new SyncedHome(); // the home as this stream sent it
  es.addEventListener("home", (ev) => {
    if (mine()) streamTake("home", data(ev), mine, null, synced);
  });
  es.addEventListener("home-patch", (ev) => {
    if (mine()) streamTake("home-patch", data(ev), mine, null, synced);
  });
  if (sel && !framed) {
    void link.chat.viewCame(key(...sel)).then(follow); // (once it is drawn)
    setTimeout(follow, LOAD_WAIT_MS);
  } else follow();
  es.addEventListener("open", () => {
    if (mine()) render();
  });
  es.addEventListener("error", () => {
    if (mine() && !state.paused) setLive("Reconnecting…");
  });
}

// What the stream says, one message at a time, in order: the home (whole, or its changes made into it by `synced`) --
// and, taken in turn with it, what ag recorded of an actor's calls (`agent`, for the actor `sel`: Details' follow of
// it, agentCame).
let streamQueue = Promise.resolve();
export function streamTake(
  name: string,
  data: unknown,
  mine: () => boolean = () => true,
  sel: At | null = null,
  synced: SyncedHome | null = null,
): void {
  streamQueue = streamQueue.then(async () => {
    if (!mine() || state.paused) return;
    try {
      const got = typeof data === "string" ? JSON.parse(data) : data; // (a stream's text; Details' follow's, a value)
      if (name === "home" || name === "home-patch") {
        const made = name === "home-patch" ? synced && synced.patch(got) : synced ? synced.whole(got) : got;
        if (!made) {
          connect(); // not made from the home this stream sent: the stream again, for the home whole
          return;
        }
        const home = made as PageHome;
        link.list.takeHome(home);
        await loadedSoon(Promise.all(allPanes().map((p) => loadChat(p)))); // a session's state: its messages may have moved on too
        if (!panes.checked) link.layout.restorePanes(); // (come before refresh's answer: what the page kept, first)
        if (!state.selected) {
          // the first agent to appear: shown, and watched
          const first = home.gatherers.find((g) => g.agents.length);
          if (first) {
            state.selected = [first.name, link.list.firstAgent(first)!.channel];
            link.layout.setAutoShown(link.layout.taskKey(...state.selected)); // shown by itself: the tab's as if empty (features/layout/panes.js's viaTabs)
            link.layout.showActorsApp(...state.selected); // an app's actor: its panel above (features/apps/app-actors.ts)
            await loadAgent();
            render(true);
            connect();
          }
        }
        link.layout.startTabs(); // the tab shown as it was left (features/layout/panes.js)
      } else {
        // what ag recorded of an actor's calls (Details' follow of it, agentCame): kept with each pane showing it, and
        // what each pane's view draws from loaded again, as its agent changed
        const [g, c] = [sel![0], sel![1]];
        const ps = showing(g, c);
        if (!ps.length) return; // for an actor no longer shown
        await loadedSoon(Promise.all(ps.flatMap((p) => [takeAgent(got, p), loadChat(p)]))); // takeAgent keeps the agent at once
      }
      render();
    } catch (err) {
      setLive(`Not updated: ${(err as Error).message}`);
    }
  });
}

/** The panes showing actor `c` of `g`: this page's own, and the others'. */
const showing = (g: string, c: string): Pane[] => [
  ...(link.layout.isAt(state.selected, g, c) ? [panes.here as Pane] : []),
  ...link.layout.actorPanes().filter((p) => link.layout.isAt([p.g as string, p.c as string], g, c)),
];

/** What ag recorded of an actor's calls, as Details' follow of it brings it (link.details.followAgents): taken in turn
 * with the stream's messages, as its `agent` was. */
function agentCame(actor: string, agent: unknown): void {
  const { group, id } = parseKey(actor);
  streamTake("agent", agent, () => !state.paused, [group, id]);
}

// What a stream message loads besides what it says -- the conversation (loadChat), the context of the agent's newest call
// (takeAgent) -- waited on at most LOAD_WAIT_MS before what it says is drawn, then drawn again once it is loaded. A load
// held up never holds back the actor's status, which the stream brings itself: a browser keeps six connections to a
// server, and the page's streams (its own, a terminal's, the Editor's, its preview's) may hold them all, so a fetch waits
// for one to close -- Chat showed a turn done while its terminal, already streaming, worked on, until some stream closed.
// Messages after it are taken meanwhile, not waiting on loads of their own while one is held up (`held`): theirs would
// be too. A load finishes in its own time, and what it brought is drawn then.
const LOAD_WAIT_MS = 400;
let held = 0; // loads still under way past their wait
function loadedSoon(work: Promise<unknown>): Promise<void> {
  let now = "waiting"; // then "done" in time, or "late"
  const late = () => {
    if (now === "waiting") {
      now = "late";
      held++;
    }
  };
  const done = work
    .then(
      () => {},
      () => {},
    )
    .then(() => {
      if (now === "late") {
        held--;
        render();
      }
      now = "done";
    });
  if (held) {
    late();
    return Promise.resolve();
  }
  return Promise.race([
    done,
    new Promise<void>((r) =>
      setTimeout(() => {
        late();
        r();
      }, LOAD_WAIT_MS),
    ),
  ]);
}
