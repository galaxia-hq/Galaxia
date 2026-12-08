// WHAT A MERGE SAYS before it is made (Manage groups' "Merge into…" asks it, ask.ts): the group removed, its actors and
// apps joining the other and sharing context with its actors from their next call -- how many of them are working now
// -- the apps that go with them, or close for the other group's own, and where its folder goes in the list; worked out
// from the home and the server's plan (tree.regroup's `from_group`, with `plan`).
import * as H from "./home";
import type { Actor, Ctx, Gatherer } from "./types";

/** What the words read: the list's derivations' context, and an app's name by its manifest -- and what it does with a
 * group's instance when the group is merged into another (its manifest's `folded`, {from} and {to} in it; "" none). */
export interface Words {
  ctx: Ctx;
  label(app: string): string;
  folded?(app: string): string;
}
/** An app a move takes (the server's plan): its instance, app and title; `joins`, the other group's own it closes for. */
export interface PlanApp {
  id: string;
  app: string;
  title?: string;
  joins?: string;
}
const WORKING = new Set(["Running", "Waiting for you", "Background"]); // groupOf's: working now
export const mvCount = (n: number, one: string, many = one + "s"): string => `${n} ${n === 1 ? one : many}`;
const title = (w: Words, g: Gatherer) => H.titleOf(w.ctx, g);

/** The apps a move takes, said: "The app Browser goes with it." -- and one that closes for the group `to`'s own of its
 * app (`joins`): "Its Paper news closes because the lab group has its own. It will use that one." */
export function appsLine(w: Words, apps: PlanApp[] | null | undefined, many: boolean, to: Gatherer | null = null) {
  if (!apps || !apps.length) return null;
  const named = (x: PlanApp) => w.label(x.app) + (x.title && x.title !== w.label(x.app) ? ` (${x.title})` : "");
  const going = apps.filter((x) => !x.joins),
    joining = apps.filter((x) => x.joins);
  const list = going.map(named),
    out: string[] = [];
  if (list.length)
    out.push(
      `The ${list.length === 1 ? "app" : "apps"} ${list.length === 1 ? list[0] : `${list.slice(0, -1).join(", ")} and ${list[list.length - 1]}`} ` +
        `${list.length === 1 ? "goes" : "go"} with ${many ? "them" : "it"}.`,
    );
  for (const x of joining)
    out.push(
      `${many ? "Their" : "Its"} ${named(x)} closes because the ${to ? title(w, to) : "other"} group has its own. ` +
        `${many ? "They" : "It"} will use that one.`,
    );
  return out.join(" ");
}
/** How many of `actors` (of group `from`) rebuild their context at their next call, working now. */
export function rebuildLine(ctx: Ctx, from: Gatherer, actors: Actor[]): string {
  const working = actors.filter((a) => WORKING.has(H.groupOf(ctx, from, a))).length,
    one = actors.length === 1;
  if (!working) return `${one ? "It rebuilds its" : "Each rebuilds its"} context when it next runs.`;
  if (one) return "It is working now and will rebuild its context at its next call.";
  return (
    `${mvCount(working, "of them is", "of them are")} working now and will rebuild ${working === 1 ? "its" : "their"} context at the next call.` +
    (working < actors.length ? " The others rebuild when they next run." : "")
  );
}
/** The actors that move (by their channels), by name, when more than one. */
export function moveNames(from: Gatherer, channels: string[]): { shown: string[]; more: number } | null {
  const moving = from.agents.filter((a) => channels.includes(a.channel));
  if (moving.length < 2) return null;
  const shown = moving.slice(0, 6);
  return { shown: shown.map(H.actorTitle), more: moving.length - shown.length };
}
/** The server's plan of a merge (tree.regroup's `from_group` with `plan`: groups.ts's mergePlan): the folder it makes in
 * `to`, named after the group, in `to`'s folder `into` (null: its top), and the apps that go. */
export interface MergePlan {
  folder: string;
  into: number | null;
  apps: PlanApp[];
}
/** What "Merge into…" says of group `from` merged into `to` (`plan`): `from` removed, its actors and apps joining `to`,
 * sharing context with its actors from their next call, who of them rebuilds now; the apps; where its folder goes in
 * the list; its coordinator agent; its history kept. */
export function mergeIntoLines(w: Words, from: Gatherer, to: Gatherer, plan: MergePlan): string[] {
  const actors = from.agents.filter((a) => !H.isCoordinator(a)),
    n = actors.length,
    others = to.agents.filter((a) => !H.isCoordinator(a)).length;
  const apps = plan.apps.length;
  const joining = [...(n ? [mvCount(n, "actor")] : []), ...(apps ? [mvCount(apps, "app")] : [])].join(" and ");
  const inside = plan.into === null ? null : H.folderById(w.ctx, to.name, plan.into);
  const one = n + apps === 1;
  const lines = [
    `${title(w, from)} will be removed.` +
      (joining
        ? ` Its ${joining} ${one ? "joins" : "join"} ${title(w, to)} and ${one ? "shares" : "share"} context with its ` +
          `${mvCount(others, "actor")} from ${one ? "its" : "their"} next call.`
        : ` It has no actors to join ${title(w, to)}.`),
  ];
  if (n) lines.push(rebuildLine(w.ctx, from, actors));
  const folded = (app: string) => (w.folded ? w.folded(app) : "");
  const appsSaid = appsLine(
    w,
    plan.apps.filter((x) => !folded(x.app)),
    true,
    to,
  );
  if (appsSaid) lines.push(appsSaid);
  for (const app of [...new Set(plan.apps.map((x) => x.app))].filter(folded))
    // as each app says it carries its own
    lines.push(
      folded(app)
        .replace(/\{from\}/g, title(w, from))
        .replace(/\{to\}/g, title(w, to)),
    );
  lines.push(
    `In the list, ${title(w, from)} becomes a folder of ${title(w, to)}, named ${plan.folder}, with everything in it, ` +
      `${inside ? `in ${inside.name}, where it was` : `at the top of ${title(w, to)}`}. Each actor stays where it is filed in it.`,
  );
  if (H.groupCrew(from)) lines.push("Its coordinator agent becomes the one over that folder.");
  lines.push("Its actors' history stays as it is.");
  return lines;
}
