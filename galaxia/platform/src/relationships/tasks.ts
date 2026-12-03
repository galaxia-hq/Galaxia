// TASKS (application_layer/server/tasks.py): what the reader works with at once -- actors and apps alike, its ITEMS --
// one row in the list, opened as one layout. An item is an actor, by its channel, or an app's instance, by "app:<its
// id>" (`appItem`); each is in one task at most, and one in none is a task of its own, needing no row here. A task is
// a LEAF: it holds items, not folders; where it is in the list's tree is where its actors are filed (folders/), each
// actor put in one joining it filed where the task is. Within a task every agent is attached to every app
// (task_links.ts: joining one attaches, leaving it detaches). Kept in the platform's own database (<home>/galaxia.db),
// so every platform on this home shows the same ones.
//
// Table `tasks`, one row per task:
//
//     id          its number (never used again)
//     gatherer    the gatherer its actors are of
//     name        what the list calls it -- "": named by what is in it (the page's: its lead actor's name, else its
//                 app's)
//     at          when it was made (ISO, UTC)
//
// Table `tasked`, one row per item in a task:
//
//     gatherer, channel   the item: an actor by the channel it was put in as -- its own, or the id the platform
//                         started it under (a Codex session's from before `ag --channel`, renamed to its thread's); the
//                         page finds it by either, as it finds folders' `filed` -- or an app's instance, "app:<its id>"
//     task                the task's id
//     at                  when it was put in it
//
// Table `tasks_grouped`, one row per gatherer whose items sharing an app were made one task, once (`group`): what was
// kept before apps were items.
//
// `add` puts items in the task another item is in -- one in none, a task made of them all; `takeOut` takes them out.
// A task left with one item, or none, is gone: its last item a task of its own again.
import type { DatabaseSync } from "node:sqlite";
import { DROP, has, MOVE, type Store } from "../shared/store.ts";
import { cut, oneLine, quoted, textOf } from "../shared/text.ts";
import { isoUtc } from "../shared/clock.ts";
import { sortedStrings } from "../shared/order.ts";
import { TaskError } from "./errors.ts";
import { keyed } from "../shared/keyed.ts";

export const OWNER = "relationships";
export const TASK_CHARS = 80; // the longest name a task takes
export const APP = "app:"; // an app's instance, as an item: APP + its id
export const TABLES = ["tasks", "tasked", "tasks_grouped"];

export function appItem(instanceId: string): string {
  return APP + String(instanceId);
}

/** The instance's id an item is, "app:<id>"; null: an actor's channel. */
export function appOf(item: string): string | null {
  return String(item).startsWith(APP) ? String(item).slice(APP.length) : null;
}

export const SCHEMA = [
  `CREATE TABLE IF NOT EXISTS tasks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    group_name TEXT NOT NULL,
    name       TEXT NOT NULL,
    at         TEXT NOT NULL
)`,
  `CREATE TABLE IF NOT EXISTS tasked (
    group_name TEXT NOT NULL,
    channel    TEXT NOT NULL,
    task       INTEGER NOT NULL,
    at         TEXT NOT NULL,
    PRIMARY KEY (group_name, channel)
)`,
  `CREATE TABLE IF NOT EXISTS tasks_grouped (
    group_name TEXT PRIMARY KEY,
    at         TEXT NOT NULL
)`,
];

/** {tasks: [{id, name}] (oldest first), tasked: {item: task id}} */
export type GroupTasks = { tasks: { id: number; name: string }[]; tasked: Record<string, number> };

/** `text` as a task's name: its spaces made one, trimmed, at most TASK_CHARS long. TaskError for none -- but with
 * `none`, "": named by what is in it. */
export function taskName(text: unknown, none = false): string {
  const name = cut(oneLine(textOf(text)), TASK_CHARS).trim();
  if (!name && !none) throw new TaskError("a task needs a name");
  return name;
}

/** In `db`'s open transaction: `gatherer`'s tasks left with fewer than two items gone (a task is two or more). After
 * any change to `tasked`: here, and by the store (`tasked`'s tidy) after a move, a merge or a discard. */
export function tidy(db: DatabaseSync, gatherer: string): void {
  db.prepare(
    "DELETE FROM tasked WHERE group_name = ? AND task IN (SELECT task FROM tasked WHERE group_name = ? " +
      "GROUP BY task HAVING count(*) < 2)",
  ).run(gatherer, gatherer);
  db.prepare("DELETE FROM tasks WHERE group_name = ? AND id NOT IN (SELECT task FROM tasked WHERE group_name = ?)").run(
    gatherer,
    gatherer,
  );
}

