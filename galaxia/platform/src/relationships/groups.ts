// Changes of groups as the list makes them, its folders going with them (application_layer/server/folders/groups.py):
// the agents move through AgentAPI (`move`, `merge_groups`, `split_group`: who shares context with whom, the agent
// layer's), and the platform files them where the list has them after, in its folders (kept.ts: the platform's
// database).
//
//     plan(gatherer, to, channels, folder)      what a move would do, for the page to ask first: AgentAPI's
//                                               `move_plan` of the actors named and every one in the folder and the
//                                               folders in it -- the coordinator agents over those folders too
//     move(gatherer, to, channels, folder, into)   it done: AgentAPI's `move`; then each actor moved filed in `to`'s
//                                               folder `into` (none: its top), or in the one it was in, inside the
//                                               folder moved -- and the folder and each folder in it `to`'s now, the
//                                               groups placed in them with them (`carried`)
//     split(gatherer, folder)                   a folder dragged outside every group: made a group of its own, named
//                                               after it (AgentAPI's `split_group`), what was in it at its top, the
//                                               folder gone
//     own(gatherer, folder)                     the folder given a group of its own where it is: `split`, with its
//                                               group's settings, then the new group placed where the folder was
//     make(title, under)                        a folder made outside every group, made a group (AgentAPI's
//                                               `make_group`), in the folder of groups `under`
//     mergePlan / merge(gatherer, to, into)     the group made a folder of `to`, named after it, in `to`'s folder
//                                               `into`: AgentAPI's `merge_groups`, then the new folder made, the
//                                               group's folders under it, its actors in them as they were (the rest in
//                                               it), the coordinator agent over the group over the new folder
//     above(gatherer)                           a group placed in another's folder back in that group: `merge`d there
//     alone(gatherer, channel, here)            an actor taken out of every group (AgentAPI's `split_group` of one),
//                                               its group of one placed in its folder (`here`), else at the list's top
//     place(gatherer, to, into)                 a group -- an actor on its own's too -- put in group `to`'s folder
//                                               `into`, keeping its own group (`to` "": back at the list's top): its
//                                               `filed` record
//     places()                                  where each group placed in another is, of those listed
//
// Each is made whole (calls.ts's `made`: places.ts's `changing`), and the coordinator agents' scopes set after it
// (coordinators.ts's `follow`). A refusal of the list's (no such folder, a name taken) is a FolderError, thrown before
// anything changes; one of the agent layer's is AgentAPI's Refused, thrown as it gives it.
import { quoted } from "../shared/text.ts";
import { sortedStrings } from "../shared/order.ts";
import type { Agents, Row } from "./agent_calls.ts";
import { FolderError, PartlyDone } from "./errors.ts";
import type { CoordinatorOver } from "./titles.ts";
import { folderName, type InGroups, type Place } from "./tree/group_folders.ts";
import {
  APP,
  type Event,
  filedEvent,
  folderEvent,
  groupEvent,
  type GroupTree,
  type Kept,
  PLACED,
} from "./tree/storage.ts";
import type { OfGroups } from "./tree/folders_of_groups.ts";

export { APP, PLACED };
export const ALONE = "self:";
const COORDINATOR = "coordinator";

export function isAlone(group: unknown): boolean {
  return String(group || "").startsWith(ALONE);
}

/** The folder and every folder in it, by id. */
function under(tree: GroupTree, fid: number): number[] {
  const out: number[] = [];
  const todo = [fid];
  while (todo.length) {
    const f = todo.pop() as number;
    out.push(f);
    for (const x of tree.folders) if (x.parent === f) todo.push(x.id);
  }
  return out;
}

export class Groups {
  private agents: Agents;
  private kept: Kept;
  private inGroups: InGroups;
  private ofGroups: OfGroups;
  private over: CoordinatorOver;
  constructor(agents: Agents, kept: Kept, inGroups: InGroups, ofGroups: OfGroups, over: CoordinatorOver) {
    this.agents = agents;
    this.kept = kept;
    this.inGroups = inGroups;
    this.ofGroups = ofGroups;
    this.over = over;
  }

  /** The coordinator agents of `gatherer` over the folders `fids` (CoordinatorOver's `overs`), by their sessions' ids.
   * */
  async crews(gatherer: string, fids: Iterable<number>, rows?: Row[]): Promise<string[]> {
    const want = new Set([...fids].map((f) => `folder:${f}`));
    const overs = this.over.overs();
    const got = rows ?? (await this.agents.sessions());
    return sortedStrings(
      got
        .filter(
          (r) => r.role === COORDINATOR && r.gatherer === gatherer && want.has(overs[String(r.session_id)] as string),
        )
        .map((r) => String(r.session_id)),
    );
  }

