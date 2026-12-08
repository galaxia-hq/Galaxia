// The list's tree as one set of calls (DESIGN.md, step 15b, 2c): `tree.*`, the system tier's, for the Sidebar, Groups,
// the Launcher and the page, in place of groups.*, folders.* and tasks.*. Each names NODES as the tree has them
// ("group:<name>", "folder:<n>", "task:<n>"; none, "" or "all": the list's top) and ITEMS as tasks do (an actor's
// channel, "app:<instance id>"), and is made by the change it stands for (calls.ts's groupChange, folderChange and
// groupsFolderChange; relationships.ts's taskChange and title; marks' hide) -- so the coordinator agents' scopes follow
// and every open page's list is rung as before. Each answers what that change answered (`moved`, `merged`, `made`,
// `left`, ...) with the list's tree after it, as the home gives it -- {nodes, items, now} (nodes.ts's `listOf`) -- but a
// plan, which answers the plan alone.
//
//     tree.make {name, parent?, kind?}        a folder under `parent` -- a group, or a folder; none: a folder of
//                                             groups at the top -- or, kind "group", a new group, at the top or in
//                                             the folder of groups `parent` -> made: its node
//     tree.rename {node, name}                a folder's or task's name, a group's title ("": its own again)
//     tree.move {to, items?, group?, nodes?, plan?, keep?}
//                                             items of group `group` put under node `to`: in their group, filed there
//                                             (a task's every item: the task with them; some of them: out of it);
//                                             in another group's, moved there (`plan`: what it would move, to ask
//                                             first); in a task, joining it. Or one node: a folder within its group,
//                                             or into another group's with every actor in it (`plan` too); a folder
//                                             of groups among those; a group into a folder of groups, or into another
//                                             group's folder keeping its own context, or back at the top; a task, its
//                                             items with it. (Step 35) `keep`: items filed under `to` whatever
//                                             group it is in, each staying in its own (no plan to ask)
//     tree.task {group, items, name?}         a new task of the items, where the first of them is
//     tree.merge {node, into, plan?}          the group `node` made a folder of the group `into` is in, at `into`
//     tree.make_group {node, top?}            a folder made a group of its own, where it is (`top`: at the top)
//     tree.alone {group, item, here?}         an actor taken out of its group, on its own (`here`: in its folder)
//     tree.remove {node}                      a folder gone, what was in it moved up
//     tree.close, tree.reopen {node}          a folder's actors closed and it marked closed; open again
//     tree.hide {node, choice}                a node kept "hidden" or "shown" ("": as its activity has it)
//     tree.set_group {node, group, move?, plan?}
//                                             (step 35) a folder's or a group's GROUP SETTING: the group what starts in
//                                             it from now on gets -- a group's name, "self:" (on its own), or none
//                                             (unset: a folder's, its parent's; a group's, its own) -> set. `move`: what
//                                             is under it now in the group it gave before moved to the one it gives
//                                             now, each kept where it is filed (`plan`: what that would move, nothing
//                                             set); else what is in it stays in its group
//     tree.regroup {items, to, plan?}         (step 35) actors and app windows put in group `to` ("self:": each actor
//                                             on its own) -- the agent layer's move -- each kept where it is filed ->
//                                             regrouped; `plan`: what it would move, to ask first. Or {from_group,
//                                             to}: a whole group into `to` (the merge: it gone, its folder `to`'s)
//
// Each is the reader's own (the page's, the Sidebar's, the Launcher's, Groups': never an agent's), so what it does to
// an actor or a group's folder is marked touched as it is done (marks/touched.ts, step 26): a folder renamed or moved,
// actors moved (into another folder, group or task, or on their own) and the folder they go in -- as a new actor put
// in the folder it was started in ("+") is.
import { quoted, textOf } from "../../shared/text.ts";
import { FolderError, Mistake } from "../errors.ts";
import type { FolderCalls } from "../calls.ts";
import type { Tasks } from "../tasks.ts";
import {
  ALL,
  ALONE,
  APP_ITEM,
  GROUP_NODE,
  folderNode,
  groupNamed,
  groupNode,
  kindOf,
  markKey,
  numberOf,
  type Snapshot,
} from "./nodes.ts";
import { folderItem } from "../marks/touched.ts";

