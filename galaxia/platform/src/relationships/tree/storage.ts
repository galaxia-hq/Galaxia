// Where the list's folders are read and written as the old shapes (application_layer/server/folders/kept.py's), for
// group_folders.ts, folders_of_groups.ts and groups.ts: since step 15b's 2c, from the tree's one table of nodes and one
// of items (nodes.ts), which this module reads and writes as the tables they replace had them --
//
//     the folders in groups      `records().folders`: each folder node with a group above it -- {id, group (the
//                                nearest above), parent (the folder it is in; null at its group's top), name, at,
//                                closed} -- numbers never used again (nodes.ts's node_numbers)
//     where each item is         `records().placed`: an actor, an app window -- [its group, its folder or null], a
//                                task's items where the task is -- and each group placed in another group's folder
//                                ("group:<name>": [that group, its folder or null]), the actors first
//     when each group changed    `records().changed`: what each group holds of the list (seconds), the home's
//                                `changed` of a group the later of this and the agent layer's
//     the folders of groups      `ofGroups()`: the folders with no group above them, and the groups in them
//
// A change puts in what changed, each as its record was (`folderEvent`, `groupEvent`, `filedEvent`), in one
// transaction (`put`): an item in a task filed elsewhere takes its task with it (the page files a task's items together).
// A change of a group's folders made as tables (`changeInGroup`: `folders`, `filed`) is made on a copy of them in
// memory, and what it changed put in so. What the agent layer tells of reaches the tree as nodes.ts says.
import { DatabaseSync } from "node:sqlite";
import type { Store } from "../../shared/store.ts";
import { compare, sortedBy } from "../../shared/order.ts";
import { isoUtc } from "../../shared/clock.ts";
import { FolderError } from "../errors.ts";
import {
  folderNode,
  groupNamed,
  groupNode,
  isApp,
  kindOf,
  type Nodes,
  nodesOf,
  numberOf,
  type Snapshot,
  snapshotOf,
  type Writer,
} from "./nodes.ts";

export const OWNER = "relationships";
export const FOLDER = "folder";
export const GROUP = "group";
export const FILED = "filed";
export const APP = "app:"; // an app's instance in a folder (the list's item), kept in `placed`
export const PLACED = "group:"; // a group placed in another group's folder, kept in `placed`

export type Folder = {
  id: number;
  group: string;
  parent: number | null;
  name: string;
  at: string | null;
  closed: string | null;
};
export type Event = {
  type: string;
  payload: Record<string, unknown>;
  properties?: Record<string, unknown>;
};
/** {folders: [{id, parent, name, closed}] (by name, whatever its case), filed: {channel: folder id}} */
export type GroupTree = {
  folders: { id: number; parent: number | null; name: string; closed: string | null }[];
  filed: Record<string, number>;
};
export type GroupsTree = {
  folders: { id: number; parent: number | null; name: string }[];
  filed: Record<string, number>;
};

/** What the list holds (module doc): the folders there are, where each item is -- an actor in a folder, an app's
 * instance, a group placed in another's folder: [its group, its folder or null] -- the highest folder id ever kept
 * (gone or not: the next is made above it), and when what each group holds of the list last changed. */
export class Records {
  folders = new Map<number, Folder>();
  placed = new Map<string, [string, number | null]>();
  top = 0;
  changed = new Map<string, number>();
}

const AS_TABLES = [
  `CREATE TABLE folders (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    group_name TEXT NOT NULL,
    parent     INTEGER,
    name       TEXT NOT NULL,
    at         TEXT NOT NULL,
    closed     TEXT
)`,
  `CREATE TABLE filed (
    group_name TEXT NOT NULL,
    channel    TEXT NOT NULL,
    folder     INTEGER NOT NULL,
    at         TEXT NOT NULL,
    PRIMARY KEY (group_name, channel)
)`,
];

/** Now (ISO, UTC), by the held clock (Python's time.time()): the clock an actor's activity is told by, which a
 * folder's `closed` is compared with. */
