// platform_ls (application_layer/server/folders/actors.py's `tree_text`): what is in one place of the list, as text an
// agent reads -- the gateway's tool (step 15.8), `galaxia tasks`.
import { dumps } from "../../shared/http_answers.ts";
import { repr, strip } from "../../shared/habits.ts";
import { FolderError } from "../errors.ts";
import { type AppInstance, Asker, CLOSED, type Deps, keptAs } from "./actors.ts";
import { APP } from "../groups.ts";
import { folderPath, trimSlashes } from "../tree/group_folders.ts";
import { aboveGroups } from "../tree/walk.ts";

type Row = Record<string, unknown>;

/** JSON as Python's json.dumps(value, ensure_ascii=False) writes it: a string as JSON.stringify writes one (its
 * controls escaped, every other character itself); anything else as json.dumps does. */
function json(value: unknown): string {
  return typeof value === "string" ? JSON.stringify(value) : dumps(value);
}

/** The folders under the asker's node as a tree: {gatherer, folders: [{name, path, actors, closed, folders, shut}],
 * actors, closed} -- at each level the folders in it (by name), the actors in it that are open or saved (the latest
 * first), and how many closed ones; `shut`, whether the folder was closed. An actor's, and a group's coordinator
 * agent's: its group's; a folder's coordinator agent's: its folder's; one above groups': each group a node of it
 * (`group`). */
export function folders(d: Deps, sc: Asker): Row {
  if (aboveGroups(sc.node)) {
    const top: Row = { gatherer: sc.g, node: sc.tree.label(sc.node), folders: [], actors: [], closed: 0 };
    for (const g of sc.tree.reads(sc.node)) {
      const part = folderTree(d, sc, g, null);
      (top.folders as Row[]).push({ ...part, name: g, path: g, shut: false, group: true });
    }
    return top;
  }
  const [g, path] = sc.where("");
  const root = path ? d.inGroups.find(g, path) : null;
  return {
    ...folderTree(d, sc, g, root),
    gatherer: g,
    ...(sc.node ? { node: sc.tree.label(sc.node) } : {}),
  };
}

/** The folders of `g` under the folder `root` (null: its top), and the actors in each, as `folders` gives them. */
function folderTree(d: Deps, sc: Asker, g: string, root: number | null): Row {
  const tree = d.inGroups.of(g);
  const keptOf = sc.kept(g);
  const inside = new Set<number>(root !== null ? [root] : []);
  for (;;) {
    const more = tree.folders.filter(
      (f) => (f.parent !== null && inside.has(f.parent)) || (root === null && f.parent === null),
    );
    const fresh = more.filter((f) => !inside.has(f.id));
    if (!fresh.length) break;
    for (const f of fresh) inside.add(f.id);
  }
  const nodes = new Map<number, Row>();
  for (const f of tree.folders)
    if (inside.has(f.id) && f.id !== root)
      nodes.set(f.id, {
        name: f.name,
        path: sc.shownPath(g, folderPath(tree, f.id)),
        actors: [],
        closed: 0,
        folders: [],
        shut: !!f.closed,
      });
  const top: Row = { folders: [], actors: [], closed: 0 };
  for (const f of tree.folders) {
    // by name already
    const node = nodes.get(f.id);
    if (node) ((nodes.get(f.parent as number) ?? top).folders as Row[]).push(node);
  }
  const mine = sc.agents
    .filter((a) => ((a.group as string) || sc.g) === g)
    .map((a, i) => ({ a, i }))
    .sort((p, q) => -Number(p.a.last || 0) - -Number(q.a.last || 0) || p.i - q.i)
    .map((x) => x.a);
  for (const a of mine) {
    if (a.coordinator) continue;
    const v = sc.view(a, keptOf);
    const fid = tree.filed[keptAs(a, tree.filed) || ""];
    const node =
      fid !== undefined && nodes.has(fid) ? nodes.get(fid) : (fid ?? null) === root || root === null ? top : undefined;
    if (!node) continue;
    v.folder = sc.node ? sc.shownPath(g, v.folder as string) : v.folder;
    if (a.status === CLOSED && !v.saved) node.closed = (node.closed as number) + 1;
    else (node.actors as Row[]).push(v);
  }
  return top;
}

function nameOf(a: Row | undefined): string | null {
  const n = (a ?? {}).name;
  return (n && typeof n === "object" ? ((n as Row).text as string) : (n as string)) || null;
}

/** platform_ls (the gateway's tool), `galaxia tasks`: what is in one place of the list, as text an agent reads -- a
 * folder's folders, its tasks, and the actors and app instances in it that are in no task; a task's actors and
 * apps. `where`: a folder's path, `task:<id>`, `/` (the group's top; above groups, the groups), or "" (the asker's
 * own folder). Only what `galaxia actors` reaches (the agent layer's `reach`). Its tasks and apps, the platform's.
 * Read only. FolderError for a place not there. */
