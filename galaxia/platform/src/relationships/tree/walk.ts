// The list's tree, and the part of it each COORDINATOR AGENT is over (application_layer/server/folders/tree.py, the
// design "Coordinator agents over folders"): the platform's own. The agent layer knows none of it: it is given each
// coordinator agent's SCOPE (`scope`), made of the part it is over, and orders those by inclusion alone.
//
// The list is one tree: everything (ALL) -> the folders of groups (of_groups.ts) -> the groups -> the folders in a
// group (in_groups.ts) -> the actors. A group placed in another group's folder (groups.ts's `place`) is in the tree
// there, under that folder: a coordinator agent over the folder, or above it, is over its actors too -- it reaches them
// by messages, and reads only its own group's work, as before. A coordinator agent is over one NODE of it, and so over
// every actor under that node:
//
//     "all"              everything: every group of the home
//     "groups:<id>"      a folder of groups (of_groups.ts's id), and the groups in it, at any depth
//     "group:<name>"     a group, the coordinator agent every group could have before
//     "folder:<id>"      a folder in a group (in_groups.ts's id: one of the whole home), and the folders in it
//
// TASKS are nodes too (step 15b), "task:<id>" (tasks.ts's id): a leaf holding items -- actors, by their channel, and
// app windows, "app:<instance id>" -- each attached to the others (task_links.ts). A task sits where its items are
// filed (its first actor's place, else its first window's), and an item is in one task at most. App windows are filed
// in the tree as actors are (storage.ts's `placed`): a window's place is its folder's path, else its group's.
//
// A coordinator agent's node is the platform's record of it (titles.ts's CoordinatorOver); none, its group's. There is
// none until the user starts one (coordinators.ts's `start`), and a node has one at most. An actor on its own (a group
// of one, `self:<channel>`) is under no node: no coordinator agent is over it.
//
// A node's SCOPE (`scope`): everything -- `all`; a folder of groups -- the groups under it (`reads`); a group -- it,
// and the groups placed in its folders; a folder in a group -- the actors filed in it and in the folders in it, and
// the groups placed there. Each lists, besides, the coordinator agents over the nodes under it that none of its groups
// holds, and its own coordinator agent where none of them holds it: so a scope includes the scopes of the nodes under
// it, and two nodes' never come out equal -- the smaller the nearer, as the tree's deeper is. Its label is the node's.
// A scope lists agents only: an app window filed in a folder (`app:<id>`) is in no group, so the agent layer would
// never find it covered by the scope over the folder's group, and that coordinator agent would no longer be over the
// folder's (nor reachable from it).
//
// A coordinator agent over a group, or a folder in one, is a member of that group, private as before (the agent
// layer's role record): it is shown the group's work. One above groups -- over a folder of groups, or everything -- is
// in a group of its own, `self:<channel>`, like an actor on its own, and reads the groups its scope covers: the policy
// shows it their work, and none of them its.
import { compare, sortedStrings } from "../../shared/order.ts";
import { folderPath, type InGroups, type Place } from "./group_folders.ts";
import type { GroupsTree, GroupTree } from "./storage.ts";
import type { OfGroups } from "./folders_of_groups.ts";
import type { GroupTasks } from "../tasks.ts";

export const ALL = "all";
export const GROUPS = "groups:";
export const GROUP = "group:";
export const FOLDER = "folder:";
export const ALONE = "self:";
export const TASK = "task:";
export const WINDOW = "app:"; // an app window, as an item: "app:<instance id>"

export type Scope = { all: boolean; groups: string[]; agents: string[]; label: string };

export function scopeOf(s: Partial<Scope> = {}): Scope {
  return { all: !!s.all, groups: [...(s.groups ?? [])], agents: [...(s.agents ?? [])], label: s.label ?? "" };
}

export function sameScope(a: Scope | undefined, b: Scope): boolean {
  return a !== undefined && JSON.stringify(scopeOf(a)) === JSON.stringify(scopeOf(b));
}

export function groupNode(name: string): string {
  return GROUP + name;
}

/** "all", "groups", "group", "folder" or "task"; null for no node. */
export function kind(node: string | null | undefined): string | null {
  const n = String(node || "");
  if (n === ALL) return ALL;
  for (const prefix of [GROUPS, GROUP, FOLDER, TASK])
    if (n.startsWith(prefix) && n.length > prefix.length) return prefix.slice(0, -1);
  return null;
}