export type Now = () => number;

export class Kept {
  private store: Store;
  private now: Now;
  /** the tree's tables (nodes.ts): declared there */
  readonly nodes: Nodes;
  /** within `oneRead`: the records read there */
  private held: Records | null | undefined = undefined;

  constructor(store: Store, now: Now) {
    this.store = store;
    this.now = now;
    this.nodes = nodesOf(store, now);
  }

  /** Now (ISO, UTC), by the held clock: when a folder was made, an actor filed, a folder closed. */
  nowIso(): string {
    return isoUtc(this.now());
  }

  /** (step 35) Node `node`'s group setting kept as `group` -- a group's name, ALONE; null: unset (a group's row kept for
   * nothing else then gone). */
  setGroup(node: string, group: string | null): void {
    this.nodes.change((w) => {
      w.put(node, { grp: group });
      if (group === null) w.prune(node);
    });
  }

  /** (step 35) Each of `items` put back under the node it was under (a folder or task still there; a group's top), and
   * each task back under the node it was (`tasks`): after the agent layer moved them to another group, which files them
   * at its top -- a group changed apart from where things are filed. */
  refile(items: ReadonlyMap<string, string>, tasks: ReadonlyMap<string, string | null>): void {
    this.nodes.change((w) => {
      for (const [task, parent] of tasks) if (w.row(task) && parent !== null) w.moveTask(task, parent);
      for (const [item, node] of items) {
        const k = kindOf(node);
        if (k === "group" || ((k === "folder" || k === "task") && w.row(node))) w.putItem(item, node);
      }
      w.tidyTasks();
    });
  }

  /** Within it, the records read once (`records`): what one read of the home asks of them -- the folders, the
   * places, when each group's changed -- all from the same read. */
  oneRead<T>(fn: () => T): T {
    if (this.held !== undefined) return fn();
    this.held = null;
    try {
      return fn();
    } finally {
      this.held = undefined;
    }
  }

  /** The list's records, read-only: empty while nothing is kept. A database or table not there yet is nothing read;
   * any other error (the database locked past the store's timeout) is thrown. Within `oneRead`, the first read's. */
  records(): Records {
    if (this.held) return this.held;
    const got = this.store.reading((db) => recordsOf(snapshotOf(db)));
    if (this.held === null) this.held = got;
    return got;
  }

  /** `events` (folderEvent, groupEvent, filedEvent) put in, in one transaction: each group they touch changed now.
   * FolderError if they were not kept (the database locked past the store's timeout). */
  put(_group: string, events: readonly Event[]): void {
    if (!events.length) return;
    try {
      this.nodes.change((w) => {
        const touched = new Set<string>();
        for (const e of events) apply(w, e, touched);
        const now = this.now();
        for (const g of [...touched].sort(compare))
          if (g) {
            const was = w.row(groupNode(g))?.changed ?? null;
            w.put(groupNode(g), { changed: was === null ? now : Math.max(was, now) });
          }
      });
    } catch (err) {
      if (err instanceof FolderError) throw err;
      if ((err as { code?: string }).code === "ERR_SQLITE_ERROR")
        throw new FolderError(`the platform couldn't save the change (${(err as Error).message})`);
      throw err;
    }
  }

