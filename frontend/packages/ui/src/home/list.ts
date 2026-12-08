// The LIST'S TREE as the home gives it (the platform's relationships/tree/nodes.ts, `listOf`): `nodes` -- every
// folder, task, and group or the list's top ("all") with a place, title or hidden mark, each with the node it is in --
// and `items`, {item: the node it is under} (an actor by its channel, an app window as "app:<id>"; none: its group's
// top). And the views the list's helpers read it by (`listViews`), made once a home (kept by its `nodes` and `items`):
//
//     folders            each group's folders -- those with the group the nearest group above them -- and what is
//                        filed in them: {group: {folders: [{id, parent, name, closed}], filed: {item: folder id}}}, a
//                        task's items filed where the task is
//     gatherer_folders   the folders of groups (none above them) and the groups in them: {folders, filed: {group: id}}
//     places             each group in another group's folder: {group: {in, folder}}
//     tasks              each group's tasks and what is in them: {group: {tasks: [{id, name}], tasked: {item: id}}}
//     titles             the reader's names for groups: {group: title}
//     hiding             the hidden marks: {key: "hidden" | "shown"}, a group's by its name, a folder of groups' as
//                        "groups:<n>", the rest by their node ("folder:<n>", "task:<n>", "all")
//
// And the edits a page makes at once, as the platform will (`withGroupTree`, `withMark`): the home's `nodes` and
// `items` made again, the views read from them after.
import type { Place, Tasks, Tree } from "./types";

export type NodeKind = "folder" | "task" | "group" | "all";
export interface ListNode {
  id: string;
  kind: NodeKind;
  parent: string | null;
  name: string;
  hidden: string | null;
  closed: string | null;
  /** (step 35) its own group setting, where it has one: a group's name, or "self:" (on its own) */
  group?: string;
}
export interface ListViews {
  folders: Record<string, Tree>;
  gatherer_folders: Tree;
  places: Record<string, Place>;
  tasks: Record<string, Tasks>;
  titles: Record<string, string>;
  hiding: Record<string, string>;
}
/** What a home holds of the tree. */
export interface ListHome {
  nodes?: readonly ListNode[] | null;
  items?: Readonly<Record<string, string>> | null;
}

const NONE: readonly ListNode[] = [];
const NO_ITEMS: Readonly<Record<string, string>> = {};

/** A folder's or task's number; null for another node. */
export function numberOf(id: string | null | undefined): number | null {
  const m = /^(?:folder|task):(\d+)$/.exec(id ?? "");
  return m ? Number(m[1]) : null;
}
/** A group's name, from its node; null for another node. */
export const groupNamed = (id: string | null | undefined): string | null =>
  id && id.startsWith("group:") ? id.slice("group:".length) : null;
export const folderNode = (n: number): string => `folder:${n}`;
export const groupNode = (name: string): string => `group:${name}`;

/** The tree indexed: each node by its id, and the nearest group above each (`groupOf`). */
class Index {
  readonly byId = new Map<string, ListNode>();
  constructor(nodes: readonly ListNode[]) {
    for (const n of nodes) this.byId.set(n.id, n);
  }
  /** The nearest group at or above node `id` -> its name; null: none (a folder of groups, the top). */
  groupOf(id: string | null | undefined): string | null {
    const seen = new Set<string>();
    let at = id ?? null;
    while (at && !seen.has(at)) {
      seen.add(at);
      const name = groupNamed(at);
      if (name !== null) return name;
      at = this.byId.get(at)?.parent ?? null;
    }
    return null;
  }
}

