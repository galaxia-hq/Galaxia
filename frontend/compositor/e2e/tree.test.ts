// The shipped helpers' tree builders (galaxia/testing/e2e/tree.ts), which apps' own browser tests fake the list's tree
// with: what each makes, read back as the page reads it (@galaxia/ui/home/list's listViews). A unit test, vitest's
// (vite.config.ts), not Playwright's (its specs are e2e/*.spec.ts).
import { describe, expect, it } from "vitest";
import { listViews } from "@galaxia/ui/home/list";
import {
  appItem,
  groupNode,
  groupOf,
  inFolder,
  inTask,
  withGroup,
  withNodes,
  type Tree,
} from "../../../galaxia/testing/e2e/tree";

const G = "demo"; // the test home's group (galaxia/testing/e2e/home.ts's GATHERER)
const CH = "chan-a";
const KEY = "0123456789abcdef";
/** A tree with nothing in it yet. */
const none = (): Tree => ({});

describe("withNodes", () => {
  it("puts each node in place of its id's, keeping what it leaves out, and files the items", () => {
    const tree: Tree = {
      nodes: [{ id: "folder:1", kind: "folder", parent: groupNode(G), name: "Old", hidden: null, closed: null }],
      items: { [CH]: "folder:1", other: "folder:1" },
    };
    const got = withNodes(tree, [{ id: "folder:1", name: "New" }, { id: "task:4" }], { [CH]: "task:4", other: null });
    expect(got).toBe(tree);
    expect(got.nodes).toEqual([
      { id: "folder:1", kind: "folder", parent: groupNode(G), name: "New", hidden: null, closed: null },
      { id: "task:4", kind: "task", parent: null, name: "", hidden: null, closed: null },
    ]);
    expect(got.items).toEqual({ [CH]: "task:4" });
  });

  it("knows each node's kind by its id, and refuses one that is no node's", () => {
    const got = withNodes(none(), [{ id: "all", hidden: "shown" }, { id: "group:self:c1" }]);
    expect(got.nodes?.map((n) => n.kind)).toEqual(["all", "group"]);
    expect(() => withNodes(none(), [{ id: "folder:x" }])).toThrow(/not a node/);
  });
});

describe("inTask", () => {
  it("makes an actor and its app window one task at the group's top", () => {
    const tree = inTask({ nodes: [], items: {} } as Tree, 99, [CH, appItem(KEY)]);
    expect(tree.nodes).toEqual([
      { id: "task:99", kind: "task", parent: groupNode(), name: "", hidden: null, closed: null },
    ]);
    expect(tree.items).toEqual({ [CH]: "task:99", "app:0123456789abcdef": "task:99" });
    expect(listViews(tree).tasks[G]).toEqual({
      tasks: [{ id: 99, name: "" }],
      tasked: { [CH]: 99, [`app:${KEY}`]: 99 },
    });
  });

  it("makes a task where its first item is, and adds to one there without moving it", () => {
    let tree = inFolder(none(), 3, [CH], { name: "Parsing" });
    tree = inTask(tree, 7, [CH], { name: "Parser work" });
    expect(tree.nodes?.find((n) => n.id === "task:7")?.parent).toBe("folder:3");
    tree = inTask(tree, 7, [appItem(KEY)]);
    expect(tree.nodes?.find((n) => n.id === "task:7")).toMatchObject({ parent: "folder:3", name: "Parser work" });
    const v = listViews(tree);
    expect(v.tasks[G].tasked).toEqual({ [CH]: 7, [`app:${KEY}`]: 7 });
    // (a task's items filed where the task is)
    expect(v.folders[G].filed).toEqual({ [CH]: 3, [`app:${KEY}`]: 3 });
  });

  it("makes a task of an item already in one where that task is", () => {
    let tree = inFolder(none(), 2, [CH]);
    tree = inTask(tree, 1, [CH]);
    tree = inTask(tree, 5, [CH]);
    expect(tree.nodes?.find((n) => n.id === "task:5")?.parent).toBe("folder:2");
  });
});

describe("inFolder and withGroup", () => {
  it("files items in a group's folder, a folder in another", () => {
    let tree = inFolder(none(), 1, [CH], { name: "Papers" });
    tree = inFolder(tree, 2, ["chan-b"], { parent: "folder:1", name: "Drafts", closed: "2026-12-03T10:00:00Z" });
    const v = listViews(tree);
    expect(v.folders[G].folders).toEqual([
      { id: 1, parent: null, name: "Papers", closed: null },
      { id: 2, parent: 1, name: "Drafts", closed: "2026-12-03T10:00:00Z" },
    ]);
    expect(v.folders[G].filed).toEqual({ [CH]: 1, "chan-b": 2 });
  });

  it("places, titles and hides groups: a folder of groups, a group in another's folder", () => {
    let tree = inFolder(none(), 5, [], { parent: null, name: "Lab" });
    tree = withGroup(tree, "lab", { parent: "folder:5", title: "The lab" });
    tree = inFolder(tree, 6, [], { name: "Side" });
    tree = withGroup(tree, "aside", { parent: "folder:6", hidden: "hidden" });
    tree = withGroup(tree, "lab", { hidden: "shown" });
    const v = listViews(tree);
    expect(v.gatherer_folders).toEqual({ folders: [{ id: 5, parent: null, name: "Lab" }], filed: { lab: 5 } });
    expect(v.places).toEqual({ aside: { in: G, folder: 6 } });
    expect(v.titles).toEqual({ lab: "The lab" });
    expect(v.hiding).toEqual({ lab: "shown", aside: "hidden" });
  });
});

describe("groupOf", () => {
  it("names the nearest group above a node, none above a folder of groups", () => {
    let tree = inFolder(none(), 1, [], { name: "A" });
    tree = inFolder(tree, 2, [], { parent: "folder:1" });
    tree = inTask(tree, 3, [CH], { parent: "folder:2" });
    tree = inFolder(tree, 9, [], { parent: null });
    expect(groupOf(tree, "task:3")).toBe(G);
    expect(groupOf(tree, groupNode("x"))).toBe("x");
    expect(groupOf(tree, "folder:9")).toBe(null);
    expect(groupOf(tree, "folder:404")).toBe(null);
  });
});
