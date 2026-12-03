// The folders the reader keeps GROUPS in, above them in the list (application_layer/server/folders/of_groups.py): only
// to organise it -- the platform's own, kept in its database (kept.ts), so every platform on this home shows the same
// ones. A group in one is the same group: its actors, what they share, its name, its hiding are as they were. With
// none, the list is as it was without them: every group at its top. Whom a coordinator agent over one coordinates is
// its scope, which the platform sets after the folders (coordinators.ts).
//
// Apart from in_groups.ts's, which keep a group's ACTORS (the group their top): those are a group's own, these the
// home's, holding groups -- and nothing else: no actor is filed in one, none is started in one, none is counted on one.
//
// `stored()` -- {folders: [{id, parent, name}], filed: {group: folder id}}:
//
//     id          its number (never used again)
//     parent      the folder it is in; null: the list's top
//     name        unique among the folders beside it, whatever its case; never holding "/" (in_groups.ts's rule)
//     filed       each group in a folder (none: at the list's top), by its name (the reader's title for it is apart:
//                 renamed so, it stays where it is)
//
// A folder deleted, what was in it -- groups and folders -- moves up into the one it was in. A group merged into
// another is gone from them (kept.ts's `mergedAway`). Each change in one transaction of its own (BEGIN IMMEDIATE),
// rolled back if it throws.
import type { DatabaseSync } from "node:sqlite";
import { isoNow } from "../../shared/clock.ts";
import { quoted, textOf } from "../../shared/text.ts";
import { FolderError } from "../errors.ts";
import { folderName } from "./group_folders.ts";
import type { GroupsTree, Kept } from "./storage.ts";

function asId(fid: unknown): number {
  if (typeof fid === "number" && Number.isFinite(fid)) return Math.trunc(fid);
  if (typeof fid === "boolean") return fid ? 1 : 0;
  if (typeof fid === "string" && /^\s*[+-]?\d+(_\d+)*\s*$/.test(fid)) return Number(fid.trim().replace(/_/g, ""));
  throw new FolderError(`no folder ${quoted(fid)}`);
}

export class OfGroups {
  private kept: Kept;
  constructor(kept: Kept) {
    this.kept = kept;
  }

  static none(): GroupsTree {
    return { folders: [], filed: {} };
  }

  /** {folders: [{id, parent, name}] (by name, whatever its case), filed: {group: folder id}}, read-only: both empty
   * while none is kept. */
  stored(): GroupsTree {
    return this.kept.ofGroups();
  }

  /** [id, parent, name] of the folder `fid`; FolderError for none. */
  private folder(db: DatabaseSync, fid: unknown): [number, number | null, string] {
    const id = asId(fid);
    const row = db.prepare("SELECT id, parent, name FROM gatherer_folders WHERE id = ?").get(id) as
      { id: number; parent: number | null; name: string } | undefined;
    if (!row) throw new FolderError(`no folder ${id}`);
    return [row.id, row.parent, row.name];
  }

  /** The name of a folder in `parent` (null: the top) already named `name`, whatever its case, but `but`. */
  private beside(db: DatabaseSync, parent: number | null, name: string, but: number | null = null): string | null {
    const row = db
      .prepare("SELECT name FROM gatherer_folders WHERE ifnull(parent, 0) = ? AND name = ? COLLATE NOCASE AND id != ?")
      .get(parent || 0, name, but || 0) as { name: string } | undefined;
    return row ? row.name : null;
  }

  private free(db: DatabaseSync, parent: number | null, name: string, but: number | null = null): void {
    const other = this.beside(db, parent, name, but);
    if (other !== null) throw new FolderError(`a folder named "${other}" is already there`);
  }

  /** A new folder, empty, in `parent` (null: the list's top) -> its id. FolderError for no such parent, or one beside
   * it already named so. */
  make(name: unknown, parent: unknown = null): number {
    const named = folderName(name);
    return this.kept.changeOfGroups((db) => {
      const up = parent === null || parent === undefined ? null : this.folder(db, parent)[0];
      this.free(db, up, named);
      return Number(
        db.prepare("INSERT INTO gatherer_folders (parent, name, at) VALUES (?, ?, ?)").run(up, named, isoNow())
          .lastInsertRowid,
      );
    });
  }

  /** The folder named `to`, what is in it still in it. FolderError for no such folder, or one beside it named so. */
  rename(fid: unknown, to: unknown): void {
    const named = folderName(to);
    this.kept.changeOfGroups((db) => {
      const [id, parent] = this.folder(db, fid);
      this.free(db, parent, named, id);
      db.prepare("UPDATE gatherer_folders SET name = ? WHERE id = ?").run(named, id);
    });
  }

  /** The folder, and all in it, put in `parent` (null: the list's top). FolderError for no such folder, a folder put
   * in itself or in one of its own, or one there named as it is. */
  move(fid: unknown, parent: unknown): void {
    this.kept.changeOfGroups((db) => {
      const [id, , name] = this.folder(db, fid);
      let into: number | null = null;
      if (parent !== null && parent !== undefined) {
        into = this.folder(db, parent)[0];
        let up: number | null = into;
        while (up !== null) {
          // its own folders, up to the top
          if (up === id) throw new FolderError(`"${name}" can't go in itself or in one of its own folders`);
          up = (db.prepare("SELECT parent FROM gatherer_folders WHERE id = ?").get(up) as { parent: number | null })
            .parent;
        }
      }
      this.free(db, into, name, id);
      db.prepare("UPDATE gatherer_folders SET parent = ? WHERE id = ?").run(into, id);
    });
  }

  /** The folder gone, what was in it -- its groups, its folders -- moved up into the one it was in. A folder moved up
   * next to one of its name keeps its own, with " 2" (" 3", ...) after it, as in_groups.ts's do. */
  delete(fid: unknown): void {
    this.kept.changeOfGroups((db) => {
      const [id, parent] = this.folder(db, fid);
      for (const c of db.prepare("SELECT id, name FROM gatherer_folders WHERE parent = ?").all(id) as {
        id: number;
        name: string;
      }[]) {
        let name = c.name;
        let n = 1;
        while (this.beside(db, parent, name, c.id) !== null) {
          n += 1;
          name = `${c.name} ${n}`;
        }
        db.prepare("UPDATE gatherer_folders SET parent = ?, name = ? WHERE id = ?").run(parent, name, c.id);
      }
      if (parent === null) db.prepare("DELETE FROM gatherers_filed WHERE folder = ?").run(id);
      else db.prepare("UPDATE gatherers_filed SET folder = ? WHERE folder = ?").run(parent, id);
      db.prepare("DELETE FROM gatherer_folders WHERE id = ?").run(id);
    });
  }

  /** The groups (by name) put in `folder` (null: the list's top). FolderError for none named, or no such folder. */
  file(groups: Iterable<unknown>, folder: unknown): void {
    const names = [...new Set([...groups].map((g) => textOf(g).trim()))].filter((g) => g);
    if (!names.length) throw new FolderError("which gatherers?");
    this.kept.changeOfGroups((db) => {
      if (folder === null || folder === undefined) {
        const out = db.prepare("DELETE FROM gatherers_filed WHERE group_name = ?");
        for (const g of names) out.run(g);
        return;
      }
      const fid = this.folder(db, folder)[0];
      const at = isoNow();
      const put = db.prepare(
        "INSERT INTO gatherers_filed (group_name, folder, at) VALUES (?, ?, ?) " +
          "ON CONFLICT (group_name) DO UPDATE SET folder = excluded.folder, at = excluded.at",
      );
      for (const g of names) put.run(g, fid, at);
    });
  }
}
