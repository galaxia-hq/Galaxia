// THE LIST'S APPS PART (DESIGN.md 44.8): every app open, at the list's top, in no folder -- the list's Agents part
// holds the agents, an app's own among them (filed in the App agents folder as the app makes them: the platform's
// tree/app_agents.ts) -- each once: an app with its own agents as its task (drawn as its app, its card listing them:
// DESIGN.md 44.4), any other as itself; the same app's together (`ordered`), an app's several windows under one line
// (`byApp`), as the Dock has them. An app with no panel and two agents or more of its own (no window to show: its task
// a group of its agents, drawn with their faces as a task was) after them, so they can be opened together -- not an
// agent with its own executor alone (25.3: that agent's own row). Not Galaxia's own (first party), and
// none with no panel (an agent's own executor: ctx.apps leaves those out). Where an app is filed shows nowhere now, so a
// folder's hidden mark hides no app. An app whose agents are all closed is `closed`: listed in the part's closed line,
// as it was in its folder's with them before.
import { appTaskOf, hasPanel, taskActors, taskApps, taskMembers, tasksOf } from "./tasks";
import type { AppItem, Gatherer, ListCtx, Status } from "./types";

/** An app of the Apps part: its group, the app (null: one with no panel, its task alone shown), its task (its own
 * agents'; null: none), and whether its agents are all closed. */
export interface AppEntry {
  g: Gatherer;
  o: AppItem | null;
  task: number | null;
  closed: boolean;
}

/** The Apps part's apps. */
export function appEntries(ctx: ListCtx): AppEntry[] {
  const out: AppEntry[] = [],
    tasks = new Set<string>();
  for (const g of ctx.home.gatherers)
    for (const o of ctx.apps(g.name)) {
      if (o.app.first_party || !hasPanel(o.app)) continue;
      const t = appTaskOf(ctx, o.id);
      if (t !== null && taskMembers(ctx, g, t).length) {
        const k = `${g.name}\u0000${t}`;
        if (tasks.has(k)) continue; // (a task of before with more than one app: once)
        tasks.add(k);
        out.push({ g, o, task: t, closed: !taskActors(ctx, g, t).length });
      } else out.push({ g, o, task: null, closed: false });
    }
  for (const g of ctx.home.gatherers)
    for (const t of tasksOf(ctx).tasks) {
      const k = `${g.name}\u0000${t.id}`;
      if (tasks.has(k) || taskApps(ctx, g, t.id).length || taskMembers(ctx, g, t.id).length < 2) continue;
      tasks.add(k);
      out.push({ g, o: null, task: t.id, closed: !taskActors(ctx, g, t.id).length });
    }
  return out;
}

const cmp = (x: string, y: string): number => x.localeCompare(y, undefined, { sensitivity: "base" });

/** `es` with their rows (`rowOf`), in order: the same app's together, by its label, each by what its row says
 * (`said`), then by its key (`keyOf`). */
export function ordered<R>(
  es: readonly AppEntry[],
  rowOf: (e: AppEntry) => R,
  said: (r: R) => string,
  keyOf: (r: R) => string,
): [AppEntry, R][] {
  const last = (e: AppEntry) => (e.o ? 0 : 1); // (one with no panel after those with: no app's label to go by)
  const label = (e: AppEntry) => (e.o ? e.o.app.label : "");
  return es
    .map((e) => [e, rowOf(e)] as [AppEntry, R])
    .sort(
      ([ex, x], [ey, y]) =>
        last(ex) - last(ey) || cmp(label(ex), label(ey)) || cmp(said(x), said(y)) || cmp(keyOf(x), keyOf(y)),
    );
}

/** Ordered pairs (`ordered`) by their app, in that order: each app's windows. */
export function byApp<R>(pairs: readonly [AppEntry, R][]): [AppEntry, R][][] {
  const by = new Map<string, [AppEntry, R][]>();
  for (const p of pairs) {
    const name = p[0].o ? p[0].o.app.name : `\u0000task:${p[0].task}`; // (one with no panel: alone)
    if (!by.has(name)) by.set(name, []);
    by.get(name)!.push(p);
  }
  return [...by.values()];
}

/** The most pressing of an app's windows' states, said on its line: one waiting on the reader, stopped on an error, with
 * a notice, at work, in the background; none of those: null. */
const PRESSING = ["asking", "error", "notified", "running", "background"];
export function pressing(states: readonly (Status | null)[]): Status | null {
  for (const cls of PRESSING) for (const s of states) if (s && s[0] === cls) return s;
  return null;
}
