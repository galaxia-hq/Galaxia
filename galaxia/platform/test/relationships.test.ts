// relationships/ (step 15.3, as relationships/) and its marks, their own rules -- what the conformance suite cannot
// reach black-box yet: an app's instances without apps/ (a fake host of the apps: opened, named, attached into a task,
// detached, moved, closed, read back from the host's records, the home's own kept in galaxia.db), what the agent
// layer's changes of groups do to every part's rows (shared/store.ts's moveActors, mergeGroup, discardActor: UPDATE OR
// REPLACE, the tasks' own rules), the tasks grouped once, the coordinators' scopes, an actor's avatar given once,
// Python's habits.
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { describe, it } from "node:test";
import type { Manifest } from "@galaxia/protocol";
import { Relationships } from "../src/relationships/relationships.ts";
import { Instances } from "../src/apps/instances.ts";
import { Tree } from "../src/relationships/tree/walk.ts";
import type { AppsHost, Instance } from "../src/protocols/relationships.ts";
import { Avatars } from "../src/agents/avatars.ts";
import { Changes } from "../src/shared/changes.ts";
import { compare } from "../src/shared/order.ts";
import { isoMicros } from "../src/shared/clock.ts";
import { linesOf, oneLine, quoted } from "../src/shared/text.ts";
import { whole } from "../src/shared/arguments.ts";
import { Store } from "../src/shared/store.ts";

const tmp = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "gxp-")));
let n = 0;

type Row = Record<string, unknown>;

/** A fake agent service: the calls relationships/ makes, each answered from `rows` (its sessions) and `events` (the
 * host's
 * records it keeps, by group), every call kept. */
function agentService(o: { rows?: Row[]; events?: Record<string, Row[]> } = {}) {
  const asked: [string, Row][] = [];
  const rows = o.rows ?? [];
  return {
    asked,
    call: async (op: string, args: Row = {}) => {
      asked.push([op, args]);
      if (op === "sessions") return rows;
      if (op === "group_names") return ["g", "h"];
      if (op === "scopes") return {};
      if (op === "has_calls") return true;
      if (op === "app_events") return (o.events ?? {})[String(args.group)] ?? [];
      return null;
    },
    feed: async () => {
      throw new Error("no feed");
    },
  };
}

const manifest = (name: string, more: Partial<Manifest> = {}) =>
  ({
    name,
    label: name.toUpperCase(),
    instances: "many",
    access: "task",
    on_task: "join",
    replaces: [],
    slot: "panel",
    backend: { python: null, command: ["x"] },
    agent: { offered: false },
    ...more,
  }) as unknown as Manifest;

/** A fake apps/: every app of `apps` found, each with a backend that titles an instance by its folder's name; what it
 * records, tells and is told kept. */
function appsHost(apps: Manifest[]) {
  const recorded: [string, string, Row, string | null][] = [];
  const told: [string, string, boolean][] = [];
  const found = new Map(apps.map((m) => [m.name, { manifest: m, failed: null as string | null }]));
  const host: AppsHost = {
    hosted: (app) => found.get(app) ?? null,
    apps: () => found,
    hasBackend: (app) => found.has(app),
    opened: async (i: Instance) => ({ title: path.basename(i.folder ?? "") || i.app, data: { n: 1 } }),
    closed: async () => undefined,
    sleep: async () => undefined,
    folded: async () => undefined,
    takesOver: async () => 0,
    tellBackend: (i, channel, attached) => void told.push([i.id, channel, attached]),
    tell: () => undefined,
    record: (i, kind, payload, channel) => void recorded.push([i.id, kind, payload, channel ?? null]),
    flush: async () => undefined,
    chosen: () => ({}),
    ownAgents: {
      every: () => new Map(),
      of: () => null,
      ofInstance: () => [],
      put: () => undefined,
      forget: () => undefined,
    },
  };
  return { host, recorded, told };
}

function platform(o: { rows?: Row[]; events?: Record<string, Row[]>; apps?: Manifest[] } = {}) {
  const home = path.join(tmp, `home${++n}`);
  fs.mkdirSync(home, { recursive: true });
  const store = new Store(path.join(home, "galaxia.db"));
  const changes = new Changes();
  const agents = agentService(o);
  const installed = {
    found: () => ({ apps: new Map(), broken: new Map() }),
    firstParty: () => false,
    origin: () => "home",
  };
  const apps = appsHost(
    o.apps ?? [manifest("pad", { instances: "per-folder" }), manifest("board", { access: "group" })],
  );
  const places = new Relationships({
    store,
    changes,
    agents,
    installed,
    settingsFile: path.join(home, "app_settings.json"),
    now: () => 1000,
    apps: apps.host,
    instances: (hooks, calls) => new Instances(store, calls, apps.host, hooks),
  });
  return { home, store, changes, agents, reader: places.marks, places, apps };
}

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
    places.application.agentDiscarded("g", "c2");
    assert.deepEqual(places.tasksKept.stored(), {}, "a task left with one item: gone");
    assert.equal(
      store.reading((db) => (db?.prepare("SELECT count(*) AS n FROM tasked").get() as { n: number }).n),
      0,
    );
    await places.application.groupsChanged({ tag: "group_made", group: "x2", title: "My X" });
    assert.equal(places.titles().x2, "My X");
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
