// The list's tree as galaxia.db keeps it (DESIGN.md, step 15b, 2c): one table of NODES -- the folders, the groups,
// the tasks -- and one of ITEMS, each actor or app window and the node it is under, in place of the ten tables the
// folders in groups, the folders of groups, the groups placed in another's folder, the tasks, the groups' titles and
// the hidden marks were each kept in (schema version 1; `migrate` carries them over once, and leaves them, unread).
//
//     nodes         id       "folder:<n>", "task:<n>", "group:<name>" (an actor on its own's: "group:self:<channel>"),
//                            or "all", the list's top
//                   kind     folder | task | group | all
//                   parent   the node it is in; NULL: the list's top
//                   name     a folder's or task's name; a group's title ("": its own)
//                   hidden   "hidden" | "shown"; NULL: as its activity has it
//                   closed   when a folder was closed; NULL: open
//                   at       when it was made, or last put where it is
//                   changed  a group's: when what it holds of the list last changed (seconds)
//                   grp      (step 35) a folder's or a group's GROUP SETTING, the group what starts in it gets: a
//                            group's name, or "self:" (on its own); NULL: unset -- a folder's, its parent's; a group's,
//                            its own (`startGroup`)
//     items         item     an actor, by its channel (or the one the platform started it under), or an app window,
//                            "app:<instance id>"
//                   node     the node it is under (none: its group's top)
//                   at       when it was put there
//     node_numbers  the highest number each kind has had, gone or not: one is never used again
//
// A group is a node whether it has a row or not: "group:<name>" with none is at the list's top, untitled, hidden as its
// activity has it. (Step 35) What starts in a node gets the nearest group setting at or above it -- a group's own name
// where its own is unset -- else the list's top's (the home's start group, `[start] group`): `startGroup`. A folder's or task's GROUP is the nearest group above it (`groupOf`); a folder with none above it
// is a folder of groups. A task is a leaf: its items are under it, and it is where they all are. An actor's group is
// the agent layer's (an app window's, its instance's): one under a node of another group is read as at its own
// group's top.
//
// What the agent layer tells of (shared/store.ts's moveActors, mergeGroup, discardActor) reaches the tree as the
// tables it replaces said: actors moved to another group leave their folders -- at the new group's top, groups.ts
// files them after -- and a task with any of them goes whole, its others leaving it; a group merged away, its actors
// out of its folders, its tasks at the other group's top, its own row (title, hidden mark, where it was filed among
// the folders of groups) gone, its folders and apps left for groups.ts's `merge` to carry; an actor discarded, gone.
// After each, a task left with fewer than two items is gone, its last item where the task was (`tidyTasks`).
import type { DatabaseSync } from "node:sqlite";
import { columns, has, type Store } from "../../shared/store.ts";
import { isoUtc } from "../../shared/clock.ts";

export const OWNER = "relationships";
export const TABLES = ["nodes", "items", "node_numbers"];
/** galaxia.db's version with the tree as nodes */
export const VERSION = 2;
/** (step 35) galaxia.db's version with the nodes' group settings (`grp`) */
export const GROUPS_VERSION = 3;
/** a group setting for on its own: what starts there shares context with no one */
export const ALONE = "self:";

export const ALL = "all";
export const FOLDER_NODE = "folder:";
export const TASK_NODE = "task:";
export const GROUP_NODE = "group:";
/** an app window, as an item */
export const APP_ITEM = "app:";

export type Kind = "folder" | "task" | "group" | "all";
export type NodeRow = {
  id: string;
  kind: Kind;
  parent: string | null;
  name: string;
  hidden: string | null;
  closed: string | null;
  at: string;
  changed: number | null;
  /** (step 35) its group setting: a group's name, ALONE, or null (unset) */
  grp: string | null;
};
export type ItemRow = { item: string; node: string; at: string };

