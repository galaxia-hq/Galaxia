// THE LIST'S VIEW-MODEL: what aside#agents draws, as plain data, from the home and what the page knows of it (ListCtx)
// and from the reader's choices and what is shown (ListView) -- one tree from the list's top (step 35's untie: a folder
// holds every group's actors and apps, a group has no place in it): its folders, its actors, tasks and apps as rows,
// each row's status and words -- its group said beside it where it differs from what starts where it is -- its folds
// (closed, saved), the hidden folders. The view draws it as it is, in its order; nothing here touches the page.
import { firstLine } from "@galaxia/ui/format";
import { appItem, key, taskId } from "@galaxia/ui/home/keys";
import { askedOf } from "@galaxia/ui/envelope";
import type { TreeFolder } from "@galaxia/ui/home/list";
import { LOCAL } from "@galaxia/ui/home/executors";
import { instanceName } from "@galaxia/ui/home/instances";
import { groupSaidOf, settingOf, startsIn } from "./folder-groups";
import { appPeerOf, peerOf } from "./peer";
import { crewAt, crewNode, crewPlace, totals } from "./groups";
import { appNotices, appStatusOf, closeHow, crewShut, groupOf, isCoordinator, savedAs, statusOf } from "./status";
import {
  actorTitle,
  appShown,
  appTaskOf,
  taskItems,
  taskActors,
  taskApps,
  taskById,
  taskLead,
  taskMembers,
  taskName,
  soleActor,
  taskOf,
  taskStatus,
  taskWhat,
} from "./tasks";
import {
  actorsWithin,
  appFolder,
  boxGroups,
  closedKids,
  closedSays,
  crewFolder,
  folderOf,
  folderTally,
  hiddenFolders,
  kidFolders,
  membersOf,
  OPEN,
  shownClosed,
  treeOf,
  type Member,
} from "./tree";
import type { Actor, AppItem, Gatherer, ListCtx, Task } from "./types";
import {
  boxKey,
  closedListed,
  CREW_GROUP,
  folderKey,
  type ActorRow,
  type AppRow,
  type FoldNode,
  type FolderNode,
  type ListModel,
  type ListView,
  type Node,
  type Row,
  type TaskRow,
} from "./rows";

export * from "./rows";

const isAt = (sel: readonly [string, string] | null | undefined, g: string, c: string | null): boolean =>
  !!sel && sel[0] === g && sel[1] === c;

/** (step 34c) Where a row's agent runs, or its app instance is placed, said where it is not this Galaxia: {onInstance}
 * (the instance's name), else nothing. */
const onInstanceOf = (machine: string | null | undefined): { onInstance?: string } =>
  machine && machine !== LOCAL ? { onInstance: instanceName(machine) } : {};
/** The list, from the home and what is shown. */
export function buildList(ctx: ListCtx, view: ListView): ListModel {
  return new Builder(ctx, view).list();
}

/** (step 35) What the list says once it has waited past the platform start's minute to be made plain folders (the
 * home's `list_update`, the platform's `waits`): why it can't be yet -- the group Galaxia could not read -- where the
 * log says so, and that only moving and filing wait (agents start, work and open apps as ever). None: not waiting. */
export function waitSays(w: { state: string; why?: string; log?: string } | null | undefined): string | null {
  if (!w || w.state !== "waiting") return null;
  return (
    `Your list can't be made plain folders yet: ${w.why || "Galaxia could not read every group"}. ` +
    "Until it can, moving and filing wait; agents start, work and open apps as ever. " +
    `Galaxia tries again when it next starts${w.log ? `; its log says more: ${w.log}` : ""}.`
  );
}

class Builder {
  /** each task's row drawn once, where its first item comes */
  private tasksDrawn = new Set<number>();
  constructor(
    private ctx: ListCtx,
    private view: ListView,
  ) {}

  list(): ListModel {
    const { ctx, view } = this;
    const all = ctx.home.gatherers;
    const top = this.boxRows(null);
    const hidden = hiddenFolders(ctx).map((f) => ({ f, title: f.name }));
    return {
      home: ctx.home.home,
      merged: !!ctx.home.merged,
      empty:
        top.length || view.folderEdit || hidden.length
          ? null
          : !all.length
            ? "No actors yet. Start one with + above."
            : "Nothing here yet.",
      wait: waitSays(ctx.home.list_update),
      top,
      adding: !!view.adding && view.adding.folder === null,
      hidden,
      visible: all,
      totals: totals(ctx),
    };
  }

