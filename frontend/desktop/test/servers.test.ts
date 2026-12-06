// frontend/desktop/src/servers.ts: a window onto another machine's Galaxia, known by its address in its folder.
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { after, describe, test } from "node:test";
import { clientsRoot, clientWindows, serverWindowAt } from "../src/servers.ts";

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

// (step 32.1) this machine's clients: each a folder of its own, marked, its window onto its server laid out as a home's
describe("this machine's clients, each a window onto its server", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "ag-desktop-clients-"));
  after(() => rmSync(root, { recursive: true, force: true }));

  function client(name: string, server: string | null, url: string | null): string {
    const folder = path.join(root, name, "windows", server || name);
    mkdirSync(path.join(folder, "run"), { recursive: true });
    if (server) writeFileSync(path.join(root, name, "client.json"), JSON.stringify({ server, as: "mac1" }));
    if (url) writeFileSync(path.join(folder, "run", "address.json"), JSON.stringify({ url, pid: 1 }));
    return folder;
  }

  test("where they live: GALAXIA_CLIENTS, else ~/.galaxia-clients", () => {
    assert.equal(clientsRoot({ GALAXIA_CLIENTS: root }), root);
    assert.equal(clientsRoot({}), path.join(os.homedir(), ".galaxia-clients"));
  });

  test("each whose window is open, by its server; a folder not marked, or with no window open, not one", () => {
    const vm = client("vm", "vm", "http://127.0.0.1:54001");
    client("off", "off", null);
    client("stray", null, "http://127.0.0.1:54002");
    assert.deepEqual(clientWindows(root), [{ machine: "vm", folder: vm, origin: "http://127.0.0.1:54001" }]);
    assert.deepEqual(clientWindows(path.join(root, "none")), []);
  });

  test("a link to a client's page is its window, as a home's window onto a server is", () => {
    assert.equal(serverWindowAt(home, "http://127.0.0.1:54001/x", root)?.machine, "vm");
    assert.equal(serverWindowAt(home, "http://127.0.0.1:54001/"), null, "(no clients looked at)");
    // (the home's own window onto a server still found first)
    assert.equal(serverWindowAt(home, "http://127.0.0.1:53725/", root)?.folder, path.join(home, "windows", "vm"));
  });
});
