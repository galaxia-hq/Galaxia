// (Step 35) A FOLDER'S GROUP, apart from where things are filed: the group what starts in a node of the list's tree gets
// (`startGroupOf`: the nearest group setting at or above it, else the list's top's, the home's start group: `topGroup`),
// and whether an item's own group is said beside it (`saysGroup`: where it differs from that of the folder it is in).
// Nothing else follows from a folder's setting: an item's group is the home's, wherever it is filed.
import type { ListHome, ListNode } from "./list";

/** The group setting of on its own, and a group of one's name's start. */
export const ALONE = "self:";

/** What a home holds of the start group. */
export interface StartHome extends ListHome {
  start_group?: string | null;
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
    at = n?.parent ?? null;
  }
  return topGroup(home);
}

/** Whether an item of group `own` (an actor on its own: a "self:" name) filed in node `at` (null: the top) has its group
 * said beside it: its group differs from the one what starts there gets. */
export function saysGroup(home: StartHome, own: string, at: string | null | undefined): boolean {
  const there = startGroupOf(home, at);
  return own.startsWith(ALONE) ? there !== ALONE : own !== there;
}
