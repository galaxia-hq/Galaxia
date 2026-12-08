// (Step 35) A FOLDER'S GROUP, apart from where things are filed: the group what starts in a node of the list's tree gets
// (`startGroupOf`: the nearest group setting at or above it -- a group's own folder's own name where its own is unset --
// else the list's top's, the home's start group: `topGroup`), and the items filed under another group's node than their
// own (`guestsOf`: an actor regrouped where it is, or started in a folder of another group), which the list draws where
// they are filed, each with its own group said, never also at its own group's top.
import { groupNamed, type ListHome, type ListNode, numberOf } from "./list";

/** The group setting of on its own, and a group of one's name's start. */
export const ALONE = "self:";

/** What a home holds of the start group and of where each item is. */
export interface StartHome extends ListHome {
  start_group?: string | null;
  gatherers?: readonly { name: string; alone?: boolean | null; agents: readonly { channel: string }[] }[];
  app_groups?: Readonly<Record<string, string>> | null;
}

/** The group what starts at the list's top gets: the home's start group ([start] group, "default" where none is set;
 * "." -- one group per terminal session -- on its own here). */
export function topGroup(home: StartHome): string {
  const g = (home.start_group || "").trim();
  return g === "." ? ALONE : g || "default";
}

const byId = (home: ListHome): Map<string, ListNode> => new Map((home.nodes ?? []).map((n) => [n.id, n]));

/** The group what starts in node `id` gets (null or "all": the list's top) -- ALONE: on its own. */
export function startGroupOf(home: StartHome, id: string | null | undefined): string {
  const nodes = byId(home);
  const seen = new Set<string>();
  let at = id ?? null;
  while (at && at !== "all" && !seen.has(at)) {
    seen.add(at);
    const n = nodes.get(at);
    if (n?.group) return n.group;
    const g = groupNamed(at);
    if (g !== null) return g;
    at = n?.parent ?? null;
  }
  return topGroup(home);
}

/** The nearest group at or above node `id`: the group whose node it is under (null: none). */
function hostOf(nodes: Map<string, ListNode>, id: string): string | null {
  const seen = new Set<string>();
  let at: string | null = id;
  while (at && !seen.has(at)) {
    seen.add(at);
    const g = groupNamed(at);
    if (g !== null) return g;
    at = nodes.get(at)?.parent ?? null;
  }
  return null;
}

/** An item filed under another group's node than its own. */
export interface Guest {
  /** its own group */
  own: string;
  /** an actor's channel, or "app:<id>" */
  item: string;
  /** the folder of the host group it is in (a task's: where the task is); null, the host's top */
  folder: number | null;
}

/** Each group's guests -- {host group: [guest]} -- and every guest's item (`items`): actors of a group (not on their
 * own) and app windows of one, filed under another group's node. */
export function guestsOf(home: StartHome): { of: Map<string, Guest[]>; items: Set<string> } {
  const nodes = byId(home);
  const items = home.items ?? {};
  const of = new Map<string, Guest[]>();
  const all = new Set<string>();
  const put = (own: string, item: string) => {
    const node = items[item];
    if (!node || own.startsWith(ALONE)) return;
    const host = hostOf(nodes, node);
    if (host === null || host === own || host.startsWith(ALONE)) return;
    const at = node.startsWith("task:") ? (nodes.get(node)?.parent ?? null) : node;
    const folder = at && at.startsWith("folder:") && nodes.has(at) ? numberOf(at) : null;
    of.set(host, [...(of.get(host) ?? []), { own, item, folder }]);
    all.add(item);
  };
  for (const g of home.gatherers ?? []) for (const a of g.agents) put(g.name, a.channel);
  for (const [id, g] of Object.entries(home.app_groups ?? {})) put(g, `app:${id}`);
  return { of, items: all };
}