export const SCHEMA = [
  `CREATE TABLE IF NOT EXISTS nodes (
    id      TEXT PRIMARY KEY,
    kind    TEXT NOT NULL,
    parent  TEXT,
    name    TEXT NOT NULL DEFAULT '',
    hidden  TEXT,
    closed  TEXT,
    at      TEXT NOT NULL,
    changed REAL,
    grp     TEXT
)`,
  "CREATE INDEX IF NOT EXISTS nodes_parent ON nodes (parent)",
  `CREATE TABLE IF NOT EXISTS items (
    item TEXT PRIMARY KEY,
    node TEXT NOT NULL,
    at   TEXT NOT NULL
)`,
  "CREATE INDEX IF NOT EXISTS items_node ON items (node)",
  `CREATE TABLE IF NOT EXISTS node_numbers (
    kind TEXT PRIMARY KEY,
    last INTEGER NOT NULL
)`,
];

export const folderNode = (n: number): string => FOLDER_NODE + n;
export const taskNode = (n: number): string => TASK_NODE + n;
export const groupNode = (name: string): string => GROUP_NODE + name;

/** The kind a node's id says; null: not a node's. */
export function kindOf(id: string | null | undefined): Kind | null {
  if (!id) return null;
  if (id === ALL) return "all";
  if (id.startsWith(GROUP_NODE)) return "group";
  if (/^folder:\d+$/.test(id)) return "folder";
  if (/^task:\d+$/.test(id)) return "task";
  return null;
}

/** A folder's or task's number; null for another node. */
export function numberOf(id: string | null | undefined): number | null {
  const m = /^(?:folder|task):(\d+)$/.exec(id ?? "");
  return m ? Number(m[1]) : null;
}

/** A group's name, from its node's id; null for another node. */
export function groupNamed(id: string | null | undefined): string | null {
  return id && id.startsWith(GROUP_NODE) ? id.slice(GROUP_NODE.length) : null;
}

export const isApp = (item: string): boolean => item.startsWith(APP_ITEM);

/** A row for a node with none: a group's, at the list's top, as it is with no row. */
function bare(id: string, at = ""): NodeRow {
  return {
    id,
    kind: kindOf(id) ?? "folder",
    parent: null,
    name: "",
    hidden: null,
    closed: null,
    at,
    changed: null,
    grp: null,
  };
}

/** The tree, as one read found it. */
export class Snapshot {
  readonly nodes = new Map<string, NodeRow>();
  /** in the order they were put there */
  readonly items = new Map<string, ItemRow>();
  readonly numbers = new Map<string, number>();
  private kids: Map<string, string[]> | null = null;

  /** The node `id`: its row; a group's with none, as it is with none; null for no such node. */
  node(id: string | null | undefined): NodeRow | null {
    if (!id) return null;
    const row = this.nodes.get(id);
    if (row) return row;
    return kindOf(id) === "group" || id === ALL ? bare(id) : null;
  }

  /** The nearest group at or above node `id` -> its name; null: none (a folder of groups, the top). */
  groupOf(id: string | null | undefined): string | null {
    const seen = new Set<string>();
    let at = id ?? null;
    while (at && !seen.has(at)) {
      seen.add(at);
      const name = groupNamed(at);
      if (name !== null) return name;
      at = this.nodes.get(at)?.parent ?? null;
    }
    return null;
  }

  /** (step 35) The group what starts in node `id` gets (null: the list's top): the nearest group setting at or above
   * it -- a group node's own name where its own is unset; a task's, its parent's -- else `top`, the list's top's (the
   * home's start group). ALONE: on its own. */
  startGroup(id: string | null | undefined, top: string): string {
    const seen = new Set<string>();
    let at = id ?? null;
    while (at && at !== ALL && !seen.has(at)) {
      seen.add(at);
      const set = this.nodes.get(at)?.grp ?? null;
      if (set) return set;
      const name = groupNamed(at);
      if (name !== null) return name;
      at = this.nodes.get(at)?.parent ?? null;
    }
    return top;
  }

  /** The nodes in node `id` (null: at the list's top), as kept. */
  inside(id: string | null): NodeRow[] {
    if (!this.kids) {
      this.kids = new Map();
      for (const n of this.nodes.values()) {
        const k = n.parent ?? "";
        if (!this.kids.has(k)) this.kids.set(k, []);
        (this.kids.get(k) as string[]).push(n.id);
      }
    }
    return (this.kids.get(id ?? "") ?? []).map((k) => this.nodes.get(k) as NodeRow);
  }

  /** The items under node `id`, in the order they were put there. */
  itemsIn(id: string): string[] {
    return [...this.items.values()].filter((i) => i.node === id).map((i) => i.item);
  }

