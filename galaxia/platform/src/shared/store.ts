// The platform's own database, <home>/galaxia.db (application_layer/server/store.py, its rules): the reader's records
// of groups and agents -- apart from the agent layer's, which keeps its own in its own folder of the home, which the
// platform never opens. The platform is galaxia.db's only writer; node:sqlite, synchronous, behind this one module (so
// another driver could take its place).
//
// Each table is declared once, by the part that owns it (`declare`: its statements, CREATE TABLE first, and its OWNER
// -- the only part that writes it; DESIGN.md, step 15, section 2, rule 4), with what becomes of its rows when what they
// name changes (the agent layer tells the platform, relationships/ hears it: `moveActors`, `mergeGroup`,
// `discardActor`): `actor`, the column naming an actor; `merged`, MOVE, DROP or a function of its own -- a table that
// names a group (a `group_name` column) must say, so one added later is decided, not forgotten.
//
// A table is made when it is first written to (`write`, `transaction`), not before: "never kept" is its absence. Read
// with `read()`, read-only, null while the file does not exist, and `has()`. The file's schema has a version (PRAGMA
// user_version): SCHEMA_VERSION, as Python's; a change later is a step of MIGRATIONS (none yet), run on a file of an
// older version as it is opened for a write.
import fs from "node:fs";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";

