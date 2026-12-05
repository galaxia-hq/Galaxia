// relationships/ (step 15.3, as relationships/) and its marks, their own rules -- what the conformance suite cannot
// reach black-box yet: an app's instances without apps/ (a fake host of the apps: opened, named, attached into a task,
// detached, moved, closed, read back from the host's records, the home's own kept in galaxia.db), what the agent
// layer's changes of groups do to every part's rows (shared/store.ts's moveActors, mergeGroup, discardActor: UPDATE OR
// REPLACE, the tasks' own rules), the tasks grouped once, the coordinators' scopes, an actor's avatar given once,
// Python's habits.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import { Tree } from "../src/relationships/tree/walk.ts";
import { Avatars } from "../src/agents/avatars.ts";
import { compare } from "../src/shared/order.ts";
import { isoMicros } from "../src/shared/clock.ts";
import { linesOf, oneLine, quoted } from "../src/shared/text.ts";
import { whole } from "../src/shared/arguments.ts";
import { version } from "../src/shared/store.ts";
import { DatabaseSync } from "node:sqlite";
import { platform, type Row } from "./relationships_home.ts";

describe("an app's instances, kept by apps/ for relationships/", () => {
  it("opens one per folder, names it, attaches an agent into its task, detaches, moves, closes", async () => {
    const { places, apps, home } = platform();
    const ins = places.instances;
    const work = path.join(home, "work");
    fs.mkdirSync(work);
    const a = await ins.open("pad", "g", work);
    assert.equal(a.title, "work");
    assert.equal((await ins.open("pad", "g", work)).id, a.id, "one per folder: the same again");
    assert.equal((await ins.rename("g", a.id, "  Shopping   list ")).name, "Shopping list");
    await places.instanceAnswers.attach("g", a.id, "c1");
    assert.deepEqual(ins.agentsOf(a.id), ["c1"]);
    assert.deepEqual(places.tasksKept.of("g").tasked, { c1: 1, [`app:${a.id}`]: 1 }, "the app put in the agent's task");
    await places.instanceAnswers.detach("g", a.id, "c1");
    assert.deepEqual(ins.agentsOf(a.id), [], "taken out of the task: detached");
    assert.deepEqual(places.tasksKept.of("g").tasked, {});
    await ins.regroup("g", a.id, "h");
    await assert.rejects(ins.instance("g", a.id), /no such instance in g/);
    await ins.closeInstance("h", a.id);
    assert.equal(ins.get(a.id), null);
    assert.deepEqual(
      apps.recorded.map(([, kind, payload, channel]) => [kind, channel, payload.by ?? payload.group ?? payload.name]),
      [
        ["app_opened", null, "user"],
        ["app_named", null, "user"],
        ["app_attached", "c1", "task"],
        ["app_detached", "c1", "task"],
        ["app_regrouped", null, "h"],
        ["app_closed", null, "user"],
      ],
    );
    assert.deepEqual(apps.told, [
      [a.id, "c1", true],
      [a.id, "c1", false],
    ]);
  });

  it("reads a group's instances back from the host's records, once, and the home's own from galaxia.db", async () => {
    const opened = { id: "a".repeat(16), app: "pad", gatherer: "g", folder: null, title: "t", data: {}, name: "" };
    const gone = { ...opened, id: "b".repeat(16) };
    const at = (type: string, instance: string, payload: Row, channel?: string) => ({
      type,
      payload,
      properties: { app: "pad", instance, ...(channel ? { channel } : {}) },
    });
    const { places, agents } = platform({
      events: {
        g: [
          at("app_opened", opened.id, { instance: opened }),
          at("app_opened", gone.id, { instance: gone }),
          at("app_named", opened.id, { name: "Kept" }),
          at("app_attached", opened.id, { by: "user" }, "c1"),
          at("app_attached", opened.id, { by: "user" }, "c2"),
          at("app_detached", opened.id, { by: "user" }, "c2"),
          at("app_closed", gone.id, {}),
        ],
      },
    });
    const got = await places.instances.instancesOf("g");
    assert.deepEqual(
      got.map((i) => [i.id, i.name]),
      [[opened.id, "Kept"]],
    );
    assert.deepEqual(places.instances.agentsOf(opened.id), ["c1"]);
    await places.instances.instancesOf("g");
    assert.equal(agents.asked.filter(([op]) => op === "app_events").length, 1, "read once");
    assert.equal(places.tasksKept.grouped("g"), true, "its items sharing an app made one task, once");
    assert.deepEqual(places.tasksKept.of("g").tasked, { c1: 1, [`app:${opened.id}`]: 1 });
  });

  it("finds the instance a panel's connection names, its group read first where it was not yet", async () => {
    const opened = { id: "c".repeat(16), app: "pad", gatherer: "g", folder: null, title: "t", data: {}, name: "" };
    const { places } = platform({
      events: {
        g: [{ type: "app_opened", payload: { instance: opened }, properties: { app: "pad", instance: opened.id } }],
      },
    });
    const gate = places.instanceAnswers.gateInstances();
    assert.throws(() => gate.of("pad", { id: opened.id, gatherer: "g" }), /no such instance/); // (not read yet)
    assert.equal((await gate.found("pad", { id: opened.id, gatherer: "g" })).id, opened.id);
    await assert.rejects(gate.found("pad", { id: "d".repeat(16), gatherer: "g" }), /no such instance/);
    await assert.rejects(gate.found("board", { id: opened.id, gatherer: "g" }), /not an instance of board/);
  });

  it("lets go of a discarded agent: detached from each instance it was attached to", async () => {
    const { places, home } = platform();
    const ins = places.instances;
    const work = path.join(home, "work");
    fs.mkdirSync(work);
    const a = await ins.open("pad", "g", work);
    await places.instanceAnswers.attach("g", a.id, "c1");
    await places.instanceAnswers.attach("g", a.id, "c2");
    assert.deepEqual(ins.agentsOf(a.id), ["c1", "c2"]);
    await places.application.agentDiscarded("g", "c2"); // (never started: the agent layer forgot it)
    assert.deepEqual(ins.agentsOf(a.id), ["c1"]);
  });

  it("tells the agent layer an agent's own window is its agent's -- to go where it goes -- not its group's one", async () => {
    const { places, home } = platform();
    const ins = places.instances;
    const work = path.join(home, "work");
    fs.mkdirSync(work);
    const shared = await ins.open("pad", "g", work);
    const own = await ins.open("pad", "g", work, {}, "user", null, "c1"); // (step 25: an executor opened for c1)
    assert.notEqual(own.id, shared.id);
    const told = async (g: string) =>
      Object.fromEntries(
        (await places.application.appInstances(g)).map((i) => [i.id, [i.one_per_group, i.own_agents]]),
      );
    assert.deepEqual(await told("g"), { [shared.id]: [true, []], [own.id]: [false, ["c1"]] });
    await places.application.groupsChanged({
      tag: "agents_moved",
      source: "g",
      group: "h",
      items: [`app:${own.id}`, "c1"],
      agents: ["c1"],
      apps: [own.id],
      replaced: {},
    });
    assert.deepEqual(await told("h"), { [own.id]: [false, ["c1"]] }, "moved with its agent, still its own");
    assert.equal((await ins.instance("h", own.id)).agent, "c1");
  });

  it("keeps the home's own in galaxia.db, a first party app's alone", async () => {
    const { places, store } = platform();
    await assert.rejects(places.instances.open("pad", ""), /only an app that comes with Galaxia/);
    places.instances.firstPartyOf = () => true;
    const own = await places.instances.open("pad", "");
    const kept = store.reading((db) =>
      (db?.prepare("SELECT id, app FROM home_instances").all() ?? []).map((r) => ({ ...r })),
    );
    assert.deepEqual(kept, [{ id: own.id, app: "pad" }]);
    await assert.rejects(places.instances.attach("", own.id, "c1"), /the home's own/);
  });

  it("refuses an agent for an app every agent of its group uses, and a coordinator agent", async () => {
    const { places } = platform({ rows: [{ session_id: "boss", gatherer: "g", role: "coordinator" }] });
    const b = await places.instances.open("board", "g");
    await assert.rejects(places.instanceAnswers.attach("g", b.id, "c1"), /every agent of the group can use BOARD/);
    const p = await places.instances.open("pad", "g");
    await assert.rejects(places.instances.attach("g", p.id, "boss"), /is the coordinator agent/);
  });

  it("puts a coordinator agent in a task with apps, attached to none of them, never with another agent", async () => {
    const { places } = platform({ rows: [{ session_id: "boss", gatherer: "g", role: "coordinator" }] });
    const p = await places.instances.open("pad", "g");
    const got = await places.taskChange({ gatherer: "g", do: "add", to: "boss", items: [`app:${p.id}`] });
    assert.deepEqual(places.tasksKept.of("g").tasked, { boss: 1, [`app:${p.id}`]: 1 }, "a task of it and the app");
    assert.deepEqual(got.attached, {}, "it reaches every app without being attached");
    assert.deepEqual(places.instances.agentsOf(p.id), []);
    const another = /the coordinator agent shares a task with apps only/;
    await assert.rejects(places.taskChange({ gatherer: "g", do: "add", to: "boss", items: ["c1"] }), another);
    await assert.rejects(places.taskChange({ gatherer: "g", do: "add", to: `app:${p.id}`, items: ["c1"] }), another);
    await assert.rejects(places.taskChange({ gatherer: "g", do: "add", to: "c1", items: ["boss"] }), another);
    assert.deepEqual(places.tasksKept.of("g").tasked, { boss: 1, [`app:${p.id}`]: 1 }, "as it was");
  });
});

describe("what the agent layer's changes of groups do to every part's rows", () => {
  it("moves an actor's rows, replacing the other group's, its task with it; merges; discards", async () => {
    const { places, reader, store } = platform();
    reader.choose("g", "c1", true);
    reader.choose("h", "c1", true); // made there meanwhile: replaced, never twice
    places.tasksKept.add("g", "c1", ["c2"], "Pair");
    places.titlesKept.give("g", "Lab");
    await places.application.groupsChanged({
      tag: "agents_moved",
      source: "g",
      group: "h",
      items: ["c1", "c2"],
      agents: ["c1", "c2"],
      apps: [],
      replaced: {},
    });
    assert.deepEqual(Object.keys(reader.saved()), ["h"]);
    assert.deepEqual(places.tasksKept.stored(), { h: { tasks: [{ id: 1, name: "Pair" }], tasked: { c1: 1, c2: 1 } } });
    await places.application.groupsChanged({
      tag: "group_merged",
      source: "h",
      group: "g",
      agents: [],
      apps: [],
      replaced: {},
    });
    assert.deepEqual(Object.keys(reader.saved()), ["g"]);
    assert.deepEqual(Object.keys(places.tasksKept.stored()), ["g"]);
    await places.application.agentDiscarded("g", "c2");
    assert.deepEqual(places.tasksKept.stored(), {}, "a task left with one item: gone");
    assert.equal(
      store.reading(
        (db) =>
          (db?.prepare("SELECT count(*) AS n FROM items WHERE node LIKE 'task:%'").get() as { n: number }).n +
          (db?.prepare("SELECT count(*) AS n FROM nodes WHERE kind = 'task'").get() as { n: number }).n,
      ),
      0,
    );
    await places.application.groupsChanged({ tag: "group_made", group: "x2", title: "My X" });
    assert.equal(places.titles().x2, "My X");
  });
});

/** A galaxia.db of version 1: the list kept in the tables before the tree's nodes. */
function versionOne(file: string): void {
  const db = new DatabaseSync(file);
  db.exec(`
    CREATE TABLE folders (id INTEGER PRIMARY KEY AUTOINCREMENT, group_name TEXT NOT NULL, parent INTEGER,
      name TEXT NOT NULL, at TEXT NOT NULL, closed TEXT);
    CREATE TABLE filed (group_name TEXT NOT NULL, channel TEXT NOT NULL, folder INTEGER NOT NULL, at TEXT NOT NULL,
      PRIMARY KEY (group_name, channel));
    CREATE TABLE placed (item TEXT PRIMARY KEY, group_name TEXT NOT NULL, folder INTEGER, at TEXT NOT NULL);
    CREATE TABLE folders_changed (group_name TEXT PRIMARY KEY, at REAL NOT NULL);
    CREATE TABLE gatherer_folders (id INTEGER PRIMARY KEY AUTOINCREMENT, parent INTEGER, name TEXT NOT NULL,
      at TEXT NOT NULL);
    CREATE TABLE gatherers_filed (group_name TEXT PRIMARY KEY, folder INTEGER NOT NULL, at TEXT NOT NULL);
    CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, group_name TEXT NOT NULL, name TEXT NOT NULL,
      at TEXT NOT NULL);
    CREATE TABLE tasked (group_name TEXT NOT NULL, channel TEXT NOT NULL, task INTEGER NOT NULL, at TEXT NOT NULL,
      PRIMARY KEY (group_name, channel));
    CREATE TABLE titles (group_name TEXT PRIMARY KEY, title TEXT NOT NULL, at TEXT NOT NULL);
    CREATE TABLE hiding (group_name TEXT PRIMARY KEY, choice TEXT NOT NULL, at TEXT NOT NULL);
    CREATE TABLE coordinator_over (agent TEXT PRIMARY KEY, over TEXT NOT NULL);
    INSERT INTO folders VALUES (1, 'g', NULL, 'Paper', 't1', NULL), (2, 'g', 1, 'Figs', 't2', 't9'),
      (3, 'h', NULL, 'Inbox', 't3', NULL), (5, 'g', NULL, 'Gone', 't4', NULL);
    DELETE FROM folders WHERE id = 5;
    INSERT INTO filed VALUES ('g', 'c1', 1, 't5'), ('g', 'c2', 2, 't6'), ('h', 'c3', 1, 't7');
    INSERT INTO placed VALUES ('app:w1', 'g', 2, 't5'), ('app:w2', 'g', NULL, 't6'), ('group:h', 'g', 1, 't7');
    INSERT INTO gatherer_folders VALUES (1, NULL, 'Work', 't1'), (2, 1, 'Old', 't2');
    INSERT INTO gatherers_filed VALUES ('k', 2, 't3');
    INSERT INTO tasks VALUES (4, 'g', 'Pair', 't8'), (7, 'g', 'Gone', 't8');
    DELETE FROM tasks WHERE id = 7;
    INSERT INTO tasked VALUES ('g', 'c2', 4, 't8'), ('g', 'app:w1', 4, 't9');
    INSERT INTO titles VALUES ('g', 'Lab', 't1');
    INSERT INTO hiding VALUES ('g', 'hidden', 't1'), ('groups:1', 'shown', 't1'), ('folder:1', 'hidden', 't1');
    INSERT INTO folders_changed VALUES ('g', 123.5);
    INSERT INTO coordinator_over VALUES ('boss', 'groups:2'), ('boss2', 'groups:1');
    PRAGMA user_version = 1;
  `);
  db.close();
}

describe("galaxia.db's tree as nodes (version 2)", () => {
  it("carries every table of version 1 over once, as the old shapes read them", () => {
    const { places, store } = platform({ before: versionOne });
    store.upgrade();
    assert.equal(
      store.reading((db) => version(db as DatabaseSync)),
      2,
    );
    assert.deepEqual(places.inGroups.stored(), {
      g: {
        folders: [
          { id: 2, parent: 1, name: "Figs", closed: "t9" },
          { id: 1, parent: null, name: "Paper", closed: null },
        ],
        filed: { c1: 1, c2: 2, "app:w1": 2 }, // the task's items where it is: its first actor's folder
      },
      h: { folders: [{ id: 3, parent: null, name: "Inbox", closed: null }], filed: {} }, // c3 was in g's folder
    });
    assert.deepEqual(places.inGroups.places(), { h: { in: "g", folder: 1 } });
    // the folders of groups numbered after the highest folder ever (5): 1 -> 6, 2 -> 7
    assert.deepEqual(places.ofGroups.stored(), {
      folders: [
        { id: 7, parent: 6, name: "Old" },
        { id: 6, parent: null, name: "Work" },
      ],
      filed: { k: 7 },
    });
    assert.deepEqual(places.tasksKept.stored(), {
      g: { tasks: [{ id: 4, name: "Pair" }], tasked: { c2: 4, "app:w1": 4 } },
    });
    assert.deepEqual(places.titlesKept.stored(), { g: "Lab" });
    assert.deepEqual(places.marks.hidden.stored(), { "folder:1": "hidden", g: "hidden", "groups:6": "shown" });
    assert.deepEqual(places.over.overs(), { boss: "groups:7", boss2: "groups:6" });
    assert.equal(places.inGroups.make("g", "New"), 8, "a number never used again: after the folders of groups too");
    assert.equal(places.tasksKept.add("g", "c1", ["c4"]), 8, "a task's: after the highest ever (7)");
    const old = store.reading((db) => (db?.prepare("SELECT count(*) AS n FROM folders").get() as { n: number }).n);
    assert.equal(old, 3, "the old tables left as they were");
    store.upgrade(); // once only
    assert.deepEqual(places.titlesKept.stored(), { g: "Lab" });
  });
});

describe("the list's tree as calls (tree.*)", () => {
  it("makes, renames, files, tasks, moves, hides and removes, by node", async () => {
    const { places } = platform();
    const t = places.treeCalls;
    type Node = { id: string; kind: string; parent: string | null; name: string; hidden: string | null };
    type Got = { nodes: Node[]; items: Record<string, string>; [k: string]: unknown };
    const node = (got: Got, id: string) => got.nodes.find((n) => n.id === id);
    const paper = (await t.make({ name: "Paper", parent: "group:g" })).made as string;
    assert.match(paper, /^folder:\d+$/);
    const figs = (await t.make({ name: "Figs", parent: paper })).made as string;
    const shelf = (await t.make({ name: "Shelf" })).made as string; // a folder of groups, at the top
    let got = (await t.rename({ node: "group:g", name: "Lab" })) as Got;
    assert.equal(node(got, "group:g")?.name, "Lab");
    assert.deepEqual(
      [node(got, figs)?.parent, node(got, paper)?.parent, node(got, shelf)?.parent],
      [paper, "group:g", null],
    );
    got = (await t.move({ to: figs, group: "g", items: ["c1", "c2"] })) as Got;
    assert.deepEqual(got.items, { c1: figs, c2: figs });
    got = (await t.task({ group: "g", items: ["c1", "c2"], name: "Pair" })) as Got;
    const task = `task:${got.task}`;
    assert.deepEqual(
      [node(got, task)?.parent, node(got, task)?.name, got.items],
      [figs, "Pair", { c1: task, c2: task }],
    );
    got = (await t.move({ to: paper, nodes: [task] })) as Got; // the task, its items with it
    assert.deepEqual([node(got, task)?.parent, got.items], [paper, { c1: task, c2: task }]);
    got = (await t.move({ to: "group:g", group: "g", items: ["c2"] })) as Got; // out of its task, alone: the task gone
    assert.deepEqual([node(got, task), got.items], [undefined, { c1: paper }]);
    got = (await t.move({ to: shelf, nodes: ["group:h"] })) as Got;
    assert.equal(node(got, "group:h")?.parent, shelf);
    got = (await t.move({ to: "all", nodes: ["group:h"] })) as Got;
    assert.equal(node(got, "group:h"), undefined, "a group with no place, title or mark: no node of its own");
    got = (await t.hide({ node: paper, choice: "hidden" })) as Got;
    assert.equal(node(got, paper)?.hidden, "hidden");
    got = (await t.remove({ node: figs })) as Got;
    assert.deepEqual(
      got.nodes.filter((n) => n.kind === "folder").map((n) => n.name),
      ["Paper", "Shelf"],
    );
    assert.deepEqual(
      await t.move({ to: paper, group: "g", items: ["c1"], plan: true }),
      {},
      "nothing to ask in a group",
    );
    await assert.rejects(t.move({ to: "group:g", items: ["c1"] }), /whose items/);
    await assert.rejects(t.move({ to: "all", nodes: [paper] }), /stays in a group/);
    await assert.rejects(t.rename({ node: "folder:999", name: "x" }), /no folder/);
    await assert.rejects(t.make({ name: "x", kind: "group", parent: paper }), /at the top, or in a folder of groups/);
    await assert.rejects(t.move({ to: "nowhere", group: "g", items: ["c1"] }), /no node "nowhere"/);
  });
});

describe("the list's tree", () => {
  it("scopes: a folder's actors and the coordinators under it; a group's, with the groups placed in it", () => {
    const { places } = platform();
    const paper = places.inGroups.make("g", "Paper");
    const figs = places.inGroups.make("g", "Figures", paper);
    places.inGroups.file("g", ["c1"], figs);
    const t = new Tree(places.inGroups, places.ofGroups, ["g", "h", "self:c9"], {});
    const crews = { boss: "group:g", fig: `folder:${figs}`, pap: `folder:${paper}` };
    const member = { boss: "g", fig: "g", pap: "g" };
    assert.deepEqual(t.scope(`folder:${paper}`, crews, member, "pap"), {
      all: false,
      groups: [],
      agents: ["c1", "fig", "pap"], // its actors; the coordinators under it, and its own (none of its groups holds them)
      label: "g/Paper",
    });
    assert.deepEqual(t.scope("group:g", crews, member, "boss").groups, ["g"]);
    assert.deepEqual(t.scope("all", crews, member).all, true);
    assert.deepEqual(t.place("g", "c1"), ["all", "group:g", `folder:${paper}`, `folder:${figs}`]);
    assert.equal(t.path("folder:999"), null);
  });

  it("holds tasks as leaves: their actors and app windows, where they sit, their name", async () => {
    const { places } = platform();
    const paper = places.inGroups.make("g", "Paper");
    places.inGroups.file("g", ["c1", "c2", "app:w1"], paper);
    const tid = places.tasksKept.add("g", "c1", ["c2", "app:w1"], "Intro");
    const t = new Tree(places.inGroups, places.ofGroups, ["g"], {}, (g) => places.tasksKept.of(g));
    const node = t.taskOf("g", "c2");
    assert.equal(node, `task:${tid}`);
    assert.equal(t.taskOf("g", "c3"), null);
    assert.deepEqual(t.actorsOf(node as string).sort(), ["c1", "c2"]);
    assert.deepEqual(t.windowsOf(node as string), ["w1"]);
    assert.deepEqual(t.path(node), ["all", "group:g", `folder:${paper}`, `task:${tid}`]);
    assert.deepEqual(t.place("g", "app:w1"), ["all", "group:g", `folder:${paper}`]);
    assert.equal(t.groupOf(node as string), "g");
    assert.equal(t.label(node), "Intro");
    assert.equal(t.path("task:999"), null);
    assert.deepEqual((await places.tree()).windowsOf(node as string), ["w1"]);
  });
});

describe("the marks (relationships/marks/) and the avatars (agents/avatars.ts)", () => {
  it("gives each actor a picture once, a hue no other open actor of its group has, and keeps it", () => {
    const { home, store } = platform();
    const dir = path.join(home, "pics");
    for (const [kind, name, hue] of [
      ["animal", "cat-red", "red"],
      ["animal", "dog-blue", "blue"],
    ]) {
      fs.mkdirSync(path.join(dir, kind), { recursive: true });
      fs.writeFileSync(path.join(dir, kind, `${name}.svg`), `<svg data-hue="${hue}"></svg>`);
    }
    fs.writeFileSync(path.join(dir, "hello.toml"), 'cat = ["meow", "purr", "hiss", "mrrp"]\n');
    const pictures = new Avatars(store, dir);
    const home1 = {
      gatherers: [
        {
          name: "g",
          agents: [
            { channel: "a", last: 1 },
            { channel: "b", last: 2 },
          ],
        },
      ],
    };
    pictures.avatars(home1);
    const [a, b] = home1.gatherers[0].agents as Row[];
    assert.notEqual(a.avatar_hue, b.avatar_hue);
    const again = { gatherers: [{ name: "g", agents: [{ channel: "a" }, { channel: "b" }] }] };
    pictures.avatars(again);
    assert.deepEqual(
      again.gatherers[0].agents.map((x: Row) => x.avatar),
      [a.avatar, b.avatar],
    );
    const cat = [a, b].find((x) => x.avatar === "animal/cat-red") as Row;
    assert.ok(["meow", "purr", "hiss", "mrrp"].includes(cat.avatar_hello as string));
  });

  it("says, for each group, the picture the next actor started in it is given -- and that actor is given it", () => {
    const { home, store } = platform();
    const dir = path.join(home, "pics");
    for (const [kind, name, hue] of [
      ["animal", "cat-red", "red"],
      ["animal", "dog-blue", "blue"],
      ["food", "pepper-green", "green"],
    ]) {
      fs.mkdirSync(path.join(dir, kind), { recursive: true });
      fs.writeFileSync(path.join(dir, kind, `${name}.svg`), `<svg data-hue="${hue}"></svg>`);
    }
    const pictures = new Avatars(store, dir);
    type G = { name: string; agents: Row[]; next_avatar?: string | null };
    const read = (gs: G[]) => pictures.avatars({ gatherers: gs }).gatherers;
    const [g1, h1] = read([
      { name: "g", agents: [{ channel: "a", last: 1 }] },
      { name: "h", agents: [] },
    ]);
    const a = g1.agents[0].avatar as string;
    assert.ok(g1.next_avatar && g1.next_avatar !== a, "a hue its open actor doesn't have");
    assert.ok(h1.next_avatar && h1.next_avatar !== a, "one no actor in the home has");
    const next = g1.next_avatar;
    const [g2] = read([{ name: "g", agents: [{ channel: "a" }, { channel: "b", last: 2 }] }]);
    assert.equal(g2.agents[1].avatar, next, "the next actor given the one said");
    assert.ok(![a, next].includes(g2.next_avatar as string), "and the one after said in its place");
    const none = new Avatars(store, path.join(home, "no-pictures"));
    const bare = none.avatars({ gatherers: [{ name: "g", agents: [] as Row[] } as G] });
    assert.equal(bare.gatherers[0].next_avatar, null, "no pictures: none");
  });

  it("gives a coordinator agent a picture of the pool and keeps it; an actor made a lead keeps the one it had", () => {
    const { home, store } = platform();
    const dir = path.join(home, "pics");
    for (const [kind, name, hue] of [
      ["animal", "cat-red", "red"],
      ["animal", "dog-blue", "blue"],
    ]) {
      fs.mkdirSync(path.join(dir, kind), { recursive: true });
      fs.writeFileSync(path.join(dir, kind, `${name}.svg`), `<svg data-hue="${hue}"></svg>`);
    }
    const pictures = new Avatars(store, dir);
    const first = {
      gatherers: [
        {
          name: "g",
          agents: [
            { channel: "crew", role: "coordinator", last: 1 },
            { channel: "p", last: 2 },
          ],
        },
      ],
    };
    pictures.avatars(first);
    const [crew, p] = first.gatherers[0].agents as Row[];
    assert.ok(["animal/cat-red", "animal/dog-blue"].includes(crew.avatar as string));
    assert.notEqual(crew.avatar, p.avatar);
    const later = {
      gatherers: [
        {
          name: "g",
          agents: [
            { channel: "crew", role: "coordinator" },
            { channel: "p", role: "coordinator", lead: true },
          ],
        },
      ],
    };
    pictures.avatars(later);
    assert.deepEqual(
      later.gatherers[0].agents.map((x: Row) => x.avatar),
      [crew.avatar, p.avatar],
    );
  });

  it("keeps a look's newest `last`, refuses a malformed one", () => {
    const { reader } = platform();
    assert.equal(reader.seen(), null);
    reader.seenMarks.look([["g", "c", 5]]);
    reader.seenMarks.look([["g", "c", 3]]);
    assert.deepEqual(reader.seen(), { g: { c: 5 } });
    assert.throws(() => reader.seenMarks.look([["g", "c", true]]), /each actor looked at/);
    assert.throws(() => reader.seenMarks.look("x"), /which actors/);
  });
});

describe("the shared helpers: text, arguments, order, times", () => {
  it("say and read values plainly", () => {
    assert.equal(oneLine("  a   b\t\n"), "a b");
    assert.equal(quoted("it's"), `"it's"`);
    assert.equal(quoted(["a", null, true]), '["a",null,true]');
    assert.equal(whole(" 12 "), 12);
    assert.throws(() => whole("x"), { name: "ValueError", message: 'not a whole number: "x"' });
    assert.ok(compare("a", "b") < 0 && compare("b", "a") > 0 && compare("a", "a") === 0);
    assert.equal(isoMicros(1_700_000_000_000_000), "2023-11-14T22:13:20+00:00");
    assert.equal(isoMicros(1_700_000_000_000_001), "2023-11-14T22:13:20.000001+00:00");
    assert.deepEqual(linesOf("a\r\nb\n\nc\n"), ["a", "b", "", "c"]);
  });
});
