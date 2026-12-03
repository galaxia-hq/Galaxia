// What `galaxia groups` asks of the platform (application_layer/server/folders/manage.py; POST /api/groups/manage,
// galaxia/cli/groups.py): the home's groups read, and changed by name, with the rules of the list's own drags and
// switches (groups.ts): the platform's, as the list's folders are. A folder takes its parent's group or has its own; an
// actor has its folder's group or is on its own. Each change is said first, in words -- who starts and stops sharing
// context with whom -- then done, unless `dry_run`: then only said.
//
//     {op: "list"}                             every group: where it is, how many actors it has, the groups and the
//                                              actors on their own inside its folders; then those on their own at the
//                                              top
//     {op: "show", group}                      one group: where it is, its folders, its actors, what is inside it
//     {op: "folder", path, to: own|parent}     the folder `path` given a group of its own where it is (groups.ts's
//                                              `own`), or the group `path` names -- inside another's folder -- made
//                                              part of that group again (`above`)
//     {op: "actor", actor, to: alone|folder}   the actor on its own, staying in its folder (`alone`'s `here`), or back
//                                              in its folder's group (`move`)
//     {op: "merge", group, into, folder?, keep?}   the group dropped into `into`'s folder `folder` (a path in it): made
//                                              a folder there (`merge`), or, `keep`, a group inside it (`place`)
//     {op: "rename", group, title}             the group's title (the platform's: titles.ts): no one's context changes
//
// A PATH names a group by its name or title, then folders of it by name, joined by "/" (`making_ag/Work/Figures`): a
// name that is no folder there may be a group placed in that folder, whose folders the rest of the path names. An
// ACTOR is named by its id (or its first characters, four at least) or its name. -> {said: [lines], done, ...};
// FolderError (said as the error) for a name not found, or a change the rules refuse.
//
// The groups and their agents are read through AgentAPI (`home_agents`), and changed through it (groups.ts); the
// groups' titles are the platform's own (titles.ts). A change done sets the coordinator agents' scopes after it
// (coordinators.ts's `follow`), and rings every open page's list.
import { cut, linesOf, quoted, textOf } from "../../shared/text.ts";
import { sortedBy, sortedStrings } from "../../shared/order.ts";
import { truthy } from "../../shared/arguments.ts";
import type { Agents, Row } from "../agent_calls.ts";
import { FolderError } from "../errors.ts";
import type { Tasks } from "../tasks.ts";
import type { Titles } from "../titles.ts";
import type { Whole } from "../calls.ts";
import type { Coordinators } from "../coordinators.ts";
import { APP, type Groups, isAlone } from "../groups.ts";
import { folderName, type InGroups, type Place } from "../tree/group_folders.ts";
import type { GroupTree } from "../tree/storage.ts";

const GroupError = FolderError;
const OWN = "own";
const PARENT = "parent";
const ALONE = "alone";
const FOLDER = "folder";
const COORDINATOR = "coordinator";

function actorTitle(a: Row): string {
  const named = a.name;
  const text = named && typeof named === "object" ? (named as Row).text : named;
  const said = String(a.last_user_message || "").trim();
  const first = linesOf(said);
  return String(text || (first.length ? cut(first[0], 60) : "") || "");
}

function who(a: Row): string {
  const title = actorTitle(a);
  return String(a.channel).slice(0, 8) + (title ? ` "${title}"` : "");
}

function plural(n: number, one: string): string {
  return `${n} ${one}` + (n === 1 ? "" : "s");
}

export type Deps = {
  agents: Agents;
  inGroups: InGroups;
  groups: Groups;
  coordinators: Coordinators;
  tasks: Tasks;
  titles: Titles;
  whole: Whole;
  ring: () => void;
  /** an agent's own app's [app, instance] (apps/' `own_agents`), else null */
  ownAgentOf: (agent: string) => [string, string] | null;
};

/** The home as the list has it: its groups (by name), their trees, where each placed group is -- read through AgentAPI
 * -- and the groups' titles (read at each ask: a change made since shows). */
class Home {
  groups = new Map<string, Row>();
  trees: Record<string, GroupTree> = {};
  places: Record<string, Place> = {};

