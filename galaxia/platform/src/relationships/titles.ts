// The reader's names for gatherers (application_layer/server/titles.py), kept in the platform's own database
// (<home>/galaxia.db), so every platform on this home shows the same. Table `titles`, one row per gatherer named:
//
//     gatherer  its name: ag's, its directory's, the one every actor and command goes by
//     title     the reader's name for it, which the page shows in its place
//     at        when it was given (ISO, UTC)
//
// Only what the page shows: the gatherer itself, its directory and its actors keep its name. A group merged into
// another is gone: the other keeps its own name (DROP).
import { DROP, has, type Store } from "../shared/store.ts";
import { cut, oneLine } from "../shared/text.ts";
import { isoNow } from "../shared/clock.ts";
import { Mistake } from "./errors.ts";
import { keyed } from "../shared/keyed.ts";

export const OWNER = "relationships";
export const TITLE_CHARS = 80;
export const SCHEMA = `CREATE TABLE IF NOT EXISTS titles (
    group_name TEXT PRIMARY KEY,
    title      TEXT NOT NULL,
    at         TEXT NOT NULL
)`;

export class Titles {
  private store: Store;

  constructor(store: Store) {
    this.store = store;
    store.declare({ name: "titles", owner: OWNER, statements: [SCHEMA], merged: DROP });
  }

  /** {gatherer: title}, read-only: {} when nothing is kept yet. */
  stored(): Record<string, string> {
    return this.store.reading((db) => {
      const found: Record<string, string> = keyed();
      if (!db || !has(db, "titles")) return found;
      for (const r of db.prepare("SELECT group_name, title FROM titles ORDER BY group_name").all() as {
        group_name: string;
        title: string;
      }[])
        found[r.group_name] = r.title;
      return found;
    });
  }

  /** `title` (one line, its spaces single; "" takes it back) for `gatherer`: every title, after. */
  give(gatherer: string, title: string): Record<string, string> {
    if (!gatherer) throw new Mistake("which gatherer?");
    const named = cut(oneLine(title || ""), TITLE_CHARS).trim();
    this.store.transaction(OWNER, ["titles"], (db) => {
      if (named && named !== gatherer)
        db.prepare(
          "INSERT INTO titles (group_name, title, at) VALUES (?, ?, ?) " +
            "ON CONFLICT (group_name) DO UPDATE SET title = excluded.title, at = excluded.at",
        ).run(gatherer, named, isoNow());
      else db.prepare("DELETE FROM titles WHERE group_name = ?").run(gatherer);
    });
    return this.stored();
  }
}

// Which coordinator agent is over which part of the list (application_layer/server/coordinator_over.py): the
// platform's own record, in galaxia.db (step 21's home move carried each `sessions.over` of the agent layer's table
// into it, and dropped the column) -- "all", "groups:<id>", "folder:<id>"; an agent not named is over its group's.
//
//     overs()                 {agent: the node it is over}: {} while none is
//     setOver(agents, over)   the coordinator agents `agents` over the node `over` from now on (null: their group's)
export class CoordinatorOver {
  private store: Store;

  constructor(store: Store) {
    this.store = store;
    store.declare({
      name: "coordinator_over",
      owner: OWNER,
      statements: ["CREATE TABLE IF NOT EXISTS coordinator_over (agent TEXT PRIMARY KEY, over TEXT NOT NULL)"],
    }); // (no group's: an agent's id is the home's)
  }

  overs(): Record<string, string> {
    return this.store.reading((db) => {
      const out: Record<string, string> = {};
      if (!db || !has(db, "coordinator_over")) return out; // no such table yet: none is over a node of its own
      for (const r of db.prepare("SELECT agent, over FROM coordinator_over WHERE over != ''").all() as {
        agent: string;
        over: string;
      }[])
        out[r.agent] = r.over;
      return out;
    });
  }

  setOver(agents: Iterable<string>, over: string | null): void {
    const list = [...agents];
    if (!list.length) return;
    this.store.transaction(OWNER, ["coordinator_over"], (db) => {
      if (over) {
        const put = db.prepare("INSERT OR REPLACE INTO coordinator_over (agent, over) VALUES (?, ?)");
        for (const a of list) put.run(a, over);
      } else {
        const out = db.prepare("DELETE FROM coordinator_over WHERE agent = ?");
        for (const a of list) out.run(a);
      }
    });
  }
}
