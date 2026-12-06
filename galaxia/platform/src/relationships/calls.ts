// The Sidebar's organize calls of the list's folders and groups (application_layer/server/folders/calls.py: the system
// tier's groups.*, folders.*, places.ts), and the routes that hand their bodies here (/api/folders,
// /api/gatherer-folders): answered by the platform, in the shapes they always had. Each change is made whole
// (`changing`), the coordinator agents' scopes set after it (coordinators.ts's `follow`), and every open page's list
// rung (`ring`).
//
//     groupChange(body)          {gatherer, to, do, ...}: groups.ts's changes (module doc there)
//     folderChange(body)         {gatherer, do, ...}: a group's folders (in_groups.ts)
//     groupsFolderChange(body)   {do, ...}: the folders of groups (of_groups.ts)
//
// A Mistake (a ValueError's) is the caller's mistake; a FolderError the list's refusal, as AgentAPI's Refused is the
// agent layer's.
import { truthy, whole } from "../shared/arguments.ts";
import { asText, textOf } from "../shared/text.ts";
import type { Marks } from "../interfaces/relationships.ts";
import type { Agents, Row } from "./agent_calls.ts";
import { Mistake, PartlyDone } from "./errors.ts";
import type { Lock } from "./lock.ts";
import type { Tasks } from "./tasks.ts";
import type { CoordinatorOver, Titles } from "./titles.ts";
import type { Coordinators } from "./coordinators.ts";
import type { Groups } from "./groups.ts";
import type { InGroups } from "./tree/group_folders.ts";
import { PLACED } from "./tree/storage.ts";
import type { OfGroups } from "./tree/folders_of_groups.ts";

export type Ring = () => void;

/** One change of the folders at a time, counted as it begins and as it ends (`changes`): a home read whose count moved
 * overlapped one (folders/__init__.py's `changing`). */
export class Whole {
  count = 0;
  readonly lock: Lock;
  constructor(lock: Lock) {
    this.lock = lock;
  }

  run<T>(fn: () => Promise<T> | T): Promise<T> {
    return this.lock.run(async () => {
      this.count += 1;
      try {
        return await fn();
      } finally {
        this.count += 1;
      }
    });
  }
}

/** A folder's id as the page gives it: a number where it is one (else left as given: refused as no folder). */
function asId(value: unknown): unknown {
  try {
    return whole(value);
  } catch {
    return asText(value);
  }
}

function optional(value: unknown): unknown {
  return value === null || value === undefined || value === "" ? null : asId(value);
}

export type Deps = {
  agents: Agents;
  groups: Groups;
  inGroups: InGroups;
  ofGroups: OfGroups;
  coordinators: Coordinators;
  titles: Titles;
  tasks: Tasks;
  over: CoordinatorOver;
  marks: Marks;
  whole: Whole;
  ring: Ring;
  /** (step 26) the agents leading their subagents' folder (leads.ts): a folder closed closes one as any actor */
  leads?: () => ReadonlySet<string>;
  /** an agent its folder's close closed: the commands its executor runs for it stopped (agents/closed_commands.ts) */
  closed?: (agent: string) => Promise<unknown>;
};

export class FolderCalls {
  private d: Deps;
  constructor(d: Deps) {
    this.d = d;
  }

  /** A change of the folders made whole (`Whole`), the coordinator agents' scopes set as the tree has them after it
   * (coordinators.ts's `follow`), still inside it -- then, once it is over, every open page's list rung. Also after
   * one the list could not finish (PartlyDone); never after a refusal, which changed nothing. */
  async made<T>(fn: () => Promise<T>, follow = true): Promise<T> {
    let made = false;
    try {
      const got = await this.d.whole.run(async () => {
        let ok = false;
        try {
          const value = await fn();
          ok = true;
          return value;
        } catch (err) {
          ok = err instanceof PartlyDone;
          throw err;
        } finally {
          made = ok;
          if (ok && follow) await this.d.coordinators.follow();
        }
      });
      return got;
    } finally {
      if (made) this.d.ring();
    }
  }