  private d: Deps;

  constructor(d: Deps) {
    this.d = d;
  }

  static async of(d: Deps): Promise<Home> {
    const h = new Home(d);
    const got = await d.agents.homeAgents(); // its agents as the home lists them
    for (const g of (got.gatherers ?? []) as Row[]) h.groups.set(String(g.name), g);
    h.trees = d.inGroups.stored();
    h.places = await d.groups.places(got);
    return h;
  }

  title(name: string): string {
    return isAlone(name) ? "on its own" : this.d.titles.stored()[name] || name;
  }

  /** What moving the folder `fid` of `group` takes, as the agent layer's move would (its `actors`): every item in it --
   * the coordinator agents over its folders too -- and every other item of a task one of them is in, and an app's own
   * agent with its instance. */
  async taken(group: string, fid: number | null): Promise<string[]> {
    let out = new Set(await this.d.groups.items(group, [], fid));
    const tasked = this.d.tasks.of(group).tasked ?? {};
    const own = new Map<string, string[]>();
    for (const s of await this.d.agents.sessions()) {
      const got = this.d.ownAgentOf(String(s.session_id));
      if (got !== null && s.gatherer === group) {
        if (!own.has(got[1])) own.set(got[1], []);
        (own.get(got[1]) as string[]).push(String(s.session_id));
      }
    }
    for (;;) {
      const joined = new Set([...out].filter((c) => c in tasked).map((c) => tasked[c]));
      const grown = new Set([
        ...out,
        ...Object.entries(tasked)
          .filter(([, t]) => joined.has(t))
          .map(([c]) => c),
      ]);
      for (const [inst, channels] of own) {
        if (grown.has(APP + inst)) for (const c of channels) grown.add(c);
        else if (channels.some((c) => grown.has(c))) grown.add(APP + inst);
      }
      if (grown.size === out.size && [...grown].every((x) => out.has(x))) return sortedStrings(out);
      out = grown;
    }
  }

  tree(group: string): GroupTree {
    return this.trees[group] ?? { folders: [], filed: {} };
  }

  actors(group: string): Row[] {
    return ((this.groups.get(group)?.agents ?? []) as Row[]).filter((a) => a.role !== COORDINATOR);
  }

  /** The group `ref` names, by its name or title (not an actor's on its own). */
  group(ref: string): string {
    const r = String(ref || "").trim();
    const names = [...this.groups.keys()].filter((n) => !isAlone(n));
    let found = names.filter((n) => n === r);
    if (!found.length) found = names.filter((n) => n.toLowerCase() === r.toLowerCase());
    if (!found.length) found = names.filter((n) => this.title(n).toLowerCase() === r.toLowerCase());
    if (!found.length) throw new GroupError(`no group ${quoted(r)}: \`galaxia groups\` lists them`);
    if (found.length > 1) throw new GroupError(`${quoted(r)} names several groups: ${found.join(", ")}`);
    return found[0];
  }

  /** `group`'s folder `fid` as a path from the group's title (null: the group alone). */
  folderPath(group: string, fid: number | null): string {
    const byid = new Map(this.tree(group).folders.map((f) => [f.id, f]));
    const parts: string[] = [];
    while (fid !== null && byid.has(fid)) {
      const f = byid.get(fid) as GroupTree["folders"][number];
      parts.push(f.name);
      fid = f.parent;
    }
    return [this.title(group), ...parts.reverse()].join("/");
  }

  where(group: string): string {
    const p = this.places[group];
    return p ? `in ${this.folderPath(p.in, p.folder)}` : "at the list's top";
  }

  placedIn(group: string, fid: number | null): string[] {
    return sortedBy(
      Object.entries(this.places)
        .filter(([g, p]) => p.in === group && p.folder === fid && this.groups.has(g))
        .map(([g]) => g),
      (g) => [this.title(g).toLowerCase()],
    );
  }