  /** The groups of one of the actors on their own, as the home lists them (AgentAPI's `home_agents`; `home`, one read
   * already). */
  async aloneNames(home?: Row): Promise<string[]> {
    const h = home ?? (await this.agents.homeAgents());
    return sortedStrings(
      new Set(((h.gatherers ?? []) as Row[]).filter((g) => isAlone(g.name)).map((g) => String(g.name))),
    );
  }

  private async check(gatherer: string, to: string): Promise<void> {
    if (to === gatherer) throw new FolderError(`already in ${to}`);
    if (!(await this.agents.groupNames()).includes(to)) throw new FolderError(`no group ${quoted(to)}`);
  }

  /** What a move names: the actors given, and -- `folder` -- every actor and app filed in it or a folder in it, and the
   * coordinator agents over those folders. FolderError for no such folder. */
  async items(gatherer: string, channels: Iterable<string>, folder: number | null): Promise<string[]> {
    const out = new Set([...channels].map(String));
    if (folder !== null) {
      const tree = this.inGroups.of(gatherer);
      if (!tree.folders.some((f) => f.id === folder)) throw new FolderError(`${gatherer} has no folder ${folder}`);
      const inside = new Set(under(tree, folder));
      for (const [c, f] of Object.entries(tree.filed)) if (inside.has(f)) out.add(c);
      for (const c of await this.crews(gatherer, inside)) out.add(c);
    }
    return sortedStrings(out);
  }

  /** The `filed` record of the group `group` placed in group `to`'s folder `folder` ("": at the list's top). */
  private placedRecord(group: string, to: string, folder: number | null): Event {
    return filedEvent(to || "", PLACED + group, to ? folder : null);
  }

  /** The records of the groups placed in `gatherer`'s folders `where` names (null: its top), placed in `to`'s folder
   * `where` maps each to, as the folders they are in move there. */
  private carried(gatherer: string, to: string, where: Map<number | null, number | null>): Event[] {
    return Object.entries(this.inGroups.places())
      .filter(([g, p]) => p.in === gatherer && where.has(p.folder) && g !== to)
      .map(([g, p]) => this.placedRecord(g, to, where.get(p.folder) ?? null));
  }

  /** Whether `group` is `outer`, or placed in it, or in a group placed in it, ... */
  private inside(group: string, outer: string): boolean {
    const placed = this.inGroups.places();
    const seen = new Set<string>();
    while (group && !seen.has(group)) {
      if (group === outer) return true;
      seen.add(group);
      group = placed[group]?.in || "";
    }
    return false;
  }

  /** {group: {in, folder}}: each group placed in another group's folder, of those listed (`home`: the home's agents,
   * read already). */
  async places(home?: Row): Promise<Record<string, Place>> {
    const placed = this.inGroups.places();
    if (!Object.keys(placed).length) return {};
    const there = new Set(await this.agents.groupNames());
    if (Object.keys(placed).some(isAlone)) for (const g of await this.aloneNames(home)) there.add(g);
    return Object.fromEntries(Object.entries(placed).filter(([g, p]) => there.has(g) && there.has(p.in)));
  }

  /** The group `gatherer` -- an actor on its own's too -- put in group `to`'s folder `into` (null: its top), keeping
   * its own group: a group inside that folder, as the list shows it, its actors sharing with each other, no one around
   * them. `to` "" or null: back at the list's top. Nothing anyone shares changes: only its `filed` record. A group
   * placed so leaves the folder of groups it was in (of_groups.ts). -> {group, in, folder}. FolderError: no such group
   * or folder, `to` an actor on its own, or `to` inside it. */
  async place(gatherer: string, to: string | null, into: number | null = null): Promise<Row> {
    const names = await this.agents.groupNames();
    if (!names.includes(gatherer) && (!isAlone(gatherer) || !(await this.aloneNames()).includes(gatherer)))
      throw new FolderError(`no group ${quoted(gatherer)}`);
    const target = String(to || "");
    if (target) {
      if (isAlone(target) || !names.includes(target)) throw new FolderError(`no group ${quoted(target)} to put it in`);
      if (this.inside(target, gatherer)) throw new FolderError("a group can't go inside itself or a group inside it");
      if (into !== null && !this.inGroups.of(target).folders.some((f) => f.id === into))
        throw new FolderError(`${target} has no folder ${into}`);
    }
    try {
      this.kept.put(gatherer, [this.placedRecord(gatherer, target, into)]);
    } catch (err) {
      if (err instanceof FolderError)
        throw new FolderError(err.message.replace("couldn't save the change", "couldn't make the change"));
      throw err;
    }
    if (target && !isAlone(gatherer) && gatherer in this.ofGroups.stored().filed) this.ofGroups.file([gatherer], null);
    return { group: gatherer, in: target || null, folder: target ? into : null };
  }

