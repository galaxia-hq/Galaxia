// The reader's names for gatherers (application_layer/server/titles.py), kept in the platform's own database
// (<home>/galaxia.db), so every platform on this home shows the same: since S2 of step 35's untie, the `groups` table's
// `title` (tree/nodes.ts) -- "": none, the group's own name shown.
//
// Only what the page shows: the gatherer itself, its directory and its actors keep its name. A group merged into
// another is gone, its title with it: the other keeps its own name (nodes.ts's `groups` declaration).
import { has, type Store } from "../shared/store.ts";
import { nodesOf, OWNER as TREE } from "./tree/nodes.ts";
import { cut, oneLine } from "../shared/text.ts";
import { Mistake } from "./errors.ts";

export const OWNER = "relationships";
export const TITLE_CHARS = 80;
export class Titles {
  private store: Store;

  constructor(store: Store, now?: () => number) {
    this.store = store;
    nodesOf(store, now); // (the `groups` table declared)
  }

  stored(): Record<string, string> {
    return this.store.reading((db) => {
      const found: Record<string, string> = {};
      if (!db || !has(db, "groups")) return found;
      for (const r of db.prepare("SELECT name, title FROM groups WHERE title != '' ORDER BY name").all() as {
        name: string;
        title: string;
      }[])
        found[r.name] = r.title;
      return found;
    });
  }

  give(gatherer: string, title: string): Record<string, string> {
    if (!gatherer) throw new Mistake("which gatherer?");
    const named = cut(oneLine(title || ""), TITLE_CHARS).trim();
    const kept = named && named !== gatherer ? named : "";
    this.store.transaction(TREE, ["groups"], (db) => {
      db.prepare(
        "INSERT INTO groups (name, title) VALUES (?, ?) ON CONFLICT (name) DO UPDATE SET title = excluded.title",
      ).run(gatherer, kept);
    });
    return this.stored();
  }
}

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