  /** [group, folder id or null, whether the path's last name was a group] of the path `ref` (module doc). */
  path(ref: string): [string, number | null, boolean] {
    const parts = String(ref || "")
      .split("/")
      .map((s: string) => s.trim())
      .filter((p) => p);
    if (!parts.length)
      throw new GroupError("which folder? A path: the group's name, then its folders' (`making_ag/Work`)");
    let group = this.group(parts[0]);
    let fid: number | null = null;
    let isGroup = true;
    for (const name of parts.slice(1)) {
      const kid = this.tree(group).folders.find((f) => f.parent === fid && f.name.toLowerCase() === name.toLowerCase());
      if (kid) {
        fid = kid.id;
        isGroup = false;
        continue;
      }
      const inside: string[] = this.placedIn(group, fid).filter(
        (g) => !isAlone(g) && [g.toLowerCase(), this.title(g).toLowerCase()].includes(name.toLowerCase()),
      );
      if (!inside.length) throw new GroupError(`${this.folderPath(group, fid)} has no folder or group ${quoted(name)}`);
      [group, fid, isGroup] = [inside[0], null, true];
    }
    return [group, fid, isGroup];
  }

  /** [its group, the actor] that `ref` names: its id, its first characters, or its name. */
  actor(ref: string): [string, Row] {
    const r = String(ref || "").trim();
    const every: [string, Row][] = [];
    for (const [g, x] of this.groups) for (const a of (x.agents ?? []) as Row[]) every.push([g, a]);
    let found = every.filter(([, a]) => a.channel === r);
    if (!found.length && r.length >= 4) found = every.filter(([, a]) => String(a.channel).startsWith(r));
    if (!found.length) found = every.filter(([, a]) => r && actorTitle(a).toLowerCase() === r.toLowerCase());
    if (!found.length)
      throw new GroupError(`no actor ${quoted(r)}: give its id (four characters at least) or its name`);
    if (found.length > 1)
      throw new GroupError(
        `${quoted(r)} names several actors: ` +
          found
            .slice(0, 6)
            .map(([, a]) => who(a))
            .join(", "),
      );
    return found[0];
  }
}

function membersLine(h: Home, n: number, others: number, group: string): string {
  return `${plural(n, "actor")} of it` + (others ? ` and the ${plural(others, "actor")} of ${h.title(group)}` : "");
}

function listing(h: Home): Row {
  const lines = ["Groups: each shares context within itself only."];
  const inside = (group: string, fid: number | null, depth: number): void => {
    const pad = "  ".repeat(depth);
    for (const g of h.placedIn(group, fid)) {
      if (isAlone(g))
        for (const a of h.actors(g)) lines.push(`${pad}- ${who(a)}, in ${h.folderPath(group, fid)}: on its own`);
      else {
        lines.push(
          `${pad}- ${h.title(g)} (${g}), in ${h.folderPath(group, fid)}: ` +
            `${plural(h.actors(g).length, "actor")}, a group of its own`,
        );
        tree(g, depth + 1);
      }
    }
  };
  const tree = (group: string, depth: number): void => {
    inside(group, null, depth);
    for (const f of h.tree(group).folders) inside(group, f.id, depth);
  };
  const top = [...h.groups.keys()].filter((g) => !(g in h.places));
  for (const g of sortedBy(
    top.filter((x) => !isAlone(x)),
    (x) => [h.title(x).toLowerCase()],
  )) {
    lines.push(`- ${h.title(g)}` + (h.title(g) !== g ? ` (${g})` : "") + `: ${plural(h.actors(g).length, "actor")}`);
    tree(g, 1);
  }
  const lone = top.filter(isAlone).flatMap((g) => h.actors(g));
  if (lone.length) {
    lines.push("On their own, at the list's top:");
    for (const a of lone) lines.push(`- ${who(a)}`);
  }
  return { said: lines, done: false, places: h.places };
}

