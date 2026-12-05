// frontend/desktop/src/relaunch.ts: the app's code hashed and watched, the windows kept across a relaunch.
import assert from "node:assert/strict";
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { after, describe, test } from "node:test";
import { codeOf, keepReopen, REOPEN_FRESH, takeReopen, watchCode } from "../src/relaunch.ts";

const root = mkdtempSync(path.join(os.tmpdir(), "ag-desktop-relaunch-"));
after(() => rmSync(root, { recursive: true, force: true }));
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

function built(name: string, files: Record<string, string>): string {
  const dir = path.join(root, name);
  for (const [f, text] of Object.entries(files)) {
    mkdirSync(path.dirname(path.join(dir, f)), { recursive: true });
    writeFileSync(path.join(dir, f), text);
  }
  return dir;
}

describe("the app's code", () => {
  test("one hash of its files, by their paths and bytes", () => {
    const a = built("a", { "main.js": "one", "sub/x.js": "two" });
    const b = built("b", { "main.js": "one", "sub/x.js": "two" });
    assert.equal(codeOf(a), codeOf(b));
    writeFileSync(path.join(b, "sub/x.js"), "three");
    assert.notEqual(codeOf(a), codeOf(b));
    const c = built("c", { "main.js": "one", "sub/y.js": "two" }); // (the same bytes in another file)
    assert.notEqual(codeOf(a), codeOf(c));
    assert.equal(typeof codeOf(path.join(root, "none")), "string"); // (no folder: a hash still)
  });

  test("watched: told once a build has settled with other code -- never for the same code written again", async () => {
    const dir = built("w", { "main.js": "one", "preload.cjs": "p" });
    const running = codeOf(dir);
    let told = 0;
    const stop = watchCode(dir, running, () => told++, 150);
    writeFileSync(path.join(dir, "main.js"), "one"); // the same code, built again
    await wait(400);
    assert.equal(told, 0);
    writeFileSync(path.join(dir, "main.js"), "two"); // a build, file by file
    await wait(50);
    writeFileSync(path.join(dir, "preload.cjs"), "q");
    await wait(60);
    assert.equal(told, 0); // (still settling)
    await wait(400);
    assert.equal(told, 1);
    writeFileSync(path.join(dir, "main.js"), "three"); // (told once: no more after)
    await wait(400);
    assert.equal(told, 1);
    stop();
  });
});

describe("the windows kept across a relaunch", () => {
  const bounds = { x: 10, y: 20, width: 640, height: 480 };
  const spec = { kind: "item", group: "g", item: "ch1", task: "g\u0000ch1" } as const;

  test("kept, then taken once, as they were", () => {
    const file = path.join(root, "reopen.json");
    const kept = {
      at: 1000,
      servers: [{ origin: "http://127.0.0.1:5000", bounds }],
      items: [{ of: "", spec, bounds }],
    };
    keepReopen(file, kept);
    assert.deepEqual(takeReopen(file, 2000), kept);
    assert.equal(existsSync(file), false);
    assert.equal(takeReopen(file, 2000), null);
  });

  test("none from a list too old, from the future, or not one; what is not a window left out", () => {
    const file = path.join(root, "reopen2.json");
    keepReopen(file, { at: 1000, servers: [], items: [{ of: "", spec, bounds }] });
    assert.equal(takeReopen(file, 1000 + REOPEN_FRESH + 1), null);
    keepReopen(file, { at: 5000, servers: [], items: [] });
    assert.equal(takeReopen(file, 1000), null);
    writeFileSync(file, "not json");
    assert.equal(takeReopen(file, 1000), null);
    writeFileSync(
      file,
      JSON.stringify({
        at: 1000,
        servers: [{ origin: 3, bounds }],
        items: [
          { of: "", spec, bounds: { x: 1 } },
          { of: "", spec, bounds },
        ],
      }),
    );
    assert.deepEqual(takeReopen(file, 1000), { at: 1000, servers: [], items: [{ of: "", spec, bounds }] });
  });
});
