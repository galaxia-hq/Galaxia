// live_docs/: an actor's change put into a file open (tests/test_platform_editor.py's PutTest and WritersTest, ported)
// -- live or as proposals -- a page that asks about each change on disk, the strictest page's hold; and who changed
// each listed file (AgentAPI's `writers`), whose changes wait for the reader.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { afterEach, beforeEach, describe, it } from "node:test";
import type { Room } from "@galaxia/livedocs/room";
import { CREDIT, Rooms, RECENT } from "../src/live_docs/rooms.ts";
import type { AgentCalls } from "../src/protocols/services.ts";
import {
  disk,
  edit,
  editors,
  file,
  open,
  refuses,
  root,
  setUp,
  sync,
  tearDown,
  TMP,
  type,
  write,
} from "./live_docs_pages.ts";

describe("an actor's change put in", () => {
  beforeEach(setUp);
  afterEach(tearDown);
  const BY = { gatherer: "g", channel: "c1", via: "test" };

  function put(room: Room, old: string, now: string, how = "live", by: Record<string, unknown> = BY) {
    const seen = room.view(how === "propose" ? by.channel : null);
    assert.ok(seen.includes(old));
    return room.put(seen, seen.replace(old, now), by, how);
  }

  it("lands live at once, in its hue and on disk, without what was not saved", async () => {
    const { room, doc } = await open("p1");
    type(room, "p1", doc, 0, "# typed, not saved\n");
    const got = put(room, "x = f()", "x = f() + 1");
    assert.deepEqual([got.landed, got.held, got.proposed], [1, [], []]);
    assert.equal(room.text.toString(), "# typed, not saved\ndef f():\n    return 1\n\nx = f() + 1\n");
    assert.equal(disk(), "def f():\n    return 1\n\nx = f() + 1\n"); // its line only
    assert.equal(room.dirty, true);
    const marks = room.state().marks as Record<string, unknown>[];
    assert.deepEqual(
      marks.map((m) => [m.gatherer, m.channel]),
      [["g", "c1"]],
    );
    assert.equal(room.text.toString().slice(marks[0].from as number, marks[0].to as number), "x = f() + 1\n");
    room.check(); // its own write is not a change on disk to merge
    assert.equal(room.conflicts.size, 0);
  });

  it("holds a live change to lines the page is editing for it", async () => {
    const { room, doc } = await open("p1");
    edit(room, "p1", doc, "return 1", "return 10"); // in the conflict zone now
    const got = put(room, "    return 10\n", "    return 100\n");
    assert.deepEqual([got.landed, (got.held as string[]).length], [0, 1]);
    const c = room.conflicts.get((got.held as string[])[0])!;
    assert.deepEqual(
      [c.base, c.theirs, c.zone, c.agent?.why, c.agent?.put],
      ["    return 10\n", "    return 100\n", true, "zone", true],
    );
    assert.ok(room.text.toString().includes("return 10\n"));
    room.save(); // a save leaves it held: it is the actor's, not the disk's
    assert.ok(room.conflicts.has(c.id));
    room.settle(c.id, "theirs");
    assert.ok(room.text.toString().includes("    return 100\n"));
    assert.equal(disk(), "def f():\n    return 100\n\nx = f()\n");
  });

  it("changes nothing proposed until it is accepted, and the actor builds on its own", async () => {
    const { room } = await open("p1");
    const was = disk();
    const got = put(room, "return 1", "return 2", "propose");
    assert.equal((got.proposed as string[]).length, 1);
    assert.deepEqual([room.text.toString(), disk()], [was, was]);
    let c = room.conflicts.get((got.proposed as string[])[0])!;
    assert.deepEqual([c.base, c.theirs, c.agent?.why], ["    return 1\n", "    return 2\n", "approve"]);
    assert.ok(room.view("c1").includes("return 2")); // its own, in
    assert.ok(!room.view("c2").includes("return 2")); // another's, not
    const again = put(room, "return 2", "return 3", "propose"); // on its own: one proposal still
    assert.equal((again.proposed as string[]).length, 1);
    c = room.conflicts.get((again.proposed as string[])[0])!;
    assert.deepEqual([c.base, c.theirs], ["    return 1\n", "    return 3\n"]);
    put(room, "x = f()", "x = f() * 2", "propose"); // another place: two
    assert.equal([...room.conflicts.values()].filter((x) => x.agent).length, 2);
    room.settle(c.id, "theirs");
    assert.equal(disk(), "def f():\n    return 3\n\nx = f()\n"); // the one accepted, written
    const rest = [...room.conflicts.values()].find((x) => x.agent)!;
    room.settle(rest.id, "mine");
    assert.equal(disk(), "def f():\n    return 3\n\nx = f()\n");
    assert.equal(room.conflicts.size, 0);
  });

  it("does not accept a proposal over lines changed since as it was", async () => {
    const { room, doc } = await open("p1");
    const c = room.conflicts.get((put(room, "return 1", "return 2", "propose").proposed as string[])[0])!;
    edit(room, "p1", doc, "return 1", "return 7");
    refuses(() => room.settle(c.id, "theirs"), "changed since it was proposed");
    room.settle(c.id, "mine");
  });

  it("merges onto what changed meanwhile, and refuses where it meets", async () => {
    const { room, conn, doc, text } = await open("p1");
    let seen = room.view();
    edit(room, "p1", doc, "x = f()", "y = f()");
    room.put(seen, seen.replace("return 1", "return 5"), BY, "live");
    assert.equal(room.text.toString(), "def f():\n    return 5\n\ny = f()\n");
    sync(conn, doc);
    assert.equal(text.toString(), room.text.toString()); // the page has it as it landed
    seen = room.view();
    edit(room, "p1", doc, "return 5", "return 6");
    refuses(() => room.put(seen, seen.replace("return 5", "return 9"), BY, "live"), "read it again");
  });

  it("asks a page that asks about each change on disk, and puts its lines back on Reject", async () => {
    const { room } = await open("p1");
    room.hold("p1", "ask");
    assert.equal(room.state().asking, true);
    write("def f():\n    return 2\n\nx = f()\n"); // not in the zone: still asked about
    room.check();
    let [c] = [...room.conflicts.values()];
    assert.deepEqual([c.asked, c.zone, c.agent, c.theirs], [true, false, null, "    return 2\n"]);
    assert.ok(room.text.toString().includes("return 1"));
    room.settle(c.id, "mine");
    assert.equal(disk(), "def f():\n    return 1\n\nx = f()\n"); // put back on the file
    write("def f():\n    return 3\n\nx = f()\n");
    room.check();
    [c] = [...room.conflicts.values()];
    room.settle(c.id, "theirs");
    assert.equal(room.text.toString(), "def f():\n    return 3\n\nx = f()\n");
    room.hold("p1", "zone"); // merged again, as before
    write("def f():\n    return 4\n\nx = f()\n");
    room.check();
    assert.equal(room.conflicts.size, 0);
    assert.ok(room.text.toString().includes("return 4"));
    refuses(() => room.hold("p1", "sometimes"), "hold 'sometimes': never, zone, ask");
  });

  it("merges the zone for a page that never asks, the file's lines winning over unsaved ones", async () => {
    const { room, conn, doc, text } = await open("p1");
    room.hold("p1", "never");
    assert.deepEqual([room.state().hold, room.state().asking], ["never", false]);
    edit(room, "p1", doc, "return 1", "return 5");
    room.save(); // in the zone, saved
    write("def f():\n    return 6\n\nx = f()\n"); // an actor's rewrite of it: merged in
    room.check();
    assert.equal(room.conflicts.size, 0);
    assert.equal(room.text.toString(), "def f():\n    return 6\n\nx = f()\n");
    edit(room, "p1", doc, "x = f()", "x = f() + 1"); // typed, not saved
    write("def f():\n    return 6\n\nx = f() * 2\n"); // the same line on disk, differently
    room.check();
    assert.equal(room.conflicts.size, 0);
    assert.equal(room.text.toString(), "def f():\n    return 6\n\nx = f() * 2\n"); // the file's lines taken
    sync(conn, doc);
    assert.equal(text.toString(), room.text.toString()); // and sent to the page
  });

  it("counts the strictest page's hold", async () => {
    const { room, doc } = await open("p1");
    room.hold("p1", "never");
    const { conn: conn2 } = await open("p2", 2);
    assert.equal(room.state().hold, "zone"); // p2 opened it as the default: the zone asked about
    edit(room, "p1", doc, "return 1", "return 5");
    room.save();
    write("def f():\n    return 6\n\nx = f()\n");
    room.check();
    const [c] = [...room.conflicts.values()];
    assert.equal(c.zone, true);
    room.hold("p2", "ask");
    assert.equal(room.state().hold, "ask");
    room.leave(conn2);
    assert.equal(room.state().hold, "never"); // the other page gone: its hold with it
  });

  it("opens a file no page has open for an actor's change, kept while it waits", async () => {
    // an editor in Review covers every file of its folder, open or not: the change to one no page has open is a
    // proposal too, kept in the file opened for it till a page settles it -- the file on disk as it was
    fs.mkdirSync(path.join(root, "src"));
    const other = path.join(root, "src", "b.py");
    fs.writeFileSync(other, "y = 1\n");
    const was = disk();
    let seen = await editors.view(file, root, "c1"); // no page: opened for it
    assert.equal(seen, was);
    const got = await editors.put(file, root, seen, seen.replace("return 1", "return 2"), BY, "propose");
    assert.equal((got.proposed as string[]).length, 1);
    assert.equal(disk(), was);
    assert.ok((await editors.view(file, root, "c1")).includes("return 2")); // its own, in
    seen = await editors.view(other, root, "c1");
    await editors.put(other, root, seen, "y = 2\n", BY, "propose");
    // counted in the listing, open by a page or not: a file's own, a folder's of the files in it
    const listed = Object.fromEntries(
      ((await editors.listing(root, root)).entries as Record<string, unknown>[]).map((e) => [e.name, e.proposed]),
    );
    assert.deepEqual(listed, { src: 1, "notes.py": 1 });
    const src = (await editors.listing(path.join(root, "src"), root)).entries as Record<string, unknown>[];
    assert.deepEqual(
      src.map((e) => e.proposed),
      [1],
    );
    // kept open past LINGER while it waits, no page ever having come
    const room = editors.rooms.get(file)!;
    room.idleSince = Date.now() / 1000 - 3600;
    await editors.look();
    assert.ok(editors.rooms.has(file));
    const [c] = [...room.conflicts.values()];
    await editors.settle(file, root, c.id, "theirs"); // accepted: written to the file
    assert.equal(disk(), was.replace("return 1", "return 2"));
    assert.equal(((await editors.listing(root, root)).entries as Record<string, unknown>[])[1].proposed, 0);
    room.idleSince = Date.now() / 1000 - 3600;
    await editors.look();
    assert.ok(!editors.rooms.has(file)); // nothing waits: closed
    assert.ok(editors.rooms.has(fs.realpathSync(other))); // the other's still waits
    const clean = path.join(root, "src", "c.py"); // opened to be read alone: closed as one its last page left
    fs.writeFileSync(clean, "z = 1\n");
    await editors.view(clean, root);
    editors.rooms.get(fs.realpathSync(clean))!.idleSince = Date.now() / 1000 - 3600;
    await editors.look();
    assert.ok(!editors.rooms.has(fs.realpathSync(clean)));
  });
});

