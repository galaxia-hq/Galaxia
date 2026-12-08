// The list's view-model: what aside#agents draws, in its order, from a home and what is shown.
import { describe, expect, it } from "vitest";
import { buildList, type ActorRow, type FolderNode, type FoldNode, type GathererNode, type Node } from "./model";
import { ALONE_KEY, type ListView } from "./rows";
import { appListedOf } from "../core/api/testing";
import { actor, app, ctxOf, gatherer, viewOf } from "./testing";

/** A node, as its kind and key, and what is in it, so a list reads as an outline. */
function outline(n: Node): unknown {
  switch (n.kind) {
    case "gatherer":
      return [n.key, n.kids.map(outline)];
    case "folder":
      return [n.key, n.kids ? n.kids.map(outline) : n.peek.map(outline)];
    case "fold":
      return [n.says, n.kids.map(outline)];
    case "gf-folder":
      return [n.key, n.kids ? n.kids.map(outline) : null];
    case "alone":
      return [n.key, n.kids.map(outline)];
    case "alone-shut":
      return n.folds.map(outline);
    default:
      return n.key;
  }
}

describe("the list", () => {
  const crew = actor("g", "crew", { role: "coordinator" });
  const newer = actor("g", "new", { created: 5 }),
    older = actor("g", "old", { created: 1, status: "running" });
  const inFolder = actor("g", "inf", { created: 3 }),
    closed = actor("g", "shut", { status: "closed", last: 50 }),
    saved = actor("g", "kept", { status: "closed", last: 60 });
  const t1 = actor("g", "t1", { created: 4, status: "asking" }),
    t2 = actor("g", "t2", { created: 2 });
  const g = gatherer("g", [crew, newer, older, inFolder, closed, saved, t1, t2]);
  const home = {
    gatherers: [g],
    folders: { g: { folders: [{ id: 1, parent: null, name: "F" }], filed: { inf: 1 } } },
    saved: { g: { kept: "2026-01-01" } },
    tasks: { g: { tasks: [{ id: 9, name: null }], tasked: { t1: 9, t2: 9, "app:i1": 9 } } },
  };
  const apps = { g: [app("g", "i1"), app("g", "i2")] };

  it("draws a gatherer's coordinator agent, folders, open rows, apps, then its folds -- a task once, where it comes", () => {
    const m = buildList(ctxOf(home, { apps }), viewOf());
    expect(m.top.map(outline)).toEqual([
      [
        "g",
        [
          "g/crew",
          ["g/folder:1", []], // folded: none of it open in a pane
          "g/new",
          "g/task:9",
          "g/old",
          "g/app:i2", // the apps: after the open actors (i1 is in the task)
          ["1 saved", []],
          ["1 closed", []],
        ],
      ],
    ]);
    const task = (m.top[0] as GathererNode).kids[3];
    expect(task).toMatchObject({
      kind: "task",
      first: "t1",
      what: "2 actors, 1 app",
      status: ["asking", "Waiting for you"],
    });
    expect((m.top[0] as GathererNode).kids[0]).toMatchObject({ group: "Coordinator agent", coordinator: true });
    expect((m.top[0] as GathererNode).counts).toMatchObject({ asking: 1, running: 1 });
  });

  it("draws a lead at its folder's top, as any coordinator agent, and folds it away as one (step 26)", () => {
    const lead = actor("g", "p", { role: "coordinator", over: "folder:1", lead: true, created: 2 });
    const sub = actor("g", "s1", { created: 3 });
    const crewOf2 = actor("g", "c2", { role: "coordinator", over: "folder:2" });
    const led = {
      gatherers: [gatherer("g", [lead, sub, crewOf2])],
      folders: {
        g: {
          folders: [
            { id: 1, parent: null, name: "Lead" },
            { id: 2, parent: null, name: "Team" },
          ],
          filed: { s1: 1 },
        },
      },
    };
    const view = viewOf({ foldersOpen: new Set(["g\u00001", "g\u00002"]) });
    const kids = (buildList(ctxOf(led), view).top[0] as GathererNode).kids;
    expect(kids.map(outline)).toEqual([
      ["g/folder:1", ["g/p", "g/s1"]], // the lead at its folder's top, then its subagents -- no longer where it is filed
      ["g/folder:2", ["g/c2"]], // (a coordinator agent the user started: the same)
    ]);
    const [top] = (kids[0] as FolderNode).kids!;
    expect(top).toMatchObject({ kind: "actor", group: "Coordinator agent", coordinator: true });
    // folded, a folder's coordinator agent folds away with the rest -- never a face on its line -- unless it is open
    // in a pane, as its actors are: a lead's as any
    const peeks = (view: ListView) =>
      ((buildList(ctxOf(led), view).top[0] as GathererNode).kids as FolderNode[])
        .slice(0, 2)
        .map((f) => [f.kids, f.peek.map((r) => r.key)]);
    expect(peeks(viewOf())).toEqual([
      [null, []],
      [null, []],
    ]);
    expect(
      peeks(
        viewOf({
          open: [
            ["g", "c2"],
            ["g", "p"],
          ],
        }),
      ),
    ).toEqual([
      [null, ["g/p"]],
      [null, ["g/c2"]],
    ]);
    // ordinary again (its folder gone): back where it is filed, an actor among the others
    const after = {
      gatherers: [gatherer("g", [actor("g", "p", { created: 2 }), sub])],
      folders: { g: { folders: [], filed: {} } },
    };
    expect((buildList(ctxOf(after), viewOf()).top[0] as GathererNode).kids.map(outline)).toEqual(["g/s1", "g/p"]);
  });

  it("folds a group's coordinator agent away with the group, open in a pane or not", () => {
    for (const open of [[], [["g", "crew"]]] as ListView["open"][]) {
      const box = buildList(ctxOf(home, { apps }), viewOf({ collapsed: new Set(["g"]), open })).top[0] as GathererNode;
      expect(box).toMatchObject({ open: false, kids: [] });
    }
  });

  it("opens folds and folders as the reader left them; folded, keeps those open in a pane in view", () => {
    const view = viewOf({
      foldersOpen: new Set(["g\u00001"]),
      foldOpen: { Closed: new Set(["g"]), Saved: new Set() },
      open: [["g", "kept"]],
    });
    const kids = (buildList(ctxOf(home, { apps }), view).top[0] as GathererNode).kids;
    expect(kids.map(outline)).toEqual([
      "g/crew",
      ["g/folder:1", ["g/inf"]],
      "g/new",
      "g/task:9",
      "g/old",
      "g/app:i2",
      ["1 saved", ["g/kept"]], // folded, but open in a pane
      ["1 closed", ["g/shut"]],
    ]);
    const peek = (kids[6] as FoldNode).kids[0] as ActorRow;
    expect(peek).toMatchObject({ group: "Saved", open: true, saved: true });
  });

  it("marks the row in focus, those open, the one being named, and the selection", () => {
    const view = viewOf({
      focused: ["g", "new"],
      selected: ["g", "new"],
      open: [
        ["g", "new"],
        ["g", "old"],
      ],
      renaming: { g: "g", c: "old" },
      picks: { g: "g", cs: new Set(["new", "old"]) },
      tab: (k) => (k === "g\u0000new" ? { n: 2, here: true } : null),
    });
    const m = buildList(ctxOf(home, { apps }), view);
    const rows = (m.top[0] as GathererNode).kids.filter((n): n is ActorRow => n.kind === "actor");
    const by = Object.fromEntries(rows.map((r) => [r.a.channel, r]));
    expect(by.new).toMatchObject({
      current: true,
      open: false,
      picked: true,
      checked: true,
      tab: { n: 2, here: true },
    });
    expect(by.old).toMatchObject({ current: false, open: true, naming: true });
    expect((m.top[0] as GathererNode).picking).toBe(true);
    // this page's own pane out of sight: neither in focus nor open
    const away = buildList(ctxOf(home, { apps }), { ...view, away: true });
    const own = (away.top[0] as GathererNode).kids.find((n) => n.kind === "actor" && n.a.channel === "new");
    expect(own).toMatchObject({ current: false, open: false });
  });

  it("says each row's line: its name, else what it was asked, else nothing yet", () => {
    const named = actor("h", "n", { name: { text: "Parser", by: "user" }, last_user_message: "fix it" });
    const asked = actor("h", "a", { last_user_message: "line one\nline two" });
    const m = buildList(ctxOf({ gatherers: [gatherer("h", [named, asked, actor("h", "x")])] }), viewOf());
    const labels = (m.top[0] as GathererNode).kids.map((n) => (n as ActorRow).label);
    expect(labels).toEqual([
      { text: "Parser", cls: "" },
      { text: "line one", cls: "unnamed" },
      { text: "No message yet", cls: "none" },
    ]);
  });

  it("puts gatherers in their folders of gatherers, groups placed inside another's folder, and hidden ones aside", () => {
    const a = gatherer("a", [actor("a", "1")]),
      b = gatherer("b", [actor("b", "2")]),
      c = gatherer("c", [actor("c", "3")]),
      h = gatherer("h", [actor("h", "4")]);
    const ctx = ctxOf({
      gatherers: [a, b, c, h],
      gatherer_folders: { folders: [{ id: 5, parent: null, name: "Work" }], filed: { a: 5 } },
      places: { c: { in: "b", folder: null } },
      merged: true,
      hiding: { h: "hidden" },
    });
    const m = buildList(ctx, viewOf({ collapsed: new Set(["a"]) }));
    expect(m.top.map(outline)).toEqual([
      ["//folder:5", [["a", []]]],
      ["b", [["c", ["c/3"]], "b/2"]], // placed groups: after the box's folders, before its actors
    ]);
    expect(((m.top[1] as GathererNode).kids[0] as GathererNode).nested).toBe(true);
    expect(m.hidden.map((x) => [x.title, x.hidden])).toEqual([["h", true]]);
    expect(m.visible.map((x) => x.name)).toEqual(["a", "b", "c"]);
    const folded = buildList(ctx, viewOf({ gfFolded: new Set([5]) }));
    expect(folded.top.map(outline)[0]).toEqual(["//folder:5", null]);
  });

  it("makes a gatherer's row draggable only where it has somewhere to go", () => {
    const a = gatherer("a", [actor("a", "1")]),
      b = gatherer("b", [actor("b", "2")]),
      lone = gatherer("self:c", [actor("self:c", "c")], { alone: true });
    const draggable = (home: Parameters<typeof ctxOf>[0], name = "a") =>
      (buildList(ctxOf(home), viewOf()).top.find((n) => n.key === name) as GathererNode).draggable;
    // the home's one database: another group to merge it into, or none (a home of one group, an actor on its own beside it)
    expect(draggable({ gatherers: [a, b], merged: true })).toBe(true);
    expect(draggable({ gatherers: [a, lone], merged: true })).toBe(false);
    expect(draggable({ gatherers: [a, b], merged: true, hiding: { b: "hidden" } })).toBe(false);
    // a database per group: only into a folder of gatherers
    expect(draggable({ gatherers: [a, b] })).toBe(false);
    const gf = { folders: [{ id: 5, parent: null, name: "Work" }], filed: {} };
    expect(draggable({ gatherers: [a], gatherer_folders: gf })).toBe(true);
    expect(draggable({ gatherers: [a], merged: true, gatherer_folders: gf })).toBe(true);
  });

  it("lists the actors on their own closed in lines at the end, and the coordinator over everything at the top", () => {
    const shut = gatherer("self:a", [actor("self:a", "a", { status: "closed" })], { alone: true });
    const live = gatherer("self:b", [actor("self:b", "b")], { alone: true });
    const top = gatherer("self:c", [actor("self:c", "c", { role: "coordinator", over: "all" })], { alone: true });
    const m = buildList(ctxOf({ gatherers: [shut, live, top] }), viewOf());
    expect(m.top.map(outline)).toEqual([["self:b", ["self:b/b"]], [["1 closed", []]]]);
    expect(m.overAll).toMatchObject({ key: "self:c/c", label: { text: "Coordinates everything", cls: "none" } });
    expect(buildList(ctxOf({ gatherers: [] }), viewOf()).empty).toBe(
      "No groups yet. Make one with the folder button above.",
    );
    // closed, the coordinator over everything leaves the top for the closed line at the end, as an actor on its own
    const shutTop = gatherer("self:c", [actor("self:c", "c", { role: "coordinator", over: "all", status: "closed" })], {
      alone: true,
    });
    const closedTop = buildList(
      ctxOf({ gatherers: [shut, live, shutTop] }),
      viewOf({ foldOpen: { Closed: new Set([ALONE_KEY]), Saved: new Set() } }),
    );
    expect(closedTop.overAll).toBeNull();
    expect(closedTop.top.map(outline)).toEqual([["self:b", ["self:b/b"]], [["2 closed", ["self:a/a", "self:c/c"]]]]);
  });

  it("lists a coordinator agent closed or saved in its node's line, as any actor -- open, at its node's top", () => {
    const crew = actor("g", "crew", { role: "coordinator", status: "closed", last: 300 });
    const team = actor("g", "team", { role: "coordinator", over: "folder:1", status: "closed" });
    const shut = actor("g", "shut", { status: "closed", last: 200 });
    const ctx = ctxOf({
      gatherers: [gatherer("g", [crew, team, shut])],
      folders: { g: { folders: [{ id: 1, parent: null, name: "Team" }], filed: {} } },
    });
    const opened = viewOf({
      foldersOpen: new Set(["g\u00001"]),
      foldOpen: { Closed: new Set(["g", "g\u0000f1"]), Saved: new Set() },
    });
    const kids = (buildList(ctx, opened).top[0] as GathererNode).kids;
    expect(kids.map(outline)).toEqual([
      ["g/folder:1", [["1 closed", ["g/team"]]]], // its folder's coordinator agent, closed: in the folder's closed line
      ["2 closed", ["g/crew", "g/shut"]], // the group's, the latest first, its gold mark kept
    ]);
    expect((kids[1] as FoldNode).kids[0]).toMatchObject({ coordinator: true, group: "Closed" });
    // saved, in the saved line; open again, back at the top
    const saved = ctxOf({ gatherers: [gatherer("g", [crew, shut])], saved: { g: { crew: "2026-01-01" } } });
    expect((buildList(saved, viewOf()).top[0] as GathererNode).kids.map(outline)).toEqual([
      ["1 saved", []],
      ["1 closed", []],
    ]);
    const back = ctxOf({ gatherers: [gatherer("g", [{ ...crew, status: "idle" }, shut])] });
    expect((buildList(back, viewOf()).top[0] as GathererNode).kids.map(outline)).toEqual(["g/crew", ["1 closed", []]]);
  });

  it("draws a coordinator agent sharing a task with apps as that task's row, at its node's top, marked", () => {
    const crew = actor("g", "crew", { role: "coordinator" });
    const ctx = ctxOf(
      {
        gatherers: [gatherer("g", [crew, actor("g", "a1")])],
        tasks: { g: { tasks: [{ id: 7, name: null }], tasked: { crew: 7, "app:i1": 7 } } },
      },
      { apps: { g: [app("g", "i1"), app("g", "i2")] } },
    );
    const kids = (buildList(ctx, viewOf()).top[0] as GathererNode).kids;
    expect(kids.map(outline)).toEqual(["g/task:7", "g/a1", "g/app:i2"]); // its app with it, not on its own
    expect(kids[0]).toMatchObject({ kind: "task", coordinator: true, what: "1 actor, 1 app" });
  });

  it("shows a closed folder in its parent's closed line, all it holds under it once opened", () => {
    const b1 = actor("g", "b1", { status: "closed", last: 900 });
    const ctx = ctxOf({
      gatherers: [gatherer("g", [b1])],
      folders: {
        g: { folders: [{ id: 1, parent: null, name: "Done", closed: "1970-01-01T00:16:40Z" }], filed: { b1: 1 } },
      },
    });
    const view = viewOf({ foldOpen: { Closed: new Set(["g"]), Saved: new Set() } });
    const [fold] = (buildList(ctx, view).top[0] as GathererNode).kids as FoldNode[];
    expect(fold.says).toBe("1 closed");
    expect(fold.title).toBe("Hide the closed folders and actors");
    const folder = fold.kids[0] as FolderNode;
    expect(folder).toMatchObject({ closed: true, held: 1, kids: null });
    const opened = buildList(ctx, { ...view, foldersOpen: new Set(["g\u00001"]) });
    const inside = ((opened.top[0] as GathererNode).kids[0] as FoldNode).kids[0] as FolderNode;
    expect(inside.kids!.map(outline)).toEqual(["g/b1"]);
  });

  it("draws an agent in a task with its own executor alone, as its own row: an app with no panel is no item (25.3)", () => {
    const solo = actor("g", "solo", { created: 6 }),
      duo1 = actor("g", "d1", { created: 4 }),
      duo2 = actor("g", "d2", { created: 3 }),
      paired = actor("g", "pd", { created: 2 });
    const executor = (id: string) => app("g", id, { app: appListedOf("executor", { label: "Executor", panel: null }) });
    const pad = app("g", "p1", { app: appListedOf("notepad", { label: "Notepad", panel: "panel/index.html" }) });
    const ctx = ctxOf(
      {
        gatherers: [gatherer("g", [solo, duo1, duo2, paired])],
        tasks: {
          g: {
            tasks: [
              { id: 1, name: null },
              { id: 2, name: null },
              { id: 3, name: null },
            ],
            tasked: { solo: 1, "app:x1": 1, d1: 2, d2: 2, "app:x2": 2, pd: 3, "app:x3": 3, "app:p1": 3 },
          },
        },
      },
      { apps: { g: [executor("x1"), executor("x2"), executor("x3"), pad] } },
    );
    const kids = (buildList(ctx, viewOf()).top[0] as GathererNode).kids;
    // the agent and its executor alone: its own row, its task's key still its task's; two agents: a task of two
    // actors, no app said; an agent and an app with a panel: a task
    expect(kids.map(outline)).toEqual(["g/solo", "g/task:2", "g/task:3"]);
    expect(kids[0]).toMatchObject({ kind: "actor", task: "g\u0000t1", label: { text: "No message yet" } });
    expect(kids[1]).toMatchObject({ kind: "task", what: "2 actors" });
    expect(kids[2]).toMatchObject({ kind: "task", what: "1 actor, 1 app" });
  });

  it("(step 35) draws the start group's own folder as the list's top, and one of another group where it is filed", () => {
    const d1 = actor("default", "d1", { created: 5 }),
      g1 = actor("g", "g1", { created: 4 }),
      g2 = actor("g", "g2", { created: 3 });
    const ctx = ctxOf({
      start_group: "default",
      gatherers: [gatherer("default", [d1]), gatherer("g", [g1, g2])],
      nodes: [
        {
          id: "folder:1",
          kind: "folder",
          parent: "group:default",
          name: "Paper",
          hidden: null,
          closed: null,
          group: "g",
        },
      ],
      items: { g2: "folder:1" },
    } as never);
    const list = buildList(ctx, viewOf({ foldersOpen: new Set(["default\u00001"]) }));
    expect(list.top.map((n) => n.key)).toEqual(["default/folder:1", "default/d1", "g"]); // no head for default
    const paper = list.top[0] as FolderNode;
    expect(paper.setting).toBe("g"); // its own setting, said by its name
    const [guest] = paper.kids as ActorRow[];
    expect([guest.key, guest.guest]).toEqual(["g/g2", "g"]); // g's, filed in default's folder, its group said
    const box = list.top[2] as GathererNode;
    expect(box.kids.map((n) => n.key)).toEqual(["g/g1"]); // not at g's top too
  });
});