  isOpenFolder(id: number): boolean {
    return this.view.foldersOpen.has(folderKey(id));
  }
  private inPane(g: Gatherer, c: string): boolean {
    return this.view.open.some((sel) => isAt(sel, g.name, c));
  }
  private openIn(id: number): Member<Gatherer>[] {
    return actorsWithin(this.ctx, id).filter(({ g, a }) => this.inPane(g, a.channel));
  }
  private editingNew(parent: number | null): boolean {
    const e = this.view.folderEdit;
    return !!e && e.id === null && e.parent === parent;
  }

  /** A box's rows: a new folder's name typed, an open coordinator agent over a group or everything filed there (at the
   * box's top, above its folders, as a folder's own is), its folders (not hidden, nor closed: in its closed line), its
   * actors open, its apps, its folds. `id`: the folder; null, the list's top -- whose folders, the new one's name typed
   * first, come last, under its own rows, as they were under the group boxes' (step 35). */
  boxRows(id: number | null): Node[] {
    const { ctx } = this,
      out: Node[] = [],
      folders: Node[] = [];
    const naming: Node[] = this.editingNew(id)
      ? [{ kind: "folder-new", key: `folder:new:${id === null ? "" : id}` }]
      : [];
    if (id !== null) out.push(...naming);
    else folders.push(...naming);
    const groups = boxGroups(ctx, id);
    const open = groups.find(([name]) => name === OPEN)?.[1] ?? [];
    for (const { g, a } of open) if (isCoordinator(a)) out.push(...this.rowsOf(g, a, CREW_GROUP));
    for (const f of kidFolders(ctx, id))
      if (f.hidden !== "hidden" && !shownClosed(ctx, f)) folders.push(...this.folderRows(f));
    if (id !== null) out.push(...folders);
    let apps = false;
    for (const [name, list] of groups) {
      if (!apps && name !== OPEN) {
        out.push(...this.appRowsIn(id)); // the apps: after the open actors
        apps = true;
      }
      if (name === "Saved" || name === "Closed") out.push(this.foldRow(id, name, list));
      else for (const { g, a } of list) if (!isCoordinator(a)) out.push(...this.rowsOf(g, a, name));
    }
    if (!apps) out.push(...this.appRowsIn(id));
    if (id === null) out.push(...folders);
    return out;
  }
  /** A fold of saved or closed actors: its line, and under it, open, its actors -- its closed folders first -- or,
   * folded, those open in a pane. */
  private foldRow(id: number | null, name: "Saved" | "Closed", list: Member<Gatherer>[]): FoldNode {
    const { ctx } = this;
    const k = boxKey(id),
      shown = this.view.foldOpen[name].has(k);
    const kids = name === "Closed" ? closedKids(ctx, id) : [];
    const [listed, more] =
      shown && name === "Closed"
        ? closedListed(list, this.view.closedPages.get(k) ?? 0, ({ g, a }) => this.inPane(g, a.channel))
        : [list, 0];
    return {
      kind: "fold",
      key: `${id === null ? "" : id}/${name}`,
      name,
      foldKey: k,
      shown,
      says: name === "Closed" ? closedSays(ctx, id, list.length) : `${list.length} ${name.toLowerCase()}`,
      title:
        name === "Saved"
          ? `${shown ? "Hide" : "Show"} the saved actors that are closed`
          : `${shown ? "Hide" : "Show"} the closed ${kids.length ? "folders and actors" : "actors"}`,
      kids: shown
        ? [...kids.flatMap((f) => this.folderRows(f)), ...listed.flatMap(({ g, a }) => this.rowsOf(g, a, name))]
        : [...kids.flatMap((f) => this.openIn(f.id)), ...list.filter(({ g, a }) => this.inPane(g, a.channel))].map(
            ({ g, a }) => this.actorRow(g, a, groupOf(ctx, g, a)),
          ),
      more,
    };
  }
  /** A folder's line, and under it, open, its box -- a closed one's, all it holds -- or, folded, its actors open in a
   * pane, its coordinator agent first if it is one of them. */
  folderRows(f: TreeFolder): Node[] {
    const { ctx, view } = this;
    const open = this.isOpenFolder(f.id),
      closed = shownClosed(ctx, f),
      t = folderTally(ctx, f.id);
    const e = view.folderEdit,
      fc = view.folderClosing;
    const node: FolderNode = {
      kind: "folder",
      key: `folder:${f.id}`,
      g: startsIn(ctx, f.id),
      f,
      open,
      closed,
      tally: t,
      held: t.open + t.saved + t.closed,
      editing: !!e && e.id === f.id,
      asking: !!fc && fc.from === "list" && fc.id === f.id,
      crew: !!crewAt(ctx, `folder:${f.id}`)[1],
      kids: null,
      empty: null,
      peek: [],
      adding: !!view.adding && view.adding.folder === f.id,
      ...settingOf(ctx, `folder:${f.id}`),
    };
    const crew = closed ? null : this.crewRow(`folder:${f.id}`);
    if (open) {
      node.kids = closed ? this.closedRows(f.id) : [...(crew ? [crew] : []), ...this.boxRows(f.id)];
      if (!node.kids.length)
        node.empty = ctx.snapshot || closed ? "Empty" : "Empty · drag actors here or start one with +";
    } else
      node.peek = [
        ...(crew && crew.kind === "actor" && this.inPane(crew.g, crew.a.channel) ? [crew] : []),
        ...this.openIn(f.id).map(({ g, a }) => this.actorRow(g, a, groupOf(ctx, g, a))),
      ];
    return [node];
  }
  /** What a closed folder holds, all closed: its folders, then its actors -- its coordinator agent among them -- the
   * latest first. */
  private closedRows(id: number): Node[] {
    const { ctx } = this;
    const mine = membersOf(ctx)
      .filter(({ a }) => (crewFolder(a) !== null ? crewFolder(a) === id : folderOf(ctx, a) === id))
      .sort((x, y) => (y.a.last || 0) - (x.a.last || 0));
    return [
      ...kidFolders(ctx, id)
        .filter((f) => f.hidden !== "hidden")
        .flatMap((f) => this.folderRows(f)),
      ...mine.flatMap(({ g, a }) => this.rowsOf(g, a, groupOf(ctx, g, a))),
    ];
  }

