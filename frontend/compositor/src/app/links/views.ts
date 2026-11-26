// The page's side of the agent pane's other views' hosts (DESIGN.md, "The end", step 4a): what the History view asks of
// what is around it (features/history/host.ts), filled here, at the app's level, from the page's state and its other
// features' parts -- the one place the view meets the page. In Chat's frame (step 4c) this is what Chat's frame fills
// instead: its own view and ui.mode for `shown`, home.watch for `home`, and Chat's backend for the records -- which here
// are the page's routes over the server's extracts (application_layer/server/extracts.py), until that backend keeps them.
import { get, post } from "../../core/api/client";
import type { Home } from "../../core/api/types";
import { chat, shell } from "../../core/features";
import { state } from "../../core/page/state";
import { setHistHost, type Rec } from "../../features/history/host";

const enc = encodeURIComponent;

export function linkViews(): void {
  setHistHost({
    // a pane shows History (the panel minimized shows none: its view is not drawn)
    shown: () => shell.allPanes().some((p) => chat.chatView(p).id === "history"),
    paused: () => !!state.paused,
    home: () => state.home as Home | null,
    records: {
      list: (gatherer) => get<Rec[]>(`/api/extracts?gatherer=${enc(gatherer)}`),
      get: (id) => get<Rec | null>(`/api/history/record?id=${enc(id)}`),
      delete: async (id) => {
        await post("/api/history/delete", { id });
      },
      save: (rec) => post<Rec>("/api/history/record", { record: rec }),
    },
  });
}
