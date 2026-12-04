// What an actor's `galaxia actors` asks of the list's folders (application_layer/server/folders/actors.py; the route
// /api/actors/<op>; galaxia/cli/actors.py), answered by the platform: the folders are its own. Whom the asker can name,
// and the agent a name names for it, are the agent layer's (AgentAPI's `actors_reach`, `actors_find`, asked as the
// platform for the asker); the rest of `galaxia actors` is the agent layer's, each its own call, which `galaxia
// actors` makes of the agent service itself -- the agent layer asking the platform, as its application, what it keeps
// of the agents it shows (application.ts: `marks`, `app_agents`) and where a new one goes (`place`, `placed`: here
// `placeNew`, `fileNew`).
//
//     folders   the folders under the asker's node, each with the actors in it and the folders in it, and the actors at
//               its top
//     folder    a folder made (`new`), renamed (`rename`), put in another (`move`: of another group, `group`, its
//               actors then sharing with it), made a group of its own (`split`) or deleted (`delete`: what was in it
//               moved up into the folder it was in) -- each named by its path (`Harnesses/Codex`)
//     move      actors put in a folder (made if new), or at the group's top -- or into another group's (`group`)
//     save      an actor saved for later, as the bookmark in the list saves one (marks/) -- and put in a folder, if
//               one is named (made if new), or at the group's top (`unfiled`); `unsave`, no longer saved (it stays
//               where it is)
//     alone     an actor taken out of every group, its group of one at the list's top
//     placeNew, fileNew   where a new actor an agent starts goes (`galaxia actors new`, the agent layer's): in the
//               folder at the path `folder` if given (made if new; from the asker's node down, a coordinator agent's)
//               -- a coordinator agent over a folder's, in its folder -- in the asker's group, a coordinator agent's
//               above groups: `group`, or the one its path starts with; then, started, filed there
//     placeSubagent, fileSubagent   the same for a subagent (`--subagent`, step 26: leads.ts): a coordinator agent's
//               where any of its actors goes; any other asker made the lead of a folder of its own first, then as a
//               coordinator agent over that folder -- its subagents there, or in the folder at the path `folder` in it
//
// A coordinator agent is over a node of the list (tree.ts): it names a folder by its path from its node down, and
// moves and files actors under it alone. Each change is made whole (`changing`), the coordinator agents' scopes set
// after it (coordinators.ts's `follow`), and every open page's list rung (`ring`). A refusal is a FolderError, in the
// words the command prints.
//
//     answer(actor, op, body)    the answer to one `galaxia actors <op>` of the list's folders' (the rest is the
//                                agent layer's: the command asks the agent service itself)
//     treeText(actor, where)     platform_ls (the gateway's tool), `galaxia tasks`: one place of the list
import type { Marks } from "../../interfaces/relationships.ts";
import { asText, textOf } from "../../shared/text.ts";
import { truthy } from "../../shared/arguments.ts";
import { folders, treeText } from "./ls.ts";
import type { Agents, Row } from "../agent_calls.ts";
import { FolderError } from "../errors.ts";
import type { Tasks } from "../tasks.ts";
import type { CoordinatorOver } from "../titles.ts";
import type { Whole } from "../calls.ts";
import type { Coordinators } from "../coordinators.ts";
import type { Groups } from "../groups.ts";
import type { Leads } from "../leads.ts";
import { folderName, folderPath, type InGroups, pathNames, TOP, trimSlashes } from "../tree/group_folders.ts";
import type { GroupTree } from "../tree/storage.ts";
import { aboveGroups, ALONE, kind, nodeOf, type Tree } from "../tree/walk.ts";

export const OWN = ["folders", "folder", "move", "save", "unsave", "alone"];
export const CLOSED = "closed";

/** An app's instance as the agent layer reads it (application.ts's `appInstances`). */
export type AppInstance = {
  id: string;
  app: string;
  title: string;
  directory: string | null;
  shown: string;
  used_by: string;
  one_per_group: boolean;
  own_agents: string[];
};