type Row = Record<string, unknown>;

export type TreeDeps = {
  folders: FolderCalls;
  /** relationships.ts's taskChange: {gatherer, do, ...} */
  taskChange: (body: Row) => Promise<Row>;
  /** relationships.ts's title: {gatherer, title} */
  title: (body: Row) => Record<string, string>;
  /** marks' hide: {gatherer, choice} */
  hide: (body: Row) => Record<string, string>;
  tasks: Tasks;
  /** the tree as galaxia.db has it now */
  nodes: () => Snapshot;
  /** the list's tree as the home gives it: {nodes, items, now} */
  tree: () => Promise<Row>;
  /** the reader touched these items of `group` (marks/touched.ts): actors' channels, folders' "folder:<n>" */
  touch?: (group: string | null, items: string[]) => void;
  /** (step 35) the home's groups, by name (the agent layer's) */
  groupNames: () => Promise<string[]>;
  /** (step 35) node `node`'s group setting kept as `group` (null: unset) */
  keepGroup: (node: string, group: string | null) => void;
  /** (step 35) the group each of `items` is in now (an actor's, the agent layer's; an app window's, its instance's);
   * one not known: none */
  groupsOf: (items: readonly string[]) => Promise<Map<string, string>>;
  /** (step 35) the actors and app windows ("app:<id>") of group `group` */
  membersOf: (group: string) => Promise<string[]>;
  /** (step 35) the home's start group, the list's top's ([start] group) */
  startGroup: () => Promise<string>;
  /** (step 35) folder `node` put under node `to`, its group setting `group` (nothing else of it changed) */
  carry: (node: string, to: string, group: string) => void;
  /** (step 35) each item put back under the node it was under, each task back where it was */
  refile: (items: ReadonlyMap<string, string>, tasks: ReadonlyMap<string, string | null>) => void;
};

/** A node named in a call: its id; null for the list's top. Mistake for what names none. */
export function nodeOf(value: unknown): string | null {
  const t = textOf(value).trim();
  if (!t || t === ALL) return null;
  if (!kindOf(t)) throw new Mistake(`no node ${quoted(t)}: "group:<name>", "folder:<n>" or "task:<n>"`);
  return t;
}

/** A node a call needs: as `nodeOf`, the top refused. */
function needed(value: unknown, what = "which node? `node`"): string {
  const n = nodeOf(value);
  if (n === null) throw new Mistake(what);
  return n;
}

function listOf(value: unknown, what: string): string[] {
  if (value === null || value === undefined) return [];
  if (!Array.isArray(value)) throw new Mistake(`${what}, a list`);
  return [...new Set(value.map((v) => textOf(v).trim()))].filter((v) => v);
}

export class TreeCalls {
  private d: TreeDeps;

  constructor(d: TreeDeps) {
    this.d = d;
  }

  /** What a change answered, with the tree after it, and `extra`. */
  private async answer(got: Row, extra: Row = {}): Promise<Row> {
    return { ...got, ...extra, ...(await this.d.tree()) };
  }

  /** The actors among `items` moved under `to` (null: none) touched, and the group's folder they went in. */
  private touchMoved(s: Snapshot, items: readonly string[], to: string | null): void {
    const into = to === null ? null : s.groupOf(to);
    const fid = to === null ? null : this.folderAt(s, to);
    const actors = items.filter((i) => !i.startsWith(APP_ITEM) && kindOf(i) === null);
    this.d.touch?.(into, [...actors, ...(into !== null && fid !== null ? [folderItem(fid)] : [])]);
  }

  /** Folder `node` in `s`: [its group (null: a folder of groups), its number]. Mistake for a node not a folder's;
   * FolderError for none there. */
  private folder(s: Snapshot, node: string): [string | null, number] {
    if (kindOf(node) !== "folder") throw new Mistake(`${quoted(node)} is not a folder`);
    if (!s.nodes.has(node)) throw new FolderError(`no folder ${quoted(node)}`);
    return [s.groupOf(node), numberOf(node) as number];
  }