/** Whether a coordinator agent over `node` is over several groups: everything, or a folder of groups. */
export function aboveGroups(node: string | null | undefined): boolean {
  const k = kind(node);
  return k === ALL || k === "groups";
}

/** The node of a coordinator agent's session (a row of AgentAPI's `sessions`): the platform's record of it (`overs`),
 * else its group's. */
export function nodeOf(row: Record<string, unknown>, overs: Record<string, string>): string {
  return String(overs[String(row.session_id || "")] || "") || groupNode(String(row.gatherer || ""));
}

/** The number after a node's "kind:" (Python's int(): leading spaces and a sign let be); null for none. */
function idOf(node: string): number | null {
  const s = node.slice(node.indexOf(":") + 1).trim();
  return /^[+-]?\d+(_\d+)*$/.test(s) ? Number(s.replace(/_/g, "")) : null;
}

/** A node as the page or the API names it, checked: a ValueError (Error named so) for none. */
export function parse(text: string): string {
  const t = String(text || "").trim();
  const k = kind(t);
  const err = new Error(`which folder? '${t}' names none`);
  err.name = "ValueError";
  if (k === null) throw err;
  if ((k === "groups" || k === "folder") && idOf(t) === null) throw err;
  return t;
}

/** The list's tree, read once (the groups, their folders, the folders of groups): what a question about places asks
 * of it. `groups`: the home's groups (AgentAPI's `group_names`). `titles`: the user's titles for groups. */
export class Tree {
  readonly groups: string[];
  readonly gf: GroupsTree;
  readonly trees = new Map<string, GroupTree>();
  readonly titles: Record<string, string>;
  readonly places: Record<string, Place>;
  private folderGroup: Map<number, string> | null = null;

  private inGroups: InGroups;
  private tasksOf: (group: string) => GroupTasks;
  private taskGroup: Map<number, string> | null = null;

  /** `tasks`: a group's tasks (tasks.ts's `of`); none given, no task in the tree. */
  constructor(
    inGroups: InGroups,
    ofGroups: OfGroups,
    groups: readonly string[],
    titles: Record<string, string> = {},
    tasks: (group: string) => GroupTasks = () => ({ tasks: [], tasked: {} }),
  ) {
    this.inGroups = inGroups;
    this.tasksOf = tasks;
    this.groups = groups.filter((g) => !String(g).startsWith(ALONE));
    this.gf = ofGroups.stored();
    this.titles = { ...titles };
    this.places = inGroups.places(); // groups inside another group's folder
  }

  foldersOf(group: string): GroupTree {
    if (!this.trees.has(group)) this.trees.set(group, this.inGroups.of(group));
    return this.trees.get(group) as GroupTree;
  }

  /** The group the folder `fid` is in; null: none has it. */
  groupOfFolder(fid: number): string | null {
    if (this.folderGroup === null) {
      const stored = this.inGroups.stored();
      for (const [g, t] of Object.entries(stored)) if (!this.trees.has(g)) this.trees.set(g, t);
      this.folderGroup = new Map();
      for (const [g, t] of Object.entries(stored)) for (const f of t.folders ?? []) this.folderGroup.set(f.id, g);
    }
    return this.folderGroup.get(fid) ?? null;
  }

  // ---- paths

  private gfChain(fid: number | null | undefined): string[] {
    const by = new Map((this.gf.folders ?? []).map((f) => [f.id, f]));
    const out: string[] = [];
    const seen = new Set<number>();
    while (fid !== null && fid !== undefined && by.has(fid) && !seen.has(fid)) {
      seen.add(fid);
      out.push(`${GROUPS}${fid}`);
      fid = (by.get(fid) as { parent: number | null }).parent;
    }
    return out.reverse();
  }

  private folderChain(group: string, fid: number | null | undefined): string[] {
    const by = new Map((this.foldersOf(group).folders ?? []).map((f) => [f.id, f]));
    const out: string[] = [];
    const seen = new Set<number>();
    while (fid !== null && fid !== undefined && by.has(fid) && !seen.has(fid)) {
      seen.add(fid);
      out.push(`${FOLDER}${fid}`);
      fid = (by.get(fid) as { parent: number | null }).parent;
    }
    return out.reverse();
  }