/** seconds a connection waits on another's lock before it fails */
export const TIMEOUT = 8;
export const SCHEMA_VERSION = 1;
export const MOVE = "move";
export const DROP = "drop";
const GROUP_COLUMN = /[(,]\s*group_name\s+\w/;

export type Merged = typeof MOVE | typeof DROP | ((db: DatabaseSync, group: string, to: string) => void);

export interface Table {
  name: string;
  /** the part that owns it: the only one that writes it */
  owner: string;
  statements: readonly string[];
  actor?: string;
  merged?: Merged;
  onMove?: (db: DatabaseSync, group: string, to: string, actors: readonly string[]) => void;
  tidy?: (db: DatabaseSync, group: string) => void;
}

/** version -> what it does to a file of the version before: none yet. */
export const MIGRATIONS: Record<number, (db: DatabaseSync) => void> = {};

export class Store {
  readonly file: string;
  readonly tables = new Map<string, Table>();

  constructor(file: string) {
    this.file = file;
  }

  /** The table declared by its owner (module doc) -> it. Error for one naming a group that does not say what a
   * merge does to it, or one declared twice. */
  declare(t: Table): Table {
    if (!t.statements.length || !t.statements[0].includes(t.name)) throw new Error(`${t.name}: its CREATE TABLE first`);
    if (t.merged === undefined && GROUP_COLUMN.test(t.statements[0]))
      throw new Error(`${t.name} names a group: say what a merge does to its rows (merged: MOVE, DROP or a function)`);
    const was = this.tables.get(t.name);
    if (was && was.owner !== t.owner) throw new Error(`${t.name} is ${was.owner}'s: ${t.owner} may not declare it`);
    this.tables.set(t.name, t);
    return t;
  }

  /** The database, read-only; null while the file does not exist. */
  read(): DatabaseSync | null {
    if (!fs.existsSync(this.file)) return null;
    return new DatabaseSync(this.file, {
      readOnly: true,
      timeout: TIMEOUT * 1000,
    });
  }

  /** The database for a change by `owner` (autocommit): brought to SCHEMA_VERSION, and `tables` made, first --
   * each the owner's own (rule 4: only its owner writes a table). */
  write(owner: string, ...tables: string[]): DatabaseSync {
    for (const name of tables) {
      const t = this.tables.get(name);
      if (!t) throw new Error(`${name}: no such table declared`);
      if (t.owner !== owner) throw new Error(`${name} is ${t.owner}'s: ${owner} may not write it`);
    }
    fs.mkdirSync(path.dirname(this.file), { recursive: true });
    const db = new DatabaseSync(this.file, { timeout: TIMEOUT * 1000 });
    try {
      this.prepare(db, tables);
    } catch (err) {
      db.close();
      throw err;
    }
    return db;
  }

  /** `fn` given `write(owner, ...tables)` in a transaction of its own (BEGIN IMMEDIATE): committed at the end, rolled
   * back if it throws; the connection closed after. */
  transaction<T>(owner: string, tables: string[], fn: (db: DatabaseSync) => T): T {
    const db = this.write(owner, ...tables);
    try {
      db.exec("BEGIN IMMEDIATE");
      try {
        const got = fn(db);
        db.exec("COMMIT");
        return got;
      } catch (err) {
        if (db.isTransaction) db.exec("ROLLBACK");
        throw err;
      }
    } finally {
      db.close();
    }
  }

  /** `fn` given the database read-only (null while the file does not exist), closed after. */
  reading<T>(fn: (db: DatabaseSync | null) => T): T {
    const db = this.read();
    try {
      return fn(db);
    } finally {
      db?.close();
    }
  }

  /** `fn` given the database in a transaction of its own (BEGIN IMMEDIATE), no table made -- for what the agent layer
   * tells of (`moveActors`, `mergeGroup`, `discardActor`): each table's rows changed as its owner's declaration says,
   * the declaration the owner's word for it (rule 4). Committed at the end, rolled back if it throws. */
  told<T>(fn: (db: DatabaseSync) => T): T {
    fs.mkdirSync(path.dirname(this.file), { recursive: true });
    const db = new DatabaseSync(this.file, { timeout: TIMEOUT * 1000 });
    try {
      this.prepare(db, []);
      db.exec("BEGIN IMMEDIATE");
      try {
        const got = fn(db);
        db.exec("COMMIT");
        return got;
      } catch (err) {
        if (db.isTransaction) db.exec("ROLLBACK");
        throw err;
      }
    } finally {
      db.close();
    }
  }

  // -- what the agent layer tells of (store.py's; relationships/ hears it: its application.* answers), each in `told`'s
  //    transaction

  /** The declared tables the file has, as they were declared. */
  private present(db: DatabaseSync): Table[] {
    return [...this.tables.values()].filter((t) => has(db, t.name));
  }

  /** Each changed table's `tidy` for `groups`, once every table has changed: what one table's tidy reads of another
   * (tasks': `tasked` and `tasks`) is then as the change left it, whatever order the tables were declared in. */
  private tidy(db: DatabaseSync, changed: readonly Table[], groups: readonly string[]): void {
    for (const t of changed) if (t.tidy) for (const g of groups) t.tidy(db, g);
  }

  /** The rows of `actors` (channels, and app instances as "app:<id>") moved from the group `group` to `to`, in every
   * table that keeps any, each replacing the one `to` has of it already (one made there meanwhile: never the move
   * refused halfway, nor a row twice); a table's `onMove` does instead what it needs; then each changed table's `tidy`
   * of both groups (a task `to` had made of them, left with none: gone). */
  moveActors(db: DatabaseSync, group: string, to: string, actors: readonly string[]): void {
    if (!actors.length) return;
    const marks = actors.map(() => "?").join(", ");
    const changed: Table[] = [];
    for (const t of this.present(db)) {
      if (t.onMove) t.onMove(db, group, to, actors);
      else if (t.actor)
        db.prepare(
          `UPDATE OR REPLACE ${t.name} SET group_name = ? WHERE group_name = ? AND ${t.actor} IN (${marks})`,
        ).run(to, group, ...actors);
      else continue;
      changed.push(t);
    }
    this.tidy(db, changed, [group, to]);
  }

  /** Every table's rows of the group `group`, merged into `to`, as each says: MOVE (its rows to the other group's
   * name, replacing as a move does), DROP (the group is gone: so are they), or a function of its own. */
  mergeGroup(db: DatabaseSync, group: string, to: string): void {
    const changed: Table[] = [];
    for (const t of this.present(db)) {
      if (t.merged === MOVE)
        db.prepare(`UPDATE OR REPLACE ${t.name} SET group_name = ? WHERE group_name = ?`).run(to, group);
      else if (t.merged === DROP) db.prepare(`DELETE FROM ${t.name} WHERE group_name = ?`).run(group);
      else if (typeof t.merged === "function") t.merged(db, group, to);
      else continue;
      changed.push(t);
    }
    this.tidy(db, changed, [to]);
  }

  /** Every row kept of the actor `actor` of `group`, gone: each table with an `actor` column loses its rows. */
  discardActor(db: DatabaseSync, group: string, actor: string): void {
    const changed: Table[] = [];
    for (const t of this.present(db)) {
      if (!t.actor) continue;
      db.prepare(`DELETE FROM ${t.name} WHERE group_name = ? AND ${t.actor} = ?`).run(group, actor);
      changed.push(t);
    }
    this.tidy(db, changed, [group]);
  }

  private prepare(db: DatabaseSync, tables: readonly string[]): void {
    const wanted = tables.map((t) => this.tables.get(t) as Table);
    if (version(db) >= SCHEMA_VERSION && wanted.every((t) => has(db, t.name))) return;
    db.exec("BEGIN IMMEDIATE"); // another process's, meanwhile: seen as done
    try {
      const was = version(db);
      for (let step = was + 1; step <= SCHEMA_VERSION; step++) MIGRATIONS[step]?.(db);
      if (was < SCHEMA_VERSION) db.exec(`PRAGMA user_version = ${SCHEMA_VERSION}`);
      for (const t of wanted) if (!has(db, t.name)) for (const statement of t.statements) db.exec(statement);
      db.exec("COMMIT");
    } catch (err) {
      if (db.isTransaction) db.exec("ROLLBACK");
      throw err;
    }
  }
}

export function version(db: DatabaseSync): number {
  return Number((db.prepare("PRAGMA user_version").get() as { user_version: number }).user_version);
}

export function has(db: DatabaseSync, name: string): boolean {
  return db.prepare("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?").get(name) !== undefined;
}

export function columns(db: DatabaseSync, name: string): string[] {
  return (db.prepare(`PRAGMA table_info(${name})`).all() as { name: string }[]).map((r) => r.name);
}
