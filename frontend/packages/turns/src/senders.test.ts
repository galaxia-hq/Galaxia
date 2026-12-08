// Who a message not stored yet is from (senders.ts): a prompt the agent scheduled for itself, as it fired, by its words --
// but never a send of the user's from Chat of the same words; and when a stored message is the one it became.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { Store } from "./store.ts";
import { FIRED_EARLY, FIRED_SECONDS, firedAs, fromWhom, SCHEDULE, whose } from "./senders.ts";

const fired = { from: SCHEDULE, id: "e4bd6ede", name: null, text: "Continue" };
const coordinator = { from: "coordinator", id: "c-1", name: null, over: "g", text: "Wait." };

describe("a prompt the agent scheduled for itself", () => {
  it("is its schedule's by its words, unless it is a send of the user's from Chat", () => {
    const s = new Store();
    s.addFact({ row: 1, type: "delivered", at: 1, read: null, payload: { text: "Continue", sender: fired, at: 1 } });
    s.addFact({
      row: 2,
      type: "delivered",
      at: 2,
      read: null,
      payload: { text: "Message from the coordinator agent: Wait.", sender: coordinator, cid: "chat:2" },
    });
    const w = fromWhom(s, null);
    assert.deepEqual(whose(w, null, "Continue"), { sender: fired }); // (its harness's queue: no send's id)
    assert.deepEqual(whose(w, "chat:9", "Continue"), {}); // the user's own, typed in Chat
    assert.deepEqual(whose(w, "chat:2", "anything"), { sender: coordinator });
    assert.equal(w.byWords.has("Continue"), false);
  });

  it("is the message of its words stored as it fired, not one stored long before or after", () => {
    assert.ok(firedAs(100, 100.4));
    assert.ok(firedAs(100, 100 - FIRED_EARLY + 1));
    assert.ok(!firedAs(100, 100 + FIRED_SECONDS + 1));
    assert.ok(!firedAs(100, 100 - FIRED_EARLY - 1));
  });
});