function show(h: Home, ref: string): Row {
  const g = h.group(ref);
  const filed = h.tree(g).filed;
  const lines = [
    `${h.title(g)} (${g}), ${h.where(g)}: ${plural(h.actors(g).length, "actor")}, sharing context with each other only.`,
  ];
  for (const f of h.tree(g).folders) lines.push(`- folder ${h.folderPath(g, f.id)}`);
  for (const a of h.actors(g)) {
    const fid = filed[String(a.channel)];
    lines.push(`- ${who(a)} -- ${a.status || "idle"}` + (fid !== undefined ? `, in ${h.folderPath(g, fid)}` : ""));
  }
  for (const fid of [null, ...h.tree(g).folders.map((f) => f.id)])
    for (const x of h.placedIn(g, fid)) {
      const what = isAlone(x) ? "on its own" : `the group ${h.title(x)} (${plural(h.actors(x).length, "actor")})`;
      const whom = isAlone(x) ? h.actors(x).map(who).join(", ") : "";
      lines.push(`- inside ${h.folderPath(g, fid)}: ${whom ? whom + " " : ""}${what}`);
    }
  return { said: lines, done: false, group: g };
}

/** What `n` actors leaving `group` (`others` staying) are told, in words. */
function leaving(h: Home, n: number, others: number, group: string): string {
  const one = n === 1;
  return (
    (one ? "Its actor stops" : `Its ${n} actors stop`) +
    " sharing context with " +
    (others ? `the ${plural(others, "other actor")} of ${h.title(group)}` : `anyone else in ${h.title(group)}`) +
    (one ? "" : ", and share with each other only") +
    (one ? "; it rebuilds its context at its next call." : "; they rebuild their context at their next call.")
  );
}

export class Manage {
  private d: Deps;
  constructor(d: Deps) {
    this.d = d;
  }

  private async folder(h: Home, ref: string, to: string, dryRun: boolean): Promise<Row> {
    const [group, fid, isGroup] = h.path(ref);
    if (to === OWN) {
      if (isGroup) throw new GroupError(`${h.folderPath(group, null)} has its own group already`);
      const moving = (await h.taken(group, fid)).filter((c) => !c.startsWith(APP));
      const others = h.actors(group).filter((a) => !moving.includes(String(a.channel))).length;
      const said = [
        `${h.folderPath(group, fid)} becomes a group of its own where it is, named after it, with ` +
          `${h.title(group)}'s settings.`,
        moving.length
          ? leaving(h, moving.length, others, group)
          : "No actor is in it: those started there later share with each other only.",
      ];
      if (dryRun) return { said, done: false };
      const made = await this.d.groups.own(group, fid as number);
      return {
        said: [...said, `Done: ${String(made.group)} is a group of its own, in ${h.folderPath(group, fid)}.`],
        done: true,
        own: made,
      };
    }
    if (to !== PARENT) throw new GroupError("to what? own (a group of its own) or parent (its parent's group)");
    if (!isGroup) throw new GroupError(`${h.folderPath(group, fid)} has its parent's group already`);
    const p = h.places[group];
    if (!p) throw new GroupError(`${h.title(group)} is at the list's top: there is no group above it`);
    const plan = await this.d.groups.mergePlan(group, p.in, p.folder, this.d.titles.stored());
    const said = [
      `${h.title(group)} becomes a folder of ${h.title(p.in)} again, named ${String(plan.folder)}, in ` +
        `${h.folderPath(p.in, p.folder)}; the group itself goes from the list.`,
      `The ${membersLine(h, Number(plan.actors), h.actors(p.in).length, p.in)} share context with each other from ` +
        "then on; those that move rebuild their context at their next call.",
    ];
    if (dryRun) return { said, done: false };
    const merged = await this.d.groups.above(group, this.d.titles.stored());
    return {
      said: [...said, `Done: ${h.title(group)} is a folder of ${h.title(p.in)}.`],
      done: true,
      merged,
    };
  }