  /** The folder a node in a group sits in: its number, a task's its parent's; null: the group's top. */
  private folderAt(s: Snapshot, node: string): number | null {
    const at = kindOf(node) === "task" ? (s.nodes.get(node)?.parent ?? null) : node;
    return kindOf(at) === "folder" ? numberOf(at) : null;
  }

  async make(a: Row): Promise<Row> {
    const kind = textOf(a.kind) || "folder";
    const parent = nodeOf(a.parent);
    const s = this.d.nodes();
    if (kind === "group") {
      if (parent !== null && this.folder(s, parent)[0] !== null)
        throw new Mistake("a new group goes at the top, or in a folder of groups");
      const got = await this.d.folders.groupChange({
        do: "new",
        name: a.name,
        folder: parent === null ? null : numberOf(parent),
      });
      const made = got.made as { group?: string } | undefined;
      return this.answer(got, { made: made?.group ? groupNode(made.group) : null });
    }
    if (kind !== "folder") throw new Mistake(`a node of kind ${quoted(kind)}? "folder" or "group"`);
    if (kindOf(parent) === "task") throw new Mistake("a task holds no folders");
    const group = parent === null ? null : kindOf(parent) === "group" ? groupNamed(parent) : this.folder(s, parent)[0];
    const at = parent !== null && kindOf(parent) === "folder" ? numberOf(parent) : null;
    const got =
      group === null
        ? await this.d.folders.groupsFolderChange({ do: "new", name: a.name, parent: at })
        : await this.d.folders.folderChange({ gatherer: group, do: "new", name: a.name, parent: at });
    return this.answer(got, { made: typeof got.made === "number" ? folderNode(got.made) : null });
  }

  async rename(a: Row): Promise<Row> {
    const node = needed(a.node);
    const s = this.d.nodes();
    const kind = kindOf(node);
    if (kind === "group") {
      this.d.title({ gatherer: groupNamed(node), title: textOf(a.name) });
      return this.answer({});
    }
    if (kind === "task") {
      const group = s.groupOf(node);
      if (group === null || !s.nodes.has(node)) throw new Mistake(`no task ${quoted(node)}`);
      return this.answer(
        await this.d.taskChange({ gatherer: group, do: "rename", id: numberOf(node), to: textOf(a.name) }),
      );
    }
    const [group, id] = this.folder(s, node);
    if (group === null)
      return this.answer(await this.d.folders.groupsFolderChange({ do: "rename", id, to: textOf(a.name) }));
    const got = await this.d.folders.folderChange({ gatherer: group, do: "rename", id, to: textOf(a.name) });
    this.d.touch?.(group, [folderItem(id)]);
    return this.answer(got);
  }

  async move(a: Row): Promise<Row> {
    const to = nodeOf(a.to);
    const plan = !!a.plan;
    const items = listOf(a.items, "which items? `items`");
    const nodes = listOf(a.nodes, "which nodes? `nodes`");
    if (!items.length && !nodes.length) throw new Mistake("move what? `items` or `nodes`");
    if (items.length && nodes.length) throw new Mistake("`items` or `nodes`, not both at once");
    const s = this.d.nodes();
    if (items.length) {
      const got = a.keep
        ? await this.fileItems(s, textOf(a.group).trim(), items, to, plan)
        : await this.moveItems(s, textOf(a.group).trim(), items, to, plan);
      if (!plan) this.touchMoved(s, items, to);
      return got;
    }
    if (nodes.length > 1) throw new Mistake("one node at a time");
    const node = needed(nodes[0], "which node?");
    if (a.keep && kindOf(node) === "folder" && to !== null && s.groupOf(node) !== s.groupOf(to))
      return this.carryFolder(s, node, to, plan);
    const got = await this.moveNode(s, node, to, plan);
    if (!plan && kindOf(node) === "task") this.touchMoved(s, s.itemsIn(node), to);
    else if (!plan && kindOf(node) === "folder" && s.groupOf(node) !== null)
      this.d.touch?.(s.groupOf(node), [folderItem(numberOf(node) as number)]);
    return got;
  }