  /** `fn(db)` on a connection holding the folders in groups as tables (`folders`, `filed`: what is filed in them,
   * actors and apps' instances alike), in a transaction of its own, rolled back if it throws -> what it answers: what
   * it changed put in at once (`put`), as each item's change. A copy of the list's, in memory: so a change reads and
   * writes them as tables, and what it changed is kept as the list keeps it. FolderError, and nothing kept, if it was
   * not. */
  changeInGroup<T>(group: string, fn: (db: DatabaseSync) => T): T {
    if (!group) throw new FolderError("which group?");
    const r = this.records();
    const kept = new Map([...r.folders].map(([fid, f]) => [fid, { ...f }]));
    const db = new DatabaseSync(":memory:");
    let got: T;
    let before: Tree;
    let after: Tree;
    try {
      for (const statement of AS_TABLES) db.exec(statement);
      const folder = db.prepare(
        "INSERT INTO folders (id, group_name, parent, name, at, closed) VALUES (?, ?, ?, ?, ?, ?)",
      );
      for (const f of kept.values())
        folder.run(f.id, String(f.group), f.parent, String(f.name), f.at || this.nowIso(), f.closed);
      db.exec("DELETE FROM sqlite_sequence WHERE name = 'folders'"); // an id is never used again
      db.prepare("INSERT INTO sqlite_sequence (name, seq) VALUES ('folders', ?)").run(Math.max(r.top, ...kept.keys()));
      const filed = db.prepare("INSERT INTO filed (group_name, channel, folder, at) VALUES (?, ?, ?, '')");
      for (const [g, ch, f] of filedOf(kept, r.placed)) filed.run(g, ch, f);
      before = tree(db);
      db.exec("BEGIN");
      try {
        got = fn(db);
        db.exec("COMMIT");
      } catch (err) {
        if (db.isTransaction) db.exec("ROLLBACK");
        throw err;
      }
      after = tree(db);
    } finally {
      db.close();
    }
    const events: Event[] = [];
    const fids = [...new Set([...before.folders.keys(), ...after.folders.keys()])].sort((a, b) => a - b);
    for (const fid of fids)
      if (JSON.stringify(before.folders.get(fid)) !== JSON.stringify(after.folders.get(fid)))
        events.push(folderEvent(fid, after.folders.get(fid) ?? null));
    const keys = sortedBy(new Set([...before.filed.keys(), ...after.filed.keys()]), (k) => k.split("\u0000"));
    for (const k of keys)
      if (before.filed.get(k) !== after.filed.get(k)) {
        const [g, c] = k.split("\u0000");
        events.push(placedEvent(g, c, after.filed.get(k) ?? null));
      }
    this.put(group, events);
    return got;
  }

  /** {group: {folders: [{id, parent, name, closed}] (by name, whatever its case), filed: {channel: folder id}}}, of
   * every group with a folder: {} when there is none yet. */
  inGroups(): Record<string, GroupTree> {
    return inGroupsOfRecords(this.records());
  }

  /** {group: [the group it is placed in, its folder or null]} of each group placed in another group's folder. */
  places(): Map<string, [string, number | null]> {
    const out = new Map<string, [string, number | null]>();
    for (const [k, v] of this.records().placed) if (k.startsWith(PLACED)) out.set(k.slice(PLACED.length), v);
    return out;
  }

  /** {group: when its folders, or what is filed in them, last changed}. */
  changed(): Map<string, number> {
    return new Map(this.records().changed);
  }

  // ---- the folders above groups

  /** {folders: [{id, parent, name}] (by name, whatever its case), filed: {group: folder id}}, read-only: both empty
   * while none is kept. */
  ofGroups(): GroupsTree {
    return ofGroupsOf(this.store.reading((db) => snapshotOf(db)));
  }

  /** The group `group` merged into another: gone from the folders above groups. */
  mergedAway(group: string): void {
    this.nodes.change((w) => {
      const own = groupNode(group);
      const r = w.row(own);
      if (r && kindOf(r.parent) === "folder" && w.snapshot().groupOf(r.parent) === null) {
        w.put(own, { parent: null });
        w.prune(own);
      }
    });
  }
}

/** Every group's folders and what is filed in them, as the tables before had them (`Kept.inGroups`'s). */
export function inGroupsOfRecords(r: Records): Record<string, GroupTree> {
  const found: Record<string, GroupTree> = {};
  const folders = sortedBy(r.folders.values(), (f) => [String(f.group), String(f.name).toLowerCase(), String(f.name)]);
  for (const f of folders)
    (found[String(f.group)] ??= { folders: [], filed: {} }).folders.push({
      id: f.id,
      parent: f.parent,
      name: f.name,
      closed: f.closed,
    });
  for (const [g, ch, f] of filedOf(r.folders, r.placed)) (found[g] ??= { folders: [], filed: {} }).filed[ch] = f;
  return found;
}