  /** The path to the group `group`: everything, its folders of groups, it -- or, placed in another group's folder,
   * the path to that folder, then it; null for no group of the home's. */
  groupPath(group: string, seen: ReadonlySet<string> = new Set()): string[] | null {
    if (!this.groups.includes(group)) return null;
    const p = this.places[group];
    if (p && this.groups.includes(p.in) && p.in !== group && !seen.has(p.in)) {
      // (never inside itself)
      const outer = this.groupPath(p.in, new Set([...seen, group]));
      if (outer !== null) return [...outer, ...this.folderChain(p.in, p.folder), groupNode(group)];
    }
    return [ALL, ...this.gfChain(this.gf.filed?.[group]), groupNode(group)];
  }

  /** The path from everything down to `node`, itself last; null for a node that is not there (a folder deleted). */
  path(node: string | null | undefined): string[] | null {
    const k = kind(node);
    const n = String(node);
    if (k === ALL) return [ALL];
    if (k === "groups") {
      const fid = idOf(n);
      if (fid === null || !(this.gf.folders ?? []).some((f) => f.id === fid)) return null;
      return [ALL, ...this.gfChain(fid)];
    }
    if (k === "group") return this.groupPath(n.slice(GROUP.length));
    if (k === "folder") {
      const fid = idOf(n);
      if (fid === null) return null;
      const g = this.groupOfFolder(fid);
      const top = g ? this.groupPath(g) : null;
      return top === null ? null : [...top, ...this.folderChain(g as string, fid)];
    }
    if (k === "task") {
      const tid = idOf(n);
      const g = tid === null ? null : this.groupOfTask(tid);
      if (g === null) return null;
      const items = this.itemsOf(n);
      const first = items.find((i) => !i.startsWith(WINDOW)) ?? items[0];
      const at = first === undefined ? this.groupPath(g) : this.place(g, first);
      return at === null || !at.length ? null : [...at, n];
    }
    return null;
  }

  /** The place of `group`'s item `channel` -- an actor, or an app window ("app:<instance id>"): the path to the folder
   * it is filed in (an actor's by its own id, or the one it was started under), else to its group; [] for one under no
   * node (on its own, or of no group of the home's). */
  place(group: string, channel: string, startedAs: string | null = null): string[] {
    const top = this.groupPath(group);
    if (top === null) return [];
    const filed = this.foldersOf(group).filed ?? {};
    const fid = channel in filed ? filed[channel] : startedAs ? filed[startedAs] : undefined;
    return fid !== undefined && fid !== null ? [...top, ...this.folderChain(group, fid)] : top;
  }

  /** The group a node over a group or a folder in one is in; null above groups, or for no such node. */
  groupOf(node: string): string | null {
    const k = kind(node);
    if (k === "group") {
      const g = node.slice(GROUP.length);
      return this.groups.includes(g) ? g : null;
    }
    if (k === "folder") {
      const fid = idOf(node);
      return fid === null ? null : this.groupOfFolder(fid);
    }
    if (k === "task") {
      const tid = idOf(node);
      return tid === null ? null : this.groupOfTask(tid);
    }
    return null;
  }

  // ---- tasks: leaves holding actors and app windows

  /** The group the task `tid` is of; null: no task has it. */
  groupOfTask(tid: number): string | null {
    if (this.taskGroup === null) {
      this.taskGroup = new Map();
      for (const g of this.groups) for (const t of this.tasksOf(g).tasks) this.taskGroup.set(t.id, g);
    }
    return this.taskGroup.get(tid) ?? null;
  }

  /** The task node the item (an actor's channel, or "app:<instance id>") of `group` is in; null: in none. */
  taskOf(group: string, item: string): string | null {
    const tid = this.tasksOf(group).tasked[item];
    return tid === undefined ? null : `${TASK}${tid}`;
  }

  /** The items of a task node: its actors' channels and its windows ("app:<instance id>"), as put in; [] for none. */
  itemsOf(node: string): string[] {
    const tid = kind(node) === "task" ? idOf(node) : null;
    const g = tid === null ? null : this.groupOfTask(tid);
    if (g === null) return [];
    return Object.entries(this.tasksOf(g).tasked)
      .filter(([, t]) => t === tid)
      .map(([item]) => item);
  }

  /** The app windows in a task node: their instance ids. */
  windowsOf(node: string): string[] {
    return this.itemsOf(node)
      .filter((i) => i.startsWith(WINDOW))
      .map((i) => i.slice(WINDOW.length));
  }

  /** The actors in a task node: their channels. */
  actorsOf(node: string): string[] {
    return this.itemsOf(node).filter((i) => !i.startsWith(WINDOW));
  }

  folderId(node: string): number | null {
    return kind(node) === "folder" ? idOf(node) : null;
  }