/** The views of `home`'s tree (module doc). */
export function viewsOf(nodes: readonly ListNode[], items: Readonly<Record<string, string>>): ListViews {
  const ix = new Index(nodes);
  const v: ListViews = {
    folders: {},
    gatherer_folders: { folders: [], filed: {} },
    places: {},
    tasks: {},
    titles: {},
    hiding: {},
  };
  const tree = (g: string) => (v.folders[g] ??= { folders: [], filed: {} });
  for (const n of nodes) {
    const kindOfParent = n.parent
      ? (ix.byId.get(n.parent)?.kind ?? (groupNamed(n.parent) !== null ? "group" : null))
      : null;
    const parentFolder = kindOfParent === "folder" ? numberOf(n.parent) : null;
    if (n.kind === "folder") {
      const g = ix.groupOf(n.id);
      const id = numberOf(n.id) as number;
      if (g === null) v.gatherer_folders.folders.push({ id, parent: parentFolder, name: n.name });
      else tree(g).folders.push({ id, parent: parentFolder, name: n.name, closed: n.closed });
    } else if (n.kind === "group") {
      const name = groupNamed(n.id) as string;
      if (n.name) v.titles[name] = n.name;
      if (n.parent && !(n.parent.startsWith("folder:") && !ix.byId.has(n.parent))) {
        // (in a folder no longer there: at the top)
        const into = ix.groupOf(n.parent);
        if (into === null) {
          if (parentFolder !== null) v.gatherer_folders.filed[name] = parentFolder;
        } else v.places[name] = { in: into, folder: parentFolder };
      }
    } else if (n.kind === "task") {
      const g = ix.groupOf(n.id);
      if (g !== null)
        (v.tasks[g] ??= { tasks: [], tasked: {} }).tasks.push({ id: numberOf(n.id) as number, name: n.name });
    }
    if (n.hidden) {
      const name = groupNamed(n.id);
      const key =
        name !== null ? name : n.kind === "folder" && ix.groupOf(n.id) === null ? `groups:${numberOf(n.id)}` : n.id;
      v.hiding[key] = n.hidden;
    }
  }
  for (const t of Object.values(v.tasks)) t.tasks.sort((a, b) => a.id - b.id);
  for (const [item, node] of Object.entries(items)) {
    const g = ix.groupOf(node);
    if (g === null) continue;
    let at: string | null = node;
    if (node.startsWith("task:") && ix.byId.has(node)) {
      (v.tasks[g] ??= { tasks: [], tasked: {} }).tasked[item] = numberOf(node) as number;
      at = ix.byId.get(node)?.parent ?? null;
    }
    const folder = at && at.startsWith("folder:") && ix.byId.has(at) ? numberOf(at) : null;
    if (folder !== null) tree(g).filed[item] = folder;
  }
  return v;
}

const made = new WeakMap<object, WeakMap<object, ListViews>>();

/** The views of `home`'s tree, made once for its `nodes` and `items` as they are (module doc). */
export function listViews(home: ListHome): ListViews {
  const nodes = home.nodes ?? NONE;
  const items = home.items ?? NO_ITEMS;
  let byItems = made.get(nodes);
  if (!byItems) made.set(nodes, (byItems = new WeakMap()));
  let got = byItems.get(items);
  if (!got) byItems.set(items, (got = viewsOf(nodes, items)));
  return got;
}

// ---- the page's own edits, made at once, as the platform will (its answer, or the next home, has the last word)

/** `home`'s tree with group `gname`'s folders and what is filed in them as `change` leaves a copy of them (null: the
 * folders of groups, `gatherer_folders`): new `nodes` and `items`, the rest as it was. */
export function withGroupTree(
  home: ListHome,
  gname: string | null,
  change: (tree: Tree) => void,
): { nodes: ListNode[]; items: Record<string, string> } {
  const nodes = [...(home.nodes ?? NONE)];
  const items = { ...(home.items ?? NO_ITEMS) };
  const v = listViews(home);
  const was = gname === null ? v.gatherer_folders : v.folders[gname] || { folders: [], filed: {} };
  const tree = structuredClone(was) as Tree;
  change(tree);
  const ix = new Index(nodes);
  const mine = (n: ListNode) => n.kind === "folder" && ix.groupOf(n.id) === gname;
  const kept = new Map(nodes.filter(mine).map((n) => [n.id, n]));
  const out = nodes.filter((n) => !mine(n));
  const top = gname === null ? null : groupNode(gname);
  for (const f of tree.folders) {
    const id = folderNode(f.id);
    out.push({
      ...(kept.get(id) ?? { hidden: null }),
      id,
      kind: "folder",
      parent: f.parent === null || f.parent === undefined ? top : folderNode(f.parent),
      name: f.name,
      closed: (f as { closed?: string | null }).closed ?? null,
    } as ListNode);
  }
  if (gname === null) {
    for (let i = 0; i < out.length; i++) {
      const n = out[i];
      if (n.kind !== "group") continue;
      const name = groupNamed(n.id) as string;
      const inFolderOfGroups = n.parent !== null && n.parent.startsWith("folder:") && ix.groupOf(n.parent) === null;
      if (name in tree.filed) out[i] = { ...n, parent: folderNode(tree.filed[name]) };
      else if (inFolderOfGroups) out[i] = { ...n, parent: null };
    }
    for (const name of Object.keys(tree.filed))
      if (!out.some((n) => n.id === groupNode(name)))
        out.push({
          id: groupNode(name),
          kind: "group",
          parent: folderNode(tree.filed[name]),
          name: "",
          hidden: null,
          closed: null,
        });
    return { nodes: out, items };
  }
  // what is filed: an item in a task takes its task there; one no longer filed, at its group's top
  const nowIx = new Index(out);
  for (const [item, node] of Object.entries(items)) {
    if (nowIx.groupOf(node) !== gname && ix.groupOf(node) !== gname) continue;
    const task = node.startsWith("task:") ? out.findIndex((n) => n.id === node) : -1;
    const want = item in tree.filed ? folderNode(tree.filed[item]) : top;
    if (task >= 0) {
      // a task goes where one of its items was filed anew (its others, unchanged, go with it)
      if (tree.filed[item] !== was.filed[item]) out[task] = { ...out[task], parent: want };
    } else if (item in tree.filed) items[item] = want as string;
    else if (!item.startsWith("app:")) delete items[item];
    else items[item] = top as string;
  }
  for (const [item, f] of Object.entries(tree.filed)) if (!(item in items)) items[item] = folderNode(f);
  return { nodes: out, items };
}