/** The channel the actor `a` is kept as, of {channel: ...} (saved, or filed): its own, else the one it was started
 * under (a codex session's from before `ag --channel`, renamed to its thread since), as the page's `savedAs` finds it;
 * null: not kept there. */
export function keptAs(a: Row, keys: Record<string, unknown>): string | null {
  const started = a.started_as as string | undefined;
  const channel = String(a.channel);
  return channel in keys ? channel : started && started in keys ? started : null;
}

export type Deps = {
  agents: Agents;
  inGroups: InGroups;
  groups: Groups;
  coordinators: Coordinators;
  tasks: Tasks;
  over: CoordinatorOver;
  marks: Marks;
  whole: Whole;
  ring: () => void;
  appInstances: (group: string) => AppInstance[];
  /** where subagents go, and how long (leads.ts) */
  leads: Leads;
};

/** Who asks, and what it can name (the agent layer's `reach`), with the list's tree: its group `g`, itself `me`, the
 * agents it can name `agents` (it first; each with its group, `started_as`, `coordinator`), and -- a coordinator
 * agent's -- the node it is over (`node`; null for an actor). */
export class Asker {
  g = "";
  agents: Row[] = [];
  me: Row = {};
  node: string | null = null;
  tree!: Tree;

  private d: Deps;

  constructor(d: Deps) {
    this.d = d;
  }

  static async of(d: Deps, actor: string): Promise<Asker> {
    const sc = new Asker(d);
    const got = await d.agents.actorsReach(actor || null);
    sc.g = String(got.gatherer);
    sc.agents = (got.agents ?? []) as Row[];
    const me = sc.agents.find((a) => a.channel === got.you);
    if (!me) throw new Error("StopIteration");
    sc.me = me;
    if (got.coordinator) sc.node = nodeOf({ session_id: got.you, gatherer: sc.g }, d.over.overs());
    sc.tree = await d.coordinators.tree();
    return sc;
  }

  foldersOf(g: string): GroupTree {
    return this.tree.foldersOf(g);
  }

  // ---- what is kept of a group's actors

  /** [{channel: when saved}, {channel: its folder's path}] of `g`'s actors. */
  kept(g: string): [Record<string, string>, Record<string, string | null>] {
    const tree = this.d.inGroups.of(g);
    const paths: Record<string, string | null> = {};
    for (const [c, fid] of Object.entries(tree.filed)) paths[c] = folderPath(tree, fid);
    return [this.d.marks.saved()[g] ?? {}, paths];
  }

  /** The agent `a` as `galaxia actors` shows it (the agent layer's view), with -- `keptOf`, its group's (`kept`) --
   * whether it is saved, and the path of its folder. */
  view(a: Row, keptOf?: [Record<string, string>, Record<string, string | null>]): Row {
    const v: Row = {};
    for (const [k, x] of Object.entries(a)) if (k !== "started_as" && k !== "coordinator") v[k] = x;
    if (!keptOf) return v;
    const filed = keptAs(a, keptOf[1]);
    return { saved: keptAs(a, keptOf[0]) !== null, folder: filed ? keptOf[1][filed] : null, ...v };
  }

  // ---- folders, as a coordinator agent names them: from its node down