  /** The highest number `kind` has had: of node_numbers, or of a node there. */
  last(kind: "folder" | "task"): number {
    let top = this.numbers.get(kind) ?? 0;
    for (const id of this.nodes.keys()) if (kindOf(id) === kind) top = Math.max(top, numberOf(id) as number);
    return top;
  }
}

/** The tree as `db` has it now; empty while it has none (a database or table not there yet: nothing kept). */
export function snapshotOf(db: DatabaseSync | null): Snapshot {
  const s = new Snapshot();
  if (!db || !has(db, "nodes")) return s;
  const grp = columns(db, "nodes").includes("grp") ? "grp" : "NULL AS grp"; // (a file before version 3: none set)
  for (const r of db
    .prepare(`SELECT id, kind, parent, name, hidden, closed, at, changed, ${grp} FROM nodes ORDER BY rowid`)
    .all() as NodeRow[])
    s.nodes.set(r.id, { ...r, changed: r.changed === null ? null : Number(r.changed), grp: r.grp ?? null });
  if (has(db, "items"))
    for (const r of db.prepare("SELECT item, node, at FROM items ORDER BY at, rowid").all() as ItemRow[])
      s.items.set(r.item, r);
  if (has(db, "node_numbers"))
    for (const r of db.prepare("SELECT kind, last FROM node_numbers").all() as { kind: string; last: number }[])
      s.numbers.set(r.kind, Number(r.last));
  return s;
}

/** The tree changed in `db`'s open transaction, `at` the time each change is kept with. */
export class Writer {
  readonly db: DatabaseSync;
  readonly at: string;

  constructor(db: DatabaseSync, at: string) {
    this.db = db;
    this.at = at;
  }

  /** The tree as this transaction has it so far. */
  snapshot(): Snapshot {
    return snapshotOf(this.db);
  }

  /** The next number of `kind` (never one used before) -> it. */
  next(kind: "folder" | "task"): number {
    const n = Math.max(this.snapshot().last(kind), 0) + 1;
    this.counted(kind, n);
    return n;
  }

  /** `kind` has had number `n`: none below it is given again. */
  counted(kind: "folder" | "task", n: number): void {
    this.db
      .prepare(
        "INSERT INTO node_numbers (kind, last) VALUES (?, ?) ON CONFLICT (kind) DO UPDATE SET last = max(last, excluded.last)",
      )
      .run(kind, n);
  }

  /** Node `id`'s row; null for none. */
  row(id: string): NodeRow | null {
    const r = this.db
      .prepare("SELECT id, kind, parent, name, hidden, closed, at, changed, grp FROM nodes WHERE id = ?")
      .get(id) as NodeRow | undefined;
    return r ? { ...r, grp: r.grp ?? null } : null;
  }

  /** Node `id` kept as `row` says, the rest as it was (a group's with no row: made). */
  put(id: string, row: Partial<Omit<NodeRow, "id">>): void {
    const was = this.row(id) ?? bare(id, this.at);
    const n = { ...was, ...row, id };
    this.db
      .prepare(
        "INSERT INTO nodes (id, kind, parent, name, hidden, closed, at, changed, grp) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) " +
          "ON CONFLICT (id) DO UPDATE SET kind = excluded.kind, parent = excluded.parent, name = excluded.name, " +
          "hidden = excluded.hidden, closed = excluded.closed, at = excluded.at, changed = excluded.changed, " +
          "grp = excluded.grp",
      )
      .run(n.id, n.kind, n.parent, n.name, n.hidden, n.closed, n.at || this.at, n.changed, n.grp ?? null);
    const k = kindOf(id);
    if (k === "folder" || k === "task") this.counted(k, numberOf(id) as number);
  }

  /** Node `id` gone (what is in it: the caller's). */
  drop(id: string): void {
    this.db.prepare("DELETE FROM nodes WHERE id = ?").run(id);
  }

  /** A group's or the top's row gone where it holds nothing a row is for (no place, title, mark, change or group
   * setting). */
  prune(id: string): void {
    const r = this.row(id);
    if (
      r &&
      (r.kind === "group" || r.kind === "all") &&
      !r.parent &&
      !r.name &&
      !r.hidden &&
      r.changed === null &&
      !r.grp
    )
      this.drop(id);
  }