/** `home`'s tree with node `key`'s hidden mark (by the key `hiding` has it under) made `choice` ("": none). */
export function withMark(home: ListHome, key: string, choice: string): { nodes: ListNode[] } {
  const id =
    key === "all" || /^(folder|task):\d+$/.test(key)
      ? key
      : /^groups:\d+$/.test(key)
        ? folderNode(Number(key.slice("groups:".length)))
        : groupNode(key);
  const nodes = [...(home.nodes ?? NONE)];
  const at = nodes.findIndex((n) => n.id === id);
  const hidden = choice || null;
  if (at >= 0) nodes[at] = { ...nodes[at], hidden };
  else if (hidden && (id === "all" || id.startsWith("group:")))
    nodes.push({ id, kind: id === "all" ? "all" : "group", parent: null, name: "", hidden, closed: null });
  return { nodes };
}

/** `home`'s tree with group `gname` titled `title` ("": its own name shown). */
export function withTitle(home: ListHome, gname: string, title: string): { nodes: ListNode[] } {
  const id = groupNode(gname);
  const nodes = [...(home.nodes ?? NONE)];
  const at = nodes.findIndex((n) => n.id === id);
  if (at >= 0) nodes[at] = { ...nodes[at], name: title };
  else if (title) nodes.push({ id, kind: "group", parent: null, name: title, hidden: null, closed: null });
  return { nodes };
}

/** The tree (`nodes`, `items`) whose views are `v` -- any of them given -- the views' other way (`viewsOf`): for a page
 * or test that has the list as views. A task sits where its first item is filed; a folder of groups is numbered as
 * given (numbers the folders in groups don't have). */
export function listFrom(v: Partial<ListViews>): { nodes: ListNode[]; items: Record<string, string> } {
  const nodes: ListNode[] = [];
  const items: Record<string, string> = {};
  const groups = new Map<string, ListNode>();
  const group = (name: string) => {
    if (!groups.has(name))
      groups.set(name, { id: groupNode(name), kind: "group", parent: null, name: "", hidden: null, closed: null });
    return groups.get(name)!;
  };
  const gf = v.gatherer_folders ?? { folders: [], filed: {} };
  for (const f of gf.folders)
    nodes.push({
      id: folderNode(f.id),
      kind: "folder",
      parent: f.parent === null || f.parent === undefined ? null : folderNode(f.parent),
      name: f.name,
      hidden: null,
      closed: null,
    });
  for (const [name, f] of Object.entries(gf.filed)) group(name).parent = folderNode(f);
  for (const [g, t] of Object.entries(v.folders ?? {})) {
    const there = new Set(t.folders.map((f) => f.id));
    for (const f of t.folders)
      nodes.push({
        id: folderNode(f.id),
        kind: "folder",
        // (a parent not there: at the group's top, as the views read it)
        parent:
          f.parent === null || f.parent === undefined || !there.has(f.parent) ? groupNode(g) : folderNode(f.parent),
        name: f.name,
        hidden: null,
        closed: (f as { closed?: string | null }).closed ?? null,
      });
    for (const [item, f] of Object.entries(t.filed)) items[item] = folderNode(f);
  }
  for (const [g, p] of Object.entries(v.places ?? {}))
    group(g).parent = p.folder === null || p.folder === undefined ? groupNode(p.in) : folderNode(p.folder);
  for (const [g, ts] of Object.entries(v.tasks ?? {}))
    for (const t of ts.tasks) {
      const members = Object.entries(ts.tasked)
        .filter(([, id]) => id === t.id)
        .map(([item]) => item);
      const first = members.find((m) => m in items);
      nodes.push({
        id: `task:${t.id}`,
        kind: "task",
        parent: first ? items[first] : groupNode(g),
        name: t.name ?? "",
        hidden: null,
        closed: null,
      });
      for (const m of members) items[m] = `task:${t.id}`;
    }
  for (const [g, title] of Object.entries(v.titles ?? {})) group(g).name = title;
  for (const [key, choice] of Object.entries(v.hiding ?? {})) {
    const at = nodes.find((n) => n.id === key || (key.startsWith("groups:") && n.id === `folder:${key.slice(7)}`));
    if (at) at.hidden = choice;
    else if (key === "all")
      nodes.push({ id: "all", kind: "all", parent: null, name: "", hidden: choice, closed: null });
    else if (!/^(folder|task):\d+$/.test(key)) group(key).hidden = choice;
  }
  return { nodes: [...groups.values(), ...nodes], items };
}