  /** [the group, the folder's path in it from its top; "" its top] that `path` names: an actor's, and a group's
   * coordinator agent's, from the group's top; a folder's coordinator agent's, from its folder down ("" or `top`: its
   * folder); one above groups', starting with the group's name (or in `group`). */
  where(path: string, group: string | null = null): [string, string] {
    const p = trimSlashes(String(path || "").trim());
    const top = TOP.includes(p.toLowerCase());
    const k = kind(this.node);
    if (this.node === null || k === "group") {
      const g = (this.node ? this.tree.groupOf(this.node) : null) || this.g;
      if (group && group !== g) throw new FolderError(`${group} is not your group: name a folder of ${g}`);
      return [g, top ? "" : p];
    }
    if (k === "folder") {
      const g = this.tree.groupOf(this.node);
      if (g === null) throw new FolderError("your folder is no longer there");
      if (group && group !== g)
        throw new FolderError(`${group} is not the group of your folder: name a folder inside yours`);
      const base = folderPath(this.foldersOf(g), this.tree.folderId(this.node)) ?? "";
      return [g, top ? base : `${base}/${p}`];
    }
    const reads = this.tree.reads(this.node);
    let g: string;
    let rest: string;
    if (group) [g, rest] = [group, p];
    else {
      const at = p.indexOf("/");
      [g, rest] = at < 0 ? [p, ""] : [p.slice(0, at), p.slice(at + 1)];
    }
    if (!reads.includes(g))
      throw new FolderError(
        "which group? Above groups a folder's path starts with its group's name: one of " +
          (reads.join(", ") || "none"),
      );
    return [g, TOP.includes(rest.replace(/^\/+|\/+$/g, "").toLowerCase()) ? "" : rest];
  }

  /** A folder's path in `g` as the asker names it (`where`'s reverse); null for its top. */
  shownPath(g: string, path: string | null | undefined): string | null {
    if (!path) return aboveGroups(this.node) ? g : null;
    const k = kind(this.node);
    if (k === "folder") {
      const base = folderPath(this.foldersOf(g), this.tree.folderId(this.node as string)) ?? "";
      if (path.toLowerCase().startsWith(`${base.toLowerCase()}/`)) return path.slice(base.length + 1) || null;
      return path === base ? null : path;
    }
    if (aboveGroups(this.node)) return `${g}/${path}`;
    return path;
  }

  /** [its group, the folder's id] of the folder at the path `where`, as the asker names it -- never its own folder,
   * nor a group's top, which no change names. */
  folderAtScope(where: string): [string, number] {
    const [g, path] = this.where(where);
    if (kind(this.node) === "folder" && path === this.where("")[1])
      throw new FolderError("that is your own folder: only the user changes it");
    return [g, this.folderAt(g, path)];
  }

  /** The folder at the path `where` -- not the top, which no change names. */
  folderAt(group: string, where: string): number {
    const fid = this.d.inGroups.find(group, where);
    if (fid === null) throw new FolderError("which folder? Give its path, as `galaxia actors folders` lists it");
    return fid;
  }

  shown(a: Row, g: string): Row {
    const v = this.view(a, this.kept(g));
    if (this.node && v.folder) v.folder = this.shownPath(g, v.folder as string);
    return v;
  }
}

export class ActorCalls {
  private d: Deps;
  constructor(d: Deps) {
    this.d = d;
  }

  private filed(group: string): Record<string, number> {
    return this.d.inGroups.of(group).filed;
  }

  /** The agent `ref` names for the asker, never a coordinator agent (the agent layer's `actors_find`). */
  private find(actor: string, ref: string): Promise<Row> {
    return this.d.agents.actorsFind(ref, true, actor || null);
  }

  /** The actor `ref` saved for later -- put in `folder` too if one is named (made if new), at the top of the asker's
   * node if `unfiled`, else left where it is. */
  async save(sc: Asker, actor: string, ref: string, folder: string | null = null, unfiled = false): Promise<Row> {
    const a = await this.find(actor, ref);
    const g = (a.group as string) || sc.g;
    let target: number | null = null;
    if (folder || unfiled) {
      const [fg, where] = sc.where(folder || "", aboveGroups(sc.node) && !folder ? g : null);
      if (fg !== g) throw new FolderError(`${folder} is a folder of ${fg}, not of ${g}: move it there first`);
      target = where ? this.d.inGroups.findOrMake(g, where) : null;
    }
    this.d.marks.choose(g, keptAs(a, this.d.marks.saved()[g] ?? {}) || String(a.channel), true);
    if (folder || unfiled) this.d.inGroups.file(g, [keptAs(a, this.filed(g)) || String(a.channel)], target);
    return { actor: sc.shown(a, g) };
  }

