// THE RAIL'S VIEW-MODEL (the list folded to a rail of tiles), from the same derivations and view as the list's (model.ts):
// one tree from the list's top (step 35), the coordinator agents over its folders at their tops: its saved and closed
// lines first, then its folders (open in place, or folded to their names and counts), its actors, its apps. Only what
// the reader checks at the rail's foot (RailView's `show`): unchecked, only the folders with an actor not closed in them
// (a busy folder open unless the reader folded it there), and no saved or closed lines. Drilled into a folder (RailView's
// `at`): only the tree from there. The view draws it as it is (Rail.tsx); nothing here touches the page.
import { firstLine, plural } from "@galaxia/ui/format";
import { appItem, key } from "@galaxia/ui/home/keys";
import { askedOf } from "@galaxia/ui/envelope";
import type { TreeFolder } from "@galaxia/ui/home/list";
import { startsIn } from "./folder-groups";
import { crewAt } from "./groups";
import { boxKey, closedListed, folderKey, type ListView } from "./rows";
import { appStatusOf, closeHow, crewShut, groupOf, isCoordinator, savedAs, statusOf } from "./status";
import {
  appTaskOf,
  taskActors,
  taskApps,
  taskById,
  taskItems,
  taskLead,
  taskMembers,
  taskName,
  soleActor,
  taskOf,
  taskStatus,
} from "./tasks";
import {
  actorsWithin,
  appFolder,
  boxGroups,
  closedKids,
  closedSays,
  crewFolder,
  folderById,
  folderOf,
  folderTally,
  kidFolders,
  membersOf,
  parentOf,
  shownClosed,
  type Member,
  type Tally,
} from "./tree";
import type { Actor, AppItem, Gatherer, ListCtx, Task } from "./types";
import type { BoxView, RActor, RApp, RailModel, RailView, RFolder, RHere, RNode, RTask, RTile } from "./rail-rows";

export * from "./rail-rows";

const isAt = (sel: readonly [string, string] | null | undefined, g: string, c: string): boolean =>
  !!sel && sel[0] === g && sel[1] === c;

/** The rail, from the home, the list's view, and the rail's own. */
export function buildRail(ctx: ListCtx, view: ListView, rv: RailView): RailModel {
  return new RailBuilder(ctx, view, rv).rail();
}

class RailBuilder {
  /** each task's tile drawn once, where its first item comes */
  private tasksDrawn = new Set<number>();
  private busy = { busy: new Set<number>(), kept: new Set<number>() };
  constructor(
    private ctx: ListCtx,
    private view: ListView,
    private rv: RailView,
  ) {}

  rail(): RailModel {
    const { ctx, rv } = this;
    this.busy = this.busyFolders();
    const forget = [...rv.busyFolded].filter((k) => !this.busy.busy.has(Number(k)));
    // drilled in: there, or, it gone (or hidden), the list's top
    const here = rv.at ? folderById(ctx, rv.at.f) : null;
    const nodes: RNode[] = [];
    if (here && here.hidden !== "hidden") nodes.push(this.here(here));
    else nodes.push(...this.box(null, this.viewOf()));
    const any = ctx.home.gatherers.some((g) => g.agents.length) || nodes.length > 0;
    if (!nodes.length) nodes.push({ kind: "none", key: "none", text: any ? "Nothing open here" : "No actors yet" });
    return { nodes, foot: any, forget, show: rv.show };
  }