  private async actor(h: Home, ref: string, to: string, dryRun: boolean): Promise<Row> {
    const [group, a] = h.actor(ref);
    const whom = who(a);
    if (to === ALONE) {
      if (isAlone(group)) throw new GroupError(`${whom} is on its own already`);
      const fid = h.tree(group).filed[String(a.channel)] ?? null;
      const said = [
        `${whom} leaves ${h.title(group)} (${plural(h.actors(group).length - 1, "other")}) and works on its own, ` +
          `staying in ${h.folderPath(group, fid)}: it shares context with no other actor, and none with it. It ` +
          "rebuilds its context at its next call.",
      ];
      if (dryRun) return { said, done: false };
      const got = await this.d.groups.alone(group, String(a.channel), true);
      return { said: [...said, `Done: ${whom} is on its own.`], done: true, alone: got };
    }
    if (to !== FOLDER) throw new GroupError("to what? folder (its folder's group) or alone (on its own)");
    if (!isAlone(group)) throw new GroupError(`${whom} has its folder's group already (${h.title(group)})`);
    const p = h.places[group];
    if (!p)
      throw new GroupError(
        `${whom} is at the list's top, in no folder: drag it into a folder, or move it into a group ` +
          "(`galaxia actors move ... --group`)",
      );
    const said = [
      `${whom} joins ${h.title(p.in)} (${plural(h.actors(p.in).length, "actor")}), its folder's group: it shares ` +
        "context with them from then on, and rebuilds its context at its next call.",
    ];
    if (dryRun) return { said, done: false };
    const moved = await this.d.groups.move(group, p.in, [String(a.channel)], null, p.folder);
    return { said: [...said, `Done: ${whom} is in ${h.title(p.in)}.`], done: true, moved };
  }

  private async merge(
    h: Home,
    ref: string,
    into: string,
    at: string | null,
    keep: boolean,
    dryRun: boolean,
  ): Promise<Row> {
    const g = h.group(ref);
    const [to, fid, isGroup] = h.path(at ? `${into}/${at}` : into);
    if (isGroup && at) throw new GroupError(`${quoted(at)} is a group inside ${h.title(into)}: name a folder`);
    const where = h.folderPath(to, fid);
    if (keep) {
      const said = [
        `${h.title(g)} goes into ${where}, keeping its own group: no actor starts or stops sharing context.`,
      ];
      if (dryRun) return { said, done: false };
      const got = await this.d.groups.place(g, to, fid);
      return { said: [...said, `Done: ${h.title(g)} is inside ${where}.`], done: true, placed: got };
    }
    const plan = await this.d.groups.mergePlan(g, to, fid, this.d.titles.stored());
    const said = [
      `${h.title(g)} becomes a folder of ${h.title(to)}, named ${String(plan.folder)}, in ${where}; the group itself goes ` +
        "from the list.",
      `The ${membersLine(h, Number(plan.actors), h.actors(to).length, to)} share context with each other from then on; ` +
        "those that move rebuild their context at their next call.",
    ];
    if (dryRun) return { said, done: false };
    const merged = await this.d.groups.merge(g, to, fid, this.d.titles.stored());
    return { said: [...said, `Done: ${h.title(g)} is a folder of ${h.title(to)}.`], done: true, merged };
  }

  private rename(h: Home, ref: string, title: string, dryRun: boolean): Row {
    const g = h.group(ref);
    const named = folderName(title);
    const said = [`${h.title(g)} is called ${named} from now on; no one's context changes.`];
    if (!dryRun) this.d.titles.give(g, named);
    return { said, done: !dryRun };
  }

  /** The answer to one `galaxia groups` command (module doc). */
  async manage(body: Row): Promise<Row> {
    const op = textOf(body.op) || "list";
    const dry = truthy(body.dry_run);
    const h = await Home.of(this.d);
    if (op === "list") return listing(h);
    if (op === "show") return show(h, textOf(body.group));
    if (op === "folder") return this.folder(h, textOf(body.path), textOf(body.to), dry);
    if (op === "actor") return this.actor(h, textOf(body.actor), textOf(body.to), dry);
    if (op === "merge")
      return this.merge(
        h,
        textOf(body.group),
        textOf(body.into),
        truthy(body.folder) ? textOf(body.folder) : null,
        truthy(body.keep),
        dry,
      );
    if (op === "rename") return this.rename(h, textOf(body.group), textOf(body.title), dry);
    throw new GroupError(`no command ${quoted(op)}: one of list, show, folder, actor, merge, rename`);
  }

  /** `manage`, made whole: once something was done, the coordinator agents' scopes set after it and every open page's
   * list rung. */
  async answer(body: Row): Promise<Row> {
    const got = await this.d.whole.run(async () => {
      const out = await this.manage(body);
      if (out.done) await this.d.coordinators.follow();
      return out;
    });
    if (got.done) this.d.ring(); // (the change over: what a page reads then is whole)
    return got;
  }
}