  /** Item `item`'s row; null: at its group's top. */
  item(item: string): ItemRow | null {
    return (
      (this.db.prepare("SELECT item, node, at FROM items WHERE item = ?").get(item) as ItemRow | undefined) ?? null
    );
  }

  /** Item `item` put under node `node`. */
  putItem(item: string, node: string): void {
    this.db
      .prepare(
        "INSERT INTO items (item, node, at) VALUES (?, ?, ?) " +
          "ON CONFLICT (item) DO UPDATE SET node = excluded.node, at = excluded.at",
      )
      .run(item, node, this.at);
  }

  /** Item `item` at its group's top: its row gone. */
  dropItem(item: string): void {
    this.db.prepare("DELETE FROM items WHERE item = ?").run(item);
  }

  /** Item `item` put where node `place` is: an actor at a group's top keeps no row; an app window keeps its group's
   * (its group's top, as the window was). */
  leave(item: string, place: string | null): void {
    if (!place || (kindOf(place) === "group" && !isApp(item))) this.dropItem(item);
    else this.putItem(item, place);
  }

  /** The items under node `id`, in the order they were put there. */
  itemsIn(id: string): string[] {
    return (
      this.db.prepare("SELECT item FROM items WHERE node = ? ORDER BY at, rowid").all(id) as { item: string }[]
    ).map((r) => r.item);
  }

  /** Task `task` put under node `parent`, everything in it with it. */
  moveTask(task: string, parent: string): void {
    const r = this.row(task);
    if (r && r.parent !== parent) this.put(task, { parent, at: this.at });
  }

  /** Each task left with fewer than two items gone, its last item where the task was. */
  tidyTasks(): void {
    for (const t of this.db
      .prepare(
        "SELECT n.id, n.parent FROM nodes n WHERE n.kind = 'task' AND " +
          "(SELECT count(*) FROM items i WHERE i.node = n.id) < 2",
      )
      .all() as { id: string; parent: string | null }[]) {
      for (const item of this.itemsIn(t.id)) this.leave(item, t.parent);
      this.drop(t.id);
    }
  }
}

/** Node ids as the hidden marks are kept by (the page's keys): a group's name, "folder:<n>", "groups:<n>" (a folder
 * of groups, as the list's coordinator agents name it), "task:<n>", "all". */
export function markedNode(key: string): string {
  if (key === ALL) return ALL;
  const m = /^(folder|groups|task):(\d+)$/.exec(key);
  if (m) return m[1] === "task" ? taskNode(Number(m[2])) : folderNode(Number(m[2]));
  return groupNode(key);
}

/** The key node `id` is marked by (`markedNode`'s other way). */
export function markKey(s: Snapshot, id: string): string {
  const name = groupNamed(id);
  if (name !== null) return name;
  if (kindOf(id) === "folder" && s.groupOf(id) === null) return `groups:${numberOf(id)}`;
  return id;
}

/** A node as the home gives it (`listOf`). */
export type ListNode = {
  id: string;
  kind: Kind;
  parent: string | null;
  name: string;
  hidden: string | null;
  closed: string | null;
  /** (step 35) its own group setting, where it has one: a group's name, or ALONE ("self:"); none: unset (its parent's;
   * a group's, its own) */
  group?: string;
};
/** The list's tree as the home gives it: `nodes` -- every folder (in a group, or of groups: none above it), task, and
 * group or the top ("all") with a place, title or hidden mark; by kind, folders by name, whatever its case, tasks by
 * number -- and `items`, {item: the node it is under} (an item with none: at its group's top), in the order put there. */
export type ListTree = { nodes: ListNode[]; items: Record<string, string> };

const KIND_ORDER: Record<Kind, number> = { all: 0, group: 1, folder: 2, task: 3 };

