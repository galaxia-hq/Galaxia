// The folders the reader keeps a group's actors in (application_layer/server/folders/in_groups.py): the list's tree,
// the group its top -- the platform's own, kept in its database (kept.ts), so every platform on this home shows the
// same ones. Folders only organise the list: what a group's actors share of one another's context is the group's,
// whatever folder each is in -- and whom a coordinator agent coordinates is its scope, which the platform sets after
// the folders (coordinators.ts).
//
// The tree, as `of(group)` and `stored()` give it -- {folders: [{id, parent, name, closed}], filed: {channel: folder}}:
//
//     id          its number (never used again)
//     parent      the folder it is in; null: the group's top level
//     name        unique among the folders beside it, whatever its case; never holding "/", which joins a folder's name
//                 to those it is in into its PATH (`Harnesses/Codex`), as `galaxia actors` names a folder
//     closed      when it was CLOSED (ISO, UTC; null: open) -- by `close`, with every folder in it, at once
//     filed       each actor in a folder (none: at its group's top), by the channel it was filed as: its own, or the id
//                 the platform started it under (a Codex session's from before `ag --channel`, renamed to its
//                 thread's) -- the page and `galaxia actors` find it by either, as they find the reader's bookmark
//
// A change is made on a connection holding the tree as tables (kept.ts's `changeInGroup`: `folders`, `filed`), in one
// transaction. Saving an actor (the marks' bookmark) is apart from this: saved or not, an actor is in its folder; a
// saved one, once closed, is listed in its folder's "saved" line, not with the closed ones. A folder deleted, what was
// in it -- actors and folders -- moves up into the one it was in.
//
// A folder CLOSED (`close`): every actor in it, at any depth -- and the coordinator agent over it or a folder in it --
// closed as the list's x closes one (AgentAPI's `stop`; one that never started, `discard`ed), its bookmark taken off
// -- then it, and every folder in it, marked closed. The list shows a closed folder in its parent's "closed" line,
// with its actors, for as long as nothing in it is open again (an actor in it used since). Reopened (`reopen`), it and
// the folders in it are open again, its actors as they are. Putting an actor or a folder in a closed folder, or making
// one there, reopens it, and the closed folders it is in.
import type { DatabaseSync } from "node:sqlite";
import type { AgentCalls } from "../../interfaces/services.ts";
import type { Marks } from "../../interfaces/relationships.ts";
import { cut, oneLine, quoted, textOf } from "../../shared/text.ts";
import { agentError, FolderError } from "../errors.ts";
import type { Snapshot } from "./nodes.ts";
import { APP, type GroupTree, type Kept, PLACED } from "./storage.ts";

export const FOLDER_CHARS = 60; // the longest name a folder takes
export const TOP = ["", "/", "top"]; // what names the group's top level, where a folder is asked for by path
export { APP, PLACED };
const CLOSED = "closed"; // an agent closed (AgentAPI's StatusCode)
const COORDINATOR = "coordinator";

/** A folder's name as given, its spaces made one and its ends trimmed; FolderError for none, or one with "/". */
export function folderName(text: unknown): string {
  const name = cut(oneLine(textOf(text)), FOLDER_CHARS).trim();
  if (!name) throw new FolderError("a folder needs a name");
  if (name.includes("/")) throw new FolderError(`"${name}": folder names can't contain "/"`);
  return name;
}

/** A folder's id as a caller gives it: an integer (Python's int()), else FolderError "no folder <repr>". */
function asId(fid: unknown): number {
  if (typeof fid === "number" && Number.isFinite(fid)) return Math.trunc(fid);
  if (typeof fid === "boolean") return fid ? 1 : 0;
  if (typeof fid === "string" && /^\s*[+-]?\d+(_\d+)*\s*$/.test(fid)) return Number(fid.trim().replace(/_/g, ""));
  throw new FolderError(`no folder ${quoted(fid)}`);
}

export type Place = { in: string; folder: number | null };

export class InGroups {
  private kept: Kept;
  constructor(kept: Kept) {
    this.kept = kept;
  }

  /** {group: {folders: [{id, parent, name, closed}] (by name, whatever its case), filed: {channel: folder id}}}, of
   * every group with a folder: {} when there is none yet. */
  stored(): Record<string, GroupTree> {
    try {
      return this.kept.inGroups();
    } catch (err) {
      process.stderr.write(`platform: folders not read: ${(err as Error).message}\n`);
      return {};
    }
  }

  /** The list's tree as its nodes are now (nodes.ts's Snapshot), read-only. */
  snapshot(): Snapshot {
    return this.kept.nodes.read();
  }

  /** `stored()` of one group: {folders, filed}, both empty for a group with none. */
  of(group: string): GroupTree {
    return this.stored()[group] ?? { folders: [], filed: {} };
  }