/** `inGroupsOfRecords` of the tree `s`. */
export const inGroupsOf = (s: Snapshot): Record<string, GroupTree> => inGroupsOfRecords(recordsOf(s));

/** The records (module doc) as the tree `s` has them. */
export function recordsOf(s: Snapshot): Records {
  const r = new Records();
  const folders = [...s.nodes.values()]
    .filter((n) => n.kind === "folder" && s.groupOf(n.id) !== null)
    .sort((a, b) => (numberOf(a.id) as number) - (numberOf(b.id) as number));
  for (const n of folders) {
    const id = numberOf(n.id) as number;
    r.folders.set(id, {
      id,
      group: s.groupOf(n.id) as string,
      parent: kindOf(n.parent) === "folder" ? numberOf(n.parent) : null,
      name: n.name,
      at: n.at,
      closed: n.closed,
    });
  }
  r.top = s.last("folder");
  const placeOf = (node: string | null): [string, number | null] | null => {
    const at = kindOf(node) === "task" ? (s.nodes.get(node as string)?.parent ?? null) : node;
    const g = s.groupOf(at);
    return g === null ? null : [g, kindOf(at) === "folder" ? numberOf(at) : null];
  };
  const later: [string, [string, number | null], string][] = [];
  for (const i of s.items.values()) {
    const p = placeOf(i.node);
    if (!p) continue;
    if (isApp(i.item)) later.push([i.item, p, i.at]);
    else r.placed.set(i.item, p);
  }
  for (const n of s.nodes.values()) {
    if (n.kind !== "group" || !n.parent) continue;
    const into = s.groupOf(n.parent);
    if (into === null) continue; // in a folder of groups: ofGroups'
    later.push([
      PLACED + (groupNamed(n.id) as string),
      [into, kindOf(n.parent) === "folder" ? numberOf(n.parent) : null],
      n.at,
    ]);
  }
  for (const [k, p] of sortedBy(later, (x) => [x[2]])) r.placed.set(k, p);
  for (const n of s.nodes.values())
    if (n.kind === "group" && n.changed !== null) r.changed.set(groupNamed(n.id) as string, n.changed);
  return r;
}

/** The folders of groups (module doc) as the tree `s` has them. */
export function ofGroupsOf(s: Snapshot): GroupsTree {
  const got: GroupsTree = { folders: [], filed: {} };
  const folders = [...s.nodes.values()].filter((n) => n.kind === "folder" && s.groupOf(n.id) === null);
  for (const n of sortedBy(folders, (f) => [f.name.toLowerCase(), f.name]))
    got.folders.push({
      id: numberOf(n.id) as number,
      parent: kindOf(n.parent) === "folder" ? numberOf(n.parent) : null,
      name: n.name,
    });
  const filed = [...s.nodes.values()].filter(
    (n) => n.kind === "group" && kindOf(n.parent) === "folder" && s.groupOf(n.parent) === null,
  );
  for (const n of sortedBy(filed, (g) => [g.at])) got.filed[groupNamed(n.id) as string] = numberOf(n.parent) as number;
  return got;
}

/** A folder's change: as it is now, `row` [group, parent, name, at, closed]; null: deleted. */
export function folderEvent(fid: number, row: readonly unknown[] | null): Event {
  const payload =
    row === null
      ? { id: fid, gone: true }
      : { id: fid, group: row[0], parent: row[1], name: row[2], at: row[3], closed: row[4] };
  return { type: FOLDER, payload };
}

/** An app's instance, or a group placed in another's folder, in `group`'s folder `folder` (a group placed in no
 * group's, `group` "": back at the list's top). */
export function filedEvent(group: string, item: string, folder: number | null): Event {
  return { type: FILED, payload: { item, group, folder } };
}

/** An actor filed in its group's folder (null: its top). */
export function groupEvent(group: string, channel: string, folder: number | null): Event {
  return { type: GROUP, properties: { channel }, payload: { group, folder } };
}