  /** Whether a place (`place`'s) is under `node`, at any depth, the node itself counted. */
  under(node: string, place: readonly string[]): boolean {
    return place.length > 0 && place.includes(node);
  }

  /** The groups under `node` -- placed in a folder under it, or in a group placed there -- but its own group. */
  inside(node: string): string[] {
    const own = this.groupOf(node);
    return sortedStrings(this.groups.filter((g) => g !== own && (this.groupPath(g) ?? []).slice(0, -1).includes(node)));
  }

  /** The groups under a node above groups (everything, a folder of groups): what its coordinator agent reads. */
  reads(node: string | null | undefined): string[] {
    if (!aboveGroups(node)) return [];
    return sortedStrings(this.groups.filter((g) => (this.groupPath(g) ?? []).includes(String(node))));
  }

  // ---- scopes

  /** The scope of the coordinator agent `mine` over `node` (module doc): `crews`, {agent: its node} of every
   * coordinator agent; `member`, {agent: its group}. A node no longer there (its folder deleted): none -- over no one.
   * */
  scope(
    node: string,
    crews: Record<string, string>,
    member: Record<string, string>,
    mine: string | null = null,
  ): Scope {
    const path = this.path(node);
    if (path === null) return scopeOf();
    const label = this.label(node);
    const k = kind(node);
    if (k === ALL) return scopeOf({ all: true, label });
    let groups: string[];
    if (k === "groups") groups = this.reads(node);
    else if (k === "group") groups = [node.slice(GROUP.length), ...this.inside(node)];
    else groups = this.inside(node);
    const held = new Set(groups);
    const agents: string[] = [];
    if (k === "folder") {
      const g = this.groupOf(node) ?? "";
      const tree = this.foldersOf(g);
      const ids = new Set([this.folderId(node)]);
      for (;;) {
        const more = (tree.folders ?? []).filter((f) => ids.has(f.parent) && !ids.has(f.id));
        if (!more.length) break;
        for (const f of more) ids.add(f.id);
      }
      agents.push(
        ...sortedStrings(
          Object.entries(tree.filed ?? {})
            .filter(([c, f]) => ids.has(f) && !c.startsWith(WINDOW)) // agents only (module doc)
            .map(([c]) => c),
        ),
      );
    }
    for (const [c, n] of Object.entries(crews).sort((a, b) => compare(a[0], b[0]) || compare(a[1], b[1]))) {
      // the coordinator agents over the nodes under it, and its own
      if ((c === mine || (n !== node && (this.path(n) ?? []).includes(node))) && !held.has(member[c])) agents.push(c);
    }
    return scopeOf({ groups, agents: [...new Set(agents)], label });
  }

  // ---- names

  title(group: string): string {
    return String(this.titles[group] || group);
  }

  /** A node as the agents and the page name it: "everything"; a folder of groups' path (`Research`); a group's name;
   * a folder's, after its group's (`paper/Figures`); "" for a node that is not there. */
  label(node: string | null | undefined): string {
    const k = kind(node);
    const n = String(node);
    if (k === ALL) return "everything";
    if (k === "groups") {
      const by = new Map((this.gf.folders ?? []).map((f) => [f.id, f]));
      const names: string[] = [];
      for (const x of (this.path(n) ?? []).slice(1)) {
        const id = idOf(x);
        if (id !== null && by.has(id)) names.push((by.get(id) as { name: string }).name);
      }
      return names.join("/");
    }
    if (k === "group") return n.slice(GROUP.length);
    if (k === "folder") {
      const g = this.groupOf(n);
      const p = g ? folderPath(this.foldersOf(g), this.folderId(n)) : null;
      return g && p ? `${g}/${p}` : "";
    }
    if (k === "task") {
      const tid = idOf(n);
      const g = tid === null ? null : this.groupOfTask(tid);
      return g === null ? "" : (this.tasksOf(g).tasks.find((t) => t.id === tid)?.name ?? "");
    }
    return "";
  }
}

/** The path to the deepest node every place is under (their least common ancestor); [] when one is under none. */
export function common(places: readonly (readonly string[])[]): string[] {
  if (!places.length || places.some((p) => !p.length)) return [];
  const out: string[] = [];
  const n = Math.min(...places.map((p) => p.length));
  for (let i = 0; i < n; i++) {
    if (places.some((p) => p[i] !== places[0][i])) break;
    out.push(places[0][i]);
  }
  return out;
}