  /** The task item `item` of `group` is in: its id; null for none. */
  private taskOf(group: string, item: string): number | null {
    return this.d.tasks.taskOf(group, item);
  }

  /** (step 35) `keep`: folder `node` put under node `to` of another group, all in it with it, no one's group changed --
   * the folder keeping the group it gave (its setting set to it where it had none, so what starts in it starts as
   * before). Nothing to ask. */
  private async carryFolder(s: Snapshot, node: string, to: string, plan: boolean): Promise<Row> {
    if (plan) return {};
    if (kindOf(to) === "task") throw new Mistake("a task holds items, not folders");
    if (kindOf(to) !== "group" && !s.nodes.has(to)) throw new Mistake(`no node ${quoted(to)}`);
    for (let at: string | null = to; at; at = s.nodes.get(at)?.parent ?? null)
      if (at === node) throw new Mistake("a folder goes in another folder, not in itself");
    const gave = s.nodes.get(node)?.grp ?? s.startGroup(node, await this.d.startGroup());
    await this.d.folders.made(async () => this.d.carry(node, to, gave), true);
    return this.answer({ carried: { node, to, group: gave } });
  }

  /** (step 35) `keep`: items of `group` put under node `to` whatever group it is in, each staying in its own -- the
   * list's place apart from the group (a whole task with them, one moved without the rest of its task out of it).
   * Within its own group: as moveItems files them. */
  private async fileItems(s: Snapshot, group: string, items: string[], to: string | null, plan: boolean): Promise<Row> {
    if (!group) throw new Mistake("whose items? `group`");
    if (to === null) throw new Mistake("put them where? `to`: a folder, a task or a group's top");
    if (kindOf(to) !== "group" && !s.nodes.has(to)) throw new Mistake(`no node ${quoted(to)}`);
    if (s.groupOf(to) === group) return this.moveItems(s, group, items, to, plan);
    if (plan) return {}; // no one's group changes: nothing to ask
    if (kindOf(to) === "task") throw new Mistake("a task holds one group's items: regroup them first (tree.regroup)");
    const leaving = items.filter((i) => {
      const t = this.taskOf(group, i);
      return t !== null && !this.d.tasks.members(group, t).every((m) => items.includes(m));
    });
    if (leaving.length) await this.d.taskChange({ gatherer: group, do: "out", items: leaving });
    const now = this.d.nodes();
    const where = new Map<string, string>();
    const tasks = new Map<string, string | null>();
    for (const i of items) {
      const n = now.items.get(i)?.node;
      if (n && kindOf(n) === "task") tasks.set(n, to);
      else where.set(i, to);
    }
    await this.d.folders.made(async () => this.d.refile(where, tasks), false);
    return this.answer({ filed: { group, items, to } });
  }

  private async moveItems(s: Snapshot, group: string, items: string[], to: string | null, plan: boolean): Promise<Row> {
    if (!group) throw new Mistake("whose items? `group`");
    if (items.some((i) => kindOf(i) === "group")) throw new Mistake("a group is a node: move it as one of `nodes`");
    if (to === null) throw new Mistake("an item stays in a group: tree.alone takes an actor out of every group");
    if (kindOf(to) !== "group" && !s.nodes.has(to)) throw new Mistake(`no node ${quoted(to)}`);
    const into = s.groupOf(to) as string;
    const folder = this.folderAt(s, to);
    const lead = kindOf(to) === "task" ? (s.itemsIn(to)[0] ?? null) : null;
    if (into !== group) {
      if (plan) return this.d.folders.groupChange({ gatherer: group, to: into, do: "plan", channels: items });
      const moved = await this.d.folders.groupChange({
        gatherer: group,
        to: into,
        do: "move",
        channels: items,
        into: folder,
      });
      if (lead === null) return this.answer(moved);
      return this.answer({ ...moved, ...(await this.d.taskChange({ gatherer: into, do: "add", to: lead, items })) });
    }
    if (plan) return {}; // within its group: nothing to ask
    if (lead !== null) return this.answer(await this.d.taskChange({ gatherer: group, do: "add", to: lead, items }));
    // a task all of whose items move goes with them; an item moved without the rest of its task leaves it
    const leaving = items.filter((i) => {
      const t = this.taskOf(group, i);
      return t !== null && !this.d.tasks.members(group, t).every((m) => items.includes(m));
    });
    if (leaving.length) await this.d.taskChange({ gatherer: group, do: "out", items: leaving });
    return this.answer(await this.d.folders.folderChange({ gatherer: group, do: "file", channels: items, folder }));
  }

