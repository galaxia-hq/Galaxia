// Under tests the user's own home is refused (galaxia/core/home.py's UNDER TESTS): the platform's homeFolder -- the
// home it serves, said or not -- refuses one of the user's own Galaxia folders (~/.galaxia, its server's folder, the
// clients'), or a folder in one, said with its path, where GX_TESTING=1 and no test means it (GX_TESTING_DEFAULT_HOME).
// HOME is a folder of the test's own throughout: nothing of the user's is read.
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { after, describe, it } from "node:test";
import { homeFolder, refusedHome } from "../src/shared/home_folder.ts";

const tmp = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "gx-uh-")));
const user = path.join(tmp, "user");
fs.mkdirSync(user);
after(() => fs.rmSync(tmp, { recursive: true, force: true }));

describe("the platform's home, under tests", () => {
  const env = { HOME: user, GX_TESTING: "1" } as NodeJS.ProcessEnv;

  it("refuses the user's own, said or not, with its path", () => {
    assert.throws(() => homeFolder(undefined, env), new RegExp(`${path.join(user, ".galaxia")} is the user's own`));
    for (const said of [".galaxia", ".galaxia-server", ".galaxia-clients/srv", ".galaxia/agents"])
      assert.throws(() => homeFolder(path.join(user, said), env), /refused/);
  });

  it("keeps a test's own, and the user's where not under tests or meant", () => {
    const mine = path.join(tmp, "home");
    assert.equal(homeFolder(mine, env), mine);
    assert.equal(homeFolder(undefined, { ...env, GALAXIA_HOME: mine }), mine);
    assert.equal(refusedHome(path.join(user, ".galaxia-node"), env), null);
    assert.equal(homeFolder(undefined, { HOME: user }), path.join(user, ".galaxia"));
    assert.equal(homeFolder(undefined, { ...env, GX_TESTING_DEFAULT_HOME: "1" }), path.join(user, ".galaxia"));
  });
});