  // -- what is busy: an actor not closed, saved or not
  private railBusy(g: Gatherer, a: Actor): boolean {
    return !["Saved", "Closed"].includes(groupOf(this.ctx, g, a));
  }
  /** The ids of the folders with an actor active in them, at any depth (`busy`); and of those with one in them or one
   * open in a pane (`kept`: the folder of a closed one shown stays in view). */
  private busyFolders(): { busy: Set<number>; kept: Set<number> } {
    const { ctx } = this,
      busy = new Set<number>(),
      kept = new Set<number>();
    const up = (a: Actor, ids: Set<number>) => {
      for (let f = folderById(ctx, folderOf(ctx, a)); f && !ids.has(f.id); f = folderById(ctx, f.parent)) ids.add(f.id);
    };
    for (const { g, a } of membersOf(ctx)) {
      if (isCoordinator(a)) continue;
      if (this.railBusy(g, a)) {
        up(a, busy);
        up(a, kept);
      } else if (this.inPane(g, a)) up(a, kept);
    }
    return { busy, kept };
  }
  private viewOf(): BoxView {
    const { rv } = this;
    return {
      ...this.busy,
      only: !rv.show.folders && !rv.dragging,
      saved: rv.show.saved,
      closed: rv.show.closed,
    };
  }
  isOpenFolder(id: number): boolean {
    return this.view.foldersOpen.has(folderKey(id));
  }
  /** A busy folder is open unless the reader folded it in the rail; any other as the list has it. */
  private railOpen(f: TreeFolder, busy: ReadonlySet<number>): boolean {
    return busy.has(f.id) ? !this.rv.busyFolded.has(folderKey(f.id)) : this.isOpenFolder(f.id);
  }
  private inPane(g: Gatherer, a: Actor): boolean {
    return this.view.open.some((sel) => isAt(sel, g.name, a.channel));
  }
  private openIn(id: number): Member<Gatherer>[] {
    return actorsWithin(this.ctx, id).filter(({ g, a }) => this.inPane(g, a));
  }

  /** A box (`id` null: the list's top): its saved and closed lines first, then an open coordinator agent over a group or
   * everything filed there, its folders, its actors open, its apps -- at the list's top its folders last, as the list
   * has them (step 35). */
  private box(id: number | null, v: BoxView): RNode[] {
    const { ctx, view } = this;
    const lines: RNode[] = [],
      crews: RNode[] = [],
      folders: RNode[] = [],
      open: RNode[] = [];
    for (const f of kidFolders(ctx, id)) {
      if (f.hidden === "hidden" || shownClosed(ctx, f)) continue; // hidden: out of it; closed: in its closed line
      if (v.only && !v.kept.has(f.id)) continue; // all in it closed, none in a pane: left out
      const isOpen = this.railOpen(f, v.busy);
      folders.push(this.folder(f, isOpen, v.busy.has(f.id), false, isOpen ? this.folderBox(f, v) : []));
      if (!isOpen) for (const { g, a } of this.openIn(f.id)) folders.push(this.actor(g, a)); // folded: those in a pane
    }
    for (const [name, items] of boxGroups(ctx, id)) {
      if (name === "Saved" || name === "Closed") {
        const k = boxKey(id),
          unfolded = view.foldOpen[name].has(k),
          what = name.toLowerCase() as "saved" | "closed";
        const kids = name === "Closed" ? closedKids(ctx, id) : [];
        const peek = () =>
          [...kids.flatMap((f) => this.openIn(f.id)), ...items.filter(({ g, a }) => this.inPane(g, a))].map(
            ({ g, a }) => this.actor(g, a),
          );
        if (!v[what]) {
          lines.push(...peek()); // its line not shown: those open in a pane, in view
          continue;
        }
        lines.push({
          kind: "fold",
          key: `fold:${id === null ? "" : id}/${name}`,
          name,
          foldKey: k,
          shown: unfolded,
          says: name === "Closed" ? closedSays(ctx, id, items.length) : `${items.length} ${what}`,
          title: `${unfolded ? "Hide" : "Show"} the ${what} ${kids.length ? "folders and actors" : "actors"}`,
        });
        if (unfolded) {
          const [listed, more] =
            name === "Closed"
              ? closedListed(items, view.closedPages.get(k) ?? 0, ({ g, a }) => this.inPane(g, a))
              : [items, 0];
          lines.push(...kids.flatMap((f) => this.closed(f)), ...listed.flatMap(({ g, a }) => this.rowsOf(g, a)));
          if (more) lines.push({ kind: "more", key: `more:${id === null ? "" : id}/${name}`, foldKey: k, more });
        } else lines.push(...peek());
        continue;
      }
      for (const { g, a } of items) (isCoordinator(a) ? crews : open).push(...this.rowsOf(g, a));
    }
    // an open coordinator agent over a group or everything filed here: at the box's top, above its folders; at the list's
    // top, its rows above its folders
    return id === null
      ? [...lines, ...crews, ...open, ...this.appsIn(id), ...folders]
      : [...lines, ...crews, ...folders, ...open, ...this.appsIn(id)];
  }
  /** What an open folder shows: its coordinator agent first (a lead too, step 26), then its box. */
  private folderBox(f: TreeFolder, v: BoxView): RNode[] {
    const crew = this.crewOf(f.id);
    return [...(crew ? this.rowsOf(crew[0], crew[1]) : []), ...this.box(f.id, v)];
  }
  /** The coordinator agent over folder `id`, open (closed: listed as a closed actor is). */
  private crewOf(id: number): [Gatherer, Actor] | null {
    const [cg, crew] = crewAt(this.ctx, `folder:${id}`);
    return cg && crew && !crewShut(this.ctx, cg, crew) ? [cg, crew] : null;
  }
  private folder(f: TreeFolder, open: boolean, busy: boolean, closed: boolean, kids: RNode[]): RFolder {
    return {
      kind: "folder",
      key: `f:${f.id}`,
      card: key("", `folder:${f.id}`),
      g: startsIn(this.ctx, f.id),
      f,
      open,
      closed,
      busy,
      tally: folderTally(this.ctx, f.id),
      kids,
    };
  }
  /** A closed folder in the closed line: its name, greyed; open, all it holds -- its folders, then its actors, the latest
   * first -- folded, those of its actors open in a pane. */
  private closed(f: TreeFolder): RNode[] {
    const { ctx } = this;
    if (!this.isOpenFolder(f.id))
      return [this.folder(f, false, false, true, []), ...this.openIn(f.id).map(({ g, a }) => this.actor(g, a))];
    const mine = membersOf(ctx)
      .filter(({ a }) => (crewFolder(a) !== null ? crewFolder(a) === f.id : folderOf(ctx, a) === f.id))
      .sort((x, y) => (y.a.last || 0) - (x.a.last || 0));
    const kids = [
      ...kidFolders(ctx, f.id)
        .filter((k) => k.hidden !== "hidden")
        .flatMap((k) => this.closed(k)),
      ...mine.map(({ g, a }) => this.actor(g, a)),
    ];
    return [this.folder(f, true, false, true, kids)];
  }