/** The agent service's `writers` over records of what agents' calls did to files (ag's hook's `file_touched`), as
 * galaxia/utils/files/who.py answers it: each file's agents, each one's latest change, the latest first, by the
 * file's path from the directory asked. */
type Writer = { gatherer: string; channel: string; at: number; how: string };

function writersOf(records: { at: number; channel: string; path: string | null; how: string | null }[]): AgentCalls {
  return {
    call: async (op, args) => {
      assert.equal(op, "writers");
      const dirs = (args?.directories as string[]).map((d) => d.replace(/\/+$/, "") + "/");
      const since = args?.since as number;
      const out: Record<string, { gatherer: string; channel: string; at: number; how: string }[]> = {};
      for (const r of [...records].sort((p, q) => q.at - p.at)) {
        if (r.at < since || !r.path || !["created", "modified", "deleted"].includes(r.how ?? "")) continue;
        const dir = dirs.find((d) => r.path!.startsWith(d));
        if (!dir) continue;
        const rel = r.path.slice(dir.length);
        const list = (out[rel] ??= []);
        if (!list.some((w) => w.channel === r.channel))
          list.push({ gatherer: "g", channel: r.channel, at: r.at, how: r.how! });
      }
      return out;
    },
    feed: async () => {
      throw new Error("no feed");
    },
  };
}

