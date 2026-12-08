// MANAGE GROUPS' ROWS (step 35: the groups alone -- where an actor or a folder is filed is the list's, its group changed
// with "Group…" there): every group but an actor's on its own, by its title, each with how many actors and apps it has,
// where its own folder sits (inside another group's folder: placeOf) and whether the list hides it; a new group's name
// box first while one is named, a group being renamed with its box in place of its name.
import * as H from "./home";
import type { Ctx, Gatherer } from "./types";

export interface MgGroupRow {
  kind: "group";
  key: string;
  g: Gatherer;
  title: string;
  /** "3 actors · 2 apps" (its coordinator agent not counted) */
  says: string;
  /** where its folder sits inside another group's ("lab / Work"); null: at the list's top */
  where: string | null;
  hidden: boolean;
  /** its title being typed in its box */
  renaming: boolean;
}
export interface MgNamingRow {
  kind: "naming";
  key: "naming";
}
export type MgRow = MgGroupRow | MgNamingRow;

/** What the rows read besides the home: the box being typed in -- a new group's (`g` null), or `rename`'s title. */
export interface ManageView {
  naming: { g: string | null; rename?: string | null } | null;
}

const count = (n: number, one: string) => `${n} ${n === 1 ? one : one + "s"}`;
const byTitle = (x: MgGroupRow, y: MgGroupRow) =>
  x.title.localeCompare(y.title, undefined, { sensitivity: "base" }) || (x.g.name < y.g.name ? -1 : 1);

export function buildManage(ctx: Ctx, mv: ManageView): MgRow[] {
  const groups = ctx.home.gatherers
    .filter((g) => !g.alone)
    .map((g): MgGroupRow => {
      const actors = g.agents.filter((a) => !H.isCoordinator(a)).length,
        apps = ctx.apps(g.name).length;
      const p = H.placeOf(ctx, g.name),
        around = p ? H.gathererNamed(ctx, p.in) : null;
      return {
        kind: "group",
        key: `g:${g.name}`,
        g,
        title: H.titleOf(ctx, g),
        says: [count(actors, "actor"), ...(apps ? [count(apps, "app")] : [])].join(" · "),
        where:
          p && around
            ? [H.titleOf(ctx, around), ...(p.folder !== null ? [H.folderPath(ctx, p.in, p.folder)] : [])].join(" / ")
            : null,
        hidden: H.isHidden(ctx, g),
        renaming: !!mv.naming && mv.naming.rename === g.name,
      };
    })
    .sort(byTitle);
  const making = !!mv.naming && mv.naming.g === null && !mv.naming.rename;
  return making ? [{ kind: "naming", key: "naming" }, ...groups] : groups;
}
