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
//     id          its number (never used again; the folders in groups' numbers too: they are all folder nodes,
//                 nodes.ts -- one with no group above it is a folder of groups)
//     parent      the folder it is in; null: the list's top
//     name        unique among the folders beside it, whatever its case; never holding "/" (in_groups.ts's rule)
//     filed       each group in a folder (none: at the list's top), by its name (the reader's title for it is apart:
//                 renamed so, it stays where it is)
//
// A folder deleted, what was in it -- groups and folders -- moves up into the one it was in. A group merged into
// another is gone from them (kept.ts's `mergedAway`). Each change in one transaction of its own (BEGIN IMMEDIATE),
// rolled back if it throws.
import { quoted, textOf } from "../../shared/text.ts";
import { FolderError } from "../errors.ts";
import { folderName } from "./group_folders.ts";
import type { GroupsTree, Kept } from "./storage.ts";
import { folderNode, groupNode, kindOf, numberOf, type Writer } from "./nodes.ts";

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

  stored(): GroupsTree {
    return this.kept.ofGroups();
  }

  /** The folder of groups `fid`: [its node, its parent's node or null, its name]. FolderError for none. */
  private folder(w: Writer, fid: unknown): [string, string | null, string] {
    const id = folderNode(asId(fid));
    const row = w.row(id);
    if (!row || row.kind !== "folder" || w.snapshot().groupOf(id) !== null)
      throw new FolderError(`no folder ${asId(fid)}`);
    return [id, row.parent, row.name];
  }

  /** The name of the folder of groups beside `parent`'s (null: the top) called `name`, whatever its case, but `but`. */
  private beside(w: Writer, parent: string | null, name: string, but: string | null = null): string | null {
    const s = w.snapshot();
    const low = name.toLowerCase();
    for (const n of s.inside(parent))
      if (n.kind === "folder" && n.id !== but && s.groupOf(n.id) === null && n.name.toLowerCase() === low)
        return n.name;
    return null;
  }

  private free(w: Writer, parent: string | null, name: string, but: string | null = null): void {
    const other = this.beside(w, parent, name, but);
    if (other !== null) throw new FolderError(`a folder named "${other}" is already there`);
  }

  make(name: unknown, parent: unknown = null): number {
    const named = folderName(name);
    return this.kept.nodes.change((w) => {
      const up = parent === null || parent === undefined ? null : this.folder(w, parent)[0];
      this.free(w, up, named);
      const n = w.next("folder");
      w.put(folderNode(n), { kind: "folder", parent: up, name: named, at: w.at });
      return n;
    });
  }

  rename(fid: unknown, to: unknown): void {
    const named = folderName(to);
    this.kept.nodes.change((w) => {
      const [id, parent] = this.folder(w, fid);
      this.free(w, parent, named, id);
      w.put(id, { name: named });
    });
  }

  move(fid: unknown, parent: unknown): void {
    this.kept.nodes.change((w) => {
      const [id, , name] = this.folder(w, fid);
      let into: string | null = null;
      if (parent !== null && parent !== undefined) {
        into = this.folder(w, parent)[0];
        let up: string | null = into;
        while (up !== null) {
          if (up === id) throw new FolderError(`"${name}" can't go in itself or in one of its own folders`);
          up = w.row(up)?.parent ?? null;
        }
      }
      this.free(w, into, name, id);
      w.put(id, { parent: into });
    });
  }

  delete(fid: unknown): void {
    this.kept.nodes.change((w) => {
      const [id, parent] = this.folder(w, fid);
      const kids = w.snapshot().inside(id);
      for (const c of kids
        .filter((k) => k.kind === "folder")
        .sort((a, b) => (numberOf(a.id) as number) - (numberOf(b.id) as number))) {
        let name = c.name;
        let n = 1;
        while (this.beside(w, parent, name, c.id) !== null) {
          n += 1;
          name = `${c.name} ${n}`;
        }
        w.put(c.id, { parent, name });
      }
      for (const g of kids.filter((k) => k.kind === "group")) {
        w.put(g.id, { parent });
        w.prune(g.id);
      }
      w.drop(id);
    });
  }

  file(groups: Iterable<unknown>, folder: unknown): void {
    const names = [...new Set([...groups].map((g) => textOf(g).trim()))].filter((g) => g);
    if (!names.length) throw new FolderError("which gatherers?");
    this.kept.nodes.change((w) => {
      if (folder === null || folder === undefined) {
        // out of the folders of groups (a group placed in another group's folder stays there: groups.ts's)
        const s = w.snapshot();
        for (const g of names) {
          const r = w.row(groupNode(g));
          if (r && kindOf(r.parent) === "folder" && s.groupOf(r.parent) === null) {
            w.put(r.id, { parent: null });
            w.prune(r.id);
          }
        }
        return;
      }
      const into = this.folder(w, folder)[0];
      for (const g of names) w.put(groupNode(g), { kind: "group", parent: into, at: w.at });
    });
  }
}
