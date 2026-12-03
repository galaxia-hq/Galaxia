// What an agent at work is doing, as Chat's view says it (view/work.ts): the kind of work each call does (`doing`, the
// agent layer's work.py's until step 22.4c), how a call went, and a turn's calls -- the newest running, the newest
// ended, the failures in a row.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { simpleCommands } from "./view/shell.ts";
import { commandsFirst, doing, doingOf, doings, ok, summary, TESTS_FAILED, type Act } from "./view/work.ts";
import type { Event, Page } from "./view/types.ts";

/** A shell call's kind: its command, and the files the agent layer read it to change (a part's `writes`). */
const shell = (command: string, writes: string[] = []) =>
  doingOf({ kind: "call", action: "shell", view: { shape: "shell", command }, writes });

const went = (kind: string, error: boolean, output: string) => ok(kind, error, TESTS_FAILED.test(output));

describe("an agent at work", () => {
  it("says a tool call's kind by what it does, as its harness's rules read it (its action and its view's shape)", () => {
    // claude's Read, Grep, WebFetch, Edit, Agent, Monitor, TodoWrite, Artifact, an MCP server's tool; codex's
    // apply_patch, spawn_agent, update_plan, view_image, web_search -- as their rules read them
    const read = (action: string, shape: string) => doing(action, { shape }, false);
    assert.deepEqual(
      [
        ["read", "read"],
        ["search", "search"],
        ["web", "web"],
        ["edit", "edit"],
        ["delegate", "agent"],
        ["task", "other"],
        ["other", "todo"],
        ["publish", "other"],
        ["other", "other"],
      ].map(([a, s]) => read(a, s)),
      ["read", "search", "search", "edit", "team", "wait", "edit", "ship", "run"],
    );
    assert.deepEqual(
      [
        ["edit", "patch"],
        ["delegate", "agent"],
        ["other", "todo"],
        ["read", "read"],
        ["web", "web"],
      ].map(([a, s]) => read(a, s)),
      ["edit", "team", "edit", "read", "search"],
    );
    assert.equal(doing(null, null, false), "run"); // no rules read it (pi's, opencode's)
    assert.equal(doing("constructor", { shape: "other" }, false), "run"); // (no object's own keys)
  });

  it("says a shell command's kind by what it runs", () => {
    assert.equal(shell("cd /r && sed -n 1,80p a.py && git log --oneline -3"), "read");
    assert.equal(shell("git -C /r --no-pager diff --stat"), "read");
    assert.equal(shell("grep -rn x src | head -3"), "search");
    assert.equal(shell("sed -i '' 's/a/b/' a.py && git diff", ["a.py"]), "edit");
    assert.equal(shell("cat > notes.md <<'EOF'\n# notes\nEOF", ["notes.md"]), "edit");
    const script = "python3 - <<'EOF'\np = 'a.py'\ns = open(p).read().replace('a', 'b')\nopen(p, 'w').write(s)\nEOF";
    assert.equal(shell(script, ["a.py"]), "edit"); // a script that only writes a file, as the agent layer reads it
    assert.equal(shell(script), "run"); // ... one it read to write none
    assert.equal(shell("cd tests && PYTHONPATH=.. python -m unittest test_x 2>&1 | tail -3"), "test");
    assert.equal(shell("npm test"), "test");
    assert.equal(shell("git add -A && git commit -qm x && git push -u origin b"), "ship");
    assert.equal(shell("gh pr create --fill"), "ship");
    assert.equal(shell("gh pr view 5"), "read");
    assert.equal(shell("sleep 20; gh pr checks 75"), "wait");
    assert.equal(shell("S=/tmp/x; node $S/driver.mjs 9222 steps.json"), "run");
    assert.equal(shell("export A=1; # a note\ncd /r"), "run"); // nothing of its own: nothing tells
    assert.equal(shell("echo 'unclosed"), "run"); // what cannot be read
    // its command whole, where a page's preview cut the part's
    const cut = { kind: "call", action: "shell", view: { shape: "shell", command: "ls" } };
    assert.equal(doingOf(cut, "ls && npm test"), "test");
  });

  it("reads a command a page's preview cut whole -- read ahead with the page, side by side -- for its kind", async () => {
    const cut = (row: number, command: string): Event =>
      ({
        row,
        type: "tool_call",
        at: 1,
        agent: "a",
        text: null,
        payload: null,
        properties: {},
        parts: [
          { kind: "call", id: `c${row}`, action: "shell", view: { shape: "shell", command: command.slice(0, 9) } },
        ],
        cut: [{ path: ["parts", 0, "view", "command"], size: command.length, kept: 9 }],
      }) as unknown as Event;
    const whole: Record<number, string> = { 1: "cat a.py && npm test", 2: "ls -la && git push" };
    const asked: number[] = [];
    const read = commandsFirst({
      events: async () => ({ events: [cut(1, whole[1]), cut(2, whole[2]), cut(3, "x")] }) as unknown as Page,
      body: async (row) => {
        asked.push(row);
        if (row === 3) throw new Error("gone"); // (asked ahead, never awaited: no unhandled rejection)
        return whole[row];
      },
    });
    const page = await read.events({});
    assert.deepEqual(asked, [1, 2, 3]); // all three asked at once, with the page
    for (const e of page.events.slice(0, 2)) await doings(e, e.parts, read);
    assert.deepEqual(asked, [1, 2, 3]); // none asked again
    assert.deepEqual(
      page.events.slice(0, 2).map((e) => e.parts[0].doing),
      ["test", "ship"],
    );
  });

  it("reads a command's simple commands as Python's shlex does", () => {
    assert.deepEqual(simpleCommands('a \'b c\' "d\\"e" && f>g 2>err; h | i'), [
      [["a", "b c", 'd"e'], []],
      [["f"], [[">", "g"]]],
      [["h"], []],
      [["i"], []],
    ]);
    assert.deepEqual(simpleCommands("cat > n.txt <<'EOF'\nhello\nEOF"), [
      [
        ["cat"],
        [
          [">", "n.txt"],
          ["<<", "hello"],
        ],
      ],
    ]);
    assert.deepEqual(simpleCommands("echo ''; x"), [
      [["echo", ""], []],
      [["x"], []],
    ]); // an empty word, quoted
    assert.equal(simpleCommands("echo 'unclosed"), null);
    assert.equal(simpleCommands("a \\"), null); // a backslash at the end
    // a quoted heredoc marker with a digit after it is read `<< \x0001`: no body is the 1st, nor is `\x000²` a number --
    // the word stands (the same cases in tests/test_utils_files.py)
    assert.deepEqual(simpleCommands("cat <<'EOF'1 > f\nx\nEOF"), [
      [
        ["cat"],
        [
          ["<<", "\x0001"],
          [">", "f"],
        ],
      ],
    ]);
    assert.deepEqual(simpleCommands("cat <<'EOF'²\nx\nEOF"), [[["cat"], [["<<", "\x000²"]]]]);
    assert.deepEqual(simpleCommands('cat <<"A"٣\nx\nA'), [[["cat"], [["<<", "\x000٣"]]]]);
    assert.deepEqual(simpleCommands("cat <<'A' <<'B'0\nx\nA\ny\nB"), [
      [
        ["cat"],
        [
          ["<<", "x"],
          ["<<", "\x0010"],
        ],
      ],
    ]);
  });

  it("says how a call went: a test run by its words, any other by its error", () => {
    assert.equal(went("test", false, "Ran 3 tests in 0.1s\n\nOK"), true);
    assert.equal(went("test", false, "Ran 3 tests\n\nFAILED (failures=1)"), false);
    assert.equal(went("test", false, "=== 2 failed, 9 passed in 1.2s ==="), false);
    assert.equal(went("read", false, "FAILED (this is only text)"), true); // only a test run's words count
    assert.equal(went("read", true, ""), false);
  });

  it("says the newest running, the newest ended and the failures in a row", () => {
    const calls: Act[] = [
      { id: "a", kind: "edit", ended: 1, ok: true },
      { id: "b", kind: "test", ended: 3, ok: false },
      { id: "c", kind: "team", ended: null, ok: true },
      { id: "d", kind: "read", ended: 4, ok: false },
      { id: "e", kind: "team", ended: null, ok: true },
    ];
    assert.deepEqual(summary(calls), {
      doing: "team",
      last: "team",
      helpers: 2,
      ended: { id: "d", kind: "read", ok: false, at: 4 },
      failed: 2,
    });
    assert.deepEqual(summary([]), { doing: null, last: null, helpers: 0, ended: null, failed: 0 });
  });
});