  async unsave(sc: Asker, actor: string, ref: string): Promise<Row> {
    const a = await this.find(actor, ref);
    const g = (a.group as string) || sc.g;
    this.d.marks.choose(g, keptAs(a, this.d.marks.saved()[g] ?? {}) || String(a.channel), false);
    return { actor: sc.shown(a, g) };
  }

  /** The actors `refs` put in the folder at the path `folder` (made if new), or at the top (none, or TOP) -> {actors,
   * folder (its path; null: the top)}. `group`, another group: into its folder, the actors then sharing with it
   * (groups.ts's `move`, each one's task with it) -> {..., group}. A coordinator agent names the folder from its node
   * down, and moves actors under it alone, to a folder under it. */
  async move(
    sc: Asker,
    actor: string,
    refs: string[],
    folder: string | null,
    group: string | null = null,
  ): Promise<Row> {
    if (!refs.length) throw new FolderError("which actors? Name one or more");
    const byChannel = new Map<string, Row>();
    for (const ref of refs) {
      const a = await this.find(actor, ref);
      byChannel.set(String(a.channel), a);
    }
    const found = [...byChannel.values()];
    const froms = new Set(found.map((a) => (a.group as string) || sc.g));
    if (froms.size > 1) throw new FolderError("those actors are in different groups: move each group's apart");
    const g = [...froms][0];
    let to: string;
    let where: string;
    if (group && group !== g && !aboveGroups(sc.node))
      [to, where] = [group, folder || ""]; // into another group:
    //                                                                                           only when the user asks
    else [to, where] = sc.where(folder || "", aboveGroups(sc.node) ? group : null);
    const { inGroups } = this.d;
    if (to !== g) {
      const target = (await this.d.agents.groupNames()).includes(to) && where ? inGroups.findOrMake(to, where) : null;
      const moved = await this.d.groups.move(
        g,
        to,
        found.map((a) => String(a.channel)),
        null,
        target,
      );
      const keptOf = sc.kept(to);
      const movedActors = (moved.actors ?? []) as string[];
      const views = found.filter((a) => movedActors.includes(String(a.channel))).map((a) => sc.view(a, keptOf));
      return { actors: views, folder: sc.shownPath(to, folderPath(inGroups.of(to), target)), group: to };
    }
    const target = where ? inGroups.findOrMake(g, where) : null;
    const filed = this.filed(g);
    inGroups.file(
      g,
      found.map((a) => keptAs(a, filed) || String(a.channel)),
      target,
    );
    const keptOf = sc.kept(g);
    return {
      actors: found.map((a) => sc.view(a, keptOf)),
      folder: sc.shownPath(g, folderPath(inGroups.of(g), target)),
    };
  }

  /** The actor `ref` taken out of every group (groups.ts's `alone`): it works on its own, sharing context with no one,
   * and no one with it -> {actor, group}. */
  async alone(sc: Asker, actor: string, ref: string): Promise<Row> {
    const a = await this.find(actor, ref);
    const g = (a.group as string) || sc.g;
    const made = await this.d.groups.alone(g, String(a.channel));
    return { actor: sc.view(a, sc.kept(g)), group: made.group };
  }

  /** The folders under the asker's node as a tree (ls.ts's `folders`). */
  folders(sc: Asker): Row {
    return folders(this.d, sc);
  }