  private async moveNode(s: Snapshot, node: string, to: string | null, plan: boolean): Promise<Row> {
    const kind = kindOf(node);
    if (to !== null && kindOf(to) !== "group" && !s.nodes.has(to)) throw new Mistake(`no node ${quoted(to)}`);
    if (kind === "task") {
      const group = s.groupOf(node);
      if (group === null || !s.nodes.has(node)) throw new Mistake(`no task ${quoted(node)}`);
      return this.moveItems(s, group, s.itemsIn(node), to, plan);
    }
    if (to !== null && kindOf(to) === "task") throw new Mistake("a task holds items, not folders or groups");
    if (kind === "folder") {
      const [group, id] = this.folder(s, node);
      const into = to === null ? null : s.groupOf(to);
      const parent = to !== null && kindOf(to) === "folder" ? numberOf(to) : null;
      if (group === null) {
        if (to !== null && (into !== null || kindOf(to) !== "folder"))
          throw new Mistake("a folder of groups goes at the top, or in another folder of groups");
        if (plan) return {};
        return this.answer(await this.d.folders.groupsFolderChange({ do: "move", id, parent }));
      }
      if (into === null)
        throw new Mistake("a group's folder stays in a group: tree.make_group makes it a group of its own");
      if (into === group) {
        if (plan) return {};
        return this.answer(await this.d.folders.folderChange({ gatherer: group, do: "move", id, parent }));
      }
      if (plan) return this.d.folders.groupChange({ gatherer: group, to: into, do: "plan", folder: id });
      return this.answer(
        await this.d.folders.groupChange({ gatherer: group, to: into, do: "move", folder: id, into: parent }),
      );
    }
    if (kind !== "group") throw new Mistake(`no node ${quoted(node)}`);
    const name = groupNamed(node) as string;
    if (plan) return {};
    if (to === null) {
      const parent = s.nodes.get(node)?.parent ?? null;
      if (parent === null) return this.answer({});
      if (s.groupOf(parent) === null)
        return this.answer(await this.d.folders.groupsFolderChange({ do: "file", gatherers: [name], folder: null }));
      return this.answer(await this.d.folders.groupChange({ gatherer: name, do: "place", to: "", into: null }));
    }
    const into = s.groupOf(to);
    if (into === null)
      return this.answer(
        await this.d.folders.groupsFolderChange({ do: "file", gatherers: [name], folder: this.folder(s, to)[1] }),
      );
    if (into === name) throw new Mistake("a group goes in another group's folder, not in its own");
    const at = kindOf(to) === "folder" ? numberOf(to) : null;
    return this.answer(await this.d.folders.groupChange({ gatherer: name, do: "place", to: into, into: at }));
  }

  async task(a: Row): Promise<Row> {
    const group = textOf(a.group).trim();
    const items = listOf(a.items, "which items? `items`");
    if (items.length < 2) throw new Mistake("a task is two items or more: `items`");
    return this.answer(
      await this.d.taskChange({
        gatherer: group,
        do: "add",
        to: items[0],
        items: items.slice(1),
        name: a.name ?? null,
      }),
    );
  }

