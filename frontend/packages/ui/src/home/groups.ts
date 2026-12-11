// GROUPS (gatherers) as the list has them: who shares context with whom -- apart from the list's tree (step 35's untie:
// a group has no place in the list, each of its actors and apps is where it is filed). Each by the reader's title for
// it (the home's `title`); an actor on its own (a group of one); the coordinator agents over the list's nodes and over
// groups; and what each group's actors do, counted.
import { folderById, hiddenAt, appFolder, appsNotified, folderOf } from "./tree";
import { appStatusOf, countState, groupOf, isCoordinator, noStates, type States } from "./status";
import type { Actor, ActorOf, Ctx, Group } from "./types";

/** The reader's title for a group (the home's `title`), shown in place of its own name; an actor on its own's. */
export const titleOf = (g: Group): string => (g.alone ? "On its own" : g.title || g.name);
export const gathererNamed = <G extends Group>(ctx: Ctx<G>, name: string): G | null =>
  ctx.home.gatherers.find((x) => x.name === name) || null;

// AN ACTOR ON ITS OWN: a group of one (groups.py's `alone`, `self:<channel>`), listed as any actor, where it is filed.
export const isAloneName = (name: string | null | undefined): boolean => String(name || "").startsWith("self:");
export const aloneActor = <G extends Group>(g: G): ActorOf<G> | undefined =>
  (g.agents as ActorOf<G>[]).find((x) => !isCoordinator(x));

// A COORDINATOR AGENT is over a NODE (coordinators.py): "all" (everything), "folder:<id>" (a folder) or "group:<name>"
// (a group: its actors wherever they are filed) -- its `over`, else its group's. One over a folder is drawn at that
// folder's top; one over a group or everything is an actor like others, listed where it is filed (first among the open
// ones there: tree.ts's boxGroups).
export const crewNode = (g: Group, a: Actor): string => a.over || `group:${g.name}`;
/** The coordinator agent over a group itself (none: the group has none). */
export const groupCrew = <G extends Group>(g: G): ActorOf<G> | null =>
  (g.agents as ActorOf<G>[]).find((a) => isCoordinator(a) && crewNode(g, a) === `group:${g.name}`) || null;
/** [its group, the coordinator agent over `node`], or [null, null]: looked for in `g` first, then every group. A lead
 * among them (step 26, `lead`). */
export function crewAt<G extends Group>(ctx: Ctx<G>, node: string, g: G | null = null): [G, ActorOf<G>] | [null, null] {
  const gs = [g, ...ctx.home.gatherers.filter((x) => x !== g)].filter((x): x is G => !!x);
  for (const x of gs) {
    const a = (x.agents as ActorOf<G>[]).find((y) => isCoordinator(y) && crewNode(x, y) === node);
    if (a) return [x, a];
  }
  return [null, null];
}
/** A node as the list names it: "everything", a folder's name, a group's title. */
export function crewPlace(ctx: Ctx, node: string): string {
  if (node === "all") return "the list root";
  const [kind, id] = [node.slice(0, node.indexOf(":")), node.slice(node.indexOf(":") + 1)];
  if (kind === "group") {
    const x = gathererNamed(ctx, id);
    return x ? titleOf(x) : id;
  }
  const f = kind === "folder" ? folderById(ctx, +id) : null;
  return f ? f.name : "a folder";
}

/** A group's line: how many of its actors do what, as the top bar counts them (status.ts's `countState`); how many of
 * its apps have a notification unseen; how many actors it has. */
export interface Counts extends States {
  of: number;
}
export function gathererCounts(ctx: Ctx, g: Group): Counts {
  const t = { ...noStates(), of: g.agents.length, notified: appsNotified(ctx, g) };
  for (const a of g.agents) countState(t, groupOf(ctx, g, a), a);
  return t;
}

/** In the page's top bar: every actor not in a hidden folder, counted by what it does -- a coordinator agent counted
 * too, but not idle -- and the apps with a notification unseen, not in a hidden folder. */
export type Totals = States;
export function totals(ctx: Ctx): Totals {
  const t = noStates();
  for (const g of ctx.home.gatherers) {
    for (const a of g.agents) if (!hiddenAt(ctx, folderOf(ctx, a))) countState(t, groupOf(ctx, g, a), a);
    t.notified += Object.keys(g.apps || {}).filter(
      (id) => appStatusOf(ctx, g.name, id) && !hiddenAt(ctx, appFolder(ctx, id)),
    ).length;
  }
  return t;
}