  /** {actors, from, to, folder, before: {group: actors}, after: {group: actors}, apps} -- what `move` would do,
   * nothing done. */
  async plan(
    gatherer: string,
    to: string,
    channels: Iterable<string> = [],
    folder: number | null = null,
  ): Promise<Row> {
    await this.check(gatherer, to);
    const got = await this.agents.movePlan(await this.items(gatherer, channels, folder), to, gatherer);
    const rest = Object.fromEntries(Object.entries(got).filter(([k]) => !["actors", "from", "to"].includes(k)));
    return { actors: got.actors, from: got.from, to: got.to, folder, ...rest };
  }

  /** The move done (module doc): {actors, apps, joined, from, to}. FolderError: no such group or folder, or a folder of
   * that name in the place it would go -- nothing then changed. `dissolve`: the folder itself gone, what was in it at
   * `into` instead (`split`'s). */
  async move(
    gatherer: string,
    to: string,
    channels: Iterable<string> = [],
    folder: number | null = null,
    into: number | null = null,
    dissolve = false,
  ): Promise<Row> {
    await this.check(gatherer, to);
    const items = await this.items(gatherer, channels, folder);
    const target = this.inGroups.of(to);
    if (into !== null && !target.folders.some((f) => f.id === into))
      throw new FolderError(`${to} has no folder ${into}`);
    if (folder !== null && !dissolve) {
      const name = (this.inGroups.of(gatherer).folders.find((f) => f.id === folder) as { name: string }).name;
      if (target.folders.some((f) => f.parent === into && f.name.toLowerCase() === name.toLowerCase()))
        throw new FolderError(`${to} already has a folder named "${name}" there`);
    }
    const tree = this.inGroups.of(gatherer); // where each was: before the agent layer's records move it
    const moved = await this.agents.move(items, to, gatherer);
    await this.files(gatherer, to, moved, tree, folder, into, dissolve);
    return moved;
  }

  /** What `move` moved filed where the list has it (module doc), in one write: each actor at `into`, or where it was
   * inside the folder moved (`tree`: `gatherer`'s before the move); the folder and those in it `to`'s; the groups
   * placed in them carried along. */
  private async files(
    gatherer: string,
    to: string,
    moved: Row,
    tree: GroupTree,
    folder: number | null,
    into: number | null,
    dissolve: boolean,
  ): Promise<void> {
    const inside = folder !== null && tree.folders.some((f) => f.id === folder) ? under(tree, folder) : [];
    const gone = dissolve && folder !== null ? folder : null;
    const crews = new Set(inside.length ? await this.crews(to, inside) : []);
    const actors = ((moved.actors ?? []) as string[]).map(String);
    const apps = ((moved.apps ?? []) as string[]).map((i) => APP + i);
    const there = new Map<string, number | null>();
    for (const c of [...actors, ...apps]) {
      const f = tree.filed[c];
      // in a folder moved: still in it; a coordinator agent in none
      there.set(c, crews.has(c) ? null : f !== undefined && inside.includes(f) && f !== gone ? f : into);
    }
    const events: Event[] = actors
      .filter((c) => there.get(c) !== null)
      .map((c) => groupEvent(to, c, there.get(c) ?? null));
    for (const c of apps) events.push(filedEvent(to, c, there.get(c) ?? null)); // an app's place
    events.push(...this.carried(gatherer, to, new Map(inside.map((f) => [f, f === gone ? into : f]))));
    if (isAlone(gatherer)) events.push(this.placedRecord(gatherer, "", null)); // back in a group: placed nowhere
    const records = this.kept.records().folders;
    for (const fid of inside) {
      // the folder at `into`, those in it where they were
      const f = records.get(fid);
      if (!f) continue;
      if (fid === gone) {
        events.push(folderEvent(fid, null));
        continue;
      }
      const parent = fid === folder || f.parent === gone ? into : f.parent;
      events.push(folderEvent(fid, [to, parent, f.name, f.at, f.closed]));
    }
    try {
      this.kept.put(to, events);
    } catch (err) {
      if (err instanceof FolderError)
        throw new PartlyDone(`${err.message}: the actors moved, but not into their folders`);
      throw err;
    }
    if (gone !== null) this.over.setOver(await this.crews(to, [gone]), null); // its folder made a group: the
    //                                                                            coordinator agent over it, the group's
  }