  async merge(a: Row): Promise<Row> {
    const node = needed(a.node);
    const name = groupNamed(node);
    if (name === null) throw new Mistake('merge which group? `node`, "group:<name>"');
    const into = needed(a.into, "into which group? `into`");
    const s = this.d.nodes();
    if (kindOf(into) !== "group" && !s.nodes.has(into)) throw new Mistake(`no node ${quoted(into)}`);
    const to = s.groupOf(into);
    if (to === null) throw new Mistake("a group merges into another group, or a folder of one");
    if (to === name) throw new Mistake("a group merges into another group, not into itself");
    if (kindOf(into) === "task") throw new Mistake("a task holds items, not groups");
    const body = { gatherer: name, to, into: kindOf(into) === "folder" ? numberOf(into) : null };
    if (a.plan) return this.d.folders.groupChange({ ...body, do: "merge_plan" });
    return this.answer(await this.d.folders.groupChange({ ...body, do: "merge" }));
  }

  async makeGroup(a: Row): Promise<Row> {
    const s = this.d.nodes();
    const [group, id] = this.folder(s, needed(a.node));
    if (group === null) throw new Mistake("a folder of groups holds groups already: a group's folder becomes one");
    return this.answer(await this.d.folders.groupChange({ gatherer: group, do: a.top ? "split" : "own", folder: id }));
  }

  async alone(a: Row): Promise<Row> {
    const group = textOf(a.group).trim();
    const item = textOf(a.item).trim();
    if (!item) throw new Mistake("which actor? `item`");
    const got = await this.d.folders.groupChange({ gatherer: group, do: "alone", channel: item, here: !!a.here });
    this.d.touch?.(group, [item]);
    return this.answer(got);
  }

  async remove(a: Row): Promise<Row> {
    const [group, id] = this.folder(this.d.nodes(), needed(a.node));
    return this.answer(
      group === null
        ? await this.d.folders.groupsFolderChange({ do: "delete", id })
        : await this.d.folders.folderChange({ gatherer: group, do: "delete", id }),
    );
  }

  /** A group's folder closed or open again (`doing`). */
  async shut(a: Row, doing: "close" | "reopen"): Promise<Row> {
    const [group, id] = this.folder(this.d.nodes(), needed(a.node));
    if (group === null) throw new Mistake(`tree.${doing}: a group's folder (a folder of groups holds no actors)`);
    return this.answer(await this.d.folders.folderChange({ gatherer: group, do: doing, id }));
  }

  async hide(a: Row): Promise<Row> {
    const t = textOf(a.node).trim();
    const node = t === ALL ? ALL : needed(a.node);
    this.d.hide({ gatherer: node === ALL ? ALL : markKey(this.d.nodes(), node), choice: textOf(a.choice) });
    return this.answer({});
  }

  /** (step 35) {node, group}: the group setting of folder or group `node` -- a group's name, ALONE, or none (null or
   * "": unset) -- kept, every open page's list rung -> {set: {node, group}} and the tree. A group's own name is its
   * setting unset. Mistake for a node that is neither, or an actor on its own's; FolderError for no such folder or
   * group. Nothing is moved: what starts there from now on gets it. */
  async setGroup(a: Row): Promise<Row> {
    const node = needed(a.node);
    const kind = kindOf(node);
    if (kind !== "folder" && kind !== "group")
      throw new Mistake(`${quoted(node)} has no group setting: a folder or a group has one`);
    const own = groupNamed(node);
    if (own !== null && own.startsWith(ALONE)) throw new Mistake("an actor on its own has no group setting");
    const given = a.group === null || a.group === undefined ? "" : textOf(a.group).trim();
    const group: string | null = given === "" || given === own ? null : given;
    if (group !== null && group !== ALONE && group.startsWith(ALONE))
      throw new Mistake(`${quoted(group)}: a group's name, or "${ALONE}" for on its own`);
    if (a.move) {
      // what is under it now in the group it gives now, to go to the one it gives once set
      const s = this.d.nodes();
      const top = await this.d.startGroup();
      const was = s.startGroup(node, top);
      const after = group ?? (own !== null ? own : s.startGroup(s.nodes.get(node)?.parent ?? null, top));
      const inside = await this.under(s, node);
      const groups = await this.d.groupsOf(inside);
      const moving =
        after === was
          ? []
          : inside.filter((i) => groups.get(i) === was && !(after === ALONE && i.startsWith(APP_ITEM)));
      if (a.plan) return moving.length ? this.regroupItems(moving, after, true) : { plans: [] };
      const got = await this.setting(node, kind, own, group);
      if (moving.length) await this.regroupItems(moving, after, false);
      return this.answer({ ...got, moved: moving });
    }
    return this.answer(await this.setting(node, kind, own, group));
  }