/** The list's tree as the home gives it (ListTree), from `s`. */
export function listOf(s: Snapshot): ListTree {
  const shown = [...s.nodes.values()].filter(
    (n) =>
      (n.kind !== "group" && n.kind !== "all") ||
      n.parent !== null ||
      n.name !== "" ||
      n.hidden !== null ||
      n.grp !== null,
  );
  const byName = (n: NodeRow) => (n.kind === "folder" ? n.name.toLowerCase() : "");
  shown.sort(
    (a, b) =>
      KIND_ORDER[a.kind] - KIND_ORDER[b.kind] ||
      (byName(a) < byName(b) ? -1 : byName(a) > byName(b) ? 1 : 0) ||
      (a.name < b.name && a.kind === "folder" ? -1 : a.name > b.name && a.kind === "folder" ? 1 : 0) ||
      (numberOf(a.id) ?? 0) - (numberOf(b.id) ?? 0) ||
      (a.id < b.id ? -1 : a.id > b.id ? 1 : 0),
  );
  const nodes = shown.map((n) => ({
    id: n.id,
    kind: n.kind,
    parent: n.parent,
    name: n.name,
    hidden: n.hidden,
    closed: n.closed,
    ...(n.grp !== null ? { group: n.grp } : {}),
  }));
  const items: Record<string, string> = {};
  for (const i of s.items.values()) items[i.item] = i.node;
  return { nodes, items };
}

/** The tree's tables declared (one a store: `nodesOf`), with what the agent layer's moves, merges and discards do to them (module doc), and the
 * step that carries the tables before them over (`migrate`). `now`: the held clock's seconds. */
const declared = new WeakMap<Store, Nodes>();

/** The store's Nodes (one a store: its tables declared once), on the held clock `now` where one is given. */
export function nodesOf(store: Store, now?: () => number): Nodes {
  let n = declared.get(store);
  if (!n) declared.set(store, (n = new Nodes(store, now ?? (() => Date.now() / 1000))));
  else if (now) n.now = now;
  return n;
}

export class Nodes {
  readonly store: Store;
  /** the held clock's seconds */
  now: () => number;

  constructor(store: Store, now: () => number) {
    this.store = store;
    this.now = now;
    store.declare({
      name: "nodes",
      owner: OWNER,
      statements: [SCHEMA[0], SCHEMA[1]],
      merged: (db, group, to) => this.merged(new Writer(db, this.nowIso()), group, to),
    });
    store.declare({
      name: "items",
      owner: OWNER,
      statements: [SCHEMA[2], SCHEMA[3]],
      onMove: (db, _group, to, actors) => this.moved(new Writer(db, this.nowIso()), to, actors),
      onDiscard: (db, _group, actor) => {
        const w = new Writer(db, this.nowIso());
        w.dropItem(actor);
        w.tidyTasks();
      },
    });
    store.declare({ name: "node_numbers", owner: OWNER, statements: [SCHEMA[4]] });
    store.migration(VERSION, OWNER, migrate);
    store.migration(GROUPS_VERSION, OWNER, withGroups);
  }

  nowIso(): string {
    return isoUtc(this.now());
  }

  /** The tree now, read-only (empty while none is kept). */
  read(): Snapshot {
    return this.store.reading((db) => snapshotOf(db));
  }

  /** `fn` given a Writer in a transaction of its own, rolled back if it throws -> what it answers. */
  change<T>(fn: (w: Writer) => T, more: readonly string[] = []): T {
    return this.store.transaction(OWNER, [...TABLES, ...more], (db) => fn(new Writer(db, this.nowIso())));
  }

  /** (step 35) Node `node`'s group setting kept as `group` -- a group's name, ALONE; null: unset (a group's row kept for
   * nothing else then gone). */
  setGroup(node: string, group: string | null): void {
    this.change((w) => {
      w.put(node, { grp: group });
      if (group === null) w.prune(node);
    });
  }

  /** Actors `actors` moved to group `to` by the agent layer (module doc). */
  private moved(w: Writer, to: string, actors: readonly string[]): void {
    const moving = new Set(actors);
    const tasks = new Set<string>();
    for (const a of actors) {
      const row = w.item(a);
      if (!row) continue;
      if (kindOf(row.node) === "task") tasks.add(row.node);
      else w.dropItem(a);
    }
    for (const t of tasks) {
      const was = w.row(t)?.parent ?? null;
      for (const other of w.itemsIn(t)) if (!moving.has(other)) w.leave(other, was);
      w.moveTask(t, groupNode(to));
    }
    w.tidyTasks();
  }

