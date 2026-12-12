// A message the agent sent another actor, as Chat's view keeps it (heads.ts): a row of the turn it was sent in, where it
// sent it -- after the calls before it, among the turn's messages -- not a list of the turn's drawn apart.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { pass, SENT, type Ev } from "./heads.ts";
import type { Part } from "./types.ts";

const ev = (row: number, type: string, parts: Part[]): Ev => ({ row, type, at: row, parts, stored: null });
const asked = (text: string): Part => ({ kind: "text", role: "user", text }) as Part;
const said = (text: string): Part => ({ kind: "text", role: "assistant", text }) as Part;
const ran = (id: string, command: string): Part =>
  ({ kind: "call", id, name: "Bash", input: { command, description: command } }) as unknown as Part;
const message = (text: string) => ({ kind: "send", to: "c-1", to_name: "making_ag coordinator", text, at: 0 });

describe("a message the agent sent another actor", () => {
  it("uses the pending reply's source row to place a sent message before the reply", () => {
    const evs = [
      ev(1, "user_message", [asked("build it")]),
      ev(2, "agent_message", [said("Reading.")]),
      { ...ev(5, "agent_message", [said("Built.")]), row: null, sourceRow: 5 },
    ];
    const sent: [number, Record<string, unknown>][] = [[4, message("the file list")]];
    const { turns } = pass({ stops: [], held: [], reports: {}, sent }, evs, null, true);
    const replies = turns[0].replies as { kind: string; text?: string; sent?: { text: string } }[];
    assert.deepEqual(
      replies.map((r) => r.sent?.text ?? r.text),
      ["Reading.", "the file list", "Built."],
    );
  });

  it("is a row of the turn it was sent in, after the calls before it; one before the pass's first turn, none", () => {
    const evs = [
      ev(1, "user_message", [asked("build it")]),
      ev(2, "agent_message", [said("Reading.")]),
      ev(3, "agent_message", [ran("a", "ls")]),
      ev(5, "agent_message", [ran("b", "make")]),
      ev(7, "agent_message", [said("Built.")]),
      ev(10, "user_message", [asked("ship it")]),
      ev(11, "agent_message", [ran("c", "git push")]),
      ev(13, "agent_message", [said("Shipped.")]),
    ];
    const sent: [number, Record<string, unknown>][] = [
      [12, message("pushed")],
      [0, message("before")],
      [4, message("the file list")],
      [8, message("done")],
    ];
    const { turns } = pass({ stops: [], held: [], reports: {}, sent }, evs, null, true);
    const rows = (n: number) =>
      (turns[n].replies as { kind: string; text?: string; sent?: { text: string }; after: number }[]).map((r) => [
        r.kind,
        r.kind === SENT ? r.sent!.text : r.text,
        r.after,
      ]);
    assert.deepEqual(rows(0), [
      ["text", "Reading.", 0],
      [SENT, "the file list", 1],
      ["text", "Built.", 2],
      [SENT, "done", 2], // (after the turn's last event, before the next turn's message)
    ]);
    assert.deepEqual(rows(1), [
      [SENT, "pushed", 1],
      ["text", "Shipped.", 1],
    ]);
    assert.equal("sent" in turns[0], false);
  });
});
