// Agent tasks remain reachable together in the sidebar, including tasks whose app has no panel.
import { appTaskOf, hasPanel, taskActors, taskApps, taskMembers, tasksOf } from "./tasks";
import type { Gatherer, ListCtx, Status } from "./types";

/** Tasks with agents that need a group row in the Agents list. */
export function agentTaskEntries(ctx: ListCtx): { g: Gatherer; task: number }[] {
  const out: { g: Gatherer; task: number }[] = [],
    tasks = new Set<string>();
  for (const g of ctx.home.gatherers)
    for (const o of ctx.apps(g.name)) {
      if (o.app.first_party || !hasPanel(o.app)) continue;
      const t = appTaskOf(ctx, o.id);
      if (t !== null && taskMembers(ctx, g, t).length) {
        const k = `${g.name}\u0000${t}`;
        if (tasks.has(k)) continue; // Older tasks can have several apps, listed together in the task card.
        tasks.add(k);
        out.push({ g, task: t });
      }
    }
  for (const g of ctx.home.gatherers)
    for (const t of tasksOf(ctx).tasks) {
      const k = `${g.name}\u0000${t.id}`;
      if (tasks.has(k) || taskApps(ctx, g, t.id).length || taskMembers(ctx, g, t.id).length < 2) continue;
      tasks.add(k);
      if (taskActors(ctx, g, t.id).length) out.push({ g, task: t.id });
    }
  return out;
}

/** The most pressing of an app's windows' states, said on its line: one waiting on the reader, stopped on an error, with
 * a notice, at work, in the background; none of those: null. */
const PRESSING = ["asking", "error", "notified", "running", "background"];
export function pressing(states: readonly (Status | null)[]): Status | null {
  for (const cls of PRESSING) for (const s of states) if (s && s[0] === cls) return s;
  return null;
}