  /** Whether a change of `group`'s own folders can change a scope: a coordinator agent is over one of them (a
   * folder's scope its actors, its label its path). Over the group, a folder of groups or everything, a scope is groups
   * whole, whatever their folders hold -- the scopes left as they are, and the call as quick as it was. */
  private scopedInside(group: string): boolean {
    const overs = new Set(Object.values(this.d.over.overs()));
    return this.d.inGroups.of(group).folders.some((f) => overs.has(`folder:${f.id}`));
  }

  /** {gatherer, to, do, channels?, folder?, into?}: actors, or a folder with every actor in it, moved from one group to
   * another (groups.ts) -> plan: what it would do, for the page to ask first; move: it done -> {moved, folders, tasks}.
   * split {gatherer, folder}: the folder made a group of its own -> {split, ...}. alone {gatherer, channel}: the actor
   * taken out of every group, on its own -> {alone, ...}. new {name, folder?}: a folder made outside every group, made
   * a group (in that folder of groups) -> {made, titles, gatherer_folders}. merge_plan / merge {gatherer, to, into?}:
   * the group `gatherer` made a folder of `to` (in its folder `into`) -> what it would do; {merged, ...}. place
   * {gatherer, to, into?}: the group (an actor on its own's too) put in `to`'s folder `into`, keeping its own group
   * (`to` "": at the list's top) -> {placed, places, gatherer_folders}. own {gatherer, folder}: the folder given a
   * group of its own where it is -> {own, ...}. above {gatherer}: a group placed in another's folder merged into that
   * group -> {merged, ...}. alone's `here`: the actor stays in its folder, on its own there. */
  async groupChange(body: Row): Promise<Row> {
    const g = textOf(body.gatherer);
    const to = textOf(body.to);
    const doing = textOf(body.do);
    const channels = truthy(body.channels) ? body.channels : [];
    if (!Array.isArray(channels)) throw new Mistake("which actors? `channels`, a list");
    const given = channels.map(asText);
    const folder = body.folder === null || body.folder === undefined || body.folder === "" ? null : whole(body.folder);
    const into = body.into === null || body.into === undefined || body.into === "" ? null : whole(body.into);
    const names = this.d.titles.stored();
    const { groups } = this.d;
    if (doing === "plan") return groups.plan(g, to, given, folder);
    if (doing === "merge_plan") return groups.mergePlan(g, to, into, names);
    if (!["new", "merge", "alone", "place", "own", "above", "split", "move"].includes(doing))
      throw new Mistake("do what? plan, move, split, alone, new, merge_plan, merge, place, own or above");
    if ((doing === "own" || doing === "split") && folder === null) throw new Mistake("which folder?");
    return this.made(async () => {
      if (doing === "new") {
        const made = await groups.make(textOf(body.name), folder);
        return { made, titles: this.d.titles.stored(), gatherer_folders: this.d.ofGroups.stored() };
      }
      if (doing === "merge") {
        const merged = await groups.merge(g, to, into, names);
        return { merged, folders: this.d.inGroups.stored(), tasks: this.d.tasks.stored() };
      }
      if (doing === "alone") {
        const alone = await groups.alone(g, textOf(body.channel), !!body.here);
        return {
          alone,
          folders: this.d.inGroups.stored(),
          tasks: this.d.tasks.stored(),
          places: await groups.places(),
        };
      }
      if (doing === "place") {
        const placed = await groups.place(g, to, into);
        return { placed, places: await groups.places(), gatherer_folders: this.d.ofGroups.stored() };
      }
      if (doing === "own") {
        const made = await groups.own(g, folder as number);
        return {
          own: made,
          folders: this.d.inGroups.stored(),
          tasks: this.d.tasks.stored(),
          titles: this.d.titles.stored(),
          places: await groups.places(),
        };
      }
      if (doing === "above") {
        const merged = await groups.above(g, names);
        return {
          merged,
          folders: this.d.inGroups.stored(),
          tasks: this.d.tasks.stored(),
          places: await groups.places(),
        };
      }
      if (doing === "split") {
        const split = await groups.split(g, folder as number);
        return {
          split,
          folders: this.d.inGroups.stored(),
          tasks: this.d.tasks.stored(),
          titles: this.d.titles.stored(),
        };
      }
      const moved = await groups.move(g, to, given, folder, into);
      return { moved, folders: this.d.inGroups.stored(), tasks: this.d.tasks.stored() };
    });
  }

