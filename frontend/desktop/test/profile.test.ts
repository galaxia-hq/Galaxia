// frontend/desktop/src/profile.ts: the app's profile in Galaxia's folder of the home, what it kept before in the home's
// desktop/ (actor-gatherer's app's, which may share the home) copied in once, never moved nor changed.
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, readlinkSync, rmSync, statSync, symlinkSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { after, describe, test } from "node:test";
import { fileURLToPath } from "node:url";
import { copyOnce, held, LOCK, MARK, profile, profileOf } from "../src/profile.ts";

const SRC = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "src", "profile.ts");
const tmp = mkdtempSync(path.join(os.tmpdir(), "ag-desktop-profile-test-"));
after(() => rmSync(tmp, { recursive: true, force: true }));
let homes = 0;

/** A home of its own, its desktop/ as actor-gatherer's app keeps it, with Electron's hold on it (`running`: by this
 * process, as a running app's is). */
function home(running = true): string {
  const h = path.join(tmp, `home${homes++}`);
  const put = (rel: string, data: string) => {
    mkdirSync(path.dirname(path.join(h, "desktop", rel)), { recursive: true });
    writeFileSync(path.join(h, "desktop", rel), data);
  };
  put("window.json", '{"x":1,"y":2,"width":900,"height":700}');
  put("permissions.json", '{"https://a.example notifications":true}');
  put("Cookies", "the cookies' database");
  put(path.join("Local Storage", "leveldb", "000003.log"), "storage");
  put(path.join("Partitions", "browser-x", "Cookies"), "a Browser's logins");
  put(path.join("Partitions", "browser-x", "Cache", "Cache_Data", "data_0"), "cached");
  put(path.join("Code Cache", "js", "index"), "compiled");
  put(path.join("GPUCache", "data_1"), "shaders");
  if (running) {
    symlinkSync(`${os.hostname()}-${process.pid}`, path.join(h, "desktop", "SingletonLock"));
    symlinkSync(path.join(tmp, "a-socket"), path.join(h, "desktop", "SingletonSocket"));
  }
  return h;
}

/** Every file and link under `folder`, by its path in it: the hash of its bytes, or where the link points. */
function contents(folder: string): Record<string, string> {
  const out: Record<string, string> = {};
  const walk = (dir: string) => {
    for (const e of readdirSync(dir, { withFileTypes: true })) {
      const p = path.join(dir, e.name);
      if (e.isSymbolicLink()) out[path.relative(folder, p)] = `-> ${readlinkSync(p)}`;
      else if (e.isDirectory()) walk(p);
      else out[path.relative(folder, p)] = createHash("sha256").update(readFileSync(p)).digest("hex");
    }
  };
  walk(folder);
  return out;
}

const mark = (h: string) => JSON.parse(readFileSync(path.join(h, "galaxia", MARK), "utf8")) as { copied: string[] };

