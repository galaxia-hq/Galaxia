import { describe, expect, it } from "vitest";
import { byPlace, folderOrder, listFrom, listViews, nodeOf, viewsOf, withMark, withTree, type ListNode } from "./list";

const views = {
  tree: {
    folders: [
      { id: 2, parent: 1, name: "Inner", closed: null, hidden: null },
      { id: 1, parent: null, name: "Top", closed: null, hidden: "hidden", group: "lab" },
      { id: 7, parent: null, name: "Shelf", closed: null, hidden: "shown", pos: 0 },
    ],
    filed: { a1: 2, a2: 1, "app:w1": 1, b1: 7 },
  },
  tasks: { tasks: [{ id: 4, name: "Pair" }], tasked: { a2: 4, "app:w1": 4 } },
  hiding: { "folder:1": "hidden", "folder:7": "shown" },
};

describe("the list's tree as the home gives it (nodes, items), and its views (step 35: one tree)", () => {
  it("are each other's other way: the views made of the tree made of them", () => {
    const tree = listFrom(views);
    expect(tree.items).toEqual({ a1: "folder:2", a2: "task:4", "app:w1": "task:4", b1: "folder:7" });
    expect(tree.nodes.find((n) => n.id === "task:4")?.parent).toBe("folder:1"); // where its first item is
    expect(tree.nodes.find((n) => n.id === "folder:1")).toMatchObject({ parent: null, group: "lab" });
    expect(tree.nodes.find((n) => n.id === "folder:7")).toMatchObject({ pos: 0 }); // its kept place
    expect(tree.nodes.find((n) => n.id === "folder:1")).not.toHaveProperty("pos");
    expect(viewsOf(tree.nodes, tree.items)).toEqual(views);
  });

  it("read an item with no node, or under a node gone, at the top -- a task's items where the task is", () => {
    const nodes: ListNode[] = [
      { id: "folder:3", kind: "folder", parent: "folder:99", name: "Orphan", hidden: null, closed: null },
      { id: "task:5", kind: "task", parent: null, name: "", hidden: null, closed: null },
    ];
    const v = viewsOf(nodes, { x: "folder:99", y: "task:5", z: "folder:3" });
    expect(v.tree.folders[0].parent).toBeNull();
    expect(v.tree.filed).toEqual({ z: 3 });
    expect(v.tasks.tasked).toEqual({ y: 5 });
  });

  it("are made once a home, again when its nodes or items change", () => {
    const home = listFrom(views);
    expect(listViews(home)).toBe(listViews(home));
    expect(listViews({ ...home, items: { ...home.items } })).not.toBe(listViews(home));
  });

  it("change as the page changes the folders at once: a task's items with their task, one no longer filed at the top", () => {
    const home = listFrom(views);
    const got = withTree(home, (t) => {
      t.filed.a2 = 2; // a task's item filed: the task there
      delete t.filed.a1; // at the top
      t.folders.push({ id: 8, parent: null, name: "New", closed: null });
    });
    expect(got.nodes.find((n) => n.id === "task:4")?.parent).toBe("folder:2");
    expect(got.items.a1).toBeUndefined();
    expect(got.nodes.find((n) => n.id === "folder:8")).toMatchObject({ parent: null, name: "New", hidden: null });
    expect(got.nodes.find((n) => n.id === "folder:1")).toMatchObject({ hidden: "hidden", group: "lab" }); // kept
    const renamed = withTree(home, (t) => void (t.folders.find((f) => f.id === 7)!.name = "Shelves"));
    expect(renamed.nodes.find((n) => n.id === "folder:7")).toMatchObject({ name: "Shelves", pos: 0 }); // its place kept
  });

  it("marks as the platform will: a folder's, the top's", () => {
    const home = listFrom(views);
    const node = (nodes: ListNode[], id: string) => nodes.find((n) => n.id === id);
    expect(node(withMark(home, "folder:1", "").nodes, "folder:1")?.hidden).toBeNull();
    expect(node(withMark(home, "all", "hidden").nodes, "all")?.hidden).toBe("hidden");
    expect(withMark(home, "folder:99", "hidden").nodes).toEqual(home.nodes);
    expect([nodeOf(null), nodeOf(3)]).toEqual(["all", "folder:3"]);
  });
});

describe("folders beside one another in their place (step 35: the untie's kept places, then by name)", () => {
  const f = (id: number, name: string, more: { parent?: number | null; pos?: number } = {}) => ({
    id,
    parent: null,
    name,
    closed: null,
    ...more,
  });
  it("a kept place first, by it; then the rest by name, case aside", () => {
    const named = [
      f(1, "making_ag", { pos: 4 }),
      f(2, "Archive"),
      f(3, "personal", { pos: 0 }),
      f(4, "zoo"),
      f(5, "beta"),
    ];
    expect([...named].sort(byPlace).map((x) => x.name)).toEqual(["personal", "making_ag", "Archive", "beta", "zoo"]);
    expect(byPlace({ name: "b", pos: 2 }, { name: "a", pos: 2 })).toBeGreaterThan(0); // the same place: by name
    expect(byPlace({ name: "b", pos: null }, { name: "a" })).toBeGreaterThan(0); // null: none
    // as the platform's folderOrder: lowercased, then as written, then by number
    expect(
      ["a1", "a_b", "B", "b"]
        .map((name, i) => ({ id: 4 - i, name }))
        .sort(byPlace)
        .map((x) => x.name),
    ).toEqual(["a1", "a_b", "B", "b"]);
    expect(byPlace({ id: 9, name: "x" }, { id: 2, name: "x" })).toBeGreaterThan(0);
  });
  it("each folder's place in the list from its top, a folder before those in it", () => {
    const order = folderOrder({
      folders: [
        f(1, "zeta", { pos: 1 }),
        f(2, "Alpha"),
        f(3, "personal", { pos: 0 }),
        f(4, "in", { parent: 3 }),
        f(5, "lost", { parent: 99 }),
      ],
      filed: {},
    });
    expect([...order.entries()].sort((x, y) => x[1] - y[1]).map(([id]) => id)).toEqual([3, 4, 1, 2, 5]);
  });
});
