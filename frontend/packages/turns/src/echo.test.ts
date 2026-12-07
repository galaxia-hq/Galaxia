// A message written twice -- its words as a message, then the same words through chat_say (echo.ts): Codex writes the
// note it means to send before the call that sends it, as one was recorded live (Codex 0.169.1, gpt-6-luna).
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { pass, type Ev } from "./heads.ts";
import type { Part } from "./types.ts";

const ev = (row: number, type: string, parts: Part[]): Ev => ({ row, type, at: row, parts, stored: null });
const asked = (text: string): Part => ({ kind: "text", role: "user", text }) as Part;
const reply = (text: string, message_type?: string): Part =>
  ({ kind: "text", role: "assistant", text, ...(message_type ? { message_type } : {}) }) as Part;
const thought = (): Part => ({ kind: "thinking", text: "" }) as Part;
const script = (id: string): Part => ({ kind: "call", id, name: "exec", input: "...", calls: [] }) as unknown as Part;
const ctx = { stops: [], held: [], reports: {}, sent: [] };
const replies = (evs: Ev[]) =>
  (pass(ctx, evs, null, true).turns[0].replies as { kind: string; text?: string; message_type?: string }[])
    .filter((r) => r.kind === "text")
    .map((r) => `${r.message_type ?? "untyped"}:${r.text}`);

describe("a message written twice", () => {
  it("keeps the typed one where the untyped words just before it are the same", () => {
    const evs = [
      ev(1, "user_message", [asked("Keep me posted.")]),
      ev(2, "agent_message", [reply("I’ll first list the files.")]),
      ev(3, "agent_reasoning", [thought()]),
      ev(4, "tool_call", [reply("I’ll first list the files.", "progress_update"), script("x1")]),
      ev(5, "agent_message", [reply("Something else.")]),
      ev(6, "tool_call", [reply("Counting now.", "progress_update"), script("x2")]),
      ev(7, "agent_message", [reply("3 lines in all.")]),
    ];
    assert.deepEqual(replies(evs), [
      "progress_update:I’ll first list the files.",
      "untyped:Something else.",
      "progress_update:Counting now.",
      "untyped:3 lines in all.",
    ]);
  });

  it("leaves a typed message alone after other words, or after the same typed", () => {
    const evs = [
      ev(1, "user_message", [asked("Go.")]),
      ev(2, "tool_call", [reply("Same.", "persistent_message")]),
      ev(3, "tool_call", [reply("Same.", "persistent_message")]),
    ];
    assert.deepEqual(replies(evs), ["persistent_message:Same.", "persistent_message:Same."]);
  });
});
