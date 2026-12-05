// The folders' part of the home the page reads (application_layer/server/folders/home.py: one join, in the one path
// the page and the apps both read -- overview/'s, step 15.4): the agent layer's home with the list's folders folded in,
// as the home had them when the agent layer kept them --
//
//     nodes, items       the list's tree: its folders, groups, tasks and where each item is (nodes.ts's `listOf`)
//     over               on each coordinator agent, and on its session, the node it is over (CoordinatorOver's
//                        `overs`; none: its group's) -- every session's own `over`, null but a coordinator agent's
//     lead               (step 26) on a coordinator agent that is a lead (leads.ts: an actor made the coordinator
//                        agent of its subagents' folder): true -- drawn at its folder's top, as any coordinator agent
//     touched            (step 26) on a subagent (the agent layer's `subagent`) the reader touched (marks/touched.ts:
//                        by its channel, or the one it was started under): true -- the page shows it finished as any
//                        actor; one not touched never, its replies being its starter's to read
//     changed            a group's: the later of the agent layer's and of when its folders, or what is filed in them,
//                        last changed (kept.ts's `changed`)
import type { CoordinatorOver } from "../titles.ts";
import type { InGroups } from "./group_folders.ts";
import type { Kept } from "./storage.ts";
import { listOf } from "./nodes.ts";
import type { OfGroups } from "./folders_of_groups.ts";

type Row = Record<string, unknown>;

/** The agent layer's home (AgentAPI's `home_agents`) with the list's folders folded in (module doc): a new object, the
 * agent layer's own left as it was. */
export function join(
  home: Row,
  o: {
    kept: Kept;
    inGroups: InGroups;
    ofGroups: OfGroups;
    over: CoordinatorOver;
    leads?: () => ReadonlySet<string>;
    touched?: () => ReadonlySet<string>;
  },
): Row {
  return o.kept.oneRead(() => {
    const overs = o.over.overs();
    const leads = o.leads?.() ?? new Set<string>();
    let touched: ReadonlySet<string> | null = null; // (read once, at the first subagent)
    const changed = o.kept.changed();
    const groups: Row[] = [];
    for (let g of (home.gatherers ?? []) as Row[]) {
      const agents: Row[] = [];
      let joined = false;
      for (let a of (g.agents ?? []) as Row[]) {
        const s = a.session as Row | null | undefined;
        if (s !== null && s !== undefined) {
          a = { ...a, session: { ...s, over: overs[String(s.session_id || "")] ?? null } };
          joined = true;
        }
        if (a.role && overs[String(a.channel || "")]) {
          a = { ...a, over: overs[String(a.channel)], ...(leads.has(String(a.channel)) ? { lead: true } : {}) };
          joined = true;
        }
        if (a.subagent) {
          touched ??= o.touched?.() ?? new Set<string>();
          const as = (a.session as Row | null | undefined)?.started_as;
          if (touched.has(String(a.channel)) || (as && touched.has(String(as)))) {
            a = { ...a, touched: true };
            joined = true;
          }
        }
        agents.push(a);
      }
      if (joined) g = { ...g, agents };
      const name = String(g.name);
      if (changed.has(name)) g = { ...g, changed: Math.max(Number(g.changed || 0), changed.get(name) as number) };
      groups.push(g); // (a group with nothing of the list's: as it was)
    }
    return { ...home, gatherers: groups, ...listOf(o.kept.nodes.read()) };
  });
}