  /** An actor's rows: its own, or its task's, once -- where the first of its items comes. A task that shows it alone
   * (step 25.3: it and its own executor, which has no panel) is its own row. */
  rowsOf(g: Gatherer, a: Actor, group: string): Row[] {
    const id = taskOf(this.ctx, a);
    return id === null || soleActor(this.ctx, g, id) ? [this.actorRow(g, a, group)] : this.taskRows(g, id, group);
  }
  private taskRows(g: Gatherer, id: number, group: string): Row[] {
    if (this.tasksDrawn.has(id)) return [];
    this.tasksDrawn.add(id);
    return [this.taskRow(g, taskById(this.ctx, id)!, group)];
  }
  /** The apps of a box, after its open actors -- every group's: each in no task its row, and each task of apps only --
   * not Galaxia's own (first party: Settings, the home's own), which is the page's, not the group's. */
  private appRowsIn(id: number | null): Row[] {
    const { ctx } = this,
      out: Row[] = [];
    for (const g of ctx.home.gatherers)
      for (const o of ctx.apps(g.name)) {
        if (o.app.first_party || appFolder(ctx, o.id) !== id) continue;
        const t = appTaskOf(ctx, o.id);
        if (t === null) out.push(this.appRow(g, o));
        else if (!taskMembers(ctx, g, t).length) out.push(...this.taskRows(g, t, OPEN));
      }
    return out;
  }
  /** The coordinator agent's row at the top of the folder `node` it is over (never a face on the folder's line; folded,
   * it folds away with the rest): none while it has none, or it is closed (crewShut: listed as a closed actor is). A lead
   * (step 26) as any. */
  crewRow(node: string): Row | null {
    const [cg, a] = crewAt(this.ctx, node);
    return cg && a && !crewShut(this.ctx, cg, a) ? this.rowsOf(cg, a, CREW_GROUP)[0] || null : null;
  }
  /** Where an actor is drawn: the folder it is over (a coordinator agent over a folder), else the one it is filed in. */
  private drawnIn(a: Actor): number | null {
    return crewFolder(a) ?? folderOf(this.ctx, a);
  }

