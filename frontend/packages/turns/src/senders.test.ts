// Who a message not stored yet is from (senders.ts): a prompt the agent scheduled for itself, as it fired, by its words --
// but never a send of the user's from Chat of the same words; and when a stored message is the one it became.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { Store, type UserMessage } from "./store.ts";
import {
  FIRED_CUT,
  FIRED_EARLY,
  FIRED_SECONDS,
  firedAs,
  firedWords,
  fromWhom,
  relabelFired,
  SCHEDULE,
  whose,
} from "./senders.ts";
import { said } from "./text.ts";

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

  it("is the message whose words start with its record's, where that holds its first 200 characters alone", () => {
    const prompt = (
      "Check the full selection's log and sort its failures, mine from the load's flakes; then report " +
      "to the coordinator and ask to push. "
    )
      .repeat(3)
      .trim();
    const cut = prompt.slice(0, FIRED_CUT);
    const sender = { from: SCHEDULE, id: "7b3175cd", name: null, text: cut };
    assert.ok(firedWords(cut, said(prompt)));
    assert.ok(!firedWords("Go on", said("Go on, and then stop."))); // (a prompt whole: its words alone)
    const s = new Store();
    s.addFact({ row: 1, type: "delivered", at: 1, read: null, payload: { text: cut, sender, at: 1 } });
    const w = fromWhom(s, null);
    assert.deepEqual(whose(w, null, prompt), { sender }); // (its harness's queue)
    assert.deepEqual(whose(w, "chat:9", prompt), {}); // the user's own, typed in Chat
    const users: UserMessage[] = [
      { row: 5, at: 1.2, said: [prompt], kind: "user", words: prompt },
      { row: 6, at: 3600, said: [prompt], kind: "user", words: prompt }, // an hour after: the user's
    ];
    relabelFired({ text: cut, sender, at: 1 }, users, []);
    assert.deepEqual(
      users.map((u) => u.sender),
      [sender, undefined],
    );
  });
});