  /** Each group placed in another group's folder: {group: {in: that group, folder: its folder's id, or null for its
   * top (a folder gone since: its top too)}}. {} when none is. */
  places(): Record<string, Place> {
    let placed: Map<string, [string, number | null]>;
    let folders: Map<number, { group: string }>;
    try {
      placed = this.kept.places();
      if (!placed.size) return {};
      folders = this.kept.records().folders;
    } catch {
      return {};
    }
    const out: Record<string, Place> = {};
    for (const [g, [into, f]] of placed)
      if (into) out[g] = { in: into, folder: f !== null && folders.get(f)?.group === into ? f : null };
    return out;
  }

  // ---- changes: each in one transaction, its group's folders after

  private change<T>(group: string, fn: (db: DatabaseSync) => T): T {
    if (!group) throw new FolderError("which gatherer?");
    return this.kept.changeInGroup(group, fn);
  }

  /** [id, parent, name] of the folder `fid` of `group`; FolderError for none. */
  private folder(db: DatabaseSync, group: string, fid: unknown): [number, number | null, string] {
    const id = asId(fid);
    const row = db.prepare("SELECT id, parent, name FROM folders WHERE id = ? AND group_name = ?").get(id, group) as
      { id: number; parent: number | null; name: string } | undefined;
    if (!row) throw new FolderError(`no folder ${id} in ${group}`);
    return [row.id, row.parent, row.name];
  }

  /** The name of a folder in `parent` (null: the top) already named `name`, whatever its case, but `but`. */
  private beside(db: DatabaseSync, group: string, parent: number | null, name: string, but: number | null = null) {
    const row = db
      .prepare(
        "SELECT name FROM folders WHERE group_name = ? AND ifnull(parent, 0) = ? AND name = ? COLLATE NOCASE AND id != ?",
      )
      .get(group, parent || 0, name, but || 0) as { name: string } | undefined;
    return row ? row.name : null;
  }

  /** The folder `fid`, something put in it, open -- and the folders it is in; null: the top. */
  private opened(db: DatabaseSync, fid: number | null): void {
    const seen = new Set<number>();
    while (fid !== null && !seen.has(fid)) {
      seen.add(fid);
      db.prepare("UPDATE folders SET closed = NULL WHERE id = ? AND closed IS NOT NULL").run(fid);
      const row = db.prepare("SELECT parent FROM folders WHERE id = ?").get(fid) as
        { parent: number | null } | undefined;
      fid = row ? row.parent : null;
    }
  }

  /** The folder `fid` and every folder in it, at any depth: their ids. */
  private inside(db: DatabaseSync, fid: number): number[] {
    const out: number[] = [];
    const todo = [fid];
    while (todo.length) {
      const f = todo.pop() as number;
      if (out.includes(f)) continue;
      out.push(f);
      for (const r of db.prepare("SELECT id FROM folders WHERE parent = ?").all(f) as { id: number }[]) todo.push(r.id);
    }
    return out;
  }

  /** A new folder, empty, in `parent` (null: the group's top) -> its id. FolderError for no such parent, or one
   * beside it already named so. */
  make(group: string, name: unknown, parent: unknown = null): number {
    const named = folderName(name);
    return this.change(group, (db) => {
      let up: number | null = null;
      if (parent !== null && parent !== undefined) {
        up = this.folder(db, group, parent)[0];
        this.opened(db, up);
      }
      const other = this.beside(db, group, up, named);
      if (other !== null) throw new FolderError(`a folder named "${other}" is already there`);
      return Number(
        db
          .prepare("INSERT INTO folders (group_name, parent, name, at) VALUES (?, ?, ?, ?)")
          .run(group, up, named, this.kept.nowIso()).lastInsertRowid,
      );
    });
  }

  /** The folder named `to`, what is in it still in it. FolderError for no such folder, or one beside it named so. */
  rename(group: string, fid: unknown, to: unknown): void {
    const named = folderName(to);
    this.change(group, (db) => {
      const [id, parent] = this.folder(db, group, fid);
      const other = this.beside(db, group, parent, named, id);
      if (other !== null) throw new FolderError(`a folder named "${other}" is already there`);
      db.prepare("UPDATE folders SET name = ? WHERE id = ?").run(named, id);
    });
  }

  /** The folder, and all in it, put in `parent` (null: the group's top). FolderError for no such folder, a folder put
   * in itself or in one of its own, or one there named as it is. */
  move(group: string, fid: unknown, parent: unknown): void {
    this.change(group, (db) => {
      const [id, , name] = this.folder(db, group, fid);
      let into: number | null = null;
      if (parent !== null && parent !== undefined) {
        into = this.folder(db, group, parent)[0];
        let up: number | null = into;
        while (up !== null) {
          // its own folders, up to the top
          if (up === id) throw new FolderError(`"${name}" can't go in itself or in one of its own folders`);
          up = (db.prepare("SELECT parent FROM folders WHERE id = ?").get(up) as { parent: number | null }).parent;
        }
      }
      const other = this.beside(db, group, into, name, id);
      if (other !== null) throw new FolderError(`a folder named "${other}" is already there`);
      db.prepare("UPDATE folders SET parent = ? WHERE id = ?").run(into, id);
      this.opened(db, into);
    });
  }

