// Chat's backend's own tests: its setup(galaxia) given @galaxia/app's fake Galaxia's object, as its program gives it
// connect()'s -- its panel's routes for History's records (tests/test_dashboard_history.py's RecordRoutesTest, the
// server's routes these replace) and the reader's own views (the page's /api/views, /views/<name>), and what the
// server's folders held copied into its data folder, once (tests/test_galaxia_home.py's cases of copy_once).
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, it } from "node:test";
import { FakeGalaxia } from "@galaxia/app/testing";
import { setup } from "./backend.ts";
import { copyOnce, MARK } from "./copied.ts";

const FOLDER = path.resolve(import.meta.dirname, "..", ".."); // apps/chat: its app.toml
const OWNER = 4242;
const REC = { id: "0123456789ab", gatherer: "g", kind: "summary", status: "done", output: "## Done", created: 1 };

/** A file written, its folders made. */
const write = (file: string, text: string) => {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, text);
};
/** Every file under `folder`, by its path there, with what it holds. */
const files = (folder: string): Record<string, string> =>
  Object.fromEntries(
    (fs.readdirSync(folder, { recursive: true }) as string[])
      .filter((p) => fs.statSync(path.join(folder, p)).isFile())
      .sort()
      .map((p) => [p, fs.readFileSync(path.join(folder, p), "utf8")]),
  );