  /** The folder `folder` of `gatherer` made a group of its own (module doc): a new group named after it -- its exact
   * name its title, where ag takes another -- and what was in it, actors and folders, at the new group's top; the
   * folder itself gone. `settings`: the new group given `gatherer`'s. -> {group, actors, apps, from}. FolderError: no
   * such folder; Refused: a group's only one of an app in it, or the move not taken. */
  async split(gatherer: string, folder: number, settings = false): Promise<Row> {
    const f = this.inGroups.of(gatherer).folders.find((x) => x.id === folder);
    if (!f) throw new FolderError(`${gatherer} has no folder ${folder}`);
    const items = await this.items(gatherer, [], folder);
    const tree = this.inGroups.of(gatherer);
    const made = await this.agents.splitGroup(gatherer, items, f.name, settings);
    await this.files(gatherer, String(made.group), made, tree, folder, null, true);
    return { group: made.group, actors: made.actors, apps: made.apps, from: gatherer };
  }

  /** A folder made outside every group -- at the list's top, or in a folder of groups `under` (of_groups.ts) -- made
   * a group of its own (the list's folder button): named after `title` (AgentAPI's `make_group`, `as_title`), and put
   * in `under`. -> {group, title}. FolderError: no name, one with "/", no such folder of groups. */
  async make(title: unknown, inFolder: number | null = null): Promise<Row> {
    const named = folderName(title);
    if (inFolder !== null && !this.ofGroups.stored().folders.some((f) => f.id === inFolder))
      throw new FolderError(`no folder of groups ${inFolder}`);
    const made = await this.agents.makeGroup(named, true);
    if (inFolder !== null) this.ofGroups.file([String(made.group)], inFolder);
    return made;
  }

  /** The name of the folder `merge` of `gatherer` into `to`, at `to`'s folder `into`, makes: the group's title, one no
   * folder beside it has. FolderError: not a merge. */
  private async merging(gatherer: string, to: string, into: number | null, titles: Record<string, string>) {
    await this.check(gatherer, to);
    if (isAlone(gatherer) || isAlone(to))
      throw new FolderError("an actor on its own can only join a group by moving into it");
    const target = this.inGroups.of(to);
    if (into !== null && !target.folders.some((f) => f.id === into))
      throw new FolderError(`${to} has no folder ${into}`);
    const base = folderName((titles[gatherer] || gatherer).replaceAll("/", "-"));
    const beside = new Set(target.folders.filter((f) => f.parent === into).map((f) => f.name.toLowerCase()));
    let name = base;
    let n = 1;
    while (beside.has(name.toLowerCase())) {
      n += 1;
      name = `${base} ${n}`;
    }
    return name;
  }

  /** What `merge` would do, nothing done, for the page to ask first: {from, to, into, folder: the name it would have,
   * actors: how many move, before: {group: actors}, apps: [{id, app, title, joins?}]}. */
  async mergePlan(gatherer: string, to: string, into: number | null, titles: Record<string, string>): Promise<Row> {
    const name = await this.merging(gatherer, to, into, titles);
    const got = await this.agents.mergePlan(gatherer, to);
    const rest = Object.fromEntries(Object.entries(got).filter(([k]) => !["from", "to"].includes(k)));
    return { from: got.from, to: got.to, into, folder: name, ...rest };
  }