describe("copyOnce", () => {
  test("copies what the app kept in the home's desktop/ into Galaxia's folder, once, leaving the old byte for byte", () => {
    const h = home();
    const before = contents(path.join(h, "desktop"));
    const mtime = statSync(path.join(h, "desktop", "Cookies")).mtimeMs;
    assert.deepEqual(copyOnce(h), ["desktop/"]);
    assert.deepEqual(mark(h).copied, ["desktop/"]);
    assert.deepEqual(contents(path.join(h, "desktop")), before); // never moved nor changed
    const got = contents(profileOf(h));
    assert.deepEqual(Object.keys(got).sort(), [
      "Cookies",
      path.join("Local Storage", "leveldb", "000003.log"),
      path.join("Partitions", "browser-x", "Cookies"),
      "permissions.json",
      "window.json",
    ]); // no cache, nor Electron's hold on the profile: this app would take actor-gatherer's for its own
    for (const [rel, hash] of Object.entries(got)) assert.equal(hash, before[rel], rel);
    assert.ok(Math.abs(statSync(path.join(profileOf(h), "Cookies")).mtimeMs - mtime) < 1); // its times kept (to the ms)
    assert.ok(!existsSync(path.join(h, "galaxia", LOCK)));

    // never again: what actor-gatherer's app keeps after, or a profile of this app's taken away
    writeFileSync(path.join(h, "desktop", "window.json"), "{}");
    rmSync(profileOf(h), { recursive: true });
    assert.deepEqual(copyOnce(h), []);
    assert.ok(!existsSync(profileOf(h)));
  });

  test("a home with nothing from before is marked, and nothing made", () => {
    const h = path.join(tmp, `home${homes++}`);
    mkdirSync(h);
    assert.deepEqual(copyOnce(h), []);
    assert.deepEqual(mark(h).copied, []);
    assert.deepEqual(readdirSync(path.join(h, "galaxia")), [MARK]);
  });

  test("no home: nothing copied, nothing made, no mark till there is one", () => {
    const h = path.join(tmp, `home${homes++}`);
    assert.deepEqual(copyOnce(h), []);
    assert.ok(!existsSync(h));
  });

  test("a profile of Galaxia's own already is kept, and marked", () => {
    const h = home(false);
    mkdirSync(profileOf(h), { recursive: true });
    writeFileSync(path.join(profileOf(h), "window.json"), "{}");
    assert.deepEqual(copyOnce(h), []);
    assert.equal(readFileSync(path.join(profileOf(h), "window.json"), "utf8"), "{}");
    assert.ok(existsSync(path.join(h, "galaxia", MARK)));
  });

  test("one that fails is said and tried again at the next start, the mark not written", () => {
    const h = home(false);
    writeFileSync(path.join(h, "galaxia"), "not a folder"); // where Galaxia's folder goes
    const said: string[] = [];
    assert.equal(profile(h, (t) => said.push(t)), profileOf(h));
    assert.match(said.join("\n"), /was not copied into/);
    rmSync(path.join(h, "galaxia"));
    assert.equal(profile(h, (t) => said.push(t)), profileOf(h));
    assert.equal(said.length, 1);
    assert.deepEqual(mark(h).copied, ["desktop/"]);
  });

  test("apps starting at once copy it once: the others find its mark", async () => {
    const h = home(false);
    const start = () =>
      new Promise<string[]>((resolve, reject) => {
        const code = `import { copyOnce } from ${JSON.stringify(SRC)}; console.log(JSON.stringify(copyOnce(${JSON.stringify(h)})));`;
        const child = spawn(process.execPath, ["--experimental-strip-types", "--no-warnings", "--input-type=module", "-e", code], {
          stdio: ["ignore", "pipe", "inherit"],
        });
        let out = "";
        child.stdout.on("data", (d) => (out += d));
        child.on("exit", (status) => (status === 0 ? resolve(JSON.parse(out) as string[]) : reject(new Error(`exit ${status}`))));
      });
    const got = await Promise.all([start(), start(), start(), start()]);
    assert.deepEqual(got.map((copied) => copied.length).sort(), [0, 0, 0, 1]);
    assert.deepEqual(mark(h).copied, ["desktop/"]);
    assert.deepEqual(readdirSync(path.join(h, "galaxia")).sort(), ["desktop", MARK]); // nothing left aside, no lock
  });
});

describe("held", () => {
  test("a lock left by a process that ended is taken; one held by a running process is waited for", () => {
    const lock = path.join(tmp, "lock");
    writeFileSync(lock, "999999999"); // no such process
    assert.equal(held(lock, 1000, () => "ran"), "ran");
    assert.ok(!existsSync(lock));
    const other = spawnSync("sh", ["-c", "echo $$"], { encoding: "utf8" }); // (ended: taken too)
    writeFileSync(lock, other.stdout.trim());
    assert.equal(held(lock, 1000, () => "ran"), "ran");
    writeFileSync(lock, String(process.ppid)); // a running process's
    assert.throws(() => held(lock, 200, () => "ran"), /is held by another process/);
    assert.ok(existsSync(lock)); // not taken from it
    rmSync(lock);
  });
});
