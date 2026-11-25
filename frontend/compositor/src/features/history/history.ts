// THE HISTORY VIEW: the actor's history to look through and pick from -- its turns, grouped by the tasks ag split it
// into when the reader asks, each opening to its messages -- searched (history.py). What is picked is exported, or
// given to the Gatherer's model to summarize, or to make a memory or a skill of, with what the reader asks of it; what
// the model made is listed at the right, kept by the server (<home>/dashboard/extracts/). Drawn by React (its frame
// HistoryView.tsx, the panel Side.tsx), for the actor a pane shows; its outline fetched as data.ts says. Added among
// the panes' views (Chat's registry) through Chat's part of the page's core (core/features/chat.ts): a feature's
// TypeScript may not import another feature (application_layer/dashboard/DESIGN.md's Rules).
import type { Home } from "../../core/api/types";
import { chat, shell } from "../../core/features";
import { ICONS } from "../../core/page/icons";
import { SNAPSHOT, state } from "../../core/page/state";
import type { Pane } from "../../core/page/types";
import { loadOutline, outlineOf, setHistHost } from "./data";
import { drawHistory, outlineSignature } from "./mount";

/** What a view draws from for a pane (Chat's feeds): its outline's events. The pane is the page's: History reads only
 * the key of its actor. */
export interface OutlineFeed<P> {
  load(p: P): Promise<unknown>;
  data(p: P): { items: unknown[]; pending: unknown[]; earlier: boolean } | null;
  signature(p: P): unknown;
}

/** The view, as it is added (Chat's views.ts), drawn for an actor (its key) as the home has it. */
export interface HistView {
  id: string;
  name: string;
  feed: string;
  frame: string;
  chat: false;
  icon: string;
  description: string;
  render(): Node[];
  mount(ctx: { actor: string; info: { cwd?: string | null; harness?: string | null } }): Node;
}

/** What this module did as the page's script ran, in that order: app/start.ts runs it once every module is loaded. */
export function start(): void {
  // what its data asks of the page: the view shown, the page paused (no polling then)
  setHistHost({
    shown: () => shell.allPanes().some((p) => chat.chatView(p).id === "history"),
    paused: () => !!state.paused,
  });
  const outline: OutlineFeed<Pane> = {
    load: (p) => loadOutline(shell.paneKey(p)),
    data: (p) => {
      const h = outlineOf(shell.paneKey(p));
      return h ? { items: h.events, pending: [], earlier: false } : null;
    },
    signature: (p) => outlineSignature(shell.paneKey(p)),
  };
  chat.addFeed("outline", outline);
  if (SNAPSHOT) return;
  const view: HistView = {
    id: "history",
    name: "History",
    feed: "outline",
    frame: "hist",
    chat: false,
    icon: ICONS.history,
    description: "Search, export and summarize the history",
    render: () => [],
    mount: ({ actor, info }) =>
      drawHistory(
        {
          actor,
          home: state.home as Home | null,
          cwd: info.cwd || "",
          harness: info.harness || null,
          icons: ICONS as Record<string, string>,
          now: Date.now() / 1000,
        },
        "History",
      ),
  };
  chat.addView(view);
}

/** A value put in a URL's query (the list's modes.ts takes it from here). */
export const enc = encodeURIComponent;