  /** The group `gatherer` dropped into the group `to`: made a folder of it, named after it, in `to`'s folder `into`
   * (null: its top) -- as a folder dropped outside every group is made a group (`split`). Its agents and everything of
   * theirs move through AgentAPI (`merge_groups`); then, in one write, the new folder, the group's folders under it,
   * each actor where it was in them (else in the new folder; a coordinator agent in none), its apps the same, the
   * groups placed in it where they were, and it placed nowhere; the coordinator agent over the group itself over the
   * new folder; its place among the folders of groups dropped. -> {group: `to`, folder: the new folder's id, name,
   * actors, apps, joined, from}. FolderError: no such group or folder, the same group, an actor on its own on either
   * side -- nothing then changed. */
  async merge(gatherer: string, to: string, into: number | null, titles: Record<string, string>): Promise<Row> {
    const name = await this.merging(gatherer, to, into, titles);
    const tree = this.inGroups.of(gatherer);
    const rows = await this.agents.sessions();
    const overs = this.over.overs();
    const crews = new Set(
      rows.filter((r) => r.role === COORDINATOR && r.gatherer === gatherer).map((r) => String(r.session_id)),
    );
    const overGroup = sortedStrings([...crews].filter((c) => !overs[c]));
    const placedBefore = gatherer in this.inGroups.places();
    const merged = await this.agents.mergeGroups(gatherer, to);
    const records = this.kept.records();
    const fid = Math.max(records.top, ...records.folders.keys()) + 1;
    const mine = new Set(tree.folders.map((f) => f.id));
    const where = (item: string): number | null => {
      // in a folder of the group: still in it; else in the new one
      if (crews.has(item)) return null; // (a coordinator agent is in none: it is over one, or the group)
      const f = tree.filed[item];
      return f !== undefined && mine.has(f) ? f : fid;
    };
    const events: Event[] = [folderEvent(fid, [to, into, name, this.kept.nowIso(), null])];
    for (const c of (merged.actors ?? []) as string[]) if (where(c) !== null) events.push(groupEvent(to, c, where(c)));
    for (const f of tree.folders) {
      // its folders: under the new one, those in them where they were
      const k = records.folders.get(f.id);
      if (!k) continue;
      events.push(folderEvent(f.id, [to, k.parent === null ? fid : k.parent, k.name, k.at, k.closed]));
    }
    for (const i of (merged.apps ?? []) as string[]) events.push(filedEvent(to, APP + i, where(APP + i)));
    // groups placed in it: where they were
    events.push(
      ...this.carried(
        gatherer,
        to,
        new Map<number | null, number | null>([[null, fid], ...[...mine].map((f) => [f, f] as [number, number])]),
      ),
    );
    if (placedBefore) events.push(this.placedRecord(gatherer, "", null)); // it, placed in a group's folder: a folder
    //                                                                       there now, nowhere else
    try {
      this.kept.put(to, events);
    } catch (err) {
      if (err instanceof FolderError)
        throw new PartlyDone(`${err.message}: the group merged, but its folder was not made`);
      throw err;
    }
    this.over.setOver(overGroup, `folder:${fid}`);
    this.kept.mergedAway(gatherer);
    return {
      group: merged.group,
      folder: fid,
      name,
      actors: merged.actors,
      apps: merged.apps,
      joined: merged.joined,
      from: gatherer,
    };
  }

  /** The folder `folder` of `gatherer` given a group of its own, where it is (the list's folder menu, `galaxia groups
   * folder ... own`): `split` -- a new group named after it, its actors and folders in it, the rest of their tasks with
   * them, `gatherer`'s settings -- then that group placed where the folder was (`place`). -> split's, with {in,
   * folder}: where it is. FolderError: as `split`'s. */
  async own(gatherer: string, folder: number): Promise<Row> {
    const f = this.inGroups.of(gatherer).folders.find((x) => x.id === folder);
    const parent = f ? f.parent : null;
    const made = await this.split(gatherer, folder, true);
    await this.place(String(made.group), gatherer, parent);
    return { ...made, in: gatherer, folder: parent };
  }

  /** The group `gatherer`, placed in a folder of another group, made part of that group again (its folder's menu,
   * `galaxia groups folder ... parent`): merged into it (`merge`), a folder of it where it was. -> merge's.
   * FolderError: placed nowhere, an actor on its own (it joins by a move), or as `merge`'s. */
  async above(gatherer: string, titles: Record<string, string>): Promise<Row> {
    const p = (await this.places())[gatherer];
    if (isAlone(gatherer)) throw new FolderError("move an actor on its own into its folder's group instead");
    if (!p)
      throw new FolderError(
        `${titles[gatherer] || gatherer} isn't in another group's folder, so there is no group above it`,
      );
    return this.merge(gatherer, p.in, p.folder, titles);
  }

  /** The actor `channel` of `gatherer` taken out of every group (AgentAPI's `split_group` of one), and, in one write
   * after, the apps that went with it at its group of one's top, and that group placed -- `here`: in its folder of
   * `gatherer`, on its own there -- else at the list's top. -> {group, actors, apps, from, in, folder}. */
  async alone(gatherer: string, channel: string, here = false): Promise<Row> {
    const c = String(channel || "").trim();
    const spot = here ? (this.inGroups.of(gatherer).filed[c] ?? null) : null;
    const made = await this.agents.splitGroup(gatherer, [c], null);
    const to = String(made.group);
    try {
      this.kept.put(gatherer, [
        ...((made.apps ?? []) as string[]).map((i) => filedEvent(to, APP + i, null)),
        this.placedRecord(to, here ? gatherer : "", spot),
      ]);
    } catch (err) {
      if (err instanceof FolderError)
        throw new PartlyDone(`${err.message}: it is on its own, but not placed in its folder`);
      throw err;
    }
    return { ...made, in: here ? gatherer : null, folder: spot };
  }
}
