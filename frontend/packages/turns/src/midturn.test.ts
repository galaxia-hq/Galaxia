// A message not the user's, as Chat's view keeps it (heads.ts): the user's own message a turn of its own, where it came
// (step 30), one written while a turn ran too; another agent's or a notice (givenAsRow) a row of the latest turn -- who
// it is from, where it came among the agent's replies -- whether written as the turn ran or starting the agent working
// again after it, its work under that turn; a session's first message alone, with no turn before it, a turn whoever
// wrote it.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { carried, givenAsRow, pass, turnStarts, type Ev } from "./heads.ts";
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

const shape = (turns: ReturnType<typeof turnsOf>) =>
  turns.map((t) => [
    t.text,
    (t.sender as Sender | undefined)?.from ?? null,
    (t.replies as { kind: string; text?: string; sender?: Sender; anew?: boolean }[]).map((r) =>
      r.kind === "received" ? `received:${r.sender!.from}${r.anew ? ":anew" : ""}` : `${r.kind}:${r.text}`,
    ),
  ]);

describe("a message not the user's", () => {
  it("is a row once a turn is there, written as it ran or not; the user's own, a turn; the first message, a turn", () => {
    for (const opened of [true, false]) {
      assert.equal(givenAsRow(coordinator, opened), opened);
      assert.equal(givenAsRow(notice, opened), opened);
      assert.equal(givenAsRow({ ...coordinator, from: "update" }, opened), opened); // a watch's news
      assert.equal(givenAsRow({ ...coordinator, from: "actor" }, opened), opened); // another actor's
      assert.equal(givenAsRow(undefined, opened), false); // the user's own
      assert.equal(givenAsRow(yours, opened), false); // (1.11) the user's words an app carried: theirs
    }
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
    assert.deepEqual(shape(turns), [
      [
        "Go ahead with (1)-(3).",
        "coordinator",
        [
          "text:Setting up a worktree.",
          "received:coordinator",
          "text:Going on with (1).",
          "received:app",
          "text:Pushed.",
        ],
      ],
      ["and also c", null, ["text:Doing c too."]],
    ]);
    assert.equal((turns[0].replies[1] as { sender: Sender }).sender, coordinator);
    // what counts the turns finds the same
    assert.deepEqual(
      turnStarts(evs, []).starts.map((s) => s.row),
      [1, 7],
    );
    assert.deepEqual([...turnStarts(evs, []).rows.keys()], [2, 4]);
  });

  it("starting the agent working again after the user's turn: a row of that turn, its work under it", () => {
    const evs = [
      ev(1, "user_message", [said("Fix the parser.")]),
      ev(2, "agent_message", [reply("Fixed.")]),
      ev(3, "user_message", [said("Also the tests.", coordinator)], ["user", "Also the tests."]),
      ev(4, "agent_message", [reply("Tests fixed too.")]),
      ev(5, "user_message", [said("done", { ...coordinator, from: "update" })], ["user", "done"]), // a watch's news
      ev(6, "agent_message", [reply("Noted.")]),
      ev(7, "user_message", [said("Thanks, now the docs.")]),
      ev(8, "agent_message", [reply("Docs.")]),
    ];
    assert.deepEqual(shape(turnsOf(evs)), [
      [
        "Fix the parser.",
        null,
        ["text:Fixed.", "received:coordinator:anew", "text:Tests fixed too.", "received:update:anew", "text:Noted."],
      ],
      ["Thanks, now the docs.", null, ["text:Docs."]],
    ]);
    const { starts, rows } = turnStarts(evs, []);
    assert.deepEqual(
      starts.map((s) => s.row),
      [1, 7],
    );
    assert.deepEqual(
      [...rows.values()],
      [
        { sender: coordinator, anew: true },
        { sender: { ...coordinator, from: "update" }, anew: true },
      ],
    );
  });

  it("the session's first message, not the user's, its turn's head -- those after it, till the user's, its rows", () => {
    const diagnose: Sender = { from: "app", id: "settings", name: null, kind: "diagnose", by_user: false, text: "x" };
    for (const first of [diagnose, coordinator, { ...coordinator, from: "actor" }]) {
      const evs = [
        ev(1, "user_message", [said("Look into the machine.", first)]),
        ev(2, "agent_message", [reply("Looking.")]),
        ev(3, "user_message", [said("And its disk.", coordinator)], ["user", "And its disk."]),
        ev(4, "agent_message", [reply("Disk full.")]),
        ev(5, "user_message", [said("Clear it.")]),
      ];
      assert.deepEqual(shape(turnsOf(evs)), [
        ["Look into the machine.", first.from, ["text:Looking.", "received:coordinator:anew", "text:Disk full."]],
        ["Clear it.", null, []],
      ]);
    }
  });

  it("after a kept turn (a carry), one not the user's is a row of the latest, never a turn", () => {
    const evs = [
      ev(1, "user_message", [said("Fix the parser.")]),
      ev(2, "agent_message", [reply("Fixed.")]),
      ev(3, "user_message", [said("Now the lexer.")]),
      ev(4, "agent_message", [reply("Lexer fixed.")]),
      ev(5, "user_message", [said("Also its tests.", coordinator)], ["user", "Also its tests."]),
      ev(6, "agent_message", [reply("Tests fixed.")]),
    ];
    const kept = pass(ctx, evs.slice(0, 2), null, false);
    const carry = carried(null, kept.left, 3, []);
    const rest = evs.slice(2);
    assert.deepEqual(shape(pass(ctx, rest, carry, true).turns), shape(turnsOf(evs)));
    assert.deepEqual(shape(turnsOf(evs)).at(-1), [
      "Now the lexer.",
      null,
      ["text:Lexer fixed.", "received:coordinator:anew", "text:Tests fixed."],
    ]);
    // what moves the carry on finds the same (agent.ts's #move: a turn kept before these events)
    assert.deepEqual(
      turnStarts(rest, [], true).starts.map((s) => s.row),
      [3],
    );
  });
});
