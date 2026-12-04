// The LIST'S TREE as a browser test fakes it -- an app's in its own repository, or Galaxia's own: the home's `nodes`
// and `items` (the platform's relationships/tree/nodes.ts, `listOf`; the page reads them with @galaxia/ui/home/list),
// built here, and put where the page reads the tree.
//
//     nodes   each folder, task, and group or the list's top ("all") with a place, title or hidden mark: {id, kind,
//             parent (the node it is in; null: the list's top), name (a folder's or task's; a group's title, "": its
//             own), hidden ("hidden" | "shown"; null: as its activity has it), closed (when a folder was closed; null:
//             open)}
//     items   {item: the node it is under}: an actor by its channel, an app window as "app:<instance id>" (`appItem`);
//             an item in none, at its group's top
//
// Built -- each on the home, or a group's apps.list answer, it is given, changed: `withGroup` (a group's node: placed,
// titled, hidden), `inFolder` (a folder, and what is filed in it), `inTask` (a task, and the actors and app windows in
// it), `withNodes` (any nodes and items). Put: `treeAs` (set before the page opens) -- in the home the page follows and
// reads, and in every group's apps.list on its own connection, which carries the tree too, read at its `now`: the page
// takes whichever tree was read later and leaves the other, so a tree faked in one alone is replaced by the other's;
// and `treeNow` -- the tree as a change of it answers (tree.*'s `nodes`, `items`, `now`), for a test that answers one
// itself. Read: `groupOf` (the group a node is in).
//
//     await treeAs(page, (tree) => inTask(tree, 99, [channel, appItem(KEY)]));   // an actor and its app one task
import type { Page } from "./pw";
import { appsListedAs, pageHomeAs, type PageHome } from "./connection";
import { GATHERER } from "./home";

export type NodeKind = "folder" | "task" | "group" | "all";
/** A node of the list's tree (module doc). */
export interface TreeNode {
  id: string;
  kind: NodeKind;
  parent: string | null;
  name: string;
  hidden: string | null;
  closed: string | null;
}
/** What carries the list's tree: the home, a group's apps.list answer, a change's answer. */
export interface Tree {
  nodes?: TreeNode[] | null;
  items?: Record<string, string> | null;
}
/** A node as a test gives it: its id, and what it says of the rest (a node there: the rest as it was; else as a new
 * one's: at the list's top, no name, no mark, open). */
export type NodeGiven = { id: string } & Partial<Omit<TreeNode, "id">>;

/** The list's top, as a node: a mark on the whole list ("hidden": the list's hidden part shown or not). */
export const TOP = "all";
/** Group `name`'s node (the test home's group, GATHERER, by default). */
export const groupNode = (name: string = GATHERER): string => `group:${name}`;
export const folderNode = (n: number): string => `folder:${n}`;
export const taskNode = (n: number): string => `task:${n}`;
/** An app window, as an item: its instance's id. */
export const appItem = (instance: string): string => `app:${instance}`;

/** Node `id`'s kind, from the id. */
function kindOf(id: string): NodeKind {
  if (id === TOP) return "all";
  if (id.startsWith("group:")) return "group";
  const numbered = /^(folder|task):\d+$/.exec(id);
  if (numbered) return numbered[1] as NodeKind;
  throw new Error(
    `not a node of the list's tree: ${JSON.stringify(id)} (folder:<n>, task:<n>, group:<name>, all)`,
  );
}

/** `tree` with `nodes` -- each in place of the one of its id there, what it leaves out as that one had it (none there:
 * as a new one has it, NodeGiven) -- and each item of `items` under the node it names (null: in none, at its group's
 * top); the same object, changed. */
export function withNodes<T extends Tree>(
  tree: T,
  nodes: NodeGiven[],
  items: Record<string, string | null> = {},
): T {
  const made = new Map((tree.nodes ?? []).map((n) => [n.id, n]));
  for (const given of nodes) {
    const was = made.get(given.id) ?? {
      id: given.id,
      kind: kindOf(given.id),
      parent: null,
      name: "",
      hidden: null,
      closed: null,
    };
    const said = Object.fromEntries(
      Object.entries(given).filter(([, v]) => v !== undefined),
    );
    made.set(given.id, { ...was, ...said });
  }
  tree.nodes = [...made.values()];
  const under = { ...(tree.items ?? {}) };
  for (const [item, node] of Object.entries(items))
    if (node === null) delete under[item];
    else under[item] = node;
  tree.items = under;
  return tree;
}

/** Whether `tree` has node `id`. */
const has = (tree: Tree, id: string): boolean =>
  (tree.nodes ?? []).some((n) => n.id === id);

/** `tree` with group `name`'s node: in `parent` (null: the list's top; a folder there: the group placed in it -- a
 * folder of groups, or a folder of another group's), titled `title` ("": by its own name), its hidden mark `hidden`
 * ("hidden" | "shown"; null: as its activity has it) -- what is not given as it was. */
