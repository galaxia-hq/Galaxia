// An app's own message as Chat draws it (notice.ts, protocol 1.10): its kind's line, filled as plain text; its link, an
// ag:// one alone; a kind not declared, its words' first line past who it is from.
import { describe, expect, it } from "vitest";
import { filled, linked, LINE_MOST, noticeOf, type NoticeApp } from "./notice";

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