/** Where an item of the list is: an actor's (`groupEvent`), an app's or a group's (`filedEvent`). */
export function placedEvent(group: string, key: string, folder: number | null): Event {
  return key.startsWith(APP) || key.startsWith(PLACED)
    ? filedEvent(group, key, folder)
    : groupEvent(group, key, folder);
}

/** Item `item` put under node `node` -- an item in a task taking its task there. */
function place(w: Writer, item: string, node: string): void {
  const row = w.item(item);
  if (row && kindOf(row.node) === "task") w.moveTask(row.node, node);
  else w.leave(item, node);
}

function apply(w: Writer, event: Event, touched: Set<string>): void {
  const p = event.payload;
  if (event.type === FOLDER) {
    const id = folderNode(Math.trunc(Number(p.id)));
    if (p.gone) {
      const g = w.snapshot().groupOf(id);
      w.drop(id);
      if (g !== null) touched.add(g);
      return;
    }
    const parent =
      p.parent === null || p.parent === undefined
        ? groupNode(String(p.group))
        : folderNode(Math.trunc(Number(p.parent)));
    w.put(id, {
      kind: "folder",
      parent,
      name: String(p.name),
      at: (p.at as string) || w.at,
      closed: (p.closed ?? null) as string | null,
    });
    touched.add(String(p.group));
  } else if (event.type === GROUP) {
    const channel = String((event.properties as Record<string, unknown>).channel);
    const group = String(p.group);
    const folder = p.folder ?? null;
    place(w, channel, folder === null ? groupNode(group) : folderNode(Math.trunc(Number(folder))));
    touched.add(group);
  } else if (event.type === FILED) {
    const item = String(p.item);
    const group = String(p.group || "");
    const folder = p.folder ?? null;
    const at = folder === null ? groupNode(group) : folderNode(Math.trunc(Number(folder)));
    if (item.startsWith(PLACED)) {
      const own = groupNode(item.slice(PLACED.length));
      if (!group) {
        // a group placed nowhere: at the list's top again (one in a folder of groups stays there: ofGroups')
        const r = w.row(own);
        if (r && r.parent && !(kindOf(r.parent) === "folder" && w.snapshot().groupOf(r.parent) === null)) {
          w.put(own, { parent: null });
          w.prune(own);
        }
        return;
      }
      w.put(own, { kind: "group", parent: at, at: w.at });
    } else place(w, item, at);
    touched.add(group);
  } else throw new Error(`no such change of the list: '${event.type}'`);
}

type Tree = { folders: Map<number, unknown[]>; filed: Map<string, number> };

/** [{id: [group, parent, name, at, closed]}, {`group\0key`: folder id}] as `db` has them. */
function tree(db: DatabaseSync): Tree {
  const folders = new Map<number, unknown[]>();
  for (const r of db.prepare("SELECT id, group_name, parent, name, at, closed FROM folders").all() as {
    id: number;
    group_name: string;
    parent: number | null;
    name: string;
    at: string;
    closed: string | null;
  }[])
    folders.set(r.id, [r.group_name, r.parent, r.name, r.at, r.closed]);
  const filed = new Map<string, number>();
  for (const r of db.prepare("SELECT group_name, channel, folder FROM filed").all() as {
    group_name: string;
    channel: string;
    folder: number;
  }[])
    filed.set(`${r.group_name}\u0000${r.channel}`, r.folder);
  return { folders, filed };
}

/** [group, key, folder id] of each actor or app's instance in a folder of its own group: one whose folder is not
 * there, or is another group's, is at its group's top. */
export function filedOf(
  kept: Map<number, Folder>,
  placed: Map<string, [string, number | null]>,
): [string, string, number][] {
  const out: [string, string, number][] = [];
  for (const [ch, [g, f]] of placed)
    if (f !== null && kept.has(f) && (kept.get(f) as Folder).group === g && !ch.startsWith(PLACED))
      out.push([g, ch, f]);
  return out;
}