  /** The rail drilled into a folder: the path over it, its name, then what is in it. */
  private here(f: TreeFolder): RHere {
    const { ctx } = this;
    const v = this.viewOf(),
      up = parentOf(ctx, f);
    const open = this.railOpen(f, v.busy);
    // the folders above it: a step each, a click showing only it
    const steps: { name: string; at: { f: number } }[] = [];
    const seen = new Set<number>();
    for (let k = folderById(ctx, up); k && !seen.has(k.id); k = folderById(ctx, parentOf(ctx, k))) {
      seen.add(k.id);
      steps.unshift({ name: k.name, at: { f: k.id } });
    }
    const kids: RNode[] = [];
    let counts: Tally | null = null;
    // its coordinator agent first -- folded, only if it is open in a pane, as the rest
    const crew = this.crewOf(f.id);
    const top = crew && (open || this.inPane(crew[0], crew[1])) ? crew : null;
    if (top) kids.push(...this.rowsOf(top[0], top[1]));
    if (open) {
      const box = this.box(f.id, v);
      kids.push(...(box.length ? box : [{ kind: "none" as const, key: "none", text: "Nothing open here" }]));
    } else {
      const t = folderTally(ctx, f.id);
      counts = countsAny(t) ? t : null;
      kids.push(...this.openIn(f.id).map(({ g, a }) => this.actor(g, a)));
    }
    return {
      kind: "here",
      key: `here:${f.id}`,
      g: startsIn(ctx, f.id),
      f,
      up: `Up: ${up === null ? "the list's top" : folderById(ctx, up)!.name}`,
      upAt: up === null ? null : { f: up },
      steps,
      name: f.name,
      open,
      busy: v.busy.has(f.id),
      counts,
      kids,
    };
  }