  /** Group `group` merged into `to` by the agent layer (module doc). */
  private merged(w: Writer, group: string, to: string): void {
    const s = w.snapshot();
    for (const i of s.items.values())
      if (!isApp(i.item) && kindOf(i.node) !== "task" && s.groupOf(i.node) === group) w.dropItem(i.item);
    for (const n of s.nodes.values())
      if (n.kind === "task" && s.groupOf(n.id) === group) w.moveTask(n.id, groupNode(to));
    const own = groupNode(group);
    const r = w.row(own);
    if (r) {
      const inFolderOfGroups = kindOf(r.parent) === "folder" && s.groupOf(r.parent) === null;
      w.put(own, { parent: inFolderOfGroups ? null : r.parent, name: "", hidden: null, changed: null });
      w.prune(own);
    }
    w.tidyTasks();
  }
}

type Old = Record<string, unknown>;

function rows(db: DatabaseSync, table: string, sql: string): Old[] {
  return has(db, table) ? (db.prepare(sql).all() as Old[]) : [];
}

function sequence(db: DatabaseSync, table: string): number {
  if (!has(db, "sqlite_sequence")) return 0;
  const r = db.prepare("SELECT seq FROM sqlite_sequence WHERE name = ?").get(table) as { seq: number } | undefined;
  return r ? Number(r.seq) : 0;
}

/** galaxia.db's step to version 2: the tables the tree was kept in before (version 1's) carried into `nodes` and
 * `items`, once, in the store's transaction; they are left as they were, unread (an older platform still starts on
 * them). A folder of groups is numbered after the folders in groups (`groups:<n>` -> folder n + the highest of
 * theirs), and the coordinator agents and hidden marks naming one follow. */
