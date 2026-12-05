// frontend/desktop/src/servers.ts: a window onto another machine's Galaxia, known by its address in its folder.
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { after, describe, test } from "node:test";
import { serverWindowAt } from "../src/servers.ts";

const home = mkdtempSync(path.join(os.tmpdir(), "ag-desktop-servers-"));
after(() => rmSync(home, { recursive: true, force: true }));

function opened(machine: string, url: string | null): string {
  const folder = path.join(home, "windows", machine);
  mkdirSync(path.join(folder, "run"), { recursive: true });
  if (url) writeFileSync(path.join(folder, "run", "address.json"), JSON.stringify({ url, pid: 1 }));
  return folder;
}

describe("a window onto a server, by its address", () => {
  test("none open: nothing", () => {
    assert.equal(serverWindowAt(home, "http://127.0.0.1:53725/"), null);
  });

  test("the window whose origin it is, whatever its path", () => {
    const vm = opened("vm", "http://127.0.0.1:53725");
    opened("box", "http://127.0.0.1:53999");
    opened("off", null); // (its folder there, no window open)
    assert.deepEqual(serverWindowAt(home, "http://127.0.0.1:53725/?x=1"), {
      machine: "vm",
      folder: vm,
      origin: "http://127.0.0.1:53725",
    });
    assert.equal(serverWindowAt(home, "http://127.0.0.1:53999/")?.machine, "box");
  });

  test("any other address: not one", () => {
    assert.equal(serverWindowAt(home, "http://127.0.0.1:4200/"), null);
    assert.equal(serverWindowAt(home, "https://example.com/"), null);
    assert.equal(serverWindowAt(home, "not a url"), null);
  });
});
