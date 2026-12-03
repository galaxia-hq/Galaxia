// installer/'s finding, read only (application_layer/installer/finding.py's rules): apps found in GALAXIA_APPS_PATH's
// folders, the home's apps/ and Galaxia's own, in that order -- a later one winning its name, in its first place; a
// manifest that can't be read, or asks a newer protocol, found broken with why; a second first party app asking a slot
// of the screen's own another has, broken; where each folder is; which are first party.
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { describe, it } from "node:test";
import { Finding } from "../src/installer/finding.ts";

const tmp = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "gxi-")));
const app = (root: string, name: string, more = "") => {
  fs.mkdirSync(path.join(tmp, root, name), { recursive: true });
  fs.writeFileSync(
    path.join(tmp, root, name, "app.toml"),
    `name = "${name}"\nlabel = "${name}"\nversion = "1"\n${more}`,
  );
};

describe("the installer's finding", () => {
  it("finds the apps in order, the broken with why, one app a slot of the screen's own", () => {
    app("shipped", "chat", '[panel]\nentry = "p.html"\nslot = "agent"\n');
    fs.writeFileSync(path.join(tmp, "shipped", "chat", "p.html"), "");
    app("shipped", "pane2", '[panel]\nentry = "p.html"\nslot = "agent"\n');
    fs.writeFileSync(path.join(tmp, "shipped", "pane2", "p.html"), "");
    app("shipped", "notes");
    app("home/apps", "notes", 'description = "the home\'s"\n');
    app("path", "newer", 'galaxia = "9.0"\n');
    app("path", "bad", "capabilities = 5\n");
    fs.mkdirSync(path.join(tmp, "path", "no-manifest"));
    const f = new Finding(path.join(tmp, "home"), path.join(tmp, "shipped"), {
      GALAXIA_APPS_PATH: path.join(tmp, "path"),
    });
    const { apps, broken } = f.found();
    assert.deepEqual([...apps.keys()], ["notes", "chat"]);
    assert.equal(apps.get("notes")?.description, ""); // (the home's first, Galaxia's own after it: the last wins)
    assert.match(broken.get(path.join(tmp, "path", "newer")) ?? "", /9\.0/);
    assert.ok(broken.get(path.join(tmp, "path", "bad")));
    assert.equal(
      broken.get(path.join(tmp, "shipped", "pane2")),
      "pane2 asks for the screen's agent slot, which chat has: one app a slot",
    );
    assert.equal(f.origin(path.join(tmp, "home", "apps", "notes")), "home");
    assert.equal(f.origin(path.join(tmp, "shipped", "chat")), "galaxia");
    assert.equal(f.origin(path.join(tmp, "path", "bad")), "path");
    assert.ok(f.firstParty(apps.get("chat")!));
    assert.deepEqual(f.shippedNames(), ["chat", "notes", "pane2"]);
    const first = f.found();
    assert.equal(f.found(), first); // (found once; again after forget())
    f.forget();
    assert.notEqual(f.found(), first);
    fs.rmSync(tmp, { recursive: true, force: true });
  });
});