  private naming(gname: string, c: string): boolean {
    const r = this.view.renaming;
    return !!r && r.g === gname && r.c === c;
  }
  actorRow(g: Gatherer, a: Actor, group: string): ActorRow {
    const { ctx, view } = this;
    const away = view.away && isAt(view.selected, g.name, a.channel);
    const current = !away && !view.appSelected && !view.appsOnly && isAt(view.focused, g.name, a.channel);
    const open = !current && !away && !view.appsOnly && this.inPane(g, a.channel);
    const picked = view.picks.g === g.name && view.picks.cs.has(a.channel);
    const named = (a.name && a.name.text) || "",
      asked = askedOf(a.last_user_message, a.last_user_by);
    const coordinator = isCoordinator(a);
    const t = taskOf(ctx, a),
      task = key(g.name, t === null ? a.channel : taskId(t));
    return {
      kind: "actor",
      key: `${g.name}/${a.channel}`,
      g,
      a,
      group,
      status: statusOf(ctx, a),
      current,
      open,
      picked,
      checked: picked && view.picks.cs.size >= 2,
      naming: this.naming(g.name, a.channel),
      coordinator,
      named,
      asked,
      label: {
        text:
          named ||
          (asked
            ? firstLine(asked, 200)
            : coordinator
              ? `Coordinates ${crewPlace(ctx, crewNode(g, a))}`
              : "No message yet"),
        cls: named ? "" : asked ? "unnamed" : "none",
      },
      saved: !!savedAs(ctx, g.name, a),
      close: closeHow(ctx, a),
      task,
      tab: view.tab(task),
      ...groupSaidOf(ctx, g, this.drawnIn(a), coordinator),
      ...onInstanceOf(a.session?.machine),
      ...peerOf(a),
    };
  }
  taskRow(g: Gatherer, t: Task, group: string): TaskRow {
    const { ctx, view } = this;
    const all = taskMembers(ctx, g, t.id),
      apps = taskApps(ctx, g, t.id),
      lead = taskLead(ctx, g, t.id),
      open = taskActors(ctx, g, t.id);
    const task = `${g.name}\u0000t${t.id}`,
      current = view.selectedTask === task;
    const items = taskItems(ctx, g, t.id),
      at = items.length ? (treeOf(ctx).filed[items[0]] ?? null) : null;
    return {
      kind: "task",
      key: `${g.name}/task:${t.id}`,
      g,
      t,
      group,
      status: taskStatus(ctx, g, t.id),
      name: taskName(ctx, g, t),
      current,
      open: !current && (all.some((a) => this.inPane(g, a.channel)) || apps.some((o) => view.appPanels.has(o.id))),
      what: taskWhat(ctx, g, t.id),
      first: lead ? lead.channel : apps.length ? appItem(apps[0].id) : null,
      naming: this.naming(g.name, `task:${t.id}`),
      members: all,
      apps,
      items,
      faces: open.slice(0, 3).map((a) => ({ a, status: statusOf(ctx, a), said: actorTitle(a) })),
      more: Math.max(0, open.length - 3),
      saved: all.length > 0 && all.every((a) => !!savedAs(ctx, g.name, a)),
      closable: all.some((a) => closeHow(ctx, a) === "close"),
      coordinator: all.some(isCoordinator),
      task,
      tab: view.tab(task),
      ...groupSaidOf(ctx, g, at, all.some(isCoordinator)),
    };
  }
  appRow(g: Gatherer, o: AppItem): AppRow {
    const { ctx, view } = this;
    const item = appItem(o.id),
      chosen = view.appSelected === o.id;
    const told = appStatusOf(ctx, g.name, o.id),
      t = appTaskOf(ctx, o.id),
      task = key(g.name, t === null ? item : taskId(t));
    return {
      kind: "app",
      key: `${g.name}/${item}`,
      g,
      o,
      item,
      shownAs: appShown(o),
      chosen,
      shown: !chosen && view.appPanels.has(o.id),
      told,
      last: told ? appNotices(ctx, g.name, o.id)[0] || null : null,
      naming: this.naming(g.name, item),
      task,
      tab: view.tab(task),
      ...groupSaidOf(ctx, g, appFolder(ctx, o.id)),
      ...onInstanceOf((o.inst as { machine?: string } | null | undefined)?.machine),
      ...appPeerOf(o.inst), // (step 43, I5b: another Galaxia instance of this server runs it)
    };
  }
}
