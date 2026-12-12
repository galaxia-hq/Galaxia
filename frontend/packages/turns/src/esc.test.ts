// What Esc does to Chat's view, the parts of it no recorded run reaches (view/chat.ts, ported from chat_view.py's
// tests): whether a hang-up took its message back (`took`), and a turn opening that a stop key and the terminal's
// message box stopped, or took back, before the harness recorded anything of it (`stopOn`).
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { took } from "./chat.ts";
import { stopOn } from "./esc.ts";
import { pass, type Ev } from "./heads.ts";
import { contextOf } from "./pass-input.ts";
import { Store } from "./store.ts";
import { Kind, type AgentNow, type Obj, type Part } from "./types.ts";

/** A hang-up (Esc) at 10.0 on the call of row 5, "Hello", stored at 9.0. */
const SHOWN: [number | null, string, number | null][] = [[5, "Hello", 9.0]];
function tookBack(
  o: {
    takesBack?: boolean;
    shown?: typeof SHOWN;
    prompts?: { text: string; sent: number }[];
    words?: string | null;
  } & Record<string, unknown> = {},
): boolean {
  const { takesBack = true, shown = SHOWN, prompts = [], words = "Hello", ...b } = o;
  const hangUp = { read: 1, row: 5, reached: "nothing", withdrawn: null, at: 10.0, ...b };
  return took(hangUp as never, words, shown as never, prompts, takesBack);
}

describe("a hang-up's message taken back", () => {
  it("is as the hook says", () => {
    assert.equal(tookBack({ withdrawn: true }), true);
    assert.equal(tookBack({ withdrawn: false }), false);
    assert.equal(tookBack({ withdrawn: true, reached: "text" }), false); // its words had come: the harness keeps it
    assert.equal(tookBack({ withdrawn: true, words: null }), false); // no user's message of its own
  });

  it("is, where an older hook hid what it withdrew, as its words had come or not", () => {
    for (const takesBack of [true, false]) {
      assert.equal(tookBack({ takesBack, shown: [] }), true);
      assert.equal(tookBack({ takesBack, shown: [], reached: "text" }), false);
    }
  });

  it("goes, shown by an older hook, by the harness sending it again", () => {
    const again = [
      { text: "Hello", sent: 9.0 },
      { text: "Hello", sent: 12.0 },
    ];
    for (const reached of ["nothing", null]) {
      assert.equal(tookBack({ reached, prompts: again }), true); // ag kept its row for the message sent again
      assert.equal(tookBack({ reached, prompts: again.slice(0, 1) }), false); // a later call of its turn
      assert.equal(tookBack({ reached, prompts: again, shown: [...SHOWN, [8, "Hello", 12.1]] }), false);
      assert.equal(tookBack({ reached, prompts: [{ text: "Bye", sent: 12.0 }] }), false);
    }
    assert.equal(tookBack({ reached: "text", prompts: again }), false); // its words had come: the harness keeps it
    assert.equal(tookBack({ takesBack: false, prompts: [{ text: "Hello", sent: 12.0 }] }), false); // a harness keeping it
  });

  it("is not one the harness's record says it kept", () => {
    assert.equal(tookBack({ withdrawn: true, kept: true }), false);
    assert.equal(tookBack({ withdrawn: true, kept: false }), true);
  });
});

describe("a turn opening stopped before its harness had it", () => {
  const now = (stoppedAt: number | null, box: string | null) =>
    ({ terminal: { open: true, shown: null, box, stopped_at: stoppedAt, typed: null } }) as unknown as AgentNow;
  const opening = { text: "Hello", cid: "p1", began: 100.0, seen: false, unseen: false };

  it("is stopped by a stop key and an empty box, taken back by its message back in the box", () => {
    const [stopped, back] = stopOn(opening, now(100.4, "empty"));
    assert.deepEqual([(stopped?.stopped as { kind: string }).kind, back], ["interrupted", null]);
    assert.deepEqual(stopOn(opening, now(100.4, "holds")), [
      null,
      { text: "Hello", at: 100.4, cid: "p1", since: 100.0 },
    ]);
  });

  it("is left opening with no stop key after it, or a box not known", () => {
    for (const n of [now(null, null), now(99.0, "empty"), now(100.4, null), now(100.4, "away")])
      assert.deepEqual(stopOn(opening, n), [opening, null]);
  });

  it("is not stopped by the box once its harness has it", () => {
    const seen = { ...opening, seen: true };
    assert.deepEqual(stopOn(seen, now(100.4, "empty")), [seen, null]);
  });
});

describe("an interruption the relay recorded after text, with no native stop", () => {
  const failed = (row: number, at: number, read: number | null) => ({
    row,
    at,
    type: "call_failed",
    read,
    payload: { status: 499, reached: "text", withdrawn: false },
  });
  const user = (row: number, at: number, words: string) => ({ row, at, said: [words], kind: Kind.USER, words });
  const evs = (rows: [number, number, string][]): Ev[] =>
    rows.map(([row, at, text]) => ({
      row,
      at,
      type: "user_message",
      parts: [{ kind: "text", role: "user", text } as Part],
      stored: null,
    }));
  const stoppedTurns = (store: Store, rows: [number, number, string][]) =>
    pass({ ...contextOf(store), sent: [] }, evs(rows), null, true).turns.map(
      (t) => (t.stopped as Obj | null)?.kind ?? null,
    );

  it("shows it once a fresh prompt follows, and not over a native stop", () => {
    const store = new Store();
    store.addUser(user(5, 9, "Hello"));
    store.addReads([{ id: 1, at: 9.1, row: 5 }]);
    store.addFact(failed(8, 10, 1));
    assert.deepEqual(contextOf(store).stops, []);
    store.addUser(user(9, 11, "Try again"));
    assert.deepEqual(contextOf(store).stops, [{ kind: "interrupted", at: 10, text: null, status: null, reason: null }]);
    store.addFact({ row: 10, at: 12, type: "turn_stopped", read: null, payload: { how: "over", at: 10.5 } });
    assert.deepEqual(contextOf(store).stops, []);
  });

  it("puts it on the interrupted turn when it was stored after the next prompt", () => {
    const store = new Store();
    store.addUser(user(5, 9, "Hello"));
    store.addUser(user(9, 11, "Try again"));
    store.addReads([
      { id: 1, at: 9.1, row: 5 },
      { id: 2, at: 11.1, row: 9 },
    ]);
    store.addFact(failed(12, 13, 1)); // after "Try again", for the call that answered "Hello"
    const [stop] = contextOf(store).stops;
    assert.equal(stop.kind, "interrupted");
    assert.ok(stop.at >= 9 && stop.at < 11, String(stop.at));
    const rows: [number, number, string][] = [
      [5, 9, "Hello"],
      [9, 11, "Try again"],
    ];
    assert.deepEqual(stoppedTurns(store, rows), ["interrupted", null]);
    store.addUser(user(14, 15, "And again")); // a later prompt never moves it onto "Try again"
    assert.deepEqual(stoppedTurns(store, [...rows, [14, 15, "And again"]]), ["interrupted", null, null]);
  });

  it("is not inferred for a failure whose read is unknown", () => {
    const store = new Store();
    store.addUser(user(5, 9, "Hello"));
    store.addFact(failed(8, 10, null));
    store.addFact(failed(9, 10.2, 7)); // a read the store does not have
    store.addUser(user(10, 11, "Try again"));
    assert.deepEqual(contextOf(store).stops, []);
  });
});
