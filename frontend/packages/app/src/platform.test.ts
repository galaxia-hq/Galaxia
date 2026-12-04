// The platform's process as a backend knows it (platform.ts): the environment's until a hello says it, then each
// hello's -- a reattach's, the platform started again, the new one's.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { PLATFORM_PID_ENV, platformPid, platformSaid } from "./platform.ts";

describe("the platform's process", () => {
  it("is its parent, else the environment's, else each hello's", () => {
    const was = process.env[PLATFORM_PID_ENV];
    try {
      delete process.env[PLATFORM_PID_ENV];
      assert.equal(platformPid(), process.ppid);
      process.env[PLATFORM_PID_ENV] = "4242";
      assert.equal(platformPid(), 4242);
      platformSaid({ protocol: "1.6", calls: [] }); // (a hello saying none: as before)
      assert.equal(platformPid(), 4242);
      platformSaid({ protocol: "1.6", calls: [], pid: 5151 });
      assert.equal(platformPid(), 5151);
      platformSaid({ protocol: "1.6", calls: [], pid: 6161, reattach: true }); // (the platform started again)
      assert.equal(platformPid(), 6161);
    } finally {
      if (was === undefined) delete process.env[PLATFORM_PID_ENV];
      else process.env[PLATFORM_PID_ENV] = was;
    }
  });
});