function channelsOf(channels: Iterable<unknown>): string[] {
  return [...new Set([...channels].map((c) => textOf(c).trim()))].filter((c) => c);
}

export class Tasks {
  private store: Store;
  private now: () => number;

  constructor(store: Store, now: () => number) {
    this.store = store;
    this.now = now;
    // a task of the items that moved group moves with them (groups' `move` moves a task whole)
    store.declare({
      name: "tasks",
      owner: OWNER,
      statements: [SCHEMA[0]],
      merged: MOVE,
      onMove: (db, gatherer, to, items) => {
        db.prepare(
          `UPDATE tasks SET group_name = ? WHERE group_name = ? AND id IN (SELECT task FROM tasked WHERE channel IN ` +
            `(${items.map(() => "?").join(", ")}))`,
        ).run(to, gatherer, ...items);
      },
    });
    store.declare({ name: "tasked", owner: OWNER, statements: [SCHEMA[1]], actor: "channel", merged: MOVE, tidy });
    // the other group's own items were grouped, or not, on their own
    store.declare({ name: "tasks_grouped", owner: OWNER, statements: [SCHEMA[2]], merged: DROP });
  }

  /** Now (ISO, UTC), by the held clock: when an item was put in a task, on the clock folders are kept by. */
  private nowIso(): string {
    return isoUtc(this.now());
  }

  /** {gatherer: {tasks: [{id, name}] (oldest first), tasked: {channel: task id}}}, of every gatherer with a task: {}
   * when there is none yet. */
  stored(): Record<string, GroupTasks> {
    return this.store.reading((db) => {
      const found: Record<string, GroupTasks> = keyed();
      if (!db || !has(db, "tasks")) return found;
      for (const r of db.prepare("SELECT id, group_name, name FROM tasks ORDER BY id").all() as {
        id: number;
        group_name: string;
        name: string;
      }[])
        (found[r.group_name] ??= { tasks: [], tasked: keyed() }).tasks.push({ id: r.id, name: r.name });
      for (const r of db.prepare("SELECT group_name, channel, task FROM tasked ORDER BY at").all() as {
        group_name: string;
        channel: string;
        task: number;
      }[])
        (found[r.group_name] ??= { tasks: [], tasked: keyed() }).tasked[r.channel] = r.task;
      return found;
    });
  }

  /** `stored()` of one gatherer: {tasks, tasked}, both empty for a gatherer with none. */
  of(gatherer: string): GroupTasks {
    return this.stored()[gatherer] ?? { tasks: [], tasked: {} };
  }

  /** `fn(db)` in a transaction of its own (BEGIN IMMEDIATE), rolled back if it throws; then the tasks left with fewer
   * than two items gone (`tidy`). */
  private change<T>(gatherer: string, fn: (db: DatabaseSync) => T): T {
    if (!gatherer) throw new TaskError("which gatherer?");
    return this.store.transaction(OWNER, TABLES, (db) => {
      const got = fn(db);
      tidy(db, gatherer);
      return got;
    });
  }

  /** The items `channels` put in the task the item `to` is in (each out of any other it was in) -> its id. `to` in
   * none: a task made of it and them, called `name` (none: named by what is in it). TaskError for no item to add. */
  add(gatherer: string, to: unknown, channels: Iterable<unknown>, name: unknown = null): number {
    const lead = textOf(to).trim();
    const items = channelsOf(channels).filter((c) => c !== lead);
    if (!lead || !items.length)
      throw new TaskError("which actors or apps? `to`, one, and `items`, those to put in its task");
    return this.change(gatherer, (db) => {
      const row = db.prepare("SELECT task FROM tasked WHERE group_name = ? AND channel = ?").get(gatherer, lead) as
        { task: number } | undefined;
      const at = this.nowIso();
      let tid: number;
      if (row) tid = row.task;
      else {
        tid = Number(
          db
            .prepare("INSERT INTO tasks (group_name, name, at) VALUES (?, ?, ?)")
            .run(gatherer, taskName(name, true), at).lastInsertRowid,
        );
        items.unshift(lead);
      }
      const put = db.prepare(
        "INSERT INTO tasked (group_name, channel, task, at) VALUES (?, ?, ?, ?) " +
          "ON CONFLICT (group_name, channel) DO UPDATE SET task = excluded.task, at = excluded.at",
      );
      for (const c of items) put.run(gatherer, c, tid, at);
      return tid;
    });
  }

  /** The items `channels` out of the task each is in: each a task of its own again (and the task's last one too). */
  takeOut(gatherer: string, channels: Iterable<unknown>): void {
    const items = channelsOf(channels);
    if (!items.length) throw new TaskError("which actors or apps?");
    this.change(gatherer, (db) => {
      const out = db.prepare("DELETE FROM tasked WHERE group_name = ? AND channel = ?");
      for (const c of items) out.run(gatherer, c);
    });
  }