  /** The items under node `node`, at any depth: in it, in its folders, in their tasks; a group's, those at its top too
   * (no row). */
  private async under(s: Snapshot, node: string): Promise<string[]> {
    const nodes = new Set([node]);
    for (let grew = true; grew;) {
      grew = false;
      for (const n of s.nodes.values())
        if (n.parent && nodes.has(n.parent) && !nodes.has(n.id) && n.kind !== "group") {
          nodes.add(n.id);
          grew = true;
        }
    }
    const out = [...s.items.values()].filter((i) => nodes.has(i.node)).map((i) => i.item);
    if (kindOf(node) === "group") {
      // a group's own folder: its items with no row too (at its top)
      const name = groupNamed(node) as string;
      return [...new Set([...out, ...(await this.d.membersOf(name)).filter((i) => !s.items.has(i))])];
    }
    return out;
  }

  /** The setting kept (setGroup's checks of the names first), every open page's list rung -> {set}. */
  private async setting(node: string, kind: string, own: string | null, group: string | null): Promise<Row> {
    return this.d.folders.made(async () => {
      const names = await this.d.groupNames();
      if (kind === "folder" && !this.d.nodes().nodes.has(node)) throw new FolderError(`no folder ${quoted(node)}`);
      if (own !== null && !names.includes(own)) throw new FolderError(`no group ${quoted(own)}`);
      if (group !== null && group !== ALONE && !names.includes(group))
        throw new FolderError(`no group ${quoted(group)}`);
      this.d.keepGroup(node, group);
      return { set: { node, group } };
    }, false);
  }

  /** (step 35) {items, to, plan?}: actors (channels) and app windows ("app:<id>") put in group `to` -- the agent
   * layer's move from the group each is in, each kept where it is filed (a task moving whole: where it was) -- or, `to`
   * "self:", each actor on its own, where it is. `plan`: what it would do, for the page to ask first -> {plans: [each
   * group's: {from, actors, ...}]}. Else -> {regrouped: {to, actors, apps}} and the tree. Mistake: no items, an item
   * no group holds, an app to be on its own. */
  async regroup(a: Row): Promise<Row> {
    const to = textOf(a.to).trim();
    const from = a.from_group === undefined || a.from_group === null ? "" : textOf(a.from_group).trim();
    if (from) {
      if (a.items !== undefined && a.items !== null)
        throw new Mistake("regroup `items` or a whole group (`from_group`), not both");
      if (!to) throw new Mistake("into which group? `to`");
      return this.mergeGroup(from, to, !!a.plan);
    }
    const items = listOf(a.items, "which items? `items`");
    if (!items.length) throw new Mistake("regroup what? `items`, or a whole group: `from_group`");
    if (!to) throw new Mistake("into which group? `to`");
    return this.regroupItems(items, to, !!a.plan);
  }

