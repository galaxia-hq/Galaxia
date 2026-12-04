// Which gatherers the reader hid (application_layer/server/hiding.py), kept in the platform's own database
// (<home>/galaxia.db), so every platform on this home -- another port, a restart, another browser -- hides the same
// ones: since step 15b's 2c, the `hidden` of a node of the tree (tree/nodes.ts) -- a group's, by its name, or the one a
// coordinator agent is over ("folder:<n>", "groups:<n>", "all"), as the page names it:
//
//     choice    "hidden": hidden by the reader; "shown": kept in view though it has had nothing for a week (which the
//               page hides by itself otherwise)
//
// One with none is left to the page: shown, unless it has had nothing for a week. A group merged into another is gone,
// and so is its choice (nodes.ts's merge rule); a folder's goes with it.
import type { Store } from "../../shared/store.ts";
import { MarkError } from "../errors.ts";
import { kindOf, markedNode, markKey, type Nodes, nodesOf } from "../tree/nodes.ts";

export const CHOICES = ["hidden", "shown"];

export class Hiding {
  private nodes: Nodes;

  constructor(store: Store, now?: () => number) {
    this.nodes = nodesOf(store, now);
  }

  stored(): Record<string, string> {
    const s = this.nodes.read();
    const keyed = [...s.nodes.values()].filter((n) => n.hidden).map((n) => [markKey(s, n.id), n.hidden as string]);
    const found: Record<string, string> = {};
    for (const [k, v] of keyed.sort((x, y) => (x[0] < y[0] ? -1 : x[0] > y[0] ? 1 : 0))) found[k] = v;
    return found;
  }

  choose(gatherer: string, choice: string): Record<string, string> {
    if (!gatherer) throw new MarkError("which gatherer?");
    if (choice && !CHOICES.includes(choice)) throw new MarkError(`a choice is one of ${CHOICES.join(", ")}, or empty`);
    this.nodes.change((w) => {
      const id = markedNode(gatherer);
      const kind = kindOf(id);
      if (kind !== "group" && kind !== "all" && !w.row(id)) return; // a folder or task no longer there
      w.put(id, { hidden: choice || null });
      w.prune(id);
    });
    return this.stored();
  }
}