  /** The folder gone, what was in it -- its actors, its folders -- moved up into the one it was in. A folder moved
   * up next to one of its name keeps its own, with " 2" (" 3", ...) after it. */
  delete(group: string, fid: unknown): void {
    this.change(group, (db) => {
      const [id, parent] = this.folder(db, group, fid);
      for (const c of db.prepare("SELECT id, name FROM folders WHERE parent = ?").all(id) as {
        id: number;
        name: string;
      }[]) {
        let name = c.name;
        let n = 1;
        while (this.beside(db, group, parent, name, c.id) !== null) {
          n += 1;
          name = `${c.name} ${n}`;
        }
        db.prepare("UPDATE folders SET parent = ?, name = ? WHERE id = ?").run(parent, name, c.id);
      }
      if (parent === null) db.prepare("DELETE FROM filed WHERE folder = ?").run(id);
      else db.prepare("UPDATE filed SET folder = ? WHERE folder = ?").run(parent, id);
      db.prepare("DELETE FROM folders WHERE id = ?").run(id);
    });
  }

  /** The actors (by the channels they are filed as, or would be) put in `folder` (null: the group's top). FolderError
   * for no such folder. */
  file(group: string, channels: Iterable<unknown>, folder: unknown): void {
    const named = [...new Set([...channels].map((c) => textOf(c).trim()))].filter((c) => c);
    if (!named.length) throw new FolderError("which actors?");
    this.change(group, (db) => {
      if (folder === null || folder === undefined) {
        const out = db.prepare("DELETE FROM filed WHERE group_name = ? AND channel = ?");
        for (const c of named) out.run(group, c);
        return;
      }
      const fid = this.folder(db, group, folder)[0];
      const at = this.kept.nowIso();
      const put = db.prepare(
        "INSERT INTO filed (group_name, channel, folder, at) VALUES (?, ?, ?, ?) " +
          "ON CONFLICT (group_name, channel) DO UPDATE SET folder = excluded.folder, at = excluded.at",
      );
      for (const c of named) put.run(group, c, fid, at);
      this.opened(db, fid);
    });
  }

  /** The folder and every folder in it marked closed now (`closed`) or open -> their ids. FolderError for no such
   * folder. Its actors are `close`'s. */
  mark(group: string, fid: unknown, closed: boolean): number[] {
    return this.change(group, (db) => {
      const id = this.folder(db, group, fid)[0];
      const ids = this.inside(db, id);
      const at = closed ? this.kept.nowIso() : null;
      const put = db.prepare("UPDATE folders SET closed = ? WHERE id = ?");
      for (const i of ids) put.run(at, i);
      return ids;
    });
  }

  /** The folder open again, and the folders in it: its actors as they are. */
  reopen(group: string, fid: unknown): void {
    this.mark(group, fid, false);
  }