export function withGroup<T extends Tree>(
  tree: T,
  name: string,
  o: { parent?: string | null; title?: string; hidden?: string | null } = {},
): T {
  return withNodes(tree, [
    { id: groupNode(name), parent: o.parent, name: o.title, hidden: o.hidden },
  ]);
}

/** `tree` with folder `n` -- in `parent` (a new one: at the test group's top, by default; null: a folder of groups, at
 * the list's top), named `name` (a new one: "Folder <n>"), closed at `closed` (null: open) -- and `items` filed in
 * it. */
export function inFolder<T extends Tree>(
  tree: T,
  n: number,
  items: string[] = [],
  o: { parent?: string | null; name?: string; closed?: string | null } = {},
): T {
  const id = folderNode(n);
  const fresh = !has(tree, id);
  return withNodes(
    tree,
    [
      {
        id,
        parent: "parent" in o ? o.parent : fresh ? groupNode() : undefined,
        name: o.name ?? (fresh ? `Folder ${n}` : undefined),
        closed: o.closed,
      },
    ],
    Object.fromEntries(items.map((item) => [item, id])),
  );
}

/** `tree` with task `n` -- in `parent` (a new one: where its first item is, as the platform makes one, else at the test
 * group's top), named `name` (a new one: "", the list names it by what is in it) -- and `items` in it: actors by their
 * channels, app windows as appItem(<instance id>). A task is where its items are: each under it. */
export function inTask<T extends Tree>(
  tree: T,
  n: number,
  items: string[],
  o: { parent?: string; name?: string } = {},
): T {
  const id = taskNode(n);
  const fresh = !has(tree, id);
  // (where its first item is: the node it is under -- one in a task, where that task is)
  let first: string | null = tree.items?.[items[0]] ?? null;
  if (first?.startsWith("task:"))
    first =
      (tree.nodes ?? []).find((node) => node.id === first)?.parent ?? null;
  return withNodes(
    tree,
    [
      {
        id,
        parent: o.parent ?? (fresh ? (first ?? groupNode()) : undefined),
        name: o.name ?? (fresh ? "" : undefined),
      },
    ],
    Object.fromEntries(items.map((item) => [item, id])),
  );
}

/** The group node `node` is in -- the nearest "group:<name>" at or above it -- by its name; null: none (a folder of
 * groups, the list's top, a node not there). */
export function groupOf(tree: Tree, node: string | null): string | null {
  const parent = new Map((tree.nodes ?? []).map((n) => [n.id, n.parent]));
  const seen = new Set<string>();
  let at = node;
  while (at && !seen.has(at)) {
    seen.add(at);
    if (at.startsWith("group:")) return at.slice("group:".length);
    at = parent.get(at) ?? null;
  }
  return null;
}

/** What a test makes of a tree: changed in place (returning nothing), or another returned in its place. */
export type TreeChange = (tree: Tree) => Tree | void;
const made = <T extends Tree>(change: TreeChange, tree: T): T =>
  (change(tree) as T | undefined) ?? tree;

/** The list's tree the page reads, as `change` makes it (set before the page opens): in the home the page follows and
 * reads now (connection.ts's pageHomeAs; `still`: the home held still from its first, as a load reads it) and in every
 * group's apps.list on the page's own connection (appsListedAs), which carries the tree too, at its `now` (the
 * platform's, kept) -- the page takes the tree read later and leaves the other, so one faked in the home alone would be
 * replaced by the apps' list's. `change` is given each home and each answer whole: its other fields too. -> the
 * page's home (connection.ts's PageHome), for a test that changes it on. */
export async function treeAs(
  page: Page,
  change: TreeChange,
  o: { still?: boolean } = {},
): Promise<PageHome> {
  await appsListedAs(page, (got, group) =>
    group === undefined ? got : made(change, got),
  );
  return pageHomeAs(page, (home) => made(change, home), o);
}

/** The list's tree as a change of it answers it (tree.*'s `nodes`, `items`, `now`): the platform's now -- its home, as
 * the test's own request reads it -- as `change` makes it, at the platform's time now (a group's apps.list says it,
 * read as it is asked: the home may be a read shared from a moment before), so read after every tree the page has, and
 * taken in place of them. For a test that answers a change of the list itself (a held call's answer: holdCalls). */
export async function treeNow(
  page: Page,
  change: TreeChange = () => {},
): Promise<{ nodes: TreeNode[]; items: Record<string, string>; now: number }> {
  const home = (await (await page.request.get("/api/home")).json()) as Tree;
  const { now } = (await (
    await page.request.get(`/api/apps?gatherer=${encodeURIComponent(GATHERER)}`)
  ).json()) as { now: number };
  const tree = made(change, home);
  return { nodes: tree.nodes ?? [], items: tree.items ?? {}, now };
}