export async function treeText(d: Deps, actor: string, at = ""): Promise<string> {
  const sc = await Asker.of(d, actor);
  const groupsShown = aboveGroups(sc.node) ? sc.tree.reads(sc.node) : [sc.g];
  const where = strip(at || "");
  if ((where === "/" || where === "") && groupsShown.length > 1)
    return ["/ (the groups you coordinate)", ...groupsShown.map((g) => `  ${g}/   group`)].join("\n");
  let g = sc.g;
  let rest = trimSlashes(where);
  if (groupsShown.length > 1) {
    const i = rest.indexOf("/");
    const [first, more] = i < 0 ? [rest, ""] : [rest.slice(0, i), rest.slice(i + 1)];
    if (!groupsShown.includes(first))
      throw new FolderError(`${where}: no group of yours named ${repr(first)} (${groupsShown.join(", ")})`);
    [g, rest] = [first, more];
  }
  const tree = d.inGroups.of(g);
  const known = d.tasks.of(g);
  const keptOf = sc.kept(g);
  const every = sc.agents.filter((a) => ((a.group as string) || sc.g) === g && !a.coordinator);
  const byItem = new Map<string, Row>();
  for (const a of every) for (const c of [a.channel, a.started_as]) if (c) byItem.set(String(c), a);
  const insts = new Map(d.appInstances(g).map((i) => [APP + i.id, i]));
  const mine = new Set([sc.me.channel, sc.me.started_as].filter((c) => c).map(String));
  const myTask = [...mine].map((c) => known.tasked[c]).find((t) => t !== undefined) ?? null;

  const folderOf = (item: string): number | null => {
    const a = byItem.get(item);
    return tree.filed[(a ? keptAs(a, tree.filed) : null) || item] ?? null;
  };
  const taskItems = (tid: number): string[] =>
    Object.entries(known.tasked)
      .filter(([x, t]) => t === tid && (byItem.has(x) || insts.has(x)))
      .map(([x]) => x);
  const taskName = (tid: number): string => {
    const name = known.tasks.find((t) => t.id === tid)?.name ?? "";
    if (name) return name;
    const lead = taskItems(tid).find((x) => byItem.has(x));
    const app = taskItems(tid).find((x) => insts.has(x));
    return lead ? (nameOf(byItem.get(lead)) ?? "") : app ? (insts.get(app) as AppInstance).shown : "";
  };
  const actorLine = (a: Row): string => {
    const v = sc.view(a, keptOf);
    const bits = [v.status || "?", v.harness || "?", v.cwd || "?"].map(String);
    if (v.asked) bits.push(`asked: ${json(v.asked)}`);
    const name = v.name ? ` ${json(v.name)}` : "";
    return `actor ${String(v.id)}${name}${v.you ? " (you)" : ""} -- ${bits.join(" · ")}`;
  };
  const appLine = (i: AppInstance): string =>
    `app ${i.shown}${i.directory ? " in " + i.directory : ""} -- used by ${i.used_by}`;

  if (rest.startsWith("task:")) {
    const tid = Number(rest.slice(5).trim());
    if (!/^\s*[+-]?\d+\s*$/.test(rest.slice(5))) throw new FolderError(`${where}: task:<its number>`);
    const items = taskItems(tid);
    if (!items.length) throw new FolderError(`${where}: no task ${rest.slice(5)} in ${g}`);
    const atPath = folderPath(tree, folderOf(items[0]));
    const out = [
      `task:${tid} ${json(taskName(tid))} (group ${g}, in /${atPath || ""})` + (tid === myTask ? " -- your task" : ""),
    ];
    for (const x of items) if (byItem.has(x)) out.push("  " + actorLine(byItem.get(x) as Row));
    for (const x of items) if (insts.has(x)) out.push("  " + appLine(insts.get(x) as AppInstance));
    return out.join("\n");
  }

  const here =
    where === ""
      ? ([...mine].map((c) => tree.filed[c]).find((f) => f !== undefined) ?? null)
      : rest
        ? d.inGroups.find(g, rest)
        : null;
  const out = [`/${folderPath(tree, here) || ""} (group ${g})`];
  for (const f of tree.folders)
    if (f.parent === here) {
      const inside = [...byItem.keys(), ...insts.keys()].filter((x) => folderOf(x) === f.id).length;
      out.push(
        `  ${f.name}/ -- folder` +
          (f.closed ? " · closed" : "") +
          (inside ? ` · ${inside} item(s) directly in it` : ""),
      );
    }
  const shownTasks = new Set<number>();
  let closed = 0;
  for (const [x, tid] of Object.entries(known.tasked)) {
    if (shownTasks.has(tid) || (!byItem.has(x) && !insts.has(x))) continue;
    const items = taskItems(tid);
    if (folderOf(items[0]) !== here) continue;
    shownTasks.add(tid);
    const nActors = items.filter((y) => byItem.has(y)).length;
    out.push(
      `  task:${tid} ${json(taskName(tid))} -- task · ${nActors} actor(s), ${items.length - nActors} app(s)` +
        (tid === myTask ? " · your task" : ""),
    );
  }
  const seen = new Set<string>();
  const latest = every
    .map((a, i) => ({ a, i }))
    .sort((p, q) => -Number(p.a.last || 0) - -Number(q.a.last || 0) || p.i - q.i)
    .map((x) => x.a);
  for (const a of latest) {
    const c = String(a.channel);
    if (seen.has(c) || [a.channel, a.started_as].some((y) => y && String(y) in known.tasked)) continue;
    seen.add(c);
    if (folderOf(c) !== here) continue;
    if (a.status === CLOSED && keptAs(a, keptOf[0]) === null && !mine.has(c)) {
      closed += 1;
      continue;
    }
    out.push("  " + actorLine(a));
  }
  for (const [item, i] of insts) if (!(item in known.tasked) && folderOf(item) === here) out.push("  " + appLine(i));
  if (closed) out.push(`  (${closed} closed actor(s) not listed)`);
  if (out.length === 1) out.push("  (nothing here)");
  out.push("A folder: platform_ls <its path>. A task: platform_ls task:<id>. The top: platform_ls /.");
  return out.join("\n");
}
