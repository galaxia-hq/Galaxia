// What Esc does to Chat's view, the parts of it no recorded run reaches (view/chat.ts, ported from chat_view.py's
// tests): whether a hang-up took its message back (`took`), and a turn opening that a stop key and the terminal's
// message box stopped, or took back, before the harness recorded anything of it (`stopOn`).
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { took } from "./chat.ts";
import { stopOn } from "./esc.ts";
import type { AgentNow } from "./types.ts";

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