  /** {gatherer, do, ...}: the gatherer's folders changed (in_groups.ts) -> {folders: every gatherer's, made?}.
   *
   * new {name, parent?} (made: its id), rename {id, to}, move {id, parent?} (a folder put in another; none: at the
   * top), delete {id} (what was in it moved up), file {channels, folder?} (actors put in a folder; none: at the top),
   * close {id} (every actor in it closed, its bookmark off, its terminals ended, then it marked closed, with the
   * folders in it: `left`, the actors in it left open, and `saved`, every one saved after), reopen {id}. */
  async folderChange(body: Row): Promise<Row> {
    const g = textOf(body.gatherer);
    const doing = textOf(body.do);
    const parent = optional(body.parent);
    if (!["new", "rename", "move", "delete", "close", "reopen", "file"].includes(doing))
      throw new Mistake("do what? One of new, rename, move, delete, file, close, reopen");
    if (doing === "file" && !Array.isArray(body.channels)) throw new Mistake("which actors? `channels`, a list");
    let made: number | null = null;
    let closing: Row = {};
    const channels = Array.isArray(body.channels) ? body.channels : [];
    const placing = channels.some((c) => String(c).startsWith(PLACED)); // (a group moved: groups')
    const { inGroups } = this.d;
    await this.made(
      async () => {
        if (doing === "new") made = inGroups.make(g, textOf(body.name), parent);
        else if (doing === "rename") inGroups.rename(g, asId(body.id), textOf(body.to));
        else if (doing === "move") inGroups.move(g, asId(body.id), parent);
        else if (doing === "delete") inGroups.delete(g, asId(body.id));
        else if (doing === "close") {
          // its actors as they are now: the home read afresh
          const left = await inGroups.close(
            g,
            asId(body.id),
            this.d.agents.calls,
            await this.d.agents.homeAgents(),
            this.d.marks,
            this.d.over.overs(),
            this.d.leads?.() ?? new Set(),
            this.d.closed ?? null,
          );
          closing = { left, saved: this.d.marks.saved() };
        } else if (doing === "reopen") inGroups.reopen(g, asId(body.id));
        else inGroups.file(g, channels.map(asText), optional(body.folder));
      },
      placing || this.scopedInside(g),
    );
    return { folders: inGroups.stored(), ...(made !== null ? { made } : {}), ...closing };
  }

  /** {do, ...}: the folders gatherers are kept in changed (of_groups.ts) -> {gatherer_folders: all, made?}.
   *
   * new {name, parent?} (made: its id), rename {id, to}, move {id, parent?} (a folder put in another; none: at the
   * top), delete {id} (what was in it moved up), file {gatherers, folder?} (gatherers put in a folder; none: at the
   * top), each out of another group's folder it was placed in. */
  async groupsFolderChange(body: Row): Promise<Row> {
    const doing = textOf(body.do);
    const parent = optional(body.parent);
    if (!["new", "rename", "move", "delete", "file"].includes(doing))
      throw new Mistake("do what? One of new, rename, move, delete, file");
    const names = body.gatherers;
    if (doing === "file" && !Array.isArray(names)) throw new Mistake("which gatherers? `gatherers`, a list");
    let made: number | null = null;
    const { ofGroups, groups } = this.d;
    await this.made(async () => {
      if (doing === "new") made = ofGroups.make(textOf(body.name), parent);
      else if (doing === "rename") ofGroups.rename(asId(body.id), textOf(body.to));
      else if (doing === "move") ofGroups.move(asId(body.id), parent);
      else if (doing === "delete") ofGroups.delete(asId(body.id));
      else {
        const list = (names as unknown[]).map(asText);
        ofGroups.file(list, optional(body.folder));
        for (const name of list) if (name in (await groups.places())) await groups.place(name, null); // out of a group's folder too
      }
    });
    return { gatherer_folders: ofGroups.stored(), ...(made !== null ? { made } : {}) };
  }
}