  /** The folder CLOSED (module doc): every actor in it, at any depth -- as `home` (the agent layer's, AgentAPI's
   * `home_agents`, read now) has them -- closed through `agents`, its bookmark taken off (`saved`, the marks'); and the
   * coordinator agents over it or a folder in it (`overs`: {agent: its node}) -- but a lead (`leads`: the agents
   * leading their subagents' folder, step 26), closed as any actor, only where it is filed in it; then it, and every
   * folder in it, marked closed (each closed through AgentAPI's `stop`, its commands stopped by the agent layer's call
   * back: relationships/callbacks.ts's `agent_closed`). -> the actors in it left
   * open, each {channel, why}: one no process of the platform's runs for (a terminal outside it has it, say), or one
   * whose end failed. FolderError for no such folder. */
  async close(
    group: string,
    fid: unknown,
    agents: AgentCalls,
    home: Record<string, unknown>,
    saved: Marks,
    overs: Record<string, string>,
    leads: ReadonlySet<string> = new Set(),
  ): Promise<{ channel: string; why: string }[]> {
    const tree = this.of(group);
    let want: number;
    try {
      want = asId(fid);
    } catch {
      throw new FolderError(`no folder ${quoted(fid)}`);
    }
    if (!tree.folders.some((f) => f.id === want)) throw new FolderError(`no folder ${want} in ${group}`);
    const ids = new Set([want]);
    for (;;) {
      // every folder in it, at any depth
      const more = tree.folders.filter((f) => f.parent !== null && ids.has(f.parent) && !ids.has(f.id));
      if (!more.length) break;
      for (const f of more) ids.add(f.id);
    }
    const gatherers = (home.gatherers ?? []) as Record<string, unknown>[];
    const g = gatherers.find((x) => x.name === group) ?? { agents: [] };
    const keptMarks = saved.saved()[group] ?? {};
    const left: { channel: string; why: string }[] = [];
    const over = new Set([...ids].map((i) => `folder:${i}`)); // a coordinator agent over it, or a folder in it
    for (const a of (g.agents ?? []) as Record<string, unknown>[]) {
      const crew = a.role === COORDINATOR && !leads.has(String(a.channel));
      if (crew ? !over.has(overs[String(a.channel)]) : within(tree, ids, a) === null) continue;
      const s = (a.session ?? {}) as Record<string, unknown>;
      for (const key of new Set([String(a.channel), s.started_as as string]))
        if (key in keptMarks) saved.choose(group, key, false); // its bookmark off: closed, it goes with the closed
      if (a.status === CLOSED) continue;
      const sid = s.session_id as string | undefined;
      try {
        if (sid && (s.terminal || s.pid || s.kept || s.turns)) {
          // turns: one that ran, its process gone -- AgentAPI's `stop` records its end
          await agents.call("stop", { agent: sid }); // (its commands stopped: callbacks.ts's `agent_closed`)
        } else if (sid && !truthyList(a.events) && !truthyList(a.reads))
          await agents.call("discard", { agent: sid }); // never started: nothing of it kept, as the list's x does
        else left.push({ channel: String(a.channel), why: "the platform isn't running it" });
      } catch (err) {
        const e = agentError(err);
        if (!e) throw err;
        left.push({ channel: String(a.channel), why: e.message });
      }
    }
    for (const [c, f] of Object.entries(tree.filed)) if (ids.has(f) && c in keptMarks) saved.choose(group, c, false); // saved, not in the home now: off too
    this.mark(group, want, true);
    return left;
  }

  /** The folder of `group` at the path `where` (its names, whatever their case), null for the top (TOP); FolderError
   * for no such folder. */
  find(group: string, where: string): number | null {
    if (
      TOP.includes(
        String(where || "")
          .trim()
          .toLowerCase(),
      )
    )
      return null;
    const tree = this.of(group);
    let parent: number | null = null;
    for (const part of pathNames(where)) {
      const hit = tree.folders.find((f) => f.parent === parent && f.name.toLowerCase() === part.toLowerCase());
      if (!hit) throw new FolderError(`no folder "${trimSlashes(where.trim())}" in ${group}`);
      parent = hit.id;
    }
    return parent;
  }

  /** `find`, the folders of the path that are not there made: the folder's id (null: the top). */
  findOrMake(group: string, where: string): number | null {
    if (
      TOP.includes(
        String(where || "")
          .trim()
          .toLowerCase(),
      )
    )
      return null;
    let parent: number | null = null;
    for (const part of pathNames(where)) {
      const tree = this.of(group);
      const hit = tree.folders.find((f) => f.parent === parent && f.name.toLowerCase() === part.toLowerCase());
      parent = hit ? hit.id : this.make(group, part, parent);
    }
    return parent;
  }
}

function truthyList(v: unknown): boolean {
  return Array.isArray(v) ? v.length > 0 : !!v;
}

/** The channel the actor `a` (the home's) is filed as, if in one of the folders `ids` (its own, or the id the
 * platform started it under, as the page finds it); null: in none of them. */
function within(tree: GroupTree, ids: Set<number>, a: Record<string, unknown>): string | null {
  const filed = tree.filed ?? {};
  const s = (a.session ?? {}) as Record<string, unknown>;
  const channel = String(a.channel);
  const started = s.started_as as string | undefined;
  const at = channel in filed ? channel : started && started in filed ? started : null;
  return at !== null && ids.has(filed[at]) ? at : null;
}

/** The folder `fid`'s path in `of()`'s `tree` (`Harnesses/Codex`); null for none, or no such folder. */
export function folderPath(tree: GroupTree, fid: number | null | undefined): string | null {
  const by = new Map((tree.folders ?? []).map((f) => [f.id, f]));
  const names: string[] = [];
  const seen = new Set<number>();
  while (fid !== null && fid !== undefined && by.has(fid) && !seen.has(fid)) {
    seen.add(fid);
    const f = by.get(fid) as GroupTree["folders"][number];
    names.push(f.name);
    fid = f.parent;
  }
  return names.reverse().join("/") || null;
}

/** `text.strip("/")`. */
export function trimSlashes(text: string): string {
  return text.replace(/^\/+|\/+$/g, "");
}

export function pathNames(text: string): string[] {
  return trimSlashes(String(text || "").trim())
    .split("/")
    .map(folderName);
}
