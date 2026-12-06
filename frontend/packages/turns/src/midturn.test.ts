// A message written while a turn ran, as Chat's view keeps it (heads.ts): the user's own a turn of its own, where it
// came (step 30); another agent's or a notice (givenAsRow) a row of the turn it came in -- who it is from, where it came
// among the agent's replies -- the turn going on with it, its work under one turn.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { givenAsRow, pass, turnStarts, type Ev } from "./heads.ts";
import type { Part, Sender } from "./types.ts";

const ev = (row: number, type: string, parts: Part[], stored: [string, string] | null = null): Ev => ({
  row,
  type,
  at: row,
  parts,
  stored,
});
const said = (text: string, sender?: Sender): Part =>
  ({ kind: "text", role: "user", text, ...(sender ? { sender } : {}) }) as Part;
const reply = (text: string): Part => ({ kind: "text", role: "assistant", text }) as Part;
const coordinator: Sender = { from: "coordinator", id: "c-1", name: null, text: "Go on with (1) first." };
const notice: Sender = { from: "app", id: "executor", name: null, kind: "command_ended", by_user: false, text: "done" };
const yours: Sender = { from: "app", id: "notes", name: null, kind: "line", by_user: true, text: "also b" };

const ctx = { stops: [], held: [], reports: {}, sent: [] };
const turnsOf = (evs: Ev[]) => pass(ctx, evs, null, true).turns;

describe("a message written while a turn ran", () => {
  it("is a row of the turn it came in where another agent or an app's notice wrote it; the user's own, a turn", () => {
    assert.equal(givenAsRow("mid_turn", coordinator), true);
    assert.equal(givenAsRow("mid_turn", notice), true);
    assert.equal(givenAsRow("mid_turn", { ...coordinator, from: "update" }), true); // a watch's news
    assert.equal(givenAsRow("mid_turn", undefined), false); // the user's own
    assert.equal(givenAsRow("mid_turn", yours), false); // (1.11) the user's words an app carried: theirs
    assert.equal(givenAsRow("user", coordinator), false); // one that started the agent's turn: a turn
  });

  it("keeps another agent's mid-turn message among the turn's replies, where it came, and the turn's work under one turn", () => {
    const evs = [
      ev(1, "user_message", [said("Go ahead with (1)-(3).", coordinator)]),
      ev(2, "agent_message", [reply("Setting up a worktree.")]),
      ev(3, "user_message", [said("wrapped", coordinator)], ["mid_turn", "Go on with (1) first."]),
      ev(4, "agent_message", [reply("Going on with (1).")]),
      ev(5, "user_message", [said("wrapped", notice)], ["mid_turn", "done"]),
      ev(6, "agent_message", [reply("Pushed.")]),
      ev(7, "user_message", [said("wrapped")], ["mid_turn", "and also c"]), // the user's own: a turn of its own
      ev(8, "agent_message", [reply("Doing c too.")]),
    ];
    const turns = turnsOf(evs);
    assert.deepEqual(
      turns.map((t) => [t.text, (t.sender as Sender | undefined)?.from ?? null]),
      [
        ["Go ahead with (1)-(3).", "coordinator"],
        ["and also c", null],
      ],
    );
    const rows = (turns[0].replies as { kind: string; text?: string; sender?: Sender }[]).map((r) => [
      r.kind,
      r.text ?? r.sender?.from,
    ]);
    assert.deepEqual(rows, [
      ["text", "Setting up a worktree."],
      ["received", "coordinator"],
      ["text", "Going on with (1)."],
      ["received", "app"],
      ["text", "Pushed."],
    ]);
    assert.equal((turns[0].replies[1] as { sender: Sender }).sender, coordinator);
    // what counts the turns finds the same
    assert.deepEqual(
      turnStarts(evs, []).starts.map((s) => s.row),
      [1, 7],
    );
    assert.deepEqual([...turnStarts(evs, []).rows.keys()], [2, 4]);
  });
});
