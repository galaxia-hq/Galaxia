// (Step 35) The list's reads of a folder's group (@galaxia/ui/home/folder-groups): the group its top is -- the home's
// start group -- and a node's own group setting, said by its folder's name.
import { ALONE, guestsOf, topGroup } from "@galaxia/ui/home/folder-groups";
import { titleOf } from "./groups";
import type { Actor, Gatherer, ListCtx } from "./types";

/** The group the list's top is: the home's start group, where it is a group (else none: on its own). */
export function startOf(ctx: ListCtx, all: Gatherer[]): Gatherer | null {
  const name = topGroup(ctx.home as Parameters<typeof topGroup>[0]);
  return name === ALONE ? null : all.find((g) => g.name === name && !g.alone) || null;
}

/** A node's own group setting, said by its name: the group's title, or "on its own"; none, unset. */
export function settingOf(ctx: ListCtx, node: string): { setting?: string } {
  const set = (ctx.home.nodes ?? []).find((n) => n.id === node) as { group?: string } | undefined;
  if (!set?.group) return {};
  if (set.group === ALONE) return { setting: "on its own" };
  const g = ctx.home.gatherers.find((x) => x.name === set.group);
  return { setting: g ? titleOf(ctx, g) : set.group };
}

/** The actors of other groups filed in folder `id` of `g` (its guests), each with its own group: the card's tree lists
 * them where the list draws them. */
export function guestActors(ctx: ListCtx, g: Gatherer, id: number | null): [Gatherer, Actor][] {
  const out: [Gatherer, Actor][] = [];
  for (const x of guestsOf(ctx.home as Parameters<typeof guestsOf>[0]).of.get(g.name) ?? []) {
    if (x.folder !== id || x.item.startsWith("app:")) continue;
    const own = ctx.home.gatherers.find((y) => y.name === x.own);
    const a = own?.agents.find((y) => y.channel === x.item);
    if (own && a && a.status !== "closed") out.push([own, a]);
  }
  return out;
}
