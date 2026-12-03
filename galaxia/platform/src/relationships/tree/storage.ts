// Where the list's folders are kept (application_layer/server/folders/kept.py): the platform's own database
// (galaxia.db, through shared/store.ts), read and written by this module alone -- everything else of the platform's
// folders asks it. (Until step 21 they were where the agent layer had kept them; step 21's one-time home move carried
// each item's latest into these tables, and `sessions.over` into coordinator_over.ts's.)
//
//     folders           the folders in groups: {id, group_name, parent, name, at, closed} -- `id` never used again
//                       (the table's AUTOINCREMENT: its sqlite_sequence the highest ever kept, gone or not), `parent`
//                       null at its group's top, `closed` when it was closed (null: open). No two beside each other
//                       share a name, whatever its case: the callers check it (in_groups.ts's `beside`)
//     filed             each actor in a folder of its group: {group_name, channel, folder, at} -- one row an actor (an
//                       actor at its group's top has none); read only where its folder is there, in its group
//     placed            each other item of the list, by its key: an app's instance ("app:<id>") in a group's folder,
//                       or at its top (folder NULL: the row still names the group it shows under); a whole GROUP
//                       ("group:<name>", an actor on its own's too, `self:<channel>`) placed in a folder of another
//                       group (folder NULL: that group's top), keeping its own group -- back at the list's top, no row
//     folders_changed   when what each group holds of the list last changed (seconds): its folders, or what is filed
//                       in them -- the home's `changed` of a group is the later of this and the agent layer's
//     gatherer_folders, gatherers_filed   the folders above groups, and the groups in them (of_groups.ts)
//
// The internal shapes groups.ts writes are those the records had: `records()` (Records: the folders, where each item
// is, the highest folder id, when each group changed) and `put(group, events)` -- a folder's, an actor's (`group`) or
// an item's (`filed`) change, each as its record was (`folderEvent`, `groupEvent`, `filedEvent`), put in at once, in
// one transaction. A change of a group's folders made as tables (`changeInGroup`: `folders`, `filed`) is made on a copy
// of them in memory, and what it changed put in so.
//
// What the agent layer tells of (shared/store.ts's moveActors, mergeGroup, discardActor; application.ts) reaches these
// tables as each says: an actor moved to another group leaves its folder (at its new group's top, as the agent layer's
// record of a move said: groups.ts files it after); an app's instance moved, its row the other group's; a group merged
// away, its actors' rows gone, its `changed` and its place among the folders of groups dropped; its folders, its apps'
// rows and the groups placed in it left as they are -- groups.ts's `merge`, which reads them after the agent layer's
// merge, makes them the other group's, under a folder of their own, as it made the records.
import { DatabaseSync } from "node:sqlite";
import { DROP, has, type Store } from "../../shared/store.ts";
import { compare, sortedBy } from "../../shared/order.ts";
import { isoUtc } from "../../shared/clock.ts";
import { FolderError } from "../errors.ts";
import { keyed } from "../../shared/keyed.ts";

export const OWNER = "relationships";
export const FOLDER = "folder";
export const GROUP = "group";
export const FILED = "filed";
export const APP = "app:"; // an app's instance in a folder (the list's item), kept in `placed`
export const PLACED = "group:"; // a group placed in another group's folder, kept in `placed`

