// (Step 35) "GROUP…": an actor's group changed where it is (tree.regroup), and a folder's group setting -- the group what
// starts in it gets -- set (tree.set_group), with what is in it now moved too where asked. Each item says what changes
// and when: an actor shares context with its new group's actors from its next call, its context rebuilt then, and stays
// where it is filed.
import { ALONE, startGroupOf } from "@galaxia/ui/home/folder-groups";
import { as, sys } from "./calls";
import type { MenuInfo, MenuItem } from "./host";
import { L, S } from "./link";
import { CTX, renderAgents, titleOf } from "./list";
import { actorTitle } from "./tasks";
import { actorsWithin } from "./tree";
import type { Actor, Folder, Gatherer } from "./types";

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
      icon: "layers",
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

/** A folder's "Group…" lines (its "⋯" menu's): for each group, on its own, and unset -- what starts in it goes there;
 * under each, smaller, the same with what is in it now in the group it gives moved too. */
export function folderGroupLine(g: Gatherer, f: Folder): MenuItem[] {
  const home = S().home! as Parameters<typeof startGroupOf>[0];
  const now = startGroupOf(home, `folder:${f.id}`);
  return [
    { sep: true, text: "", run: () => {} },
    {
      icon: "layers",
      text: "Group…",
      note: `What starts in it goes ${now === ALONE ? "on its own" : `into ${nameOf(now)}`}`,
      run: (button: HTMLElement) =>
        L.panes.openPop(`fgroup:${g.name}:${f.id}`, button, {
          menu: { head: `What starts in ${f.name} goes into`, items: folderGroupItems(g, f).slice(1) },
        }),
    },
  ];
}

/** Its lines, in a menu of their own (folderGroupLine): */
export function folderGroupItems(g: Gatherer, f: Folder): MenuItem[] {
  const home = S().home! as Parameters<typeof startGroupOf>[0];
  const node = `folder:${f.id}`;
  const now = startGroupOf(home, node);
  const own = (home.nodes ?? []).find((n) => n.id === node)?.group ?? null;
  const parent = startGroupOf(home, f.parent === null ? `group:${g.name}` : `folder:${f.parent}`);
  const inIt = actorsWithin(CTX, g, f.id).filter((a) => a.role !== "coordinator" && g.name === now).length;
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
      icon: "layers",
      text: `Starts in: ${label}`,
      note: `What starts in ${f.name} from now on goes ${to === ALONE ? "on its own" : `into ${label}`}`,
      run: set(to, false, `What starts in ${f.name} goes into ${nameOf(gives)}`),
    });
    if (inIt)
      out.push({
        small: true,
        text: `…and move the ${actors(inIt)} in it now`,
        note: "each stays where it is, its context rebuilt at its next call",
        run: set(to, true, `${f.name}: ${actors(inIt)} moved to ${nameOf(gives)}`),
      });
  }
  return out;
}
