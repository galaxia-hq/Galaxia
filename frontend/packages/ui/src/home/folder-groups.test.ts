import { describe, expect, it } from "vitest";
import { saysGroup, startGroupOf, topGroup } from "./folder-groups";

const node = (id: string, parent: string | null, group?: string) => ({
  id,
  kind: (id.split(":")[0] as "folder" | "task") || "folder",
  parent,
  name: id,
  hidden: null,
  closed: null,
  ...(group ? { group } : {}),
});

describe("a folder's group (step 35): what starts in it gets, nothing more", () => {
  const home = {
    start_group: "default",
    nodes: [
      node("folder:1", null, "g"),
      node("folder:2", "folder:1", "h"),
      node("folder:3", "folder:2"),
      node("folder:4", null),
      node("folder:5", "folder:1", "self:"),
      node("task:9", "folder:3"),
    ],
  };

  it("starts in the nearest setting above, else the start group", () => {
    expect(
      ["folder:3", "folder:2", "folder:1", "folder:4", "folder:5", "task:9", "all", null].map((n) =>
        startGroupOf(home, n),
      ),
    ).toEqual(["h", "h", "g", "default", "self:", "h", "default", "default"]);
    expect([topGroup({}), topGroup({ start_group: "." }), topGroup({ start_group: " lab " })]).toEqual([
      "default",
      "self:",
      "lab",
    ]);
  });

  it("says an item's group where it differs from what starts where it is filed", () => {
    expect(saysGroup(home, "g", "folder:1")).toBe(false);
    expect(saysGroup(home, "g", "folder:3")).toBe(true); // (h's there)
    expect(saysGroup(home, "default", null)).toBe(false);
    expect(saysGroup(home, "self:c5", "folder:5")).toBe(false); // on its own where things start on their own
    expect(saysGroup(home, "self:c5", null)).toBe(true);
  });
});
