import { describe, expect, it } from "vitest";
import { guestsOf, startGroupOf, topGroup } from "./folder-groups";

const node = (id: string, parent: string | null, group?: string) => ({
  id,
  kind: (id.split(":")[0] as "folder" | "group" | "task") || "folder",
  parent,
  name: id,
  hidden: null,
  closed: null,
  ...(group ? { group } : {}),
});

describe("a folder's group (step 35)", () => {
  const home = {
    start_group: "default",
    nodes: [
      node("folder:1", "group:g"),
      node("folder:2", "folder:1", "h"),
      node("folder:3", "folder:2"),
      node("folder:4", null),
      node("folder:5", "group:g", "self:"),
      node("task:9", "folder:3"),
    ],
    items: { c1: "folder:3", c2: "folder:1", c3: "task:9", c4: "group:h", "app:x": "folder:2" },
    gatherers: [
      { name: "g", agents: [{ channel: "c1" }, { channel: "c2" }] },
      { name: "h", agents: [{ channel: "c3" }, { channel: "c4" }] },
      { name: "self:c5", alone: true, agents: [{ channel: "c5" }] },
    ],
    app_groups: { x: "h" },
  };

  it("starts in the nearest setting above, a group's own, else the start group", () => {
    expect(
      ["folder:3", "folder:2", "folder:1", "group:g", "folder:4", "folder:5", "task:9", null].map((n) =>
        startGroupOf(home, n),
      ),
    ).toEqual(["h", "h", "g", "g", "default", "self:", "h", "default"]);
    expect([topGroup({}), topGroup({ start_group: "." }), topGroup({ start_group: " lab " })]).toEqual([
      "default",
      "self:",
      "lab",
    ]);
  });

  it("finds what is filed under another group's node than its own, where", () => {
    const got = guestsOf(home);
    expect(Object.fromEntries(got.of)).toEqual({
      g: [
        { own: "h", item: "c3", folder: 3 }, // in a task in g's folder 3
        { own: "h", item: "app:x", folder: 2 },
      ],
    });
    expect([...got.items].sort()).toEqual(["app:x", "c3"]);
  });
});
