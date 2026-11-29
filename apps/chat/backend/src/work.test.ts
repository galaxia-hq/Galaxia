// What an agent at work is doing, as Chat's view says it (view/work.ts: work.py's `summary` and `ok`, ported): how a
// call went, and a turn's calls -- the newest running, the newest ended, the failures in a row.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { ok, summary, TESTS_FAILED, type Act } from "./view/work.ts";

const went = (kind: string, error: boolean, output: string) => ok(kind, error, TESTS_FAILED.test(output));

describe("an agent at work", () => {
  it("says how a call went: a test run by its words, any other by its error", () => {
    assert.equal(went("test", false, "Ran 3 tests in 0.1s\n\nOK"), true);
    assert.equal(went("test", false, "Ran 3 tests\n\nFAILED (failures=1)"), false);
    assert.equal(went("test", false, "=== 2 failed, 9 passed in 1.2s ==="), false);
    assert.equal(went("read", false, "FAILED (this is only text)"), true); // only a test run's words count
    assert.equal(went("read", true, ""), false);
  });

  it("says the newest running, the newest ended and the failures in a row", () => {
    const calls: Act[] = [
      { id: "a", kind: "edit", ended: 1, ok: true },
      { id: "b", kind: "test", ended: 3, ok: false },
      { id: "c", kind: "team", ended: null, ok: true },
      { id: "d", kind: "read", ended: 4, ok: false },
      { id: "e", kind: "team", ended: null, ok: true },
    ];
    assert.deepEqual(summary(calls), {
      doing: "team",
      last: "team",
      helpers: 2,
      ended: { id: "d", kind: "read", ok: false, at: 4 },
      failed: 2,
    });
    assert.deepEqual(summary([]), { doing: null, last: null, helpers: 0, ended: null, failed: 0 });
  });
});
