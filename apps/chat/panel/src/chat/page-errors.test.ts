// A live page's error sent back by "Ask to fix" (page-errors.ts): which page, the error quoted as the page's; one set of
// options for each actor's replies, as Markdown's `live` asks.
import { describe, expect, it } from "vitest";
import { fixMessage, livePages } from "./page-errors";

const PAGE = '\n  <div id="c" style="position:relative">\n<script>const top = 1;</script>';

describe("Ask to fix", () => {
  it("names the page by its block's first line and quotes the page's error, its line too", () => {
    const m = fixMessage(
      { kind: "error", message: "SyntaxError: Identifier 'top' has already been declared", line: 3 },
      PAGE,
      "reply",
    );
    expect(m).toBe(
      [
        "The HTML page in your reply didn't work in Chat. The page reported this error (line 3 of its block):",
        "",
        "> SyntaxError: Identifier 'top' has already been declared",
        "",
        'Its block starts with `<div id="c" style="position:relative">`.',
        "Please fix it.",
      ].join("\n"),
    );
  });

  it("keeps the error on one quoted line, a long first line cut, backticks in it kept as code", () => {
    const m = fixMessage(
      { kind: "load", message: "couldn't load\nhttps://cdn.example/x.js", line: 9 },
      "<p>`" + "x".repeat(200) + "</p>",
      "subagent",
    );
    expect(m).toContain("in your subagent's reply");
    expect(m).toContain("reported this error:\n\n> couldn't load https://cdn.example/x.js\n");
    expect(m).not.toContain("line 9"); // (a file not loaded: no line of the block's)
    const start = m.split("\n").find((l) => l.startsWith("Its block starts with"))!;
    expect(start.startsWith("Its block starts with `` <p>`")).toBe(true);
    expect(start.endsWith("… ``.")).toBe(true);
  });

  it("gives one set of options for each actor's replies, and its subagents' apart", () => {
    expect(livePages("g\u0000a")).toBe(livePages("g\u0000a"));
    expect(livePages("g\u0000a")).not.toBe(livePages("g\u0000b"));
    expect(livePages("g\u0000a", "subagent")).not.toBe(livePages("g\u0000a"));
  });
});