  // -- tiles
  /** An actor's tile, or its task's -- once, where the first of its items comes. A task that shows it alone (step
   * 25.3: it and its own executor, which has no panel) is its own tile. */
  private rowsOf(g: Gatherer, a: Actor): RTile[] {
    const id = taskOf(this.ctx, a);
    return id === null || soleActor(this.ctx, g, id) ? [this.actor(g, a)] : this.taskOnce(g, id);
  }
  private taskOnce(g: Gatherer, id: number): RTile[] {
    if (this.tasksDrawn.has(id)) return [];
    this.tasksDrawn.add(id);
    return [this.task(g, taskById(this.ctx, id)!)];
  }
  /** The apps of a box, after its actors -- every group's: each in no task its own tile, and each task of apps only --
   * not Galaxia's own (first party: Settings: the page's, model.ts's appRowsIn). */
  private appsIn(id: number | null): RTile[] {
    const { ctx } = this,
      out: RTile[] = [];
    for (const g of ctx.home.gatherers)
      for (const o of ctx.apps(g.name)) {
        if (o.app.first_party || appFolder(ctx, o.id) !== id) continue;
        const t = appTaskOf(ctx, o.id);
        if (t === null) out.push(this.app(g, o));
        else if (!taskMembers(ctx, g, t).length) out.push(...this.taskOnce(g, t));
      }
    return out;
  }
  actor(g: Gatherer, a: Actor): RActor {
    const { ctx, view } = this;
    const current = !view.appSelected && isAt(view.focused, g.name, a.channel); // an app selected: it is, not the actor
    const picked = view.picks.g === g.name && view.picks.cs.has(a.channel);
    return {
      kind: "actor",
      key: `a:${g.name}/${a.channel}`,
      card: key(g.name, a.channel),
      g,
      a,
      status: statusOf(ctx, a),
      current,
      open: !current && this.inPane(g, a),
      picked,
      checked: picked && view.picks.cs.size >= 2,
      name: railName(a),
      saved: !!savedAs(ctx, g.name, a),
      close: closeHow(ctx, a),
      coordinator: isCoordinator(a),
    };
  }
  private task(g: Gatherer, t: Task): RTask {
    const { ctx, view } = this;
    const all = taskMembers(ctx, g, t.id),
      apps = taskApps(ctx, g, t.id),
      lead = taskLead(ctx, g, t.id),
      open = taskActors(ctx, g, t.id);
    const who = lead || open[0] || all[0] || null;
    const status = taskStatus(ctx, g, t.id),
      current = view.selectedTask === `${g.name}\u0000t${t.id}`;
    return {
      kind: "task",
      key: `t:${g.name}/${t.id}`,
      coordinator: all.some(isCoordinator),
      card: key(g.name, `task:${t.id}`),
      g,
      t,
      name: taskName(ctx, g, t),
      status,
      face: who,
      faceApp: who ? null : apps[0] || null,
      n: all.length + apps.length,
      dot: !!lead || status[0] === "notified",
      apps: all.length ? apps : [],
      current,
      open: !current && (all.some((a) => this.inPane(g, a)) || apps.some((o) => view.appPanels.has(o.id))),
      what: [all.length ? plural(all.length, "actor") : null, apps.length ? plural(apps.length, "app") : null]
        .filter(Boolean)
        .join(", "),
      first: lead ? lead.channel : apps.length ? appItem(apps[0].id) : null,
      items: taskItems(ctx, g, t.id),
      members: all.length,
      saved: all.length > 0 && all.every((a) => !!savedAs(ctx, g.name, a)),
      closable: all.some((a) => closeHow(ctx, a) === "close"),
    };
  }
  private app(g: Gatherer, o: AppItem): RApp {
    const { ctx, view } = this;
    const chosen = view.appSelected === o.id;
    return {
      kind: "app",
      key: `o:${g.name}/${o.id}`,
      card: key(g.name, appItem(o.id)),
      g,
      o,
      item: appItem(o.id),
      chosen,
      shown: !chosen && view.appPanels.has(o.id),
      told: appStatusOf(ctx, g.name, o.id),
    };
  }
}

/** Whether a folded folder has a count the rail draws: any but idle (the rail marks no idle actor). */
const countsAny = (c: Tally): boolean =>
  !!(c.asking || c.error || c.notified || c.running || c.background || c.finished);

/** What the rail writes under an actor's avatar, and its card at its top: its name, else what it was last asked (a
 * message from another actor, as the list says it), else that it has had none. */
export function railName(a: Actor): RActor["name"] {
  if (a.name && a.name.text) return { text: a.name.text, cls: "" };
  const asked = askedOf(a.last_user_message, a.last_user_by);
  if (asked) return { text: firstLine(asked, 160), cls: "unnamed" };
  return { text: isCoordinator(a) ? "Coordinator agent" : "No message yet", cls: "none" };
}
