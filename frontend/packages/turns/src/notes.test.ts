// (step 30) An app's message given to the agent as a note as it worked, as Chat's view keeps it (heads.ts): a reply of
// the turn it came in, where it came, who it is from (`appNoteSender`) -- the agent layer's sender of it, else its said
// and its stream's label (an app's own events.insert); a stream's note of no app, none.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { pass, type Ev } from "./heads.ts";
import { appNoteSender } from "./parts.ts";
import type { Part } from "./types.ts";

const ev = (row: number, type: string, parts: Part[]): Ev => ({ row, type, at: row, parts, stored: null });
const note = (payload: unknown): Part =>
  ({ kind: "note", name: "context_stream", text: JSON.stringify(payload) }) as Part;
const sender = {
  from: "app",
  id: "executor",
  name: null,
  kind: "command_ended",
  fields: { code: 0 },
  by_user: false,
  text: "made",
};

describe("an app's note as the agent worked", () => {
  it("is from the app its record says, else its said and stream", () => {
    assert.deepEqual(appNoteSender(JSON.stringify({ stream: "Executor", text: "made", sender })), sender);
    assert.deepEqual(
      appNoteSender(
        JSON.stringify({ stream: "Notes", text: "x", said: { kind: "line", fields: { words: "x" }, by_user: true } }),
      ),
      { from: "app", id: null, name: "Notes", kind: "line", fields: { words: "x" }, by_user: true, text: "x" },
    );
    assert.equal(appNoteSender(JSON.stringify({ stream: "News", text: "plain words" })), null); // (no app's message)
    assert.equal(appNoteSender("{not json"), null);
    assert.equal(appNoteSender(undefined), null);
  });

  it("is a reply of the turn it came in, where it came; another stream's none", () => {
    const evs = [
      ev(1, "user_message", [{ kind: "text", role: "user", text: "build it" } as Part]),
      ev(2, "agent_message", [{ kind: "text", role: "assistant", text: "Building." } as Part]),
      ev(3, "context_stream", [note({ stream: "Executor", text: "made", sender })]),
      ev(4, "context_stream", [note({ stream: "News", text: "plain" })]),
      ev(5, "agent_message", [{ kind: "text", role: "assistant", text: "Built." } as Part]),
    ];
    const { turns } = pass({ stops: [], held: [], reports: {}, sent: [] }, evs, null, true);
    assert.deepEqual(
      (turns[0].replies as { kind: string; text?: string; sender?: unknown }[]).map((r) => [
        r.kind,
        r.text ?? r.sender,
      ]),
      [
        ["text", "Building."],
        ["app_note", sender],
        ["text", "Built."],
      ],
    );
  });
});

describe("a subagent's report, its start in a turn held by its message alone (step 36)", () => {
  it("is said to be of a subagent started in an earlier turn, in the turn it came in; known, under its own", () => {
    const report = {
      kind: "note",
      name: "agent",
      said: { kind: "agent_report", detail: { from: "ab81", text: "Ran ls." } },
    } as unknown as Part;
    const evs = [
      ev(10, "user_message", [{ kind: "text", role: "user", text: "and now?" } as Part]),
      ev(11, "context", [report]),
    ];
    const bare = {
      row: 10,
      heads: [],
      wentOn: [],
      ats: [],
      inOrder: true,
      agents: {},
      spawned: {},
      skills: {},
      used: [],
      asked: [],
      leftOut: [],
      bare: true,
    };
    const held = pass({ stops: [], held: [], reports: {}, sent: [] }, evs, bare, true).turns;
    assert.deepEqual(
      held[0].replies.map((r) => [r.kind, r.earlier ?? false]),
      [["report", true]],
    );
    const read = pass({ stops: [], held: [], reports: {}, sent: [] }, evs, { ...bare, bare: false }, true).turns;
    assert.deepEqual(
      read[0].replies.map((r) => [r.kind, r.earlier ?? false]),
      [["report", false]],
    );
  });
});