export function migrate(db: DatabaseSync): void {
  for (const statement of SCHEMA) db.exec(statement);
  if ((db.prepare("SELECT count(*) AS n FROM nodes").get() as { n: number }).n) return; // carried over already
  const w = new Writer(db, isoUtc(Date.now() / 1000));
  const str = (v: unknown): string => (v === null || v === undefined ? "" : String(v));

  // the folders in groups, their numbers kept
  const folders = rows(db, "folders", "SELECT id, group_name, parent, name, at, closed FROM folders ORDER BY id");
  const groupOfFolder = new Map(folders.map((f) => [Number(f.id), str(f.group_name)]));
  let folderTop = sequence(db, "folders");
  for (const f of folders) {
    const id = Number(f.id);
    folderTop = Math.max(folderTop, id);
    const parent = f.parent === null ? null : Number(f.parent);
    const up =
      parent !== null && groupOfFolder.get(parent) === str(f.group_name)
        ? folderNode(parent)
        : groupNode(str(f.group_name));
    w.put(folderNode(id), {
      kind: "folder",
      parent: up,
      name: str(f.name),
      closed: f.closed === null || f.closed === undefined ? null : str(f.closed),
      at: str(f.at) || w.at,
    });
  }
  // the folders of groups, numbered after them
  const ofGroups = rows(db, "gatherer_folders", "SELECT id, parent, name, at FROM gatherer_folders ORDER BY id");
  const renumbered = new Map(ofGroups.map((f) => [Number(f.id), folderTop + Number(f.id)]));
  for (const f of ofGroups)
    w.put(folderNode(renumbered.get(Number(f.id)) as number), {
      kind: "folder",
      parent:
        f.parent === null || !renumbered.has(Number(f.parent))
          ? null
          : folderNode(renumbered.get(Number(f.parent)) as number),
      name: str(f.name),
      at: str(f.at) || w.at,
    });
  w.counted("folder", folderTop + Math.max(sequence(db, "gatherer_folders"), ...ofGroups.map((f) => Number(f.id)), 0));
  for (const r of rows(db, "gatherers_filed", "SELECT group_name, folder, at FROM gatherers_filed ORDER BY at")) {
    const into = renumbered.get(Number(r.folder));
    if (into !== undefined) w.put(groupNode(str(r.group_name)), { parent: folderNode(into), at: str(r.at) || w.at });
  }
  // where each item is: actors filed in their group's folders; app windows and groups placed
  const inGroup = (group: string, folder: unknown): string =>
    folder !== null && folder !== undefined && groupOfFolder.get(Number(folder)) === group
      ? folderNode(Number(folder))
      : groupNode(group);
  for (const r of rows(db, "filed", "SELECT group_name, channel, folder, at FROM filed ORDER BY at, rowid")) {
    const node = inGroup(str(r.group_name), r.folder);
    if (kindOf(node) === "folder") {
      w.db
        .prepare("INSERT OR REPLACE INTO items (item, node, at) VALUES (?, ?, ?)")
        .run(str(r.channel), node, str(r.at));
    }
  }
  for (const r of rows(db, "placed", "SELECT item, group_name, folder, at FROM placed ORDER BY at, rowid")) {
    const item = str(r.item);
    const node = inGroup(str(r.group_name), r.folder);
    if (item.startsWith(GROUP_NODE)) w.put(item, { kind: "group", parent: node, at: str(r.at) || w.at });
    else w.db.prepare("INSERT OR REPLACE INTO items (item, node, at) VALUES (?, ?, ?)").run(item, node, str(r.at));
  }
  // the tasks, each where the first of its actors is (else its first window), its items in it
  const tasked = rows(db, "tasked", "SELECT group_name, channel, task, at FROM tasked ORDER BY at, rowid");
  let taskTop = sequence(db, "tasks");
  for (const t of rows(db, "tasks", "SELECT id, group_name, name, at FROM tasks ORDER BY id")) {
    const id = Number(t.id);
    taskTop = Math.max(taskTop, id);
    const members = tasked.filter((r) => Number(r.task) === id && str(r.group_name) === str(t.group_name));
    if (members.length < 2) continue;
    const first =
      members.find((m) => !isApp(str(m.channel)) && w.item(str(m.channel))) ??
      members.find((m) => isApp(str(m.channel)) && w.item(str(m.channel)));
    const place = first ? (w.item(str(first.channel)) as ItemRow).node : groupNode(str(t.group_name));
    w.put(taskNode(id), { kind: "task", parent: place, name: str(t.name), at: str(t.at) || w.at });
    for (const m of members)
      w.db
        .prepare("INSERT OR REPLACE INTO items (item, node, at) VALUES (?, ?, ?)")
        .run(str(m.channel), taskNode(id), str(m.at));
  }
  w.counted("task", taskTop);
  // the groups' titles, the hidden marks, when each group's list changed
  for (const r of rows(db, "titles", "SELECT group_name, title, at FROM titles"))
    w.put(groupNode(str(r.group_name)), { name: str(r.title) });
  for (const r of rows(db, "hiding", "SELECT group_name, choice FROM hiding")) {
    let key = str(r.group_name);
    const m = /^groups:(\d+)$/.exec(key);
    if (m && renumbered.has(Number(m[1]))) key = `groups:${renumbered.get(Number(m[1]))}`;
    const node = markedNode(key);
    if (kindOf(node) === "group" || node === ALL) w.put(node, { kind: kindOf(node) as Kind, hidden: str(r.choice) });
    else if (w.row(node)) w.put(node, { hidden: str(r.choice) });
  }
  for (const r of rows(db, "folders_changed", "SELECT group_name, at FROM folders_changed"))
    w.put(groupNode(str(r.group_name)), { changed: Number(r.at) });
  // the coordinator agents over a folder of groups (each row once: an old number may be another's new one)
  for (const r of rows(db, "coordinator_over", "SELECT agent, over FROM coordinator_over")) {
    const m = /^groups:(\d+)$/.exec(str(r.over));
    if (m && renumbered.has(Number(m[1])))
      db.prepare("UPDATE coordinator_over SET over = ? WHERE agent = ?").run(
        `groups:${renumbered.get(Number(m[1]))}`,
        str(r.agent),
      );
  }
}

/** (step 35) galaxia.db's step to version 3: the nodes given their group settings (`grp`), every one unset -- a
 * folder's group its parent's, a group's its own, as before. Only a column added: nothing is moved, renamed or
 * renumbered, so the list reads as it did. Again on a file that has the column: nothing. */
export function withGroups(db: DatabaseSync): void {
  if (!has(db, "nodes")) return; // (made at the version, with the column: SCHEMA)
  if (!columns(db, "nodes").includes("grp")) db.exec("ALTER TABLE nodes ADD COLUMN grp TEXT");
}