export const IN_GROUPS = ["folders", "filed", "placed", "folders_changed"];
export const OF_GROUPS = ["gatherer_folders", "gatherers_filed"];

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
  /** within `oneRead`: the records read there */
  private held: Records | null | undefined = undefined;

  constructor(store: Store, now: Now) {
    this.store = store;
    this.now = now;
    store.declare({
      name: "folders",
      owner: OWNER,
      statements: [
        `CREATE TABLE IF NOT EXISTS folders (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    group_name TEXT NOT NULL,
    parent     INTEGER,
    name       TEXT NOT NULL,
    at         TEXT NOT NULL,
    closed     TEXT
)`,
      ],
      // a group merged away: its folders left as they are -- groups.ts's `merge` makes them `to`'s, under a folder
      // of their own (a merge the list did not make leaves them under the group gone, which no one lists)
      merged: () => undefined,
    });
    store.declare({
      name: "filed",
      owner: OWNER,
      statements: [
        `CREATE TABLE IF NOT EXISTS filed (
    group_name TEXT NOT NULL,
    channel    TEXT NOT NULL,
    folder     INTEGER NOT NULL,
    at         TEXT NOT NULL,
    PRIMARY KEY (group_name, channel)
)`,
      ],
      actor: "channel",
      // actors moved to another group: out of their folders, at the new group's top (groups.ts files them after)
      onMove: (db, _group, _to, actors) => {
        const out = db.prepare("DELETE FROM filed WHERE channel = ?");
        for (const a of actors) out.run(a);
      },
      // a group merged away: its actors out of its folders (groups.ts's `merge` files them in `to`'s after)
      merged: (db, group) => {
        db.prepare("DELETE FROM filed WHERE group_name = ?").run(group);
      },
    });
    store.declare({
      name: "placed",
      owner: OWNER,
      statements: [
        `CREATE TABLE IF NOT EXISTS placed (
    item       TEXT PRIMARY KEY,
    group_name TEXT NOT NULL,
    folder     INTEGER,
    at         TEXT NOT NULL
)`,
      ],
      actor: "item",
      // a group merged away: its apps' rows and the groups placed in its folders left as they are -- groups.ts's
      // `merge` carries them into `to`'s, as it reads them after the agent layer's merge
      merged: () => undefined,
    });
    store.declare({
      name: "folders_changed",
      owner: OWNER,
      statements: [
        `CREATE TABLE IF NOT EXISTS folders_changed (
    group_name TEXT PRIMARY KEY,
    at         REAL NOT NULL
)`,
      ],
      merged: DROP,
    });
    store.declare({
      name: "gatherer_folders",
      owner: OWNER,
      statements: [
        `CREATE TABLE IF NOT EXISTS gatherer_folders (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    parent INTEGER,
    name   TEXT NOT NULL,
    at     TEXT NOT NULL
)`,
        "CREATE UNIQUE INDEX IF NOT EXISTS gatherer_folders_named ON gatherer_folders (ifnull(parent, 0), name COLLATE NOCASE)",
      ],
    });
    store.declare({
      name: "gatherers_filed",
      owner: OWNER,
      statements: [
        `CREATE TABLE IF NOT EXISTS gatherers_filed (
    group_name TEXT PRIMARY KEY,
    folder     INTEGER NOT NULL,
    at         TEXT NOT NULL
)`,
      ],
      merged: DROP,
    });
  }

  /** Now (ISO, UTC), by the held clock: when a folder was made, an actor filed, a folder closed. */
  nowIso(): string {
    return isoUtc(this.now());
  }

  // ---- the folders in groups, and what is filed in them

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
    const got = this.store.reading((db) => (db ? read(db) : new Records()));
    if (this.held === null) this.held = got;
    return got;
  }

  /** `events` (folderEvent, groupEvent, filedEvent) put in, in one transaction: each group they touch changed now.
   * FolderError if they were not kept (the database locked past the store's timeout). */
  put(_group: string, events: readonly Event[]): void {
    if (!events.length) return;
    try {
      this.store.transaction(OWNER, IN_GROUPS, (db) => {
        const touched = new Set<string>();
        const at = this.nowIso();
        for (const e of events) apply(db, e, at, touched);
        const now = this.now();
        const put = db.prepare(
          "INSERT INTO folders_changed (group_name, at) VALUES (?, ?) " +
            "ON CONFLICT (group_name) DO UPDATE SET at = max(at, excluded.at)",
        );
        for (const g of [...touched].sort(compare)) if (g) put.run(g, now);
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
    const r = this.records();
    const found: Record<string, GroupTree> = keyed();
    const folders = sortedBy(r.folders.values(), (f) => [
      String(f.group),
      String(f.name).toLowerCase(),
      String(f.name),
    ]);
    for (const f of folders)
      (found[String(f.group)] ??= { folders: [], filed: keyed() }).folders.push({
        id: f.id,
        parent: f.parent,
        name: f.name,
        closed: f.closed,
      });
    for (const [g, ch, f] of filedOf(r.folders, r.placed)) (found[g] ??= { folders: [], filed: keyed() }).filed[ch] = f;
    return found;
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
    return this.store.reading((db) => {
      const got: GroupsTree = { folders: [], filed: keyed() };
      if (!db || !has(db, "gatherer_folders")) return got;
      for (const r of db.prepare("SELECT id, parent, name FROM gatherer_folders ORDER BY lower(name), name").all() as {
        id: number;
        parent: number | null;
        name: string;
      }[])
        got.folders.push({ id: r.id, parent: r.parent, name: r.name });
      if (has(db, "gatherers_filed"))
        for (const r of db.prepare("SELECT group_name, folder FROM gatherers_filed ORDER BY at").all() as {
          group_name: string;
          folder: number;
        }[])
          got.filed[r.group_name] = r.folder;
      return got;
    });
  }

  /** `fn(db)` on the folders above groups (`gatherer_folders`, `gatherers_filed`), in a transaction of its own (BEGIN
   * IMMEDIATE), rolled back if it throws. */
  changeOfGroups<T>(fn: (db: DatabaseSync) => T): T {
    return this.store.transaction(OWNER, OF_GROUPS, fn);
  }

  /** The group `group` merged into another: gone from the folders above groups. */
  mergedAway(group: string): void {
    this.changeOfGroups((db) => db.prepare("DELETE FROM gatherers_filed WHERE group_name = ?").run(group));
  }
}

function read(db: DatabaseSync): Records {
  const r = new Records();
  if (has(db, "folders")) {
    for (const f of db.prepare("SELECT id, group_name, parent, name, at, closed FROM folders ORDER BY id").all() as {
      id: number;
      group_name: string;
      parent: number | null;
      name: string;
      at: string;
      closed: string | null;
    }[])
      r.folders.set(f.id, {
        id: f.id,
        group: f.group_name,
        parent: f.parent,
        name: f.name,
        at: f.at,
        closed: f.closed,
      });
    const seq = db.prepare("SELECT seq FROM sqlite_sequence WHERE name = 'folders'").get() as
      { seq: number } | undefined;
    r.top = Math.max(seq ? Number(seq.seq) : 0, ...r.folders.keys());
  }
  if (has(db, "filed"))
    for (const x of db.prepare("SELECT group_name, channel, folder FROM filed ORDER BY at, rowid").all() as {
      group_name: string;
      channel: string;
      folder: number;
    }[])
      r.placed.set(x.channel, [x.group_name, x.folder]);
  if (has(db, "placed"))
    for (const x of db.prepare("SELECT item, group_name, folder FROM placed ORDER BY at, rowid").all() as {
      item: string;
      group_name: string;
      folder: number | null;
    }[])
      r.placed.set(x.item, [x.group_name, x.folder]);
  if (has(db, "folders_changed"))
    for (const x of db.prepare("SELECT group_name, at FROM folders_changed").all() as {
      group_name: string;
      at: number;
    }[])
      r.changed.set(x.group_name, Number(x.at));
  return r;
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

function apply(db: DatabaseSync, event: Event, at: string, touched: Set<string>): void {
  const p = event.payload;
  if (event.type === FOLDER) {
    const fid = Math.trunc(Number(p.id));
    if (p.gone) {
      const row = db.prepare("SELECT group_name FROM folders WHERE id = ?").get(fid) as
        { group_name: string } | undefined;
      db.prepare("DELETE FROM folders WHERE id = ?").run(fid);
      if (row) touched.add(row.group_name);
      return;
    }
    db.prepare(
      "INSERT INTO folders (id, group_name, parent, name, at, closed) VALUES (?, ?, ?, ?, ?, ?) " +
        "ON CONFLICT (id) DO UPDATE SET group_name = excluded.group_name, parent = excluded.parent, " +
        "name = excluded.name, at = excluded.at, closed = excluded.closed",
    ).run(
      fid,
      String(p.group),
      (p.parent ?? null) as number | null,
      String(p.name),
      (p.at as string) || at,
      (p.closed ?? null) as string | null,
    );
    touched.add(String(p.group));
  } else if (event.type === GROUP) {
    const channel = String((event.properties as Record<string, unknown>).channel);
    const group = String(p.group);
    const folder = p.folder ?? null;
    db.prepare("DELETE FROM filed WHERE channel = ?").run(channel);
    if (folder !== null)
      db.prepare("INSERT INTO filed (group_name, channel, folder, at) VALUES (?, ?, ?, ?)").run(
        group,
        channel,
        Math.trunc(Number(folder)),
        at,
      );
    touched.add(group);
  } else if (event.type === FILED) {
    const item = String(p.item);
    const group = String(p.group || "");
    const folder = p.folder ?? null;
    if (!group) {
      // a group placed nowhere: at the list's top again
      db.prepare("DELETE FROM placed WHERE item = ?").run(item);
      return;
    }
    db.prepare(
      "INSERT INTO placed (item, group_name, folder, at) VALUES (?, ?, ?, ?) " +
        "ON CONFLICT (item) DO UPDATE SET group_name = excluded.group_name, folder = excluded.folder, at = excluded.at",
    ).run(item, group, folder === null ? null : Math.trunc(Number(folder)), at);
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
