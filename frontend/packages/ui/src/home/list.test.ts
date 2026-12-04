import { describe, expect, it } from "vitest";
import { listFrom, listViews, viewsOf, withGroupTree, withMark, withTitle, type ListNode } from "./list";

const views = {
  folders: {
    g: {
      folders: [
        { id: 2, parent: 1, name: "Inner", closed: null },
        { id: 1, parent: null, name: "Top", closed: null },
      ],
      filed: { a1: 2, a2: 1, "app:w1": 1 },
    },
  },
  gatherer_folders: { folders: [{ id: 7, parent: null, name: "Shelf" }], filed: { k: 7 } },
  places: { h: { in: "g", folder: 1 } },
  tasks: { g: { tasks: [{ id: 4, name: "Pair" }], tasked: { a2: 4, "app:w1": 4 } } },
  titles: { g: "Lab" },
  hiding: { g: "hidden", "groups:7": "shown", "folder:1": "hidden" },
};

describe("the list's tree as the home gives it (nodes, items), and its views", () => {
  it("are each other's other way: the views made of the tree made of them", () => {
    const tree = listFrom(views);
    expect(tree.items).toEqual({ a1: "folder:2", a2: "task:4", "app:w1": "task:4" });
    expect(tree.nodes.find((n) => n.id === "task:4")?.parent).toBe("folder:1"); // where its first item is
    expect(viewsOf(tree.nodes, tree.items)).toEqual({
      ...views,
      gatherer_folders: { folders: [{ id: 7, parent: null, name: "Shelf" }], filed: { k: 7 } },
    });
  });

  it("are made once a home, again when its nodes or items change", () => {
    const home = listFrom(views);
    expect(listViews(home)).toBe(listViews(home));
    expect(listViews({ ...home, items: { ...home.items } })).not.toBe(listViews(home));
  });

  it("change as the page changes a group's folders at once: a task's items with their task, one no longer filed out", () => {
    const home = listFrom(views);
    const got = withGroupTree(home, "g", (t) => {
      t.filed.a2 = 2; // a task's item filed: the task there
      delete t.filed.a1; // at the group's top
      t.folders.push({ id: 8, parent: null, name: "New", closed: null });
    });
    expect(got.nodes.find((n) => n.id === "task:4")?.parent).toBe("folder:2");
    expect(got.items.a1).toBeUndefined();
    expect(got.nodes.find((n) => n.id === "folder:8")).toMatchObject({ parent: "group:g", name: "New" });
    expect(got.nodes.find((n) => n.id === "folder:1")?.hidden).toBe("hidden"); // what the page didn't change, kept
    const of = withGroupTree(home, null, (t) => {
      delete t.filed.k;
    });
    expect(viewsOf(of.nodes, of.items).gatherer_folders.filed).toEqual({});
  });

  it("marks and titles as the platform will: a group's, a folder of groups' by its key", () => {
    const home = listFrom(views);
    const node = (nodes: ListNode[], id: string) => nodes.find((n) => n.id === id);
    expect(node(withMark(home, "groups:7", "").nodes, "folder:7")?.hidden).toBeNull();
    expect(node(withMark(home, "other", "hidden").nodes, "group:other")?.hidden).toBe("hidden");
    expect(node(withTitle(home, "g", "Bench").nodes, "group:g")?.name).toBe("Bench");
    expect(viewsOf(withTitle(home, "g", "").nodes, home.items).titles).toEqual({});
  });
});
