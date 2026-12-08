// (Step 35) The list's reads of a folder's group (@galaxia/ui/home/folder-groups): the group the list's top starts things
// in -- the home's start group -- the group a folder's "+" starts in, a node's own group setting, said by its folder's
// name, and a row's group, said beside it where it differs from what starts where it is.
import { ALONE, saysGroup, startGroupOf, topGroup, type StartHome } from "@galaxia/ui/home/folder-groups";
import { nodeOf } from "@galaxia/ui/home/list";
import { titleOf } from "./groups";
import type { Gatherer, ListCtx } from "./types";

const homeOf = (ctx: ListCtx) => ctx.home as StartHome;
/** A real group (not one on its own) by its name. */
const realNamed = (ctx: ListCtx, name: string): Gatherer | null =>
  ctx.home.gatherers.find((g) => g.name === name && !g.alone) || null;

/** The group the list's top starts things in: the home's start group, where it is a group (else none: on its own). */
export function startOf(ctx: ListCtx): Gatherer | null {
  const name = topGroup(homeOf(ctx));
  return name === ALONE ? null : realNamed(ctx, name);
}

/** The group the latest active of the home's groups: what one on its own runs under, with nothing selected. */
const latestGroup = (ctx: ListCtx): Gatherer | null =>
  [...ctx.home.gatherers.filter((g) => !g.alone)].sort((x, y) => (y.last || 0) - (x.last || 0))[0] || null;

/** The group a "+" in folder `id` (null: the list's top) starts in to begin with -- its folder's (startGroupOf) -- or,
 * on its own there or that group not made yet, the one what starts runs under (the latest active); null: no group. */
export function startsIn(ctx: ListCtx, id: number | null): Gatherer | null {
  const name = startGroupOf(homeOf(ctx), nodeOf(id));
  return (name !== ALONE && realNamed(ctx, name)) || latestGroup(ctx);
}

/** A node's own group setting, said by its name: the group's title, or "on its own"; none, unset -- or where it says
 * nothing the folder's own name doesn't (a group's box made a folder: "making_ag", its group making_ag). */
export function settingOf(ctx: ListCtx, node: string): { setting?: string } {
  const set = (ctx.home.nodes ?? []).find((n) => n.id === node) as { group?: string; name?: string } | undefined;
  if (!set?.group) return {};
  if (set.group === ALONE) return { setting: "on its own" };
  const g = ctx.home.gatherers.find((x) => x.name === set.group);
  const said = g ? titleOf(g) : set.group;
  const same = (x: string) => x.trim().toLowerCase() === (set.name || "").trim().toLowerCase();
  return same(said) || same(set.group) ? {} : { setting: said };
}

/** A row's group said beside it -- its title -- where it differs from what starts in folder `at` (null: the top), where
 * it is drawn; none where it is the same, and none for a coordinator agent (it says what it coordinates). */
export function groupSaidOf(ctx: ListCtx, g: Gatherer, at: number | null, coordinator = false): { groupSaid?: string } {
  if (coordinator || !saysGroup(homeOf(ctx), g.name, nodeOf(at))) return {};
  return { groupSaid: titleOf(g) };
}
