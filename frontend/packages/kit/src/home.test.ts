// The home followed (home.ts): whole, then each change made into it, its actors keyed; a change that doesn't fit, the
// home asked whole again at once; the stream ended, again a second later; again() and stop().
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AGAIN_MS, followHome, type Watching } from "./home";

type Item = Record<string, unknown>;
/** A home.watch played by the test: each stream opened, its items sent by `send`, ended by `end`. */
function watcher() {
  const opened: { topics?: unknown[]; each: (i: Item) => void; closed: boolean; end: () => void }[] = [];
  const g: Watching = {
    system: {
      home: {
        watch(options, each) {
          let end = () => {};
          const done = new Promise<unknown>((r) => (end = () => r(null)));
          const s = { topics: options.topics, each, closed: false, end };
          opened.push(s);
          return {
            close() {
              s.closed = true;
              end();
            },
            done,
          };
        },
      },
    },
  };
  return { g, opened, last: () => opened[opened.length - 1] };
}
const home = (v: number, agents = ["a"]) => ({
  home: { now: v, gatherers: [{ name: "g", agents: agents.map((channel) => ({ channel })) }] },
  v,
});

describe("followHome", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("tells the home whole, then each change made into it, its actors keyed", () => {
    const w = watcher(),
      got: unknown[] = [];
    const f = followHome(w.g, ["gatherers"], (h) => got.push(structuredClone(h)));
    expect(w.last().topics).toEqual(["gatherers"]);
    w.last().each(home(1));
    expect(got).toEqual([{ now: 1, gatherers: [{ name: "g", agents: [{ channel: "a", key: "g\u0000a" }] }] }]);
    w.last().each({ v: 2, base: 1, changes: [{ kind: "home", id: [], set: { now: 2 } }] });
    expect((got[1] as { now: number }).now).toBe(2);
    expect(f.home?.gatherers?.[0].agents?.[0].key).toBe("g\u0000a");
    expect(w.opened).toHaveLength(1);
  });

  it("asks for the home whole again at once where the changes don't fit, a second on where the stream ended", async () => {
    const w = watcher();
    followHome(w.g, null, () => {});
    w.last().each(home(1));
    w.last().each({ v: 3, base: 2, changes: [] }); // made from another home
    expect(w.opened[0].closed).toBe(true);
    await vi.advanceTimersByTimeAsync(0);
    expect(w.opened).toHaveLength(2);
    w.last().end(); // the dashboard ended it
    await vi.advanceTimersByTimeAsync(AGAIN_MS - 1);
    expect(w.opened).toHaveLength(2);
    await vi.advanceTimersByTimeAsync(1);
    expect(w.opened).toHaveLength(3);
  });

  it("follows a home.watch asked before it first (adopt), its items so far first; its own once that one ends", async () => {
    const w = watcher(),
      got: unknown[] = [];
    // asked early, as a panel's head asks it: its first items come before the follower is made
    const held: Item[] = [];
    let to: ((i: Item) => void) | null = null;
    const early = w.g.system.home.watch({ topics: ["gatherers"] }, (i) => (to ? to(i) : held.push(i)));
    w.last().each(home(1));
    const f = followHome(w.g, ["gatherers"], (h) => got.push(structuredClone(h)), {
      adopt: {
        stream: early,
        follow(each) {
          to = each;
          for (const i of held.splice(0)) each(i);
        },
      },
    });
    expect(w.opened).toHaveLength(1); // (none asked of its own)
    expect(got).toEqual([{ now: 1, gatherers: [{ name: "g", agents: [{ channel: "a", key: "g\u0000a" }] }] }]);
    w.last().each({ v: 2, base: 1, changes: [{ kind: "home", id: [], set: { now: 2 } }] });
    expect((got[1] as { now: number }).now).toBe(2);
    w.last().end(); // ended: its own asked a second later, as any stream of its own
    await vi.advanceTimersByTimeAsync(AGAIN_MS);
    expect(w.opened).toHaveLength(2);
    expect(w.last().topics).toEqual(["gatherers"]);
    f.again();
    expect(w.opened).toHaveLength(3);
    f.stop();
    expect(w.last().closed).toBe(true);
  });

  it("asks again when told, and follows no more once stopped", async () => {
    const w = watcher(),
      got: unknown[] = [];
    const f = followHome(w.g, null, (h) => got.push(h));
    f.again();
    await vi.advanceTimersByTimeAsync(0);
    expect(w.opened).toHaveLength(2);
    expect(w.opened[0].closed).toBe(true);
    w.opened[0].each(home(1)); // the old stream's: not told
    expect(got).toEqual([]);
    f.stop();
    expect(w.last().closed).toBe(true);
    w.last().each(home(2));
    await vi.advanceTimersByTimeAsync(AGAIN_MS * 2);
    expect(got).toEqual([]);
    expect(w.opened).toHaveLength(2);
  });
});