  /** (step 35) {from_group, to}: every actor and app window of group `from` put in `to` -- the agent layer's merge (its
   * actors' history kept in the log as it was): `from` then gone from the list, its folder a folder of `to` named after
   * it with everything in it -- where `from` is placed in a folder of `to`, there; else at `to`'s top. `plan`: what it
   * would do, to ask first -> {merge: {from, to, into, folder, actors, before, apps}}. Else -> {merged} and the tree.
   * Mistake: on its own on either side, the same group. */
  private async mergeGroup(from: string, to: string, plan: boolean): Promise<Row> {
    if (from.startsWith(ALONE) || to.startsWith(ALONE))
      throw new Mistake("an actor on its own is no group to merge: regroup it by its channel (`items`)");
    if (from === to) throw new Mistake("a group merges into another group, not into itself");
    const s = this.d.nodes();
    const at = s.nodes.get(groupNode(from))?.parent ?? null;
    const into = at !== null && kindOf(at) === "folder" && s.groupOf(at) === to ? numberOf(at) : null;
    const body = { gatherer: from, to, into };
    if (plan) return { merge: await this.d.folders.groupChange({ ...body, do: "merge_plan" }) };
    return this.answer(await this.d.folders.groupChange({ ...body, do: "merge" }));
  }

  private async regroupItems(items: readonly string[], to: string, plan: boolean): Promise<Row> {
    if (to.startsWith(ALONE) && to !== ALONE) throw new Mistake(`${quoted(to)}: a group's name, or "${ALONE}"`);
    if (to === ALONE && items.some((i) => i.startsWith(APP_ITEM)))
      throw new Mistake("an app window is not on its own: name a group for it");
    const groups = await this.d.groupsOf(items);
    const unknown = items.filter((i) => !groups.has(i));
    if (unknown.length) throw new Mistake(`in no group: ${unknown.map((u) => quoted(u)).join(", ")}`);
    const from = new Map<string, string[]>();
    for (const i of items) {
      const g = groups.get(i) as string;
      if (g === to) continue; // in it already
      from.set(g, [...(from.get(g) ?? []), i]);
    }
    const sources = [...from.entries()].sort(([x], [y]) => (x < y ? -1 : x > y ? 1 : 0));
    if (plan) {
      const plans: Row[] = [];
      for (const [g, its] of sources)
        plans.push(
          to === ALONE
            ? { from: g, to: ALONE, actors: its }
            : { from: g, ...(await this.d.folders.groupChange({ gatherer: g, to, do: "plan", channels: its })) },
        );
      return { plans };
    }
    const s = this.d.nodes();
    const where = new Map<string, string>();
    const tasks = new Map<string, string | null>();
    for (const i of items) {
      const n = s.items.get(i)?.node ?? groupNode(groups.get(i) as string); // (no row: at its group's top, kept there)
      if (n.startsWith(GROUP_NODE + ALONE)) continue;
      where.set(i, n);
      if (kindOf(n) === "task") tasks.set(n, s.nodes.get(n)?.parent ?? null);
    }
    const actors: string[] = [];
    const apps: string[] = [];
    for (const [g, its] of sources) {
      if (to === ALONE) {
        for (const c of its) await this.d.folders.groupChange({ gatherer: g, do: "alone", channel: c, here: true });
      } else await this.d.folders.groupChange({ gatherer: g, to, do: "move", channels: its });
      for (const i of its) (i.startsWith(APP_ITEM) ? apps : actors).push(i);
    }
    if (to !== ALONE && (actors.length || apps.length))
      await this.d.folders.made(async () => this.d.refile(where, tasks), false);
    this.d.touch?.(to === ALONE ? null : to, actors);
    return this.answer({ regrouped: { to, actors, apps } });
  }

  /** The calls, by name, as the gate is given them. */
  calls(): Record<string, (a: Row) => Promise<Row>> {
    return {
      "tree.make": (a) => this.make(a),
      "tree.rename": (a) => this.rename(a),
      "tree.move": (a) => this.move(a),
      "tree.task": (a) => this.task(a),
      "tree.merge": (a) => this.merge(a),
      "tree.make_group": (a) => this.makeGroup(a),
      "tree.alone": (a) => this.alone(a),
      "tree.remove": (a) => this.remove(a),
      "tree.close": (a) => this.shut(a, "close"),
      "tree.reopen": (a) => this.shut(a, "reopen"),
      "tree.hide": (a) => this.hide(a),
      "tree.set_group": (a) => this.setGroup(a),
      "tree.regroup": (a) => this.regroup(a),
    };
  }
}