describe("who changed each listed file", () => {
  let tmp = "";
  let work = "";
  let live: Rooms;
  beforeEach(() => {
    tmp = fs.mkdtempSync(path.join(TMP, "gx-writers-"));
    work = path.join(tmp, "work");
    fs.mkdirSync(path.join(work, "src"), { recursive: true });
    for (const name of ["a.py", "b.py", "c.py"]) fs.writeFileSync(path.join(work, "src", name), "x = 1\n");
    const now = Date.now() / 1000;
    const src = path.join(work, "src");
    live = new Rooms({
      watch: false,
      agents: writersOf([
        { at: now - (RECENT + 600), channel: "c3", path: `${src}/c.py`, how: "modified" }, // too long ago
        { at: now - 300, channel: "c1", path: `${src}/a.py`, how: "modified" },
        { at: now - 60, channel: "c1", path: `${src}/a.py`, how: "modified" }, // c1's latest
        { at: now - 30, channel: "c2", path: `${src}/a.py`, how: "modified" }, // a second actor on it
        { at: now - 20, channel: "c1", path: `${src}/b.py`, how: "read" }, // a read changes nothing
        { at: now - 10, channel: "c1", path: null, how: null }, // a call that touched no file
      ]),
    });
  });
  afterEach(() => {
    live.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  });

  const writers = async (dir: string, since: number | null = null) =>
    Object.fromEntries(
      ((await live.listing(dir, "/", since)).entries as Record<string, unknown>[]).map(
        (e) => [e.name as string, e.writers as Writer[]] as const,
      ),
    );
  const waiting = async (dir: string) =>
    Object.fromEntries(
      ((await live.listing(dir, "/")).entries as Record<string, unknown>[]).map((e) => [
        e.name,
        (e.waiting as Record<string, unknown>[]).map((w) => w.channel),
      ]),
    );

  it("lists both actors that changed a file, the latest first", async () => {
    const got = await writers(path.join(work, "src"));
    assert.deepEqual(
      got["a.py"].map((w) => w.channel),
      ["c2", "c1"],
    );
    assert.ok(got["a.py"].every((w) => w.gatherer === "g" && w.how === "modified"));
    assert.ok((got["a.py"][0].at as number) > (got["a.py"][1].at as number));
    assert.deepEqual([got["b.py"], got["c.py"]], [[], []]);
  });

  it("lists the writers of the window asked", async () => {
    const got = await writers(path.join(work, "src"), Date.now() / 1000 - 45);
    assert.deepEqual(
      got["a.py"].map((w) => w.channel),
      ["c2"],
    );
  });

  it("lists who changed what is in a folder", async () => {
    const got = await writers(work);
    assert.deepEqual(
      got.src.map((w) => w.channel),
      ["c2", "c1"],
    );
  });

  it("has nothing waiting from the actors with no file open", async () => {
    assert.deepEqual(await waiting(path.join(work, "src")), { "a.py": [], "b.py": [], "c.py": [] });
  });

  it("has an actor's proposal waiting in its file and its folder", async () => {
    const { room } = await live.join(path.join(work, "src", "b.py"), "/", "p1", 1);
    const seen = room.view("c9");
    room.put(seen, seen.replace("x = 1", "x = 2"), { gatherer: "g", channel: "c9", via: "test" }, "propose");
    assert.deepEqual(await waiting(path.join(work, "src")), { "a.py": [], "b.py": ["c9"], "c.py": [] });
    assert.deepEqual(await waiting(work), { src: ["c9"] });
    const [c] = [...room.conflicts.values()];
    room.settle(c.id, "theirs"); // accepted: nothing waits
    assert.deepEqual(await waiting(work), { src: [] });
  });

  it("has a conflict waiting from the actors that changed the file since it began", async () => {
    const { room } = await live.join(path.join(work, "src", "a.py"), "/", "p1", 1);
    const { Conflict } = await import("@galaxia/livedocs/room");
    const c = new Conflict(0, 1, "x", "y", { since: Date.now() / 1000 - 45, id: "k", now: Date.now() / 1000 });
    room.conflicts.set("k", c); // c2 changed it 30 s ago, c1 60 s
    assert.deepEqual((await waiting(path.join(work, "src")))["a.py"], ["c2"]);
    c.since = Date.now() / 1000 - 90;
    assert.deepEqual((await waiting(path.join(work, "src")))["a.py"], ["c1", "c2"]);
    assert.ok(CREDIT > 0);
  });
});
