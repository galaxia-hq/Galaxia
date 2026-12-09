// Each group's apps as the list knows them: taken from the home it follows (its `instances`, by `app_groups`), read of
// the host after its own acts -- whichever was read later on the server kept.
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { PageHome } from "./link";

const asked = vi.fn<(g: string) => Promise<unknown>>();
const state: { home: Partial<PageHome> | null } = { home: null };
vi.mock("./link", () => ({
  L: {
    appHost: {
      found: () => [{ name: "notepad" }],
      loaded: () => Promise.resolve(),
      groupApps: (g: string) => asked(g),
    },
  },
  S: () => state,
  inPane: () => false,
  snap: () => false,
}));
const drawn = vi.fn();
vi.mock("./list", () => ({ renderAgents: () => drawn() }));
vi.mock("./seen", () => ({ takeTree: () => false }));
vi.mock("./tasks", () => ({ hasPanel: () => true }));
vi.mock("./calls", () => ({ as: (x: unknown) => x }));

import { appsFromHome, appsKnown, readApps } from "./apps";

const inst = (id: string, gatherer: string, more: Record<string, unknown> = {}) => ({
  id,
  app: "notepad",
  gatherer,
  folder: null,
  title: id,
  data: {},
  name: "",
  ...more,
});
/** A home of groups g and lab, read on the server at `now`, its open instances each with its agents attached. */
const homeOf = (now: number, open: ReturnType<typeof inst>[], attached: Record<string, string[]> = {}) =>
  ({
    now,
    nodes: [],
    items: {},
    gatherers: [
      { name: "g", agents: [] },
      { name: "lab", agents: [] },
    ],
    app_groups: Object.fromEntries(open.map((i) => [i.id, i.gatherer])),
    instances: Object.fromEntries(open.map((i) => [i.id, { ...i, attached: attached[i.id] || [] }])),
  }) as unknown as PageHome;

describe("a group's apps, from the home the list follows", () => {
  beforeEach(() => {
    appsKnown.clear();
    asked.mockReset();
    drawn.mockReset();
  });

  it("takes each group's instances, their agents attached apart, every group known -- one with none, none", () => {
    const home = homeOf(100, [inst("n1", "g"), inst("x1", "g", { agent: "a2" }), inst("n2", "lab")], { n1: ["a1"] });
    expect(appsFromHome(home)).toBe(true);
    expect(appsKnown.get("g")).toEqual({
      instances: [inst("n1", "g"), inst("x1", "g", { agent: "a2" })],
      attached: { n1: ["a1"], x1: [] },
    });
    expect(appsKnown.get("lab")).toEqual({ instances: [inst("n2", "lab")], attached: { n2: [] } });
    expect(asked).not.toHaveBeenCalled(); // (nothing read)
  });

  it("takes them again as the home changes: one closed gone, one attached, one moved to the group it is in now", () => {
    appsFromHome(homeOf(100, [inst("n1", "g"), inst("n2", "lab")]));
    const moved = homeOf(110, [inst("n1", "g")], { n1: ["a1", "a2"] });
    moved.app_groups = { n1: "lab" }; // (moved with its task: the home's group for it, its own word behind)
    appsFromHome(moved);
    expect(appsKnown.get("g")).toEqual({ instances: [], attached: {} });
    expect(appsKnown.get("lab")).toEqual({ instances: [inst("n1", "lab")], attached: { n1: ["a1", "a2"] } });
  });

  it("keeps a group's apps read after the home over it, and takes a home read after them", async () => {
    state.home = homeOf(100, [inst("n1", "g")]);
    appsFromHome(state.home as PageHome);
    asked.mockResolvedValue({ instances: [inst("n1", "g"), inst("n3", "g")], attached: { n3: ["a1"] }, now: 200 });
    await readApps("g", true); // (an app opened into a task: read at once)
    expect(appsKnown.get("g")!.instances.map((i) => i.id)).toEqual(["n1", "n3"]);
    expect(drawn).toHaveBeenCalledOnce();
    appsFromHome(homeOf(150, [inst("n1", "g")])); // read on the server before it: not taken
    expect(appsKnown.get("g")!.instances.map((i) => i.id)).toEqual(["n1", "n3"]);
    expect(appsKnown.get("lab")).toEqual({ instances: [], attached: {} }); // (its other groups' are)
    appsFromHome(homeOf(250, [inst("n1", "g")])); // read after it: taken
    expect(appsKnown.get("g")!.instances.map((i) => i.id)).toEqual(["n1"]);
  });

  it("does not take a read made before the home it has", async () => {
    state.home = homeOf(300, [inst("n1", "g")]);
    appsFromHome(state.home as PageHome);
    asked.mockResolvedValue({ instances: [], attached: {}, now: 290 }); // (asked before n1 opened, answered after)
    await readApps("g", true);
    expect(appsKnown.get("g")!.instances.map((i) => i.id)).toEqual(["n1"]);
    expect(drawn).not.toHaveBeenCalled();
  });

  it("takes nothing of a home without `instances` (a platform before them): read as the list is drawn", () => {
    const home = homeOf(100, [inst("n1", "g")]);
    delete (home as { instances?: unknown }).instances;
    expect(appsFromHome(home)).toBe(false);
    expect(appsKnown.size).toBe(0);
  });
});
