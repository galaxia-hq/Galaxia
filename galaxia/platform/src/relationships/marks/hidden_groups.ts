// Which gatherers the reader hid (application_layer/server/hiding.py), kept in the platform's own database
// (<home>/galaxia.db), so every platform on this home -- another port, a restart, another browser -- hides the same
// ones. Table `hiding`, one row per gatherer the reader chose for:
//
//     gatherer  its name
//     choice    "hidden": hidden by the reader; "shown": kept in view though it has had nothing for a week (which the
//               page hides by itself otherwise)
//     at        when it was chosen (ISO, UTC)
//
// A gatherer with no row is left to the page: shown, unless it has had nothing for a week. A group merged into another
// is gone, and so is its choice (DROP).
import type { Store } from "../../shared/store.ts";
import { DROP } from "../../shared/store.ts";
import { isoNow } from "../../shared/habits.ts";
import { MarkError } from "../errors.ts";
import { hasTable, OWNER } from "./saved.ts";
import { keyed } from "../../shared/keyed.ts";

export const CHOICES = ["hidden", "shown"];
export const SCHEMA = `CREATE TABLE IF NOT EXISTS hiding (
    group_name TEXT PRIMARY KEY,
    choice     TEXT NOT NULL,
    at         TEXT NOT NULL
)`;

export class Hiding {
  private store: Store;

  constructor(store: Store) {
    this.store = store;
    store.declare({ name: "hiding", owner: OWNER, statements: [SCHEMA], merged: DROP });
  }

  /** {gatherer: "hidden" | "shown"}, read-only: {} when nothing is kept yet. */
  stored(): Record<string, string> {
    return this.store.reading((db) => {
      const found: Record<string, string> = keyed();
      if (!db || !hasTable(db, "hiding")) return found;
      const rows = db.prepare("SELECT group_name, choice FROM hiding ORDER BY group_name").all() as {
        group_name: string;
        choice: string;
      }[];
      for (const r of rows) found[r.group_name] = r.choice;
      return found;
    });
  }

  /** Keep `choice` ("hidden", "shown", or "" to leave it to the page) for `gatherer`: every choice, after. */
  choose(gatherer: string, choice: string): Record<string, string> {
    if (!gatherer) throw new MarkError("which gatherer?");
    if (choice && !CHOICES.includes(choice)) throw new MarkError(`a choice is one of ${CHOICES.join(", ")}, or empty`);
    this.store.transaction(OWNER, ["hiding"], (db) => {
      if (choice)
        db.prepare(
          "INSERT INTO hiding (group_name, choice, at) VALUES (?, ?, ?) " +
            "ON CONFLICT (group_name) DO UPDATE SET choice = excluded.choice, at = excluded.at",
        ).run(gatherer, choice, isoNow());
      else db.prepare("DELETE FROM hiding WHERE group_name = ?").run(gatherer);
    });
    return this.stored();
  }
}
