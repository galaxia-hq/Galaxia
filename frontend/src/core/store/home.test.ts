// The home as the stream sends it (home.ts): whole, then as patches -- each home handed to the page a copy of its own,
// the same objects as before where no patch reached; a patch not made from the home here refused, for the whole again.
import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import type { Home, HomeChange } from "../api/types";
import { SyncedHome } from "./home";

interface Cases {
  homes: Home[];
  cases: { name: string; old: number; new: number; changes: HomeChange[] }[];
}
const fixtures = (): Cases =>
  JSON.parse(
    fs.readFileSync(path.join(import.meta.dirname, "..", "api", "fixtures", "home-patches.json"), "utf8"),
  ) as Cases;

const AGENT = (channel: string, more: Record<string, unknown> = {}) => ({ channel, status: "idle", last: 1, ...more });
const home = () =>
  ({
    now: 1,
    gatherers: [
      { name: "a", agents: [AGENT("a1"), AGENT("a2")], last: 1 },
      { name: "b", agents: [AGENT("b1")], last: 1 },
    ],
    seen: null,
  }) as unknown as Home;

describe("SyncedHome", () => {
  it("hands each home a copy of the page's own: what the page changes in it, never the home patched next", () => {
    const synced = new SyncedHome();
    const sent = { ...home(), v: 3 };
    const got = synced.whole(sent);
    expect(synced.v).toBe(3);
    expect(got).toEqual(home());
    expect("v" in got).toBe(false);
    expect(got.gatherers[0]).not.toBe(sent.gatherers[0]); // a copy
    got.gatherers[0].agents[0].status = "changed here"; // as the page's modules change what they take
    const next = synced.patch({ v: 4, base: 3, changes: [{ kind: "agent", id: ["a", "a1"], set: { last: 2 } }] })!;
    expect(next.gatherers[0].agents[0]).toMatchObject({ status: "idle", last: 2 });
  });

  it("keeps the agents and groups no patch reached the same objects, and those it reached new", () => {
    const synced = new SyncedHome();
    const first = synced.whole({ ...home(), v: 1 });
    const second = synced.patch({
      v: 2,
      base: 1,
      changes: [
        { kind: "home", id: [], set: { now: 2 } },
        { kind: "agent", id: ["a", "a2"], set: { status: "running" } },
      ],
    })!;
    expect(second).not.toBe(first);
    expect(second.gatherers[1]).toBe(first.gatherers[1]); // group b: untouched
    expect(second.gatherers[0]).not.toBe(first.gatherers[0]); // group a: one of its agents changed
    expect(second.gatherers[0].agents[0]).toBe(first.gatherers[0].agents[0]); // a1 the same
    expect(second.gatherers[0].agents[1]).not.toBe(first.gatherers[0].agents[1]);
    expect(second.gatherers[0].agents[1].status).toBe("running");
    const third = synced.patch({
      v: 3,
      base: 2,
      changes: [
        { kind: "group", id: ["a"], set: { agents: ["a3", "a1", "a2"] } },
        { kind: "agent", id: ["a", "a3"], put: AGENT("a3") },
      ],
    })!;
    expect(third.gatherers[0].agents.map((a) => a.channel)).toEqual(["a3", "a1", "a2"]);
    expect(third.gatherers[0].agents[1]).toBe(first.gatherers[0].agents[0]);
    expect(third.gatherers[0].agents[2]).toBe(second.gatherers[0].agents[1]);
    expect(third.gatherers[1]).toBe(first.gatherers[1]);
  });

  it("refuses a patch whose base is not the home it has, or whose changes don't fit it", () => {
    const synced = new SyncedHome();
    expect(synced.patch({ v: 2, base: 1, changes: [] })).toBeNull(); // none yet
    synced.whole({ ...home(), v: 5 });
    expect(synced.patch({ v: 7, base: 6, changes: [] })).toBeNull(); // one missed
    expect(synced.patch({ v: 6, base: 5, changes: [{ kind: "agent", id: ["a", "nope"], set: { x: 1 } }] })).toBeNull();
    expect(synced.v).toBe(5); // the home it has kept: the page asks for the whole again
    const got = synced.patch({ v: 6, base: 5, changes: [{ kind: "agent", id: ["a", "a1"], set: { x: 1 } }] });
    expect(got && synced.v).toBe(6);
  });

  it("makes the server's homes one patch after another, as the stream sends them", () => {
    const { homes, cases } = fixtures();
    const steps = cases.filter((c) => c.new === c.old + 1 && c.name.startsWith("made at random, step"));
    expect(steps.length).toBeGreaterThan(5);
    const synced = new SyncedHome();
    let got = synced.whole({ ...homes[steps[0].old], v: steps[0].old });
    for (const c of steps) {
      const before = got;
      got = synced.patch({ v: c.new, base: c.old, changes: c.changes })!;
      expect(got, c.name).toEqual(homes[c.new]);
      for (const g of got.gatherers || [])
        for (const a of g.agents || []) {
          const was = before.gatherers.find((x) => x.name === g.name)?.agents.filter((x) => x.channel === a.channel);
          const reached = c.changes.some(
            (x) =>
              (x.kind === "home" && "put" in x) || (x.id[0] === g.name && (x.id.length === 1 || x.id[1] === a.channel)),
          );
          if (was && was.length === 1 && !reached && !(g.agents.filter((x) => x.channel === a.channel).length > 1))
            expect(a, c.name).toBe(was[0]);
        }
    }
  });
});