  /** Task `tid` called `to` -- "" (spaces only too): named by what is in it again, as one is that was never named.
   * TaskError for no such task. */
  rename(gatherer: string, tid: unknown, to: unknown): void {
    const name = taskName(to, true);
    this.change(gatherer, (db) => {
      const id = typeof tid === "boolean" ? Number(tid) : tid;
      const got = db
        .prepare("UPDATE tasks SET name = ? WHERE group_name = ? AND id = ?")
        .run(name, gatherer, typeof id === "number" || typeof id === "string" ? id : null);
      if (!got.changes) throw new TaskError(`no task ${shown(tid)} in ${gatherer}`);
    });
  }

  /** Task `tid`'s items, as they were put in it, the first put in first. */
  members(gatherer: string, tid: number): string[] {
    return Object.entries(this.of(gatherer).tasked)
      .filter(([, t]) => t === tid)
      .map(([c]) => c);
  }

  taskOf(gatherer: string, item: string): number | null {
    return this.of(gatherer).tasked[item] ?? null;
  }

  /** Whether the gatherer's items sharing an app were made one task already (`group`). */
  grouped(gatherer: string): boolean {
    return this.store.reading(
      (db) =>
        !!db &&
        has(db, "tasks_grouped") &&
        db.prepare("SELECT 1 FROM tasks_grouped WHERE group_name = ?").get(gatherer) !== undefined,
    );
  }

  /** Once for a gatherer (`tasks_grouped`): the items each of `links` holds -- an app's instance and the agents
   * attached to it -- made one task, with those in a task with any of them: the oldest such task, else a new one named
   * by what is in it -> the tasks made or grown. What was kept before apps were items: an app is in the task of the
   * actors working with it, and actors sharing an app in one. Done already: nothing ([]). */
  group(gatherer: string, links: Iterable<Iterable<unknown>>): number[] {
    const linked = [...links].map((l) => channelsOf(l));
    return this.change(gatherer, (db) => {
      if (db.prepare("SELECT 1 FROM tasks_grouped WHERE group_name = ?").get(gatherer)) return [];
      db.prepare("INSERT INTO tasks_grouped (group_name, at) VALUES (?, ?)").run(gatherer, this.nowIso());
      const up = new Map<string, string>();
      const top = (x: string): string => {
        while ((up.get(x) ?? x) !== x) x = up.get(x) as string;
        return x;
      };
      const join = (x: string, y: string) => {
        x = top(x);
        y = top(y);
        if (x !== y) up.set(y, x);
      };
      const was = new Map(
        (
          db.prepare("SELECT channel, task FROM tasked WHERE group_name = ?").all(gatherer) as {
            channel: string;
            task: number;
          }[]
        ).map((r) => [r.channel, r.task]),
      );
      const byTask = new Map<number, string[]>();
      for (const [c, tid] of was) {
        if (!byTask.has(tid)) byTask.set(tid, []);
        (byTask.get(tid) as string[]).push(c);
      }
      const seen = new Set(was.keys());
      for (const items of [...byTask.values(), ...linked]) {
        for (const x of items) seen.add(x);
        for (const x of items.slice(1)) join(items[0], x);
      }
      const groups = new Map<string, string[]>();
      for (const x of seen) {
        const t = top(x);
        if (!groups.has(t)) groups.set(t, []);
        (groups.get(t) as string[]).push(x);
      }
      const at = this.nowIso();
      const grown: number[] = [];
      for (const items of groups.values()) {
        const tids = [...new Set(items.filter((x) => was.has(x)).map((x) => was.get(x) as number))].sort(
          (a, b) => a - b,
        );
        if (items.length < 2 || (tids.length === 1 && items.every((x) => was.has(x)))) continue; // alone, or one task
        const tid = tids.length
          ? tids[0]
          : Number(
              db.prepare("INSERT INTO tasks (group_name, name, at) VALUES (?, '', ?)").run(gatherer, at)
                .lastInsertRowid,
            );
        const put = db.prepare(
          "INSERT INTO tasked (group_name, channel, task, at) VALUES (?, ?, ?, ?) " +
            "ON CONFLICT (group_name, channel) DO UPDATE SET task = excluded.task",
        );
        for (const x of sortedStrings(items)) put.run(gatherer, x, tid, at);
        grown.push(tid);
      }
      return grown;
    });
  }
}

/** A task's id as a refusal names it (Python's f-string of what was given). */
function shown(tid: unknown): string {
  if (tid === null || tid === undefined) return "None";
  return typeof tid === "string" ? tid : quoted(tid);
}
