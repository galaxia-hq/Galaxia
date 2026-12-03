// DOCS/ (DESIGN.md, step 15, section 2): files shared live -- one document per file whatever app opened it, each
// connection an editor of its own, the file on disk one more (docs.ts: the rooms, around @galaxia/livedocs' merge),
// the folders' listings, what an actor changed of a file (Chat's backend's), the edit guard's answer. A service no
// part imports: its answers registered with the gate, its routes with connections/http/; what it needs of apps/ (the
// guard, a backend asked) handed in by main.ts (protocols/docs.ts), so it could be a process of its own.
import type { Calls } from "../protocols/dispatch.ts";
import type { AppsAsked, DocsNeeds } from "../protocols/live_docs.ts";
import type { Routes } from "../protocols/http.ts";
import type { AgentCalls } from "../protocols/services.ts";
import { answers } from "./calls.ts";
import { Rooms } from "./rooms.ts";
import { addRoutes } from "./routes.ts";

export const PART = "live_docs";

export class LiveDocs {
  readonly live: Rooms;
  readonly needs: DocsNeeds;
  readonly agents: AgentCalls | null;

  constructor(o: { apps: AppsAsked; agents: AgentCalls | null; now: () => number; poll?: number }) {
    const apps = o.apps;
    this.needs = {
      guard: (gatherer, channel, file) => apps.guard(gatherer, channel, file),
      request: (app, method, rest, query) => apps.request(app, null, method, rest, query, Buffer.alloc(0)),
    };
    this.agents = o.agents;
    this.live = new Rooms({ agents: o.agents, now: o.now, poll: o.poll });
  }

  /** Its answers registered with the gate, its routes with connections/http/. */
  register(gate: Calls, routes: Routes): void {
    gate.answer(PART, answers(this.live, this.needs, this.agents));
    addRoutes(routes, this.needs);
  }

  /** No more looks at the open files; every page's stream of one ended. */
  close(): void {
    this.live.close();
  }
}