  /** A folder, by its path (from the asker's node down), made (`new`: the folders of its path not there made too),
   * renamed (`rename`: `to` its new name), put in another (`move`: `to` the other's path; none, or TOP: the top -- of
   * `group`, another group, the folder's actors then sharing with it), made a group of its own (`split`) or deleted
   * (`delete`) -> what `folders` says, after, and what was done. */
  async folder(
    sc: Asker,
    actor: string,
    doing: string,
    name: string,
    to = "",
    group: string | null = null,
  ): Promise<Row> {
    if (!["new", "rename", "move", "split", "delete"].includes(doing))
      throw new FolderError("`galaxia actors folder` new, rename, move, split or delete?");
    const shownName = pathNames(name).join("/");
    const { inGroups, groups } = this.d;
    if (doing === "new") {
      const [g, where] = sc.where(name);
      inGroups.findOrMake(g, where);
      return { ...this.folders(await Asker.of(this.d, actor)), done: doing, name: shownName };
    }
    const [g, fid] = sc.folderAtScope(name);
    const across = doing === "split" || (doing === "move" && group && group !== g);
    if (across) {
      let done: Row;
      if (doing === "split") {
        const made = await groups.split(g, fid);
        done = { done: doing, name: shownName, group: made.group };
      } else {
        const target =
          (await this.d.agents.groupNames()).includes(group as string) && !TOP.includes((to || "").trim().toLowerCase())
            ? inGroups.findOrMake(group as string, to || "")
            : null;
        await groups.move(g, group as string, [], fid, target);
        done = {
          done: doing,
          name: shownName,
          group,
          to: folderPath(inGroups.of(group as string), target),
        };
      }
      return { ...this.folders(await Asker.of(this.d, actor)), ...done };
    }
    const done: Row = { done: doing, name: shownName };
    if (doing === "rename") {
      inGroups.rename(g, fid, to);
      done.to = folderName(to);
    } else if (doing === "move") {
      const [tg, where] = sc.where(to || "");
      if (tg !== g) throw new FolderError(`${to} is in ${tg}: --group ${tg} moves a folder into another group`);
      const dest = where ? inGroups.find(g, where) : null;
      inGroups.move(g, fid, dest);
      done.to = sc.shownPath(g, folderPath(inGroups.of(g), dest));
    } else inGroups.delete(g, fid);
    return { ...this.folders(await Asker.of(this.d, actor)), ...done };
  }

  /** Where a new actor the agent `actor` starts goes (module doc; the agent layer's `actors_new` asks it, as the
   * application's `place`): {group, folder: the id of the folder at the path `folder` (made if new), or the asker's
   * own a folder's coordinator agent's; null: none}. FolderError for a folder or group the asker may not name. */
  async placeNew(actor: string, folder: string | null, group: string | null): Promise<Row> {
    const sc = await Asker.of(this.d, actor);
    const [g, where] = sc.where(String(folder || ""), String(group || "") || null);
    if (!where) return { group: g, folder: null };
    return this.d.whole.run(() => ({ group: g, folder: this.d.inGroups.findOrMake(g, where) }));
  }

  /** The new actor `channel` the agent `actor` started filed in the folder `target` (`placeNew`'s), the coordinator
   * agents' scopes following, every open page told -> {saved, folder: its path as the asker names it}. */
  async fileNew(actor: string, group: string, target: number, channel: string): Promise<Row> {
    await this.d.whole.run(async () => {
      this.d.inGroups.file(group, [channel], target);
      await this.d.coordinators.follow();
    });
    this.d.ring();
    const sc = await Asker.of(this.d, actor);
    const keptOf = sc.kept(group);
    let folder = keptOf[1][channel] ?? null;
    if (folder && sc.node) folder = sc.shownPath(group, folder);
    return { saved: keptAs({ channel }, keptOf[0]) !== null, folder };
  }

