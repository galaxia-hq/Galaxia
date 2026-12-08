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
import { Folders, folderName } from "./folders.ts";
import type { GroupsTree, Kept } from "./storage.ts";
import { folderNode, groupNode, kindOf } from "./nodes.ts";

function asId(fid: unknown): number {
  if (typeof fid === "number" && Number.isFinite(fid)) return Math.trunc(fid);
  if (typeof fid === "boolean") return fid ? 1 : 0;
  if (typeof fid === "string" && /^\s*[+-]?\d+(_\d+)*\s*$/.test(fid)) return Number(fid.trim().replace(/_/g, ""));
  throw new FolderError(`no folder ${quoted(fid)}`);
}

export class OfGroups {
  private kept: Kept;
  private folders: Folders;
  constructor(kept: Kept) {
    this.kept = kept;
    this.folders = new Folders(kept);
  }

  static none(): GroupsTree {
    return { folders: [], filed: {} };
  }

  stored(): GroupsTree {
    return this.kept.ofGroups();
  }

  /** The folder of groups `fid`'s node, checked: FolderError for none. */
  private node(fid: unknown): string {
    const id = folderNode(asId(fid));
    const s = this.kept.nodes.read();
    if (s.nodes.get(id)?.kind !== "folder" || s.groupOf(id) !== null) throw new FolderError(`no folder ${asId(fid)}`);
    return id;
  }

  make(name: unknown, parent: unknown = null): number {
    folderName(name);
    return this.folders.make(name, parent === null || parent === undefined ? null : this.node(parent));
  }

  rename(fid: unknown, to: unknown): void {
    folderName(to);
    this.folders.rename(this.node(fid), to);
  }

  move(fid: unknown, parent: unknown): void {
    const id = this.node(fid);
    this.folders.move(id, parent === null || parent === undefined ? null : this.node(parent));
  }

  delete(fid: unknown): void {
    this.folders.delete(this.node(fid));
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
      const into = this.node(folder);
      for (const g of names) w.put(groupNode(g), { kind: "group", parent: into, at: w.at });
    });
  }
}
