// A group's apps as the page knows them: taken from the home it follows (its `instances`, by `app_groups`) where none
// were read since -- a tab's map of a group not shown yet, a group whose instance closed -- and the instances a working
// agent is attached to, from it too.
import { beforeEach, describe, expect, it, vi } from "vitest";

const { asked, drawn, state, frames } = vi.hoisted(() => ({
  asked: vi.fn<(g: string) => Promise<unknown>>(),
  drawn: vi.fn(),
  state: { home: null } as { home: Record<string, unknown> | null },
  frames: { apps: [] as { instance: { id: string } }[] },
}));
vi.mock("./common", () => ({ renderAgents: () => drawn(), snap: () => false, state, frames }));
vi.mock("../apps/host", () => ({
  found: () => [{ name: "notepad" }],
  loaded: () => Promise.resolve(),
  groupApps: (g: string) => asked(g),
  named: () => ({ name: "notepad", panel: {} }),
}));

import { appClosed, appsFromHome, appsGone, attachedHere, readApps } from "./group-apps";
import { appsKnown } from "../../core/model/home-read";
import type { PageHome } from "../../core/page/types";

const inst = (id: string, gatherer: string) => ({
  id,
  app: "notepad",
  gatherer,
  folder: null,
  title: id,
  data: {},
  name: "",
});
const homeOf = (now: number, open: ReturnType<typeof inst>[], attached: Record<string, string[]> = {}) => ({
  now,
  nodes: [],
  items: {},
  gatherers: [
    { name: "g", agents: [] },
    { name: "lab", agents: [] },
  ],
  app_groups: Object.fromEntries(open.map((i) => [i.id, i.gatherer])),
  instances: Object.fromEntries(open.map((i) => [i.id, { ...i, attached: attached[i.id] || [] }])),
});
const flush = () => new Promise((r) => setTimeout(r, 0));

describe("a group's apps, from the page's home", () => {
  beforeEach(() => {
    appsKnown.clear();
    asked.mockReset();
    drawn.mockReset();
  });

  it("takes a group's from the home without reading them, and draws the page again once", async () => {
    state.home = homeOf(100, [inst("n1", "g"), inst("n2", "lab")], { n1: ["a1"] });
    expect(appsFromHome("g")).toBe(true);
    expect(appsKnown.get("g")).toEqual({ instances: [inst("n1", "g")], attached: { n1: ["a1"] } });
    expect(appsKnown.has("lab")).toBe(false); // (that group's alone)
    await flush();
    expect(drawn).toHaveBeenCalledOnce();
    expect(appsFromHome("g")).toBe(true); // the same again: not drawn again
    await flush();
    expect(drawn).toHaveBeenCalledOnce();
    expect(asked).not.toHaveBeenCalled();
  });

  it("says the agents' instances as the home has them", () => {
    state.home = homeOf(100, [inst("n1", "g"), inst("n2", "g"), inst("n3", "lab")], { n1: ["a1"], n3: ["a1"] });
    expect(attachedHere("g", "a1")!.map((i) => i.id)).toEqual(["n1"]);
    expect(attachedHere("g", "a2")).toEqual([]);
  });

  it("keeps a read made after the home over it", async () => {
    state.home = homeOf(100, [inst("n1", "g")]);
    asked.mockResolvedValue({ instances: [inst("n1", "g"), inst("n3", "g")], attached: {}, now: 200 });
    await readApps("g", true); // (an app opened: read at once)
    appsFromHome("g", homeOf(150, [inst("n1", "g")]) as unknown as PageHome); // read before it: not taken
    expect(appsKnown.get("g")!.instances.map((i) => i.id)).toEqual(["n1", "n3"]);
    appsFromHome("g", homeOf(250, [inst("n1", "g")]) as unknown as PageHome);
    expect(appsKnown.get("g")!.instances.map((i) => i.id)).toEqual(["n1"]);
  });

  it("takes a group whose instance closed from the next home, reading nothing", () => {
    const first = homeOf(1000, [inst("n1", "g"), inst("n2", "g")]); // (after the reads above: the page's clock)
    state.home = first;
    appsFromHome("g");
    appsGone(first as unknown as PageHome);
    const next = homeOf(1010, [inst("n1", "g")]);
    appsGone(next as unknown as PageHome);
    expect(appsKnown.get("g")!.instances.map((i) => i.id)).toEqual(["n1"]);
    expect(asked).not.toHaveBeenCalled();
  });

  it("reads them of a home without `instances` (a platform before them)", async () => {
    state.home = { ...homeOf(100, [inst("n1", "g")]), instances: undefined };
    expect(appsFromHome("g")).toBe(false);
    expect(attachedHere("g", "a1")).toBeNull();
    const before = homeOf(100, [inst("n1", "g")]),
      after = homeOf(110, []);
    delete (before as { instances?: unknown }).instances;
    delete (after as { instances?: unknown }).instances;
    appsKnown.set("g", { instances: [inst("n1", "g")], attached: {} });
    asked.mockResolvedValue({ instances: [], attached: {}, now: 120 });
    appsGone(before as unknown as PageHome);
    appsGone(after as unknown as PageHome);
    await flush();
    expect(asked).toHaveBeenCalledWith("g");
  });
});

describe("an app closed, as the page's home says it", () => {
  beforeEach(() => {
    frames.apps = [];
  });

  it("is one its group's other instances are listed without", () => {
    state.home = homeOf(100, [inst("n1", "g"), inst("n2", "lab")]);
    expect(appClosed("g", "gone1")).toBe(true);
    expect(appClosed("g", "n1")).toBe(false); // (open)
    expect(appClosed("lab", "n1")).toBe(false); // (open, in another group: moved there, not closed)
  });

  it("is not known of a group with none listed, nor of a home without them", () => {
    state.home = homeOf(100, [inst("n2", "lab")]);
    expect(appClosed("g", "gone1")).toBe(false); // (that group not read yet: as the host starts)
    state.home = { ...homeOf(100, [inst("n1", "g")]), app_groups: undefined };
    expect(appClosed("g", "gone1")).toBe(false); // (a platform before them)
    state.home = null;
    expect(appClosed("g", "gone1")).toBe(false);
  });

  it("is never one a panel of the page's shows: opened a moment ago, before the home brings it", () => {
    state.home = homeOf(100, [inst("n1", "g")]);
    frames.apps = [{ instance: { id: "new1" } }];
    expect(appClosed("g", "new1")).toBe(false);
    frames.apps = [];
    expect(appClosed("g", "new1")).toBe(true);
  });
});
