// The rail's view-model: what nav#rail draws, in its order, from a home, the list's view and the rail's own -- (DESIGN.md
// 44.8) the apps open, then one tree from the list's top of the agents, as the list's (step 35).
import { describe, expect, it } from "vitest";
import { buildRail, type RailView, type RNode } from "./rail-model";
import { appListedOf } from "../core/api/testing";
import { actor, app, ctxOf, gatherer, viewOf } from "./testing";

/** A node as its key, and what is in it, so a rail reads as an outline. */
function outline(n: RNode): unknown {
  switch (n.kind) {
    case "folder":
    case "here":
      return [n.key, n.kids.map(outline)];
    case "fold":
      return `[${n.says}]`;
    case "app-kind":
      return [n.key, n.kids.map(outline)];
    case "none":
      return `(${n.text})`;
    default:
      return n.key;
  }
}
const railOf = (more: Partial<RailView> = {}): RailView => ({
  show: { folders: false, saved: false, closed: false },
  busyFolded: new Set(),
  at: null,
  dragging: false,
  ...more,
});

describe("the rail", () => {
  const crew = actor("g", "crew", { role: "coordinator" });
  const busy = actor("g", "busy", { created: 5, status: "running" }),
    idle = actor("g", "idle", { created: 4 });
  const shut = actor("g", "shut", { status: "closed", last: 50 }),
    kept = actor("g", "kept", { status: "closed", last: 60 });
  const t1 = actor("g", "t1", { created: 3, status: "asking" }),
    t2 = actor("g", "t2", { created: 2 });
  const g = gatherer("g", [crew, busy, idle, shut, kept, t1, t2]);
  const home = {
    gatherers: [g],
    tree: {
      folders: [
        { id: 1, parent: null, name: "Busy" },
        { id: 2, parent: null, name: "Quiet" },
        { id: 3, parent: 1, name: "Inner" },
      ],
      filed: { busy: 3, shut: 2 },
    },
    saved: { g: { kept: "2026-01-01" } },
    tasks: { tasks: [{ id: 9, name: null }], tasked: { t1: 9, t2: 9, "app:i1": 9 } }, // (i1's own agents)
  };
  const apps = { g: [app("g", "i1")] };

  it("(44.8) draws the apps over the agents; the top: its busy folders open, its tiles -- its coordinator agent first", () => {
    const m = buildRail(ctxOf(home, { apps }), viewOf(), railOf());
    expect(m.apps.map(outline)).toEqual(["t:g/9"]); // i1 and its own agents: its task's tile, drawn as its app
    expect(m.nodes.map(outline)).toEqual([
      "a:g/crew", // its group's coordinator agent, at the top's top
      "a:g/idle",
      "a:g/t1", // an app's own agents: each its own tile, as any agent
      "a:g/t2",
      // (step 35) the top's folders under its tiles -- busy, open; Quiet (only a closed actor in it) left out, as are
      // the saved and closed lines
      ["f:1", [["f:3", ["a:g/busy"]]]],
    ]);
    expect(m.foot).toBe(true);
    expect(m.apps[0]).toMatchObject({
      n: 3,
      dot: true,
      what: "2 actors, 1 app",
      first: "t1",
      face: null,
      faceApp: { id: "i1" },
    });
    expect(m.nodes[4]).toMatchObject({ card: "\u0000folder:1", g: { name: "g" } });
  });

  it("draws an agent in a task with its own executor alone as its own tile, the executor none (25.3)", () => {
    const solo = actor("g", "solo", { created: 6 });
    const executor = app("g", "x1", { app: appListedOf("executor", { label: "Executor", panel: null }) });
    const ctx = ctxOf(
      {
        gatherers: [gatherer("g", [solo, t1, t2])],
        tasks: {
          tasks: [
            { id: 1, name: null },
            { id: 9, name: null },
          ],
          tasked: { solo: 1, "app:x1": 1, t1: 9, t2: 9 },
        },
      },
      { apps: { g: [executor] } },
    );
    const m = buildRail(ctx, viewOf(), railOf());
    expect(m.nodes.map(outline)).toEqual(["a:g/solo", "a:g/t1", "a:g/t2"]);
    // (an executor: no panel, no tile; t1 and t2's task, of an app with none, its tile over the agents, their faces)
    expect(m.apps.map(outline)).toEqual(["t:g/9"]);
    expect(m.apps[0]).toMatchObject({ faceApp: null, face: t1, n: 2 });
  });

  it("draws an app with its own agents as its app's face alone: no agent's face, no count of what it holds", () => {
    const mail = app("g", "m1", { title: "Inbox" });
    const ctx = ctxOf(
      {
        gatherers: [gatherer("g", [t1, t2])],
        tasks: { tasks: [{ id: 9, name: null }], tasked: { t1: 9, t2: 9, "app:m1": 9 } },
      },
      { apps: { g: [mail] } },
    );
    const tile = buildRail(ctx, viewOf(), railOf()).apps.find((n) => n.kind === "task");
    expect(tile).toMatchObject({ face: null, faceApp: { id: "m1" }, n: 3, dot: true });
  });

  it("shows every folder, and its saved and closed lines, as its foot says; a busy folder folded by the reader", () => {
    const show = { folders: true, saved: true, closed: true };
    const m = buildRail(ctxOf(home, { apps }), viewOf(), railOf({ show, busyFolded: new Set(["1", "2"]) }));
    // its saved line (no closed one: Quiet's actor is in Quiet), its coordinator agent, its tiles, its folders -- Busy
    // folded by the reader in the rail
    expect(m.nodes.map(outline)).toEqual([
      "[1 saved]",
      "a:g/crew",
      "a:g/idle",
      "a:g/t1",
      "a:g/t2",
      ["f:1", []],
      ["f:2", []],
    ]);
    expect(m.forget).toEqual(["2"]); // Quiet is busy no more: forgotten
    expect(m.nodes[0]).toMatchObject({ kind: "fold", name: "Saved", foldKey: "top", shown: false });
  });

  it("lists a closed coordinator agent in its box's closed line", () => {
    const closed = { ...home, gatherers: [gatherer("g", [{ ...crew, status: "closed", last: 70 }, idle, shut])] };
    const show = { folders: false, saved: false, closed: true };
    const m = buildRail(
      ctxOf(closed, { apps }),
      viewOf({ foldOpen: { Closed: new Set(["top"]), Saved: new Set() } }),
      railOf({ show }),
    );
    // (shut is in its folder; t1 and t2 gone, i1 an app of its own again)
    expect(m.nodes.map(outline)).toEqual(["[1 closed]", "a:g/crew", "a:g/idle"]);
    expect(m.apps.map(outline)).toEqual(["o:g/i1"]);
  });

  it("(44.8) draws an app's several windows as one tile, how many on it, their tiles after it while open", () => {
    const two = { g: [app("g", "i1"), app("g", "i2", { title: "Docs" })] };
    const folded = buildRail(ctxOf(home, { apps: two }), viewOf(), railOf());
    expect(folded.apps.map(outline)).toEqual([["k:notepad", []]]);
    expect(folded.apps[0]).toMatchObject({
      kind: "app-kind",
      n: 2,
      label: "Notepad",
      status: ["asking", "Waiting for you"],
    });
    const open = buildRail(ctxOf(home, { apps: two }), viewOf({ appKindsOpen: new Set(["notepad"]) }), railOf());
    expect(open.apps.map(outline)).toEqual([["k:notepad", ["o:g/i2", "t:g/9"]]]); // (Docs, then the task's name)
  });

  it("(44.8) keeps an open app after all its agents close", () => {
    const done = {
      ...home,
      gatherers: [gatherer("g", [crew, { ...t1, status: "closed" }, { ...t2, status: "closed" }])],
    };
    expect(buildRail(ctxOf(done, { apps }), viewOf(), railOf()).apps.map(outline)).toEqual(["t:g/9"]);
  });

  it("lists a closed line's newest 20 open, its Show more under them", () => {
    const many = Array.from({ length: 23 }, (_, i) => actor("g", `c${i}`, { status: "closed", last: 1000 - i }));
    const m = buildRail(
      ctxOf({ gatherers: [gatherer("g", many)] }),
      viewOf({ foldOpen: { Closed: new Set(["top"]), Saved: new Set() } }),
      railOf({ show: { folders: false, saved: false, closed: true } }),
    );
    expect(m.nodes.map(outline)).toEqual([
      "[23 closed]",
      ...many.slice(0, 20).map((a) => `a:g/${a.channel}`),
      "more:/Closed",
    ]);
    expect(m.nodes[21]).toMatchObject({ kind: "more", foldKey: "top", more: 3 });
  });

  it("drilled into a folder: the path over it, Up to the folder it is in, then what is in it", () => {
    const m = buildRail(ctxOf(home, { apps }), viewOf(), railOf({ at: { f: 3 } }));
    expect(m.nodes.map(outline)).toEqual([["here:3", ["a:g/busy"]]]);
    expect(m.apps).toEqual([]); // (44.8: drilled in, that folder's agents alone)
    expect(m.nodes[0]).toMatchObject({
      name: "Inner",
      up: "Up: Busy",
      upAt: { f: 1 },
      steps: [{ name: "Busy", at: { f: 1 } }],
    });
    expect(buildRail(ctxOf(home, { apps }), viewOf(), railOf({ at: { f: 1 } })).nodes[0]).toMatchObject({
      up: "Up: the list's top",
      upAt: null,
      steps: [],
    });
    // gone: the list's top
    const gone = buildRail(ctxOf(home, { apps }), viewOf(), railOf({ at: { f: 77 } }));
    expect(gone.nodes.map(outline)[0]).toBe("a:g/crew");
  });

  it("an actor on its own as any tile, where it is filed; closed, in its box's closed line, as its foot says", () => {
    const lone = gatherer("self:x", [actor("self:x", "x", { status: "closed", last: 99 })], { alone: true });
    const both = { ...home, gatherers: [g, lone], merged: true };
    expect(buildRail(ctxOf(both), viewOf(), railOf()).nodes.map(outline)).not.toContain("a:self:x/x");
    const m = buildRail(
      ctxOf(both),
      viewOf({ foldOpen: { Closed: new Set(["top"]), Saved: new Set() } }),
      railOf({ show: { folders: false, saved: false, closed: true } }),
    );
    expect(m.nodes.map(outline).slice(0, 2)).toEqual(["[1 closed]", "a:self:x/x"]);
  });

  it("an actor's tile: who it is, and whether it is the one shown, open beside, or selected", () => {
    const view = viewOf({
      focused: ["g", "idle"],
      open: [["g", "busy"]],
      picks: { g: "g", cs: new Set(["idle", "busy"]) },
    });
    const m = buildRail(ctxOf(home, { apps }), view, railOf());
    expect(m.nodes.find((n) => n.key === "a:g/idle")).toMatchObject({
      current: true,
      open: false,
      checked: true,
      card: "g\u0000idle",
      name: { text: "No message yet", cls: "none" },
    });
    expect(m.nodes.find((n) => n.key === "a:g/crew")).toMatchObject({
      name: { text: "Coordinator agent", cls: "none" },
    });
    expect(buildRail(ctxOf({ gatherers: [] }), viewOf(), railOf())).toMatchObject({
      nodes: [{ kind: "none", text: "No actors yet" }],
      foot: false,
    });
  });
});
