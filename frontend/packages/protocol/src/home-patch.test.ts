// The home's patches (home-patch.ts), on the server's cases (fixtures/home-patches.json, written by
// tests/test_sync_patch.py from the browser tests' home and homes made at random from it): each patch makes the new
// home from the old exactly, keeps what it did not reach, changes neither; what doesn't fit is refused.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import { HOME, PatchError, applyHomePatch, kindsTable, type HomeChange } from "./home-patch.ts";

interface Cases {
  kinds: ReturnType<typeof kindsTable>;
  homes: Record<string, unknown>[];
  cases: { name: string; old: number; new: number; changes: HomeChange[] }[];
  refused: { name: string; home: number; changes: HomeChange[] }[];
}
const fixtures = (): Cases =>
  JSON.parse(fs.readFileSync(path.join(import.meta.dirname, "fixtures", "home-patches.json"), "utf8")) as Cases;

type Group = { name: string; agents: { channel: string }[] };
const groups = (home: unknown) => (home as { gatherers: Group[] }).gatherers;

describe("applyHomePatch", () => {
  it("knows the home's records as the server does", () => {
    assert.deepEqual(kindsTable(), fixtures().kinds);
    assert.equal(HOME.name, "home");
  });

  it("makes each case's new home from its old, exactly", () => {
    const { homes, cases } = fixtures();
    assert.ok(cases.length > 20);
    for (const c of cases) {
      const old = homes[c.old],
        before = JSON.stringify(old),
        changes = JSON.stringify(c.changes);
      const got = applyHomePatch(old, c.changes);
      assert.deepEqual(got, homes[c.new], c.name);
      // an agent whose fields came or went has them in the server's order (one whose fields' order alone changed may
      // not: JSON's objects have none, and `diff` sees no change)
      for (const g of groups(got))
        for (const a of g.agents || []) {
          const keys = (x: object | undefined) => (x ? Object.keys(x) : []);
          const find = (home: unknown) =>
            groups(home)
              .find((x) => x.name === g.name)
              ?.agents?.find((x) => x.channel === a.channel);
          const was = keys(find(old)).sort().join(),
            now = keys(find(homes[c.new]));
          if (was !== [...now].sort().join()) assert.deepEqual(Object.keys(a), now, c.name);
        }
      assert.equal(JSON.stringify(old), before, c.name); // neither changed
      assert.equal(JSON.stringify(c.changes), changes, c.name);
    }
  });

  it("keeps what no change reached, the same objects", () => {
    const { homes, cases } = fixtures();
    let kept = 0;
    for (const c of cases) {
      if (c.changes.some((x) => x.kind === "home" && "put" in x)) continue;
      const got = applyHomePatch(homes[c.old], c.changes);
      const ofGroups = c.changes.filter((x) => ["group", "agent", "app", "notice"].includes(x.kind));
      const named = (id: unknown[]) => ofGroups.some((x) => JSON.stringify(x.id) === JSON.stringify(id));
      const reached = (name: string) => ofGroups.some((x) => x.id[0] === name);
      for (const g of groups(got)) {
        const was = groups(homes[c.old]).find((x) => x.name === g.name);
        if (!was || named([g.name])) continue;
        if (!reached(g.name)) {
          assert.equal(g, was);
          kept++;
        }
        for (const a of g.agents || []) {
          const before: { channel: string }[] = (was.agents || []).filter((x) => x.channel === a.channel);
          if (before.length === 1 && !named([g.name, a.channel])) {
            assert.equal(a, before[0]);
            kept++;
          }
        }
      }
      if (!c.changes.some((x) => x.kind === "harness" || (x.kind === "home" && x.set && "harness_info" in x.set)))
        assert.equal(
          (got as { harness_info: unknown }).harness_info,
          (homes[c.old] as { harness_info: unknown }).harness_info,
        );
    }
    assert.ok(kept > 10);
  });

  it("refuses changes that don't fit the home", () => {
    const { homes, refused } = fixtures();
    for (const c of refused) assert.throws(() => applyHomePatch(homes[c.home], c.changes), PatchError, c.name);
    assert.throws(() => applyHomePatch(homes[0], "nope" as unknown as HomeChange[]), PatchError);
  });

  it("takes any field's name, __proto__ too", () => {
    const home = { gatherers: [{ name: "g", agents: [{ channel: "c", status: "idle" }] }] };
    const got = applyHomePatch(home, [{ kind: "agent", id: ["g", "c"], set: JSON.parse('{"__proto__": 1}') }]);
    const agent = groups(got)[0].agents[0];
    assert.equal(Object.getPrototypeOf(agent), Object.prototype);
    assert.deepEqual(Object.keys(agent), ["channel", "status", "__proto__"]);
  });
});