  /** Where a subagent the agent `actor` starts goes (module doc; leads.ts): {group, folder (its id; null: the group's
   * top), lead?: {folder: its path} -- the asker made the lead of that folder now}. A coordinator agent's as any actor
   * it starts (`placeNew`); any other asker, the lead of a folder of its own first (leads.ts's `make`), which a lead
   * whose folder the reader deleted is again -- then as that folder's coordinator agent. The lead's folder held till
   * the subagent is filed (`fileSubagent`). FolderError: an actor on its own (no folder holds one), or a folder or
   * group the asker may not name. */
  async placeSubagent(actor: string, folder: string | null, group: string | null): Promise<Row> {
    return this.d.whole.run(async () => {
      const sc = await Asker.of(this.d, actor);
      const me = String(sc.me.channel);
      let lead: Row | null = null;
      const gone = kind(sc.node) === "folder" && sc.tree.path(sc.node) === null && this.d.leads.isLead(me);
      if (sc.node === null || gone) {
        if (sc.g.startsWith(ALONE))
          throw new FolderError(
            "you are an actor on its own, in no group: a subagent goes in a folder of your group -- ask the user " +
              "to put you in one, or start an actor without --subagent",
          );
        const filedAs = [me, ...(sc.me.started_as ? [String(sc.me.started_as)] : [])];
        const made = await this.d.leads.make(me, sc.g, filedAs, sc.me.name);
        sc.node = `folder:${made.folder}`; // (as a coordinator agent over it now: its paths from its folder down)
        sc.tree = await this.d.coordinators.tree();
        lead = { folder: made.path };
      }
      const [g, where] = sc.where(String(folder || ""), String(group || "") || null);
      const fid = where ? this.d.inGroups.findOrMake(g, where) : null;
      const held = this.d.leads.folderOf(me);
      if (held !== null) this.d.leads.hold(held);
      return { group: g, folder: fid, ...(lead ? { lead } : {}) };
    });
  }

  /** The subagent `channel` the agent `actor` started filed in the folder `target` (`placeSubagent`'s; null: its
   * group's top, nothing filed) and kept as the asker's subagent where the asker leads a folder; the asker's folder
   * held no longer -> {saved, folder: its path as the asker names it}. */
  async fileSubagent(actor: string, group: string, target: number | null, channel: string): Promise<Row> {
    try {
      this.d.leads.started(actor, channel);
      if (target !== null) return await this.fileNew(actor, group, target, channel);
      const sc = await Asker.of(this.d, actor);
      return { saved: keptAs({ channel }, sc.kept(group)[0]) !== null, folder: null };
    } finally {
      const held = this.d.leads.folderOf(actor);
      if (held !== null) this.d.leads.unhold(held);
    }
  }

  /** The answer to one `galaxia actors <op>` of the list's folders' (module doc), the platform's own. The rest are the
   * agent layer's: `galaxia actors` asks the agent service itself. */
  async answer(actor: string, op: string, body: Row): Promise<Row> {
    const text = (k: string) => textOf(body[k]);
    const given = (k: string) => text(k) || null;
    if (op === "folders") return this.folders(await Asker.of(this.d, actor));
    if (OWN.includes(op)) {
      const got = await this.d.whole.run(async () => {
        const sc = await Asker.of(this.d, actor);
        let out: Row;
        if (op === "save") out = await this.save(sc, actor, text("ref"), given("folder"), truthy(body.unfiled));
        else if (op === "unsave") out = await this.unsave(sc, actor, text("ref"));
        else if (op === "folder")
          out = await this.folder(sc, actor, text("do"), text("name"), text("to"), given("group"));
        else if (op === "move") {
          const refs = body.refs;
          out = await this.move(sc, actor, Array.isArray(refs) ? refs.map(asText) : [], text("folder"), given("group"));
        } else out = await this.alone(sc, actor, text("ref"));
        await this.d.coordinators.follow();
        return out;
      });
      this.d.ring(); // (the change over: what a page reads then is whole)
      return got;
    }
    throw new FolderError(
      `no \`galaxia actors ${op}\` here: the platform answers its list's folders' (${OWN.join(", ")}); ` +
        "the rest the agent service does",
    );
  }

  /** platform_ls (the gateway's tool), `galaxia tasks`: one place of the list (ls.ts). */
  treeText(actor: string, at = ""): Promise<string> {
    return treeText(this.d, actor, at);
  }
}