describe("Chat's backend", () => {
  let tmp: string, home: string, data: string;
  const started: FakeGalaxia[] = [];
  /** Its backend connected to a fake dashboard on the test's home and data folder. */
  const start = async () => {
    const fake = await FakeGalaxia.start((g) => setup(g, { owner: OWNER, alive: (pid) => pid === OWNER }), {
      folder: FOLDER,
      home,
      data,
    });
    started.push(fake);
    return fake;
  };
  beforeEach(() => {
    tmp = fs.mkdtempSync(path.join(os.tmpdir(), "chat-backend-"));
    home = path.join(tmp, "home");
    data = path.join(home, "galaxia", "apps", "chat", "data");
    fs.mkdirSync(home);
  });
  afterEach(async () => {
    for (const fake of started.splice(0)) await fake.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  });

  it("keeps History's records: written, read, listed and deleted", async () => {
    const fake = await start();
    const inst = await fake.open({ gatherer: "g" });
    assert.deepEqual(await fake.json(inst, "POST", "records", { record: REC }), [200, REC]);
    assert.deepEqual(await fake.json(inst, "GET", `records/${REC.id}`), [200, REC]);
    assert.deepEqual(await fake.json(inst, "GET", "records", undefined, { query: { group: "g" } }), [200, [REC]]);
    assert.deepEqual(await fake.json(inst, "GET", "records", undefined, { query: { group: "h" } }), [200, []]);
    assert.deepEqual(await fake.json(inst, "DELETE", `records/${REC.id}`), [200, { id: REC.id }]);
    assert.deepEqual(await fake.json(inst, "GET", `records/${REC.id}`), [200, null]);
    assert.deepEqual(await fake.json(inst, "GET", "records", undefined, { query: { group: "g" } }), [200, []]);
    assert.deepEqual(fs.readdirSync(path.join(data, "records")), []); // in its data folder
    assert.deepEqual(await fake.json(null, "GET", "records", undefined, { query: { group: "g" } }), [200, []]); // no instance named
  });

  it("marks one running its dashboard's, and refuses what is not a record", async () => {
    const fake = await start();
    const [, kept] = await fake.json(null, "POST", "records", { record: { ...REC, status: "running" } });
    assert.equal((kept as { server: number }).server, OWNER);
    for (const [body, why] of [
      [{}, "a record is an object"],
      [{ record: { ...REC, kind: "poem" } }, "a record's kind is one of summary, memory, agents, skill"],
      [{ record: { ...REC, id: "../../x" } }, "no such extract"],
    ] as const) {
      const [status, got] = await fake.json(null, "POST", "records", body);
      assert.deepEqual([status, got], [400, { error: "invalid", message: why }]);
    }
    assert.deepEqual((await fake.json(null, "GET", "records"))[0], 400); // whose?
    assert.deepEqual((await fake.json(null, "DELETE", "records/..%2F..%2Fx"))[0], 400);
    assert.deepEqual(await fake.json(null, "GET", "records/..%2F..%2Fx"), [200, null]);
    assert.deepEqual((await fake.json(null, "PUT", "records"))[0], 405);
  });

  it("serves the reader's own chat views: their names, and each one's script", async () => {
    write(path.join(data, "views", "b.js"), "window.b = 1;");
    write(path.join(data, "views", "a.view.js"), "window.a = 1;");
    write(path.join(data, "views", "notes.txt"), "not a view");
    write(path.join(data, "views", ".hidden.js"), "not a view");
    write(path.join(data, "views", "folder.js", "x"), "a folder is no view");
    write(path.join(tmp, "elsewhere.js"), "window.linked = 1;");
    fs.symlinkSync(path.join(tmp, "elsewhere.js"), path.join(data, "views", "linked.js"));
    fs.writeFileSync(path.join(data, MARK), "{}"); // (nothing to copy)
    const fake = await start();
    const inst = await fake.open({ gatherer: "g" });
    assert.deepEqual(await fake.json(inst, "GET", "views"), [200, ["a.view.js", "b.js", "linked.js"]]);
    const got = await fake.request(inst, "GET", "views/b.js");
    assert.deepEqual(
      [got.status, got.text(), got.headers["Content-Type"]],
      [200, "window.b = 1;", "text/javascript; charset=utf-8"],
    );
    assert.equal((await fake.request(inst, "GET", "views/linked.js")).text(), "window.linked = 1;");
    for (const name of ["notes.txt", ".hidden.js", "folder.js", "..%2F..%2Felsewhere.js", "none.js"])
      assert.equal((await fake.request(inst, "GET", `views/${name}`)).status, 404, name);
  });

  it("has no views while it has none", async () => {
    const fake = await start();
    assert.deepEqual(await fake.json(null, "GET", "views"), [200, []]);
  });

  it("copies what <home>/galaxia/ held of them in, once, never changing it", async () => {
    const own = path.join(home, "galaxia");
    write(path.join(own, "extracts", `${REC.id}.json`), JSON.stringify(REC));
    write(path.join(own, "views", "mine.js"), "window.mine = 1;");
    const kept = () => [files(path.join(own, "extracts")), files(path.join(own, "views"))];
    const before = kept();
    const fake = await start();
    assert.equal(fs.existsSync(path.join(data, MARK)), false); // not before it is first read
    assert.deepEqual(await fake.json(null, "GET", "records", undefined, { query: { group: "g" } }), [200, [REC]]);
    assert.deepEqual(await fake.json(null, "GET", "views"), [200, ["mine.js"]]);
    assert.deepEqual(JSON.parse(fs.readFileSync(path.join(data, MARK), "utf8")).copied, [
      "galaxia/extracts/",
      "galaxia/views/",
    ]);
    await fake.json(null, "DELETE", `records/${REC.id}`);
    assert.deepEqual(kept(), before); // the server's own, as they were: copied, not moved
    write(path.join(own, "views", "later.js"), "window.later = 1;"); // after the copy: the server's, not Chat's
    const again = await start();
    assert.deepEqual(await again.json(null, "GET", "views"), [200, ["mine.js"]]);
    assert.deepEqual(await again.json(null, "GET", "records", undefined, { query: { group: "g" } }), [200, []]);
  });

  it("copies only what its data folder has not, and tries again where a copy failed", () => {
    const own = path.join(home, "galaxia");
    write(path.join(own, "extracts", `${REC.id}.json`), JSON.stringify(REC));
    write(path.join(own, "views", "mine.js"), "window.mine = 1;");
    write(path.join(data, "views", "kept.js"), "window.kept = 1;"); // its own already
    const locked = path.join(tmp, "locked");
    fs.mkdirSync(locked, { mode: 0o500 });
    const said: unknown[] = [];
    const was = console.error;
    console.error = (...a: unknown[]) => void said.push(a.join(" "));
    try {
      assert.deepEqual(copyOnce(home, path.join(locked, "data")), []); // not written: said, no mark
    } finally {
      console.error = was;
      fs.chmodSync(locked, 0o700);
    }
    assert.match(String(said[0]), /^chat: what .* kept was not copied into .*locked\/data: /);
    assert.deepEqual(copyOnce(home, path.join(locked, "data")), ["galaxia/extracts/", "galaxia/views/"]);
    assert.deepEqual(copyOnce(home, data), ["galaxia/extracts/"]);
    assert.deepEqual(files(path.join(data, "views")), { "kept.js": "window.kept = 1;" });
    assert.deepEqual(copyOnce(home, data), []); // once
    assert.deepEqual(copyOnce(path.join(tmp, "no-home"), path.join(tmp, "data2")), []); // nothing to copy: marked all the same
    assert.equal(fs.existsSync(path.join(tmp, "data2", MARK)), true);
  });
});
