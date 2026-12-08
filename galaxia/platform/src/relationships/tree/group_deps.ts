// (Step 35) What tree.set_group and tree.regroup (tree/calls.ts) are given of the rest of relationships/: a node's
// group setting kept, the group each actor or app window is in, a group's members, the home's start group, and what
// the agent layer moved filed back where it was -- a group changed apart from where things are filed.
import type { AgentCalls } from "../../interfaces/services.ts";
import type { Agents } from "../agent_calls.ts";
import { appItem } from "../tasks.ts";
import type { Kept } from "./storage.ts";

export function groupDeps(
  r: { agents: Agents; instances: { groups(): Map<string, string> }; kept: Kept },
  calls: AgentCalls,
) {
  /** The group each of `items` is in (null: every actor and app window): an actor's, as the agent layer's home lists
   * it (every actor, the platform's sessions or not); an app window's ("app:<id>"), its instance's. */
  const groupsOf = async (items: readonly string[] | null): Promise<Map<string, string>> => {
    const out = new Map<string, string>();
    const want = items ? new Set(items) : null;
    const home = (await r.agents.homeAgents()) as { gatherers?: { name: string; agents?: { channel: string }[] }[] };
    for (const g of home.gatherers ?? [])
      for (const a of g.agents ?? []) if (!want || want.has(a.channel)) out.set(a.channel, g.name);
    for (const [id, g] of r.instances.groups()) if (!want || want.has(appItem(id))) out.set(appItem(id), g);
    return out;
  };
  return {
    keepGroup: (node: string, group: string | null) => r.kept.setGroup(node, group),
    groupsOf: (items: readonly string[]) => groupsOf(items),
    membersOf: async (g: string) => [...(await groupsOf(null)).entries()].filter(([, x]) => x === g).map(([i]) => i),
    startGroup: async () =>
      String(((await calls.call("start_options", {})) as { start_group?: string } | null)?.start_group || "default"),
    carry: (node: string, to: string, group: string) =>
      r.kept.nodes.change((w) => w.put(node, { parent: to, grp: group, at: w.at })),
    refile: (items: ReadonlyMap<string, string>, tasks: ReadonlyMap<string, string | null>) =>
      r.kept.refile(items, tasks),
  };
}
