// (Step 35) "GROUP…": an actor's group changed where it is (tree.regroup); a folder's group setting -- the group what
// starts in it gets -- set (tree.set_group); and the user's shortcut, everything in a folder put in one group (set_group's
// `move`) instead of each actor's one by one. Each item says what changes and when: an actor shares context with its new
// group's actors from its next call, its context rebuilt then, and stays where it is filed. The folder is no group's:
// nothing ties them after (the untie).
import { ALONE, startGroupOf } from "@galaxia/ui/home/folder-groups";
import { as, sys } from "./calls";
import type { MenuInfo, MenuItem } from "./host";
import { L, S } from "./link";
import { CTX, renderAgents, titleOf } from "./list";
import { actorTitle } from "./tasks";
import { actorsWithin, appFolder, within } from "./tree";
import type { TreeFolder } from "@galaxia/ui/home/list";
import type { Actor, Gatherer } from "./types";

const groupsShown = (): Gatherer[] =>
  S()
    .home!.gatherers.filter((g) => !g.alone)
    .sort((a, b) => titleOf(a).localeCompare(titleOf(b)));
const count = (g: Gatherer): number => g.agents.filter((a) => a.status !== "closed" && a.role !== "coordinator").length;
const actors = (n: number) => `${n} actor${n === 1 ? "" : "s"}`;
const groupNamed = (name: string): Gatherer | null => S().home!.gatherers.find((g) => g.name === name) || null;
const nameOf = (name: string): string =>
  name === ALONE ? "on its own" : (groupNamed(name) && titleOf(groupNamed(name)!)) || name;

async function done(said: string, act: () => Promise<unknown>): Promise<void> {
  try {
    await act();
  } catch (e) {
    L.data.setLive(`Not changed: ${(e as Error).message}`);
    return;
  }
  await L.data.loadHome();
  renderAgents();
  L.data.setLive(said);
}

/** An actor's "Group…": every group but its own, and on its own -- each saying what changes for it, and when. */
export function actorGroupMenu(g: Gatherer, a: Actor): MenuInfo {
  const name = actorTitle(a) || a.channel.slice(0, 8);
  const now = g.alone ? null : g;
  const items: MenuItem[] = groupsShown()
    .filter((x) => x.name !== g.name)
    .map((x) => ({
      icon: "group",
      text: titleOf(x),
      note:
        `Shares context with ${titleOf(x)}'s ${actors(count(x))}` +
        (now ? `, no longer ${titleOf(now)}'s` : "") +
        ", from its next call: its context is rebuilt then. It stays where it is.",
      run: () => void done(`${name} is in ${titleOf(x)}`, () => sys().tree.regroup(x.name, { items: [a.channel] })),
    }));
  if (!g.alone)
    items.push({
      icon: "agent",
      text: "On its own",
      note: "Shares context with no one from its next call: its context is rebuilt then. It stays where it is.",
      run: () => void done(`${name} is on its own`, () => sys().tree.regroup(ALONE, { items: [a.channel] })),
    });
  return { head: `Group of ${name}`, sub: now ? `Now in ${titleOf(now)}` : "Now on its own", items };
}

/** Every group's actors (not a coordinator agent) and apps filed in folder `id`, or in a folder in it, not of group
 * `to` -- what "Put everything in it in…" moves -- by their groups' titles. */
function notIn(id: number, to: string): { actors: number; apps: number; from: string[] } {
  const actors = actorsWithin(CTX, id).filter(({ g }) => g.name !== to);
  const apps = S().home!.gatherers.flatMap((g) =>
    g.name === to
      ? []
      : CTX.apps(g.name)
          .filter((o) => !o.app.first_party)
          .filter((o) => {
            const at = appFolder(CTX, o.id);
            return at !== null && within(CTX, at, id);
          })
          .map(() => g),
  );
  const from = [...new Set([...actors.map(({ g }) => g), ...apps])].map((g) => nameOf(g.name));
  return { actors: actors.length, apps: apps.length, from };
}
const counted = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;

/** A folder's "Group…" line (its "⋯" menu's): what starts in it, and everything in it put in one group -- a menu of its
 * own (folderGroupItems). */
export function folderGroupLine(f: TreeFolder): MenuItem[] {
  const home = S().home! as Parameters<typeof startGroupOf>[0];
  const now = startGroupOf(home, `folder:${f.id}`);
  return [
    { sep: true, text: "", run: () => {} },
    {
      icon: "group",
      text: "Group…",
      note: `What starts in it goes ${now === ALONE ? "on its own" : `into ${nameOf(now)}`}`,
      run: (button: HTMLElement) =>
        L.panes.openPop(`fgroup:${f.id}`, button, {
          menu: { head: `Groups in ${f.name}`, items: folderGroupItems(f).slice(1) },
        }),
    },
  ];
}

/** Its lines, in a menu of their own (folderGroupLine): for each group, on its own, and its parent's -- what starts in
 * it from now on goes there (tree.set_group); then, the shortcut for its actors and apps, "Put everything in it in" each
 * group (tree.set_group's `move`: whatever group each is in, each staying where it is filed), saying who changes. */
export function folderGroupItems(f: TreeFolder): MenuItem[] {
  const home = S().home! as Parameters<typeof startGroupOf>[0];
  const node = `folder:${f.id}`;
  const now = startGroupOf(home, node);
  const own = (home.nodes ?? []).find((n) => n.id === node)?.group ?? null;
  const parent = startGroupOf(home, f.parent === null ? null : `folder:${f.parent}`);
  const set = (to: string | null, move: boolean, said: string) => () =>
    void done(said, async () => as(await sys().tree.setGroup(node, { group: to ?? "", move })));
  const out: MenuItem[] = [{ sep: true, text: "", run: () => {} }];
  const choices: [string | null, string][] = [
    ...groupsShown().map((x): [string, string] => [x.name, titleOf(x)]),
    [ALONE, "On its own"],
    ...(own ? [[null, `Its parent's (${nameOf(parent)})`] as [null, string]] : []),
  ];
  for (const [to, label] of choices) {
    const gives = to ?? parent;
    if (gives === now && (to !== null || !own)) continue;
    out.push({
      icon: "group",
      text: `New things start in: ${label}`,
      note: `What starts in ${f.name} from now on goes ${to === ALONE ? "on its own" : `into ${label}`}`,
      run: set(to, false, `What starts in ${f.name} goes into ${nameOf(gives)}`),
    });
  }
  const puts = groupsShown()
    .map((x) => [x, notIn(f.id, x.name)] as const)
    .filter(([, w]) => w.actors + w.apps > 0);
  if (puts.length) out.push({ sep: true, text: "", run: () => {} });
  for (const [x, w] of puts) {
    const what = [w.actors ? counted(w.actors, "actor") : null, w.apps ? counted(w.apps, "app") : null]
      .filter(Boolean)
      .join(" and ");
    out.push({
      icon: "group",
      text: `Put everything in it in ${titleOf(x)}…`,
      note:
        `${what} (from ${w.from.join(", ")}) ${w.actors + w.apps === 1 ? "joins" : "join"} ${titleOf(x)} from ` +
        `${w.actors + w.apps === 1 ? "its" : "their"} next call, each staying where it is filed`,
      run: set(x.name, true, `Everything in ${f.name} is in ${titleOf(x)}`),
    });
  }
  return out;
}
