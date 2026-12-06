// An app's own message as Chat draws it (notice.ts, protocol 1.10): its kind's line, filled as plain text; its link, an
// ag:// one alone; a kind not declared, its words' first line past who it is from.
import { describe, expect, it } from "vitest";
import { appMessageOf, filled, linked, LINE_MOST, noticeOf, type NoticeApp } from "./notice";

const EXECUTOR: NoticeApp = {
  name: "executor",
  label: "Executor",
  mark: "/apps/mark/executor.svg",
  messages: [{ kind: "command_ended", shape: "notice", line: "{how}: {command}", open: "ag://executor/command/{id}" }],
  asked: { when: "(From the executor: ", pattern: "^(?=\\(From the executor: [^)]*\\)\\s*([\\s\\S]*)$)" },
};

describe("notice", () => {
  it("fills a line's fields as text, on one line, a field it lacks as nothing", () => {
    expect(filled("{how}: {command} ({missing})", { how: "Finished", command: "a\n  b" })).toBe("Finished: a b ()");
    expect(filled("{n} {flag} {list}", { n: 3, flag: false, list: [1, 2] })).toBe("3 false [1,2]");
    expect(filled("{x}", { x: "y".repeat(LINE_MOST + 50) }).length).toBe(LINE_MOST);
    expect(filled("{constructor}", {})).toBe(""); // (its own keys alone)
  });

  it("opens an ag:// link alone, its fields filled as parts of it", () => {
    expect(linked("ag://executor/command/{id}", { id: "a b/c" })).toBe("ag://executor/command/a%20b%2Fc");
    expect(linked("{id}", { id: "javascript:alert(1)" })).toBeNull();
    expect(linked("", { id: "x" })).toBeNull();
  });

  it("is the app's, by its kind; else its words' first line, past who it is from", () => {
    const fields = { how: "Failed", command: "make", id: "executor-1" };
    expect(noticeOf([EXECUTOR], { id: "executor", kind: "command_ended", fields, text: "x" })).toEqual({
      label: "Executor",
      mark: "/apps/mark/executor.svg",
      line: "Failed: make",
      open: "ag://executor/command/executor-1",
    });
    const words = "(From the executor: background command) It ended.\nMore.";
    expect(noticeOf([EXECUTOR], { id: "executor", kind: null, fields: null, text: words }).line).toBe("It ended.");
    expect(noticeOf([], { id: "pager", kind: "x", text: "Hello\nthere" })).toEqual({
      label: "pager",
      mark: null,
      line: "Hello",
      open: null,
    });
  });
});

describe("(1.11) an app's message by its kind's shape", () => {
  const NOTES: NoticeApp = {
    name: "notes",
    label: "Notes",
    mark: null,
    messages: [{ kind: "line", shape: "yours", line: "{page}", open: "ag://notes/page/{page_id}" }],
  };
  const CHAT: NoticeApp = {
    name: "chat",
    label: "Chat",
    mark: null,
    messages: [{ kind: "page_error", shape: "inline" }],
  };
  const apps = [EXECUTOR, NOTES, CHAT];
  it("draws the user's words it carries as theirs: its source line, its link, the words", () => {
    const fields = { page: "Todo <b>", page_id: "p 1", words: "water the plants" };
    expect(
      appMessageOf(apps, { id: "notes", kind: "line", fields, by_user: true, text: "(From my Notes...) x" }),
    ).toEqual({
      shape: "yours",
      label: "Notes",
      mark: null,
      line: "Todo <b>", // (as text: React writes it so)
      open: "ag://notes/page/p%201",
      words: "water the plants",
    });
    // no words field: the words the agent was given; a kind not declared, but the user's: theirs all the same
    expect(appMessageOf(apps, { id: "notes", kind: "line", fields: {}, text: "x" }).words).toBe("x");
    expect(appMessageOf(apps, { id: "notes", kind: "other", by_user: true, text: "y" }).shape).toBe("yours");
  });
  it("is inline where its kind says, a notice by its kind's line, else a notice of its first line", () => {
    expect(appMessageOf(apps, { id: "chat", kind: "page_error", text: "x" }).shape).toBe("inline");
    const n = appMessageOf(apps, {
      id: "executor",
      kind: "command_ended",
      fields: { how: "Done", command: "make" },
      text: "x",
    });
    expect([n.shape, n.line]).toEqual(["notice", "Done: make"]);
    const other = appMessageOf(apps, { id: "gone", name: "Paper news", kind: "picks", text: "Three papers\nmore" });
    expect([other.shape, other.label, other.line]).toEqual(["notice", "Paper news", "Three papers"]);
  });
});
