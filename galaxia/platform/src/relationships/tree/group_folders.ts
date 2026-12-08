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
// A change is made on the tree's nodes (storage.ts's `change`), in one transaction. Saving an actor (the marks' bookmark) is apart from this: saved or not, an actor is in its folder; a
// saved one, once closed, is listed in its folder's "saved" line, not with the closed ones. A folder deleted, what was
// in it -- actors and folders -- moves up into the one it was in.
//
// A folder CLOSED (`close`): every actor in it, at any depth -- and the coordinator agent over it or a folder in it --
// closed as the list's x closes one (AgentAPI's `stop`; one that never started, `discard`ed), its bookmark taken off
// -- then it, and every folder in it, marked closed. The list shows a closed folder in its parent's "closed" line,
// with its actors, for as long as nothing in it is open again (an actor in it used since). Reopened (`reopen`), it and
// the folders in it are open again, its actors as they are. Putting an actor or a folder in a closed folder, or making
// one there, reopens it, and the closed folders it is in.
import type { AgentCalls } from "../../interfaces/services.ts";
import type { Marks } from "../../interfaces/relationships.ts";
import { quoted, textOf } from "../../shared/text.ts";
import { agentError, FolderError } from "../errors.ts";
import { sortedBy } from "../../shared/order.ts";
import { folderNode, groupNode, kindOf, type Snapshot, type Writer } from "./nodes.ts";
import { APP, type GroupTree, type Kept, PLACED, place } from "./storage.ts";
import { FOLDER_CHARS, Folders, folderName } from "./folders.ts";

export const TOP = ["", "/", "top"]; // what names the group's top level, where a folder is asked for by path
export { APP, PLACED };
const CLOSED = "closed"; // an agent closed (AgentAPI's StatusCode)
const COORDINATOR = "coordinator";

export { FOLDER_CHARS, folderName };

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
  private folders: Folders;
  constructor(kept: Kept) {
    this.kept = kept;
    this.folders = new Folders(kept);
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

  // ---- changes: each in one transaction on the tree's nodes (storage.ts's `change`), the group changed now if it changed
  // anything -- as each was when made on a copy of the group's folders as tables (S1 of step 35's untie)

  private change<T>(group: string, fn: (w: Writer, touched: Set<string>) => T): T {
    if (!group) throw new FolderError("which gatherer?");
    return this.kept.change(fn);
  }

  /** [its node, its parent's node (its group's own at its top), its name] of folder `fid` of `group`; FolderError for
   * none. */
  private folder(w: Writer, group: string, fid: unknown): [string, string, string] {
    const id = asId(fid);
    const node = folderNode(id);
    const row = w.row(node);
    if (!row || row.kind !== "folder" || w.snapshot().groupOf(node) !== group)
      throw new FolderError(`no folder ${id} in ${group}`);
    return [node, row.parent ?? groupNode(group), row.name];
  }

  /** The folder `node`, something put in it, open -- and the folders it is in (up to its group's top). */
  private opened(w: Writer, group: string, node: string, touched: Set<string>): void {
    const seen = new Set<string>();
    let at: string | null = node;
    while (at !== null && kindOf(at) === "folder" && !seen.has(at)) {
      seen.add(at);
      const r = w.row(at);
      if (!r) break;
      if (r.closed !== null) {
        w.put(at, { closed: null });
        touched.add(group);
      }
      at = r.parent;
    }
  }

  /** The folder of `group` item `key` is filed in -- a task's item where its task is -- as a node; null: none of
   * `group`'s (its top, or another group's folder). */
  private filedIn(w: Writer, group: string, key: string): string | null {
    const r = w.item(key);
    if (!r) return null;
    const at = kindOf(r.node) === "task" ? (w.row(r.node)?.parent ?? null) : r.node;
    return at !== null && kindOf(at) === "folder" && w.row(at) && w.snapshot().groupOf(at) === group ? at : null;
  }

  /** Folder `fid` of `group`'s node, checked; FolderError for none. */
  private node(group: string, fid: unknown): string {
    const id = asId(fid);
    const node = folderNode(id);
    const s = this.kept.nodes.read();
    if (s.nodes.get(node)?.kind !== "folder" || s.groupOf(node) !== group)
      throw new FolderError(`no folder ${id} in ${group}`);
    return node;
  }

  /** Where folder `fid` of `group` is put: its node -- the group's own node for none (its top). */
  private within(group: string, fid: unknown): string {
    return fid === null || fid === undefined ? groupNode(group) : this.node(group, fid);
  }

  /** A new folder, empty, in `parent` (null: the group's top) -> its id. FolderError for no such parent, or one
   * beside it already named so. */
  make(group: string, name: unknown, parent: unknown = null): number {
    if (!group) throw new FolderError("which gatherer?");
    folderName(name);
    return this.folders.make(name, this.within(group, parent));
  }

  /** The folder named `to`, what is in it still in it. FolderError for no such folder, or one beside it named so. */
  rename(group: string, fid: unknown, to: unknown): void {
    if (!group) throw new FolderError("which gatherer?");
    folderName(to);
    this.folders.rename(this.node(group, fid), to);
  }

  /** The folder, and all in it, put in `parent` (null: the group's top). FolderError for no such folder, a folder put
   * in itself or in one of its own, or one there named as it is. */
  move(group: string, fid: unknown, parent: unknown): void {
    if (!group) throw new FolderError("which gatherer?");
    const node = this.node(group, fid);
    this.folders.move(node, this.within(group, parent));
  }

  /** The folder gone, what was in it -- its actors, its folders, the groups placed in it -- moved up into the one it
   * was in. A folder moved up next to one of its name keeps its own, with " 2" (" 3", ...) after it. */
  delete(group: string, fid: unknown): void {
    if (!group) throw new FolderError("which gatherer?");
    this.folders.delete(this.node(group, fid));
  }

  /** The actors (by the channels they are filed as, or would be) put in `folder` (null: the group's top). FolderError
   * for no such folder. A group's own node's key ("group:<name>", PLACED) puts that group there, keeping its own. */
  file(group: string, channels: Iterable<unknown>, folder: unknown): void {
    const named = [...new Set([...channels].map((c) => textOf(c).trim()))].filter((c) => c);
    if (!named.length) throw new FolderError("which actors?");
    this.change(group, (w, touched) => {
      if (folder === null || folder === undefined) {
        for (const c of sortedBy(named, (x) => [x]))
          if (!c.startsWith(PLACED) && this.filedIn(w, group, c) !== null) {
            place(w, c, groupNode(group));
            touched.add(group);
          }
        return;
      }
      const into = this.folder(w, group, folder)[0];
      for (const c of sortedBy(named, (x) => [x])) {
        if (c.startsWith(PLACED)) {
          w.put(groupNode(c.slice(PLACED.length)), { kind: "group", parent: into, at: w.at });
          touched.add(group);
        } else if (this.filedIn(w, group, c) !== into) {
          place(w, c, into);
          touched.add(group);
        }
      }
      this.opened(w, group, into, touched);
    });
  }

  /** The folder and every folder in it marked closed now (`closed`) or open -> their ids. FolderError for no such
   * folder. Its actors are `close`'s. */
  mark(group: string, fid: unknown, closed: boolean): number[] {
    if (!group) throw new FolderError("which gatherer?");
    return this.folders.mark(this.node(group, fid), closed);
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
