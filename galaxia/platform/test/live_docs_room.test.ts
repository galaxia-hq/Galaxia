// live_docs/: a file open for editing (tests/test_platform_editor.py's RoomTest, ported): one Yjs document
// (@galaxia/livedocs' Room), which every page editing it shares, with the file on disk one more of its editors -- what
// is written to the file merged in, around what the pages typed and did not save; conflicts, the conflict zone, saving;
// what cannot be opened; a new file or folder; a folder's listing.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { afterEach, beforeEach, describe, it } from "node:test";
import * as Y from "yjs";
import type { Room } from "@galaxia/livedocs/room";
import { ZONE_GRACE } from "../src/live_docs/rooms.ts";
import { create, TEMP } from "../src/live_docs/files.ts";
import {
  conflicts,
  disk,
  drain,
  edit,
  editors,
  file,
  open,
  refuses,
  refusesLater,
  region,
  root,
  setUp,
  tearDown,
  type,
  updates,
  write,
  zone,
} from "./live_docs_pages.ts";

describe("a file open for editing", () => {
  beforeEach(setUp);
  afterEach(tearDown);

  it("opens as it is", async () => {
    const { room, text } = await open("p1");
    assert.equal(text.toString(), disk());
    assert.equal(room.dirty, false);
  });

  it("sends a page's edit to the others, not to itself", async () => {
    const { room, conn: c1, doc: d1 } = await open("p1", 1);
    const { conn: c2, doc: d2, text: t2 } = await open("p2", 2);
    drain(c1);
    type(room, "p1", d1, 0, "# hi\n");
    const sent = updates(c2);
    assert.equal(sent.length, 1);
    Y.applyUpdate(d2, sent[0][1].update as Uint8Array);
    assert.equal(t2.toString(), "# hi\n" + disk());
    assert.deepEqual(updates(c1), []);
    assert.equal(room.dirty, true);
  });

  it("merges the disk's change around what was not saved", async () => {
    const { room, conn, doc, text } = await open("p1");
    type(room, "p1", doc, 0, "# typed, not saved\n");
    drain(conn);
    write("def f():\n    return 2\n\nx = f()\n"); // an actor's edit, on another line
    room.check();
    const sent = updates(conn);
    assert.ok(sent.length && sent[0][1].disk);
    for (const [, u] of sent) Y.applyUpdate(doc, u.update as Uint8Array);
    const merged = "# typed, not saved\ndef f():\n    return 2\n\nx = f()\n";
    assert.equal(text.toString(), merged);
    assert.equal(room.text.toString(), merged);
    assert.equal(room.dirty, true); // the file has the actor's change, not the typed line
    assert.notEqual(room.changed, null);
    room.save();
    assert.equal(disk(), merged);
    assert.equal(room.dirty, false);
  });

  it("makes a conflict, not a merge, of the same lines changed on both sides", async () => {
    const { room, conn, doc } = await open("p1");
    edit(room, "p1", doc, "return 1", "return 10"); // typed here, not saved
    drain(conn);
    write("def f():\n    return 2\n\nx = f()\n"); // the actor's, the same line
    room.check();
    assert.deepEqual(updates(conn), []); // nothing merged into the page's line
    assert.ok(room.text.toString().includes("return 10"));
    const [c] = conflicts(room);
    assert.deepEqual([region(room, c), c.theirs, c.base], ["    return 10\n", "    return 2\n", "    return 1\n"]);
    assert.ok(disk().includes("return 2")); // the file is the actor's until a page says
    room.settle(c.id as string, "theirs");
    assert.equal(room.text.toString(), disk());
    assert.deepEqual(conflicts(room), []);
    assert.equal(room.dirty, false);
  });

  it("merges lines changed on one side around a conflict", async () => {
    const { room, doc } = await open("p1");
    edit(room, "p1", doc, "return 1", "return 10");
    write("# top\ndef f():\n    return 2\n\nx = f()\ny = 2\n"); // a line above, the same line, a line below
    room.check();
    assert.equal(room.text.toString(), "# top\ndef f():\n    return 10\n\nx = f()\ny = 2\n");
    assert.equal(room.conflicts.size, 1);
  });

  it("keeps both, and keeps mine", async () => {
    const { room, doc, text } = await open("p1");
    type(room, "p1", doc, text.toString().length, "y = 3\n");
    write("def f():\n    return 1\n\nx = f()\nz = 9\n"); // both put a line at the end
    room.check();
    let [c] = conflicts(room);
    assert.deepEqual([region(room, c), c.theirs], ["y = 3\n", "z = 9\n"]);
    room.settle(c.id as string, "both");
    assert.ok(room.text.toString().endsWith("x = f()\ny = 3\nz = 9\n"));
    edit(room, "p1", doc, "return 1", "return 3");
    write("def f():\n    return 4\n\nx = f()\nz = 9\n");
    room.check();
    [c] = conflicts(room);
    room.settle(c.id as string, "mine");
    assert.ok(room.text.toString().includes("return 3"));
    assert.equal(room.dirty, true); // the file has the actor's: a save writes mine
    refuses(() => room.settle(c.id as string, "theirs"), "settled already");
  });

  it("moves a conflict's lines with edits before them", async () => {
    const { room, doc } = await open("p1");
    edit(room, "p1", doc, "x = f()", "x = f() * 2");
    write("def f():\n    return 1\n\nx = g()\n");
    room.check();
    type(room, "p1", doc, 0, "# 😀 a wide note above\n"); // wider in UTF-8 than in UTF-16
    edit(room, "p1", doc, "* 2", "* 3"); // and in it
    const [c] = conflicts(room);
    assert.equal(region(room, c), "x = f() * 3\n");
  });

  it("does not save over a conflict it just found", async () => {
    const { room, doc, text } = await open("p1");
    type(room, "p1", doc, text.toString().length, "y = 3\n");
    write("def f():\n    return 1\n\nx = f()\nz = 9\n"); // not looked at before the save
    refuses(() => room.save(), "Resolve the conflicts");
    assert.ok(disk().endsWith("z = 9\n")); // the actor's line still there
    const [c] = conflicts(room);
    room.settle(c.id as string, "both");
    room.save();
    assert.equal(disk(), "def f():\n    return 1\n\nx = f()\ny = 3\nz = 9\n");
  });

  it("saves the lines of a conflict already shown", async () => {
    const { room, doc } = await open("p1");
    edit(room, "p1", doc, "return 1", "return 10");
    write("def f():\n    return 2\n\nx = f()\n");
    room.check();
    room.save();
    assert.ok(disk().includes("return 10"));
    assert.equal(room.conflicts.size, 0);
  });

  it("asks before a write from before a save undoes it", async () => {
    const { room, doc } = await open("p1");
    edit(room, "p1", doc, "return 1", "return 5");
    room.save();
    write("def f():\n    return 1\n\nx = f() + 1\n"); // a script's: the file before the save, changed
    room.check();
    assert.equal(room.text.toString(), "def f():\n    return 5\n\nx = f() + 1\n"); // its other change merged
    const [c] = conflicts(room); // the saved line: asked about
    assert.deepEqual([region(room, c), c.theirs, c.zone], ["    return 5\n", "    return 1\n", true]);
  });

  it("asks about undoing a save on purpose, then takes it", async () => {
    const { room, doc, text } = await open("p1");
    const original = text.toString();
    edit(room, "p1", doc, "return 1", "return 5");
    room.save();
    write(original); // `git checkout` of the file, say
    room.check();
    const [c] = conflicts(room);
    room.settle(c.id as string, "theirs");
    assert.equal(room.text.toString(), original);
    assert.equal(room.dirty, false);
  });

  it("merges a change after a save to other lines", async () => {
    const { room, doc } = await open("p1");
    edit(room, "p1", doc, "return 1", "return 5");
    room.save();
    write("def f():\n    return 5\n\nx = f() + 1\n"); // read after the save, changed elsewhere
    room.check();
    assert.equal(room.text.toString(), disk());
    assert.equal(room.conflicts.size, 0);
  });

  it("asks about an actor rewriting lines edited here", async () => {
    // auto-saved as typed, then rewritten by an actor that read them: the lines kept, its rewrite shown
    const { room, doc } = await open("p1");
    edit(room, "p1", doc, "return 1", "return 5");
    room.save();
    edit(room, "p1", doc, "x = f()", "x = f() * 2"); // a second save, of another line
    room.save();
    write("def f():\n    return 6\n\nx = f() * 3\n"); // read after both, rewrote both
    room.check();
    const found = conflicts(room)
      .map((c) => [region(room, c), c.theirs, c.zone])
      .sort((p, q) => String(p[0]).localeCompare(String(q[0])));
    assert.deepEqual(found, [
      ["    return 5\n", "    return 6\n", true],
      ["x = f() * 2\n", "x = f() * 3\n", true],
    ]);
  });

  it("keeps in its zone what the pages changed, moved with every edit", async () => {
    const { room, doc } = await open("p1");
    assert.deepEqual(zone(room), []);
    edit(room, "p1", doc, "return 1", "return 1  # 😀 one");
    assert.deepEqual(zone(room), ["return 1  # 😀 one"]);
    write("# a line the actor put on top\ndef f():\n    return 1  # 😀 one\n\nx = f()\n");
    room.check(); // the disk's: not in it, and it moves
    assert.deepEqual(zone(room), ["return 1  # 😀 one"]);
    edit(room, "p1", doc, "x = f()\n", ""); // a line taken out: where it was
    assert.equal(room.zone.length, 2);
    assert.equal(room.zone[1][0], room.zone[1][1]);
  });

  it("asks about a line in the zone changed by the actor after a save", async () => {
    const { room, doc } = await open("p1");
    edit(room, "p1", doc, "return 1", "return 5");
    room.save();
    room.check();
    write("def f():\n    return 6\n\nx = f() + 1\n"); // its line, and another
    room.check();
    assert.equal(room.text.toString(), "def f():\n    return 5\n\nx = f() + 1\n");
    const [c] = conflicts(room);
    assert.equal(c.zone, true);
  });

  it("gives the file back the zone's lines once it is cleared", async () => {
    const { room, doc } = await open("p1");
    edit(room, "p1", doc, "return 1", "return 5");
    room.save();
    assert.deepEqual(room.clearZone().zone, []);
    write("def f():\n    return 6\n\nx = f()\n");
    room.check();
    assert.equal(room.conflicts.size, 0);
    assert.ok(room.text.toString().includes("return 6"));
  });

  it("does not count the actor's rewrite taken as the zone's", async () => {
    const { room, doc } = await open("p1");
    edit(room, "p1", doc, "return 1", "return 5");
    room.save();
    write("def f():\n    return 6\n\nx = f()\n");
    room.check();
    const [c] = conflicts(room);
    room.settle(c.id as string, "theirs");
    write("def f():\n    return 7\n\nx = f()\n"); // the actor again: merged, not asked
    room.check();
    assert.deepEqual([room.conflicts.size, disk()], [0, room.text.toString()]);
  });

  it("makes a second actor's change to a conflict's lines that conflict's", async () => {
    // two actors: the first rewrote a line edited here (a conflict); the second, reading the file, added to the
    // first's rewrite -- not merged around the line kept here: the conflict shows the file's lines as they are now
    const { room, doc } = await open("p1");
    edit(room, "p1", doc, "return 1", "return 1  # many shapes, I suppose");
    room.save();
    write("def f():\n    return 1  # circle\n    # square\n\nx = f()\n"); // the first actor's, in its place
    room.check();
    const [first] = conflicts(room);
    write("def f():\n    return 1  # circle\n    # square\n    # kite\n\nx = f()\n"); // the second's, after it
    room.check();
    assert.equal(room.text.toString(), "def f():\n    return 1  # many shapes, I suppose\n\nx = f()\n");
    const [c] = conflicts(room);
    assert.equal(c.theirs, "    return 1  # circle\n    # square\n    # kite\n");
    assert.deepEqual([c.since, c.zone], [first.since, true]);
    assert.ok((c.at as number) >= (first.at as number));
    room.settle(c.id as string, "theirs");
    assert.equal(room.text.toString(), disk());
  });

  /** A line edited here, saved, then rewritten by an actor: its conflict. */
  function rewritten(room: Room, doc: Y.Doc) {
    edit(room, "p1", doc, "return 1", "return 5");
    room.save();
    write("def f():\n    return 6\n\nx = f()\n");
    room.check();
    const [c] = conflicts(room);
    return c;
  }

  it("puts the file's lines edited in the box in place of the page's", async () => {
    const { room, conn, doc } = await open("p1");
    const c = rewritten(room, doc);
    drain(conn);
    room.settle(c.id as string, "edited", "    return 6 + 1\n", "    return 6\n", "    return 5\n");
    assert.ok(updates(conn).length); // sent to the pages
    assert.deepEqual([conflicts(room), room.text.toString()], [[], "def f():\n    return 6 + 1\n\nx = f()\n"]);
    assert.deepEqual(zone(room), ["    return 6 + 1\n"]); // the page's lines now: the zone's
    room.save();
    assert.equal(disk(), "def f():\n    return 6 + 1\n\nx = f()\n");
    write("def f():\n    return 7\n\nx = f()\n"); // the actor again: asked
    room.check();
    assert.equal(room.conflicts.size, 1);
  });

  it("refuses lines edited from what changed since", async () => {
    const { room, doc } = await open("p1");
    rewritten(room, doc);
    write("def f():\n    return 7\n\nx = f()\n"); // the actor again, while the box was open
    room.check();
    const [c] = conflicts(room);
    const id = c.id as string;
    refuses(
      () => room.settle(id, "edited", "    return 6 + 1\n", "    return 6\n", "    return 5\n"),
      "the proposed lines changed",
    );
    refuses(
      () => room.settle(id, "edited", "    return 7 + 1\n", "    return 7\n", "    return 4\n"),
      "your lines changed",
    );
    refuses(() => room.settle(id, "edited"), "the lines, please");
    assert.equal(room.conflicts.size, 1); // still there, to look at again
    room.settle(id, "edited", "", "    return 7\n", "    return 5\n"); // all taken out
    assert.equal(room.text.toString(), "def f():\n\nx = f()\n");
  });

  it("keeps a conflict beside the one edited on its lines", async () => {
    const { room, doc } = await open("p1");
    edit(room, "p1", doc, "return 1", "return 5");
    edit(room, "p1", doc, "x = f()", "x = f() * 5");
    room.save();
    write("def f():\n    return 6\n\nx = f() * 6\n");
    room.check();
    const [first] = conflicts(room);
    room.settle(first.id as string, "edited", "    return 6\n    # two lines now, 😀\n");
    const [second] = conflicts(room);
    assert.deepEqual([region(room, second), second.theirs], ["x = f() * 5\n", "x = f() * 6\n"]);
    assert.equal(room.text.toString(), "def f():\n    return 6\n    # two lines now, 😀\n\nx = f() * 5\n");
  });

  it("lets its zone go once the file's last page closed it", async () => {
    const { room, conn, doc } = await open("p1");
    edit(room, "p1", doc, "return 1", "return 5");
    room.save();
    room.leave(conn);
    await editors.look();
    assert.ok(room.zone.length); // its stream may come back: kept a moment
    room.idleSince = (room.idleSince as number) - (ZONE_GRACE + 1);
    await editors.look();
    assert.deepEqual(room.zone, []);
  });

  it("saves its own file only, and keeps its mode", async () => {
    fs.chmodSync(file, 0o755);
    const { room, conn, doc } = await open("p1");
    type(room, "p1", doc, 0, "#!/bin/sh\n");
    room.save();
    assert.equal(fs.statSync(file).mode & 0o777, 0o755);
    assert.deepEqual(fs.readdirSync(root).sort(), ["notes.py"]); // nothing left beside it
    room.check(); // its own write: no change from the disk
    assert.deepEqual(
      updates(conn).filter(([, v]) => v.disk),
      [],
    );
  });

  it("writes a file deleted on disk again as it saves", async () => {
    const { room, text } = await open("p1");
    fs.unlinkSync(file);
    room.check();
    assert.equal(room.missing, true);
    room.save();
    assert.equal(disk(), text.toString());
    assert.equal(room.missing, false);
  });

  it("takes a page's cursor with it as it goes", async () => {
    const { room, conn: c1 } = await open("p1", 11);
    const { conn: c2 } = await open("p2", 22);
    room.aware("p1", new Uint8Array([1, 2]));
    assert.deepEqual(
      drain(c2).filter(([n]) => n === "aware"),
      [["aware", { update: new Uint8Array([1, 2]) }]],
    );
    const { conn: c3 } = await editors.join(file, root, "p3", 33); // one that comes later is sent the others' cursors
    const [, init] = drain(c3)[0];
    assert.deepEqual(init.aware, [new Uint8Array([1, 2])]);
    room.leave(c1);
    assert.ok(drain(c2).some(([n, v]) => n === "left" && v.client === 11));
  });

  it("ends a page's old stream when it opens another", async () => {
    const { room, conn: c1 } = await open("p1");
    const { conn: again } = await open("p1");
    assert.equal(c1.queue.takeNow(), null);
    assert.equal(room.conns.get("p1"), again);
  });

  it("stays open after its pages go, with unsaved changes", async () => {
    const { room, conn, doc } = await open("p1");
    type(room, "p1", doc, 0, "# kept\n");
    room.leave(conn);
    const clean = path.join(root, "clean.txt");
    fs.writeFileSync(clean, "x\n");
    const other = await editors.join(clean, root, "p2", 2);
    await editors.leave(other.room, other.conn);
    editors.lingerS = 0;
    editors.poll = 0.01;
    editors.watch();
    for (let i = 0; i < 200 && editors.rooms.has(clean); i++) await new Promise((r) => setTimeout(r, 10));
    assert.equal(editors.rooms.has(clean), false);
    assert.equal(editors.rooms.has(file), true);
    const { text } = await open("p3");
    assert.ok(text.toString().startsWith("# kept\n"));
  });

  it("refuses what cannot be opened", async () => {
    fs.writeFileSync(path.join(root, "b.bin"), Buffer.from([0, 1, 2]));
    fs.writeFileSync(path.join(root, "latin.txt"), Buffer.from("café", "latin1"));
    for (const [p, said] of [
      ["/etc/hosts", "not under"],
      [path.join(root, "b.bin"), "not a text file"],
      [path.join(root, "latin.txt"), "not UTF-8"],
      [path.join(root, "none.txt"), "does not exist"],
      [root, "not a file"],
      ["notes.py", "absolute"],
    ])
      await refusesLater(() => editors.join(p, root, "p", 1), said);
    editors.maxBytes = 10;
    await refusesLater(() => editors.join(file, root, "p", 1), "too large");
  });

  it("makes a new file or folder, and the folders above it", async () => {
    let got = create(path.join(root, "new.py"), root);
    assert.deepEqual(got, { path: path.join(root, "new.py"), dir: false });
    assert.equal(fs.statSync(got.path as string).size, 0);
    got = create(path.join(root, "pkg", "sub"), root, true);
    assert.ok(fs.statSync(got.path as string).isDirectory() && got.dir);
    got = create(path.join(root, "lib", "deep", "m.py"), root); // "lib/deep/m.py": both made
    assert.ok(fs.statSync(got.path as string).isFile());
    assert.ok(fs.statSync(path.join(root, "lib", "deep")).isDirectory());
  });

  it("refuses a new file where one is, or outside the root", async () => {
    for (const [p, as] of [
      [file, "already exists"],
      [path.join(root, "pkg") + "/", "a name"],
      [path.join(root, "notes.py", "x.py"), "a file is in the way"],
      ["/etc/new.txt", "not under"],
      [`${root}/..`, "a name"], // (os.path.join's, not normalised)
      [`${root}/../out.txt`, "not under"],
      ["new.txt", "absolute"],
    ]) {
      let said = as;
      if (p.endsWith("pkg/")) {
        fs.mkdirSync(p, { recursive: true });
        said = "already exists";
      }
      refuses(() => create(p, root), said);
    }
    assert.ok(disk()); // what was there: left as it was
  });

  it("refuses a link out of the root", async () => {
    fs.symlinkSync("/etc/hosts", path.join(root, "hosts"));
    await refusesLater(() => editors.join(path.join(root, "hosts"), root, "p", 1), "not under");
  });

  it("lists a folder's entries", async () => {
    fs.mkdirSync(path.join(root, "src"));
    fs.mkdirSync(path.join(root, ".git"));
    fs.mkdirSync(path.join(root, "node_modules"));
    fs.writeFileSync(path.join(root, "a.txt"), "a");
    fs.writeFileSync(path.join(root, ".x.py.123" + TEMP), "half written");
    const { room, doc } = await open("p1");
    type(room, "p1", doc, 0, "#");
    const got = await editors.listing(root, root);
    const entries = got.entries as Record<string, unknown>[];
    assert.deepEqual(
      entries.map((e) => e.name),
      ["src", "a.txt", "notes.py"],
    );
    assert.deepEqual([entries[2].pages, entries[2].dirty], [1, true]);
    assert.equal(entries[1].pages, 0);
    await assert.rejects(editors.listing("/etc", root), /not under/);
  });
});
