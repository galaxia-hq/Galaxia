// A long conversation's earlier turns: the view carries its latest alone (`turns_from`), the rest are stubs until
// fetched (agents.turns, through the page's `galaxia`, played by a fake) -- a page at a time, once each, then kept and
// put in their place in every view of the actor after.
import type { FakeGalaxia } from "@galaxia/kit/testing";
import { beforeEach, describe, expect, it } from "vitest";
import { fakeGalaxia, turnOf } from "../core/api/testing";
import { PAGE, fetchEarlier, forgetEarlier, isStub, loadedAfter, missing, onEarlier, whole } from "./earlier";
import type { Turn } from "./types";

const turn = (n: number): Turn => turnOf(n, { text: `t${n}`, row_id: 10 * n, end: n });
const all = Array.from({ length: 100 }, (_, n) => turn(n));

let fake: FakeGalaxia, asked: Record<string, unknown>[], came: string[];

beforeEach(() => {
  forgetEarlier();
  asked = [];
  came = [];
  onEarlier((actor) => came.push(actor));
  fake = fakeGalaxia();
  fake.answers["agents.turns"] = async (args: Record<string, unknown>) => {
    asked.push(args);
    const from = args.start as number,
      to = args.stop as number;
    return { turns: all.slice(from, to), turns_from: from, turns_count: all.length };
  };
});

describe("a long conversation's earlier turns", () => {
  it("are stubs in their place until fetched, the latest as the view has them", () => {
    const got = whole("g\0a", all.slice(80), 80);
    expect(got).toHaveLength(100);
    expect(got.slice(0, 80).every(isStub)).toBe(true);
    expect(got.slice(80)).toEqual(all.slice(80));
    expect(got[3].n).toBe(3);
    expect(missing(got, 70, 80)).toBe(true);
    expect(missing(got, 80, 90)).toBe(false);
    expect(loadedAfter(got, 10)).toBe(80);
    const short = all.slice(0, 5);
    expect(whole("g\0a", short, 0)).toBe(short); // a short one's: as it came
  });

  it("are fetched a page at a time, once, and kept for every view after", async () => {
    await Promise.all([fetchEarlier("g\0a", 75, 80), fetchEarlier("g\0a", 78, 80)]);
    expect(asked).toEqual([{ channel: "a", group: "g", start: 80 - PAGE, stop: 80 }]);
    expect(came).toEqual(["g\0a"]);
    const got = whole("g\0a", all.slice(80), 80);
    expect(got.slice(80 - PAGE, 80)).toEqual(all.slice(80 - PAGE, 80));
    expect(isStub(got[80 - PAGE - 1])).toBe(true);
    await fetchEarlier("g\0a", 70, 80); // kept: none asked
    expect(asked).toHaveLength(1);
    await fetchEarlier("g\0a", 50, 80); // only those not kept
    expect(asked[1]).toMatchObject({ start: 80 - 2 * PAGE, stop: 80 - PAGE }); // a page before those kept
    expect(whole("g\0b", all.slice(80), 80).slice(0, 80).every(isStub)).toBe(true); // another actor's: its own
  });

  it("stay stubs when the fetch fails, and are asked for again", async () => {
    fake.answers["agents.turns"] = async () => {
      throw new Error("gone");
    };
    await fetchEarlier("g\0a", 60, 80);
    expect(isStub(whole("g\0a", all.slice(80), 80)[70])).toBe(true);
    expect(came).toEqual([]);
  });
});
