// galaxia_exec (DESIGN.md, "Step 33"): a program run in its sandbox (agents/exec.ts, sandbox.ts, exec/galaxia.py,
// exec/watch.py), as a job of a real supervisor (test/supervisor.ts) -- its calls made as its agent's (a fake caller
// here; agents/tools.ts's own `call` at the end), what it prints its answer, its limits (memory held by the watcher,
// whatever the program does to its own Python) and its cancelling -- and what the sandbox refuses it: another folder's
// file read or written, a socket (the platform's port too), a new process, the platform's environment. Run where this
// machine can make a sandbox (macOS: sandbox-exec; Linux: bubblewrap), each such test skipped, saying why, where it
// cannot.
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { after, describe, it } from "node:test";
import { EXEC, EXEC_CALL, EXEC_ENDED, Programs, type Caller, type ProgramTool } from "../src/agents/exec.ts";
import { bwrapArgs, OLDEST, Sandboxes, seatbelt } from "../src/agents/sandbox.ts";
import { AgentTools } from "../src/agents/tools.ts";
import { AG_TOOL_NAMES, AG_TOOLS, CLI, MACHINE_CALLS, PROGRAMS, PYTHON, SAY } from "../src/agents/told.ts";
import type { ToolResult } from "../src/interfaces/apps.ts";
import { app, inst, parts, ROWS, text } from "./agent_tools_parts.ts";
import { startSupervisor } from "./supervisor.ts";

const sup = await startSupervisor("gx-exec-");
after(() => sup.stop());
const jobs = sup.jobs;
const made = await new Sandboxes({ jobs }).made();
const skip = "why" in made ? `no sandbox here: ${made.why}` : false;

const tool = (name: string, kind: ProgramTool["kind"], more: Partial<ProgramTool> = {}): ProgramTool => ({
  name,
  description: `${name}'s description.`,
  inputSchema: { type: "object", properties: {} },
  kind,
  ...more,
});
const TOOLS: ProgramTool[] = [
  tool("notes_read", "app", {
    app: "notes",
    tool: "read",
    inputSchema: {
      type: "object",
      required: ["page"],
      properties: { page: { type: "string", description: "the page's title" } },
    },
  }),
  tool("notes_fail", "app", { app: "notes", tool: "fail" }),
  tool("executor_run", "machine", {
    tool: "run",
    // (an optional argument listed before the required one: the function takes the required one first)
    inputSchema: {
      type: "object",
      required: ["command"],
      properties: { cwd: { type: "string" }, command: { type: "string" }, timeout: { type: "number" } },
    },
  }),
  tool("actors_list", "agent"),
  tool("chat_say", "platform"),
];
const said = (t: string, isError = false): ToolResult => ({ content: [{ type: "text", text: t }], isError });

/** A caller that keeps each call and answers it as a tool would. */
function caller(wait = 0): { calls: [string, Record<string, unknown>][]; call: Caller } {
  const calls: [string, Record<string, unknown>][] = [];
  const call: Caller = async (name, args) => {
    calls.push([name, args]);
    if (wait) await new Promise((r) => setTimeout(r, wait));
    if (name === "notes_read") return said(JSON.stringify({ page: args.page, lines: ["a TODO", "done", "TODO b"] }));
    if (name === "executor_run") return said(JSON.stringify({ output: "x.py\ny.txt\n", code: 0 }));
    if (name === "notes_fail") return said("notes_fail: you may not use this Notes: it is not in your task", true);
    return said("Shown.");
  };
  return { calls, call };
}

const run = (code: string, o: { programs?: Programs; call?: Caller; signal?: AbortSignal; timeout?: number } = {}) =>
  (o.programs ?? new Programs({ jobs })).run(
    "c1",
    { code, ...(o.timeout ? { timeout: o.timeout } : {}) },
    TOOLS,
    o.call ?? caller().call,
    o.signal,
  );

describe("exec.ts: a program's calls, what it prints", () => {
  it(
    "makes a machine call with its id, recorded as the program gave it, a `call` of its own overridden",
    { skip },
    async () => {
      const { calls, call } = caller();
      const recs: Record<string, unknown>[] = [];
      const recorder = {
        record: (_kind: string, payload: Record<string, unknown>) => void recs.push(payload),
        flush: async () => {},
      };
      await new Programs({ jobs }).run(
        "c1",
        { code: "import galaxia\ngalaxia.call('executor_run', {'command': 'cat a.txt', 'call': 'mine'})" },
        TOOLS,
        call,
        undefined,
        recorder,
      );
      const runId = String(recs[0].run);
      assert.deepEqual(calls, [["executor_run", { command: "cat a.txt", call: `${runId}:1` }]]);
      assert.deepEqual([recs[0].n, recs[0].input], [1, { command: "cat a.txt", call: "mine" }]);
    },
  );

  it("makes its calls as the agent's, its results parsed; what it prints is the answer", { skip }, async () => {
    const { calls, call } = caller();
    const got = await run(
      [
        "import galaxia",
        "rows = []",
        'for page in ["Plan", "Ideas"]:',
        '    rows += [l for l in galaxia.app("notes").read(page=page)["lines"] if "TODO" in l]',
        'files = galaxia.machine.run(command="ls")["output"].split()',
        "galaxia.actors.list()",
        'galaxia.say("checking", "progress_update")',
        "print(len(rows), [f for f in files if f.endswith('.py')])",
        // its arguments as a Python function's (33.2's live check: run("ls"); 33.3's: list(cwd)): by position, the
        // required ones first, then the rest, or by name; too many, or one given twice, refused
        'galaxia.machine.run("ls -a")',
        'galaxia.machine.run("ls", "src", 5)',
        'galaxia.machine.run("ls", timeout=5)',
        "import inspect",
        "print(inspect.signature(galaxia.machine.run))",
        "for f in (lambda: galaxia.machine.run('a', 'b', 1, 2), lambda: galaxia.machine.run('a', command='b'),",
        "          lambda: galaxia.machine.run('a', 'b', cwd='c'), lambda: galaxia.machine.run(cwd='c')):",
        "    try:",
        "        f()",
        "    except TypeError as e:",
        "        print(e)",
      ].join("\n"),
      { call },
    );
    assert.equal(
      text(got),
      "4 ['x.py']\n(command, cwd=None, timeout=None)\n" +
        "run() takes 3 positional arguments (command, cwd, timeout), 4 given\nrun() got 'command' twice\n" +
        "run() got 'cwd' twice\nrun() needs command\n",
    );
    assert.equal(got.isError, false);
    // a machine call made with its id (`<run>:<n>`: its place among the program's calls), which its executor's records
    // carry; no other call is given one
    const ids = calls.map(([, a]) => a.call);
    const runId = String(ids[2]).split(":")[0];
    assert.match(runId, /^[0-9a-f-]{36}$/);
    const at = (n: number) => `${runId}:${n}`;
    assert.deepEqual(ids, [undefined, undefined, at(3), undefined, undefined, at(6), at(7), at(8)]);
    for (const [, a] of calls) delete a.call;
    assert.deepEqual(calls, [
      ["notes_read", { page: "Plan" }],
      ["notes_read", { page: "Ideas" }],
      ["executor_run", { command: "ls" }],
      ["actors_list", {}],
      ["chat_say", { text: "checking", type: "progress_update" }],
      ["executor_run", { command: "ls -a" }],
      ["executor_run", { command: "ls", cwd: "src", timeout: 5 }],
      ["executor_run", { command: "ls", timeout: 5 }],
    ]);
  });

  it(
    "raises a refusal as galaxia.ToolError; refuses a program from a program; says a tool's arguments",
    { skip },
    async () => {
      const got = await run(
        [
          "import galaxia",
          "for f in (lambda: galaxia.app('notes').fail(), lambda: galaxia.call('galaxia_exec', {'code': '1'}),",
          "          lambda: galaxia.app('book'), lambda: galaxia.machine.nope):",
          "    try:",
          "        f()",
          "    except (galaxia.ToolError, AttributeError) as e:",
          "        print(type(e).__name__, e)",
          "print(galaxia.app('notes').read.__doc__.splitlines()[2])",
          "print(sorted(galaxia.tools()) == galaxia.tools(), 'executor_run' in galaxia.tools())",
          "galaxia.app('notes').read()",
        ].join("\n"),
      );
      const lines = text(got).split("\n");
      assert.equal(lines[0], "ToolError notes_fail: you may not use this Notes: it is not in your task");
      assert.equal(lines[1], "ToolError galaxia_exec: a program can't run another program");
      assert.match(lines[2], /^ToolError no app 'book' among those whose tools you may call now: notes$/);
      assert.match(lines[3], /^AttributeError galaxia.machine has no 'nope' \(not your executor's tool\): run$/);
      assert.equal(lines[4], "  page (string, required): the page's title");
      assert.equal(lines[5], "True True");
      // the program's own failure: its traceback, its lines alone, and the call an error
      assert.ok(text(got).includes('File "<program>", line 10') && text(got).includes("TypeError"));
      assert.ok(!text(got).includes("galaxia.py"));
      assert.equal(got.isError, true);
      assert.ok(text(got).endsWith("(exit code 1)"));
    },
  );
});

describe("sandbox.ts: what a program can't reach", () => {
  it("reads and writes its own folder alone, opens no socket, starts no process, sees no token", { skip }, async () => {
    const elsewhere = fs.mkdtempSync(path.join(os.tmpdir(), "galaxia-exec-test-"));
    fs.writeFileSync(path.join(elsewhere, "secret"), "the user's");
    const server = net.createServer((s) => s.end("hello")); // (the platform's port, as a program would find it)
    await new Promise<void>((r) => server.listen(0, "127.0.0.1", r));
    const port = (server.address() as net.AddressInfo).port;
    process.env.GALAXIA_RUN_TOKEN = "a-run-token";
    try {
      const got = await run(
        [
          "import json, os, socket, subprocess, threading, warnings",
          // Python 3.12 on warns of os.fork() in a process with threads (the library's own two) even when the fork
          // is refused, on stderr -- part of the answer, as it should be: silenced here alone, so the answer is the
          // JSON and nothing else (anything more, the sandbox's or the watcher's, still fails the parse below)
          "warnings.filterwarnings('ignore', 'This process .* is multi-threaded', DeprecationWarning)",
          "out = {}",
          "def tried(name, f):",
          "    try:",
          "        f(); out[name] = 'ALLOWED'",
          "    except Exception as e:",
          "        out[name] = type(e).__name__",
          `tried('ssh', lambda: os.listdir(${JSON.stringify(path.join(os.homedir(), ".ssh"))}))`,
          `tried('home', lambda: out.__setitem__('listed', os.listdir(${JSON.stringify(os.homedir())})))`,
          `tried('read', lambda: open(${JSON.stringify(path.join(elsewhere, "secret"))}).read())`,
          `tried('write', lambda: open(${JSON.stringify(path.join(elsewhere, "new"))}, 'w').write('x'))`,
          `tried('socket', lambda: socket.create_connection(('127.0.0.1', ${port}), timeout=3))`,
          "tried('process', lambda: subprocess.run(['/bin/echo', 'hi'], capture_output=True))",
          "tried('fork', lambda: os.fork())",
          "tried('own', lambda: open('mine.txt', 'w').write('kept?'))",
          "t = threading.Thread(target=lambda: None); t.start(); t.join(); out['thread'] = 'ok'",
          "out['env'] = sorted(os.environ)",
          "out['values'] = sorted(os.environ.values())",
          "out['cwd'] = os.getcwd()",
          "print(json.dumps(out))",
        ].join("\n"),
      );
      const out = JSON.parse(text(got)) as Record<string, unknown>;
      for (const k of ["ssh", "read", "write", "socket", "process", "fork"])
        assert.notEqual(out[k], "ALLOWED", `${k}: ${String(out[k])}`);
      // the user's home: not listed -- or, where Galaxia's Python is in it (pyenv), only the folder leading to it
      const toPython = path.relative(os.homedir(), "why" in made ? "/" : made.python.prefix).split(path.sep)[0];
      for (const name of (out.listed as string[] | undefined) ?? [])
        assert.equal(name, toPython, `the home listed: ${JSON.stringify(out.listed)}`);
      assert.equal(out.own, "ALLOWED");
      assert.equal(out.thread, "ok");
      assert.ok(!(out.env as string[]).some((k) => k.startsWith("GALAXIA") || k.includes("TOKEN")), String(out.env));
      assert.ok(!(out.values as string[]).includes("a-run-token"));
      assert.ok(!fs.existsSync(String(out.cwd)), "its folder is gone after it");
      assert.ok(!fs.existsSync(path.join(elsewhere, "new")));
    } finally {
      delete process.env.GALAXIA_RUN_TOKEN;
      server.close();
      fs.rmSync(elsewhere, { recursive: true, force: true });
    }
  });

  it("is refused, saying why, where this machine can make no sandbox", async () => {
    const none = new Sandboxes({ os: "win32" });
    assert.deepEqual(await none.made(), { why: "no sandbox for a program on win32: only macOS and Linux have one" });
    const got = await run("print(1)", { programs: new Programs({ jobs, sandboxes: none }) });
    assert.equal(got.isError, true);
    assert.equal(
      text(got),
      `${EXEC}: this machine can't run a program in a sandbox: no sandbox for a program on win32: only macOS and ` +
        "Linux have one",
    );
  });

  it("is refused, saying which Python it found, where Galaxia's Python is older than OLDEST", { skip }, async () => {
    // a python3 that answers the platform's question as 3.8 would (its version under OLDEST)
    const folder = fs.mkdtempSync(path.join(os.tmpdir(), "galaxia-exec-old-"));
    const old = path.join(folder, "python3");
    fs.writeFileSync(old, `#!/bin/sh\necho '["${old}", "${folder}", false, "3.8.10"]'\n`, { mode: 0o755 });
    try {
      const refused = await new Sandboxes({ jobs, python: old }).made();
      assert.deepEqual(refused, {
        why:
          `Galaxia's Python (${old}) is 3.8.10, and a program needs ${OLDEST.join(".")} or newer: start the platform ` +
          "with `galaxia start`, or set GALAXIA_PLATFORM_PYTHON to a newer Python",
      });
    } finally {
      fs.rmSync(folder, { recursive: true, force: true });
    }
  });

  it("gives seatbelt and bwrap their interpreter, library and folder alone", () => {
    const py = { executable: "/opt/py/bin/python3", prefix: "/opt/py" };
    const profile = seatbelt(py, "/g/exec", "/t/f");
    assert.ok(profile.startsWith("(version 1)\n(deny default)\n"));
    assert.ok(profile.includes('(allow file-write* (subpath "/t/f"))'));
    assert.ok(profile.includes('(allow process-exec (subpath "/opt/py"))'));
    assert.ok(!profile.includes("network") && !profile.includes("process-fork"));
    const args = bwrapArgs(py, "/g/exec", "/t/f");
    assert.ok(args.includes("--unshare-all") && args.includes("--die-with-parent") && args.includes("--clearenv"));
    assert.deepEqual(args.slice(args.indexOf("/g/exec") - 1, args.indexOf("/g/exec") + 2), [
      "--ro-bind",
      "/g/exec",
      "/galaxia-exec",
    ]);
    assert.deepEqual(args.slice(args.indexOf("--bind"), args.indexOf("--bind") + 3), ["--bind", "/t/f", "/t/f"]);
    assert.ok(!args.includes(os.homedir()));
  });
});

describe("exec.ts: the limits, and cancelling", () => {
  it("stops a program past its time, cuts what it prints, counts its calls", { skip }, async () => {
    const slow = await run("print('started', flush=True)\nwhile True:\n    pass", { timeout: 1 });
    assert.equal(slow.isError, true);
    assert.equal(text(slow), "started\n\n(stopped: it ran past its 1 s)");
    const loud = await run("print('x' * 500)", { programs: new Programs({ jobs, limits: { output: 100 } }) });
    assert.equal(text(loud), `${"x".repeat(50)}\n... [401 characters cut] ...\n${"x".repeat(49)}\n`);
    const many = await run(
      "import galaxia\nfor i in range(4):\n    try:\n        galaxia.actors.list()\n    except galaxia.ToolError as e:\n" +
        "        print(e)",
      { programs: new Programs({ jobs, limits: { calls: 3 } }) },
    );
    assert.equal(text(many), "actors_list: a program may make 3 calls at most\n");
    const bad = await run("print(1)", { timeout: 601 });
    assert.equal(text(bad), `${EXEC}: \`timeout\` is seconds, more than 0 and 600 at most`);
  });

  it(
    "holds its memory from outside: stopping its threads and patching the library change nothing",
    { skip },
    async () => {
      const got = await run(
        [
          "import ctypes, galaxia, resource, sys, threading",
          "for t in threading.enumerate():                  # its own threads, the library's, told to do nothing",
          "    if t is not threading.main_thread():",
          "        t.run = lambda: None",
          "galaxia._no_processes = galaxia._limits = lambda *a: None",
          "for which in (resource.RLIMIT_AS, resource.RLIMIT_DATA, resource.RLIMIT_RSS):",
          "    try:",
          "        resource.setrlimit(which, (resource.RLIM_INFINITY, resource.RLIM_INFINITY))",
          "    except (ValueError, OSError) as e:",
          "        print('its limit held:', type(e).__name__)",
          "import time",
          "chunks = []",
          "for i in range(128):                              # 16 MB a step, touched: 2 GB at most, over 6 s",
          "    chunks.append(bytearray(16 * 1024 * 1024))",
          "    ctypes.memset(ctypes.addressof((ctypes.c_char * len(chunks[-1])).from_buffer(chunks[-1])), 1, len(chunks[-1]))",
          "    time.sleep(0.05)",
          "print('never: it used', len(chunks) * 16, 'MB')",
        ].join("\n"),
        { programs: new Programs({ jobs, limits: { memory: 300 * 1024 * 1024 } }) },
      );
      assert.equal(got.isError, true);
      assert.ok(!text(got).includes("never"), text(got));
      // macOS: killed by the watcher past it; Linux: refused it by the kernel (RLIMIT_AS), its MemoryError its own
      assert.ok(
        text(got).endsWith("(stopped: it used more than 300 MB of memory)") || text(got).includes("MemoryError"),
        text(got),
      );
    },
  );

  it("is refused, saying so, on a platform with no supervisor", async () => {
    const got = await run("print(1)", { programs: new Programs({ jobs: null, sandboxes: new Sandboxes({ jobs }) }) });
    assert.equal(
      text(got),
      `${EXEC}: no supervisor: this platform runs no processes (galaxia start runs it under one)`,
    );
  });

  it("refuses an agent's program past its programs at once", { skip }, async () => {
    const programs = new Programs({ jobs, limits: { perAgent: 1 } });
    const first = run("import time\ntime.sleep(1)\nprint('first')", { programs });
    await new Promise((r) => setTimeout(r, 200));
    const second = await run("print('second')", { programs });
    assert.equal(text(second), `${EXEC}: you have 1 programs running already; wait for one to end`);
    assert.equal(text(await first), "first\n");
    assert.equal(text(await run("print('third')", { programs })), "third\n");
  });

  it("is killed when its call is cancelled (Esc), a call it waits on cancelled with it", { skip }, async () => {
    const esc = new AbortController();
    let cancelled = false;
    const call: Caller = (_name, _args, signal) =>
      new Promise((resolve) => {
        signal.addEventListener("abort", () => {
          cancelled = true;
          resolve(said("cancelled"));
        });
      });
    setTimeout(() => esc.abort(), 500);
    const started = Date.now();
    const got = await run("import galaxia\nprint('waiting', flush=True)\ngalaxia.actors.list()\nprint('never')", {
      call,
      signal: esc.signal,
    });
    assert.ok(Date.now() - started < 5000);
    assert.equal(text(got), "waiting\n\n(stopped: its call was cancelled)");
    assert.equal(got.isError, true);
    assert.ok(cancelled);
  });
});

describe("tools.ts: galaxia_exec, part of routing", () => {
  it("gives a program its executor's tools where no executor window is held yet: the Local one, as a translation's", async () => {
    const its = (name: string) => ({ name, description: `${name}.`, input_schema: { type: "object", properties: {} } });
    const executor = app("executor", { executor: true, tools: [its("run"), its("read"), its("stop_agent")] });
    const { p } = parts({ rows: ROWS, apps: [app("book"), executor] });
    const g = new AgentTools({ ...p, jobs });
    assert.equal(await p.executorApp(p.executors(), ROWS[0]), null); // (none held: its launch's own lookup)
    const machine = (await g.programTools(ROWS[0])).filter((t) => t.kind === "machine");
    assert.deepEqual(
      machine.map((t) => [t.name, t.tool]),
      [
        ["executor_run", "run"],
        ["executor_read", "read"],
      ],
    );
    // no folder, no Local executor to open for it (serving.ts's `machine` refuses the same): none
    const nowhere = { ...ROWS[0], cwd: "" };
    assert.deepEqual(
      (await g.programTools(nowhere)).filter((t) => t.kind === "machine"),
      [],
    );
    const none = parts({ rows: ROWS, apps: [app("book")] });
    const without = new AgentTools({ ...none.p, jobs });
    assert.deepEqual(
      (await without.programTools(ROWS[0])).filter((t) => t.kind === "machine"),
      [],
    );
  });
  it(
    "is listed, told and given its tools; each of its calls is routed and refused as the agent's own",
    { skip },
    async () => {
      const { p, calls } = parts({ rows: ROWS, usable: { c1: [[inst("b1", "book"), "your task (task:1)"]] } });
      const g = new AgentTools({ ...p, jobs });
      assert.ok(AG_TOOL_NAMES.includes(EXEC) && (await g.tools("g")).some((t) => t.name === EXEC));
      assert.ok(g.instructions().includes(PROGRAMS) && !g.instructions().includes(PYTHON));
      assert.ok(g.instructions(true).includes(CLI + " " + PYTHON) && !g.instructions(true).includes(PROGRAMS));
      const listed = await g.programTools(ROWS[0]);
      assert.ok(!listed.some((t) => t.name === EXEC));
      assert.deepEqual(
        listed.filter((t) => t.kind === "app").map((t) => [t.name, t.app, t.tool]),
        [
          ["book_add", "book", "add"],
          ["notes_add", "notes", "add"],
        ],
      );
      const program =
        "import galaxia\ntry:\n    print(galaxia.call('book_add'))\nexcept galaxia.ToolError as e:\n    print(e)";
      // c1 may use b1: the call routed to it, as c1's
      assert.equal(text(await g.call(ROWS, "c1", EXEC, { code: program })), "book_add on b1\n");
      assert.equal(calls.at(-1)?.[4].channel, "c1");
      // c2 may not: refused in the very words its own call is
      const direct = await g.call(ROWS, "c2", "book_add", {});
      assert.equal(direct.isError, true);
      assert.equal(text(await g.call(ROWS, "c2", EXEC, { code: program })), text(direct) + "\n");
    },
  );

  it(
    "records each call a program makes and its end, in its agent's channel, the end written before it answers",
    { skip },
    async () => {
      const { p } = parts({ rows: ROWS, usable: { c1: [[inst("b1", "book"), "your task (task:1)"]] } });
      const recs: { group: string; channel: string; kind: string; payload: Record<string, unknown> }[] = [];
      let flushed = 0;
      const g = new AgentTools({
        ...p,
        jobs,
        record: (group, channel, kind, payload) => recs.push({ group, channel, kind, payload }),
        // a slow writer: the answer must wait for it
        flushRecords: () => new Promise<void>((r) => setTimeout(() => r(void (flushed = Date.now())), 300)),
      });
      assert.ok((await g.programTools(ROWS[0])).some((t) => t.name === SAY));
      const code = [
        "import galaxia",
        "galaxia.say('checking the book', 'progress_update')",
        "print(galaxia.call('book_add', {'title': 'x'}))",
        "try:",
        "    galaxia.call('galaxia_exec', {'code': '1'})",
        "except galaxia.ToolError as e:",
        "    print(e)",
      ].join("\n");
      const got = await g.call(ROWS, "c1", EXEC, { code });
      const answered = Date.now();
      assert.equal(text(got), "book_add on b1\ngalaxia_exec: a program can't run another program\n");
      assert.ok(flushed > 0 && answered >= flushed, "answered before its records were written");
      assert.deepEqual(
        recs.map((r) => [r.group, r.channel, r.kind]),
        [
          ["g", "c1", EXEC_CALL],
          ["g", "c1", EXEC_CALL],
          ["g", "c1", EXEC_CALL],
          ["g", "c1", EXEC_ENDED],
        ],
      );
      const run = recs[0].payload.run;
      assert.ok(typeof run === "string" && recs.every((r) => r.payload.run === run));
      const calls = recs.slice(0, 3).map((r) => r.payload);
      assert.deepEqual(
        calls.map((c) => [c.n, c.tool, c.kind, c.ok, c.output]),
        [
          [1, SAY, "platform", true, "Shown."],
          [2, "book_add", "app", true, "book_add on b1"],
          [3, EXEC, null, false, "galaxia_exec: a program can't run another program"],
        ],
      );
      assert.deepEqual(calls[0].input, { text: "checking the book", type: "progress_update" });
      assert.equal(calls[1].short, "add");
      const ended = recs[3].payload;
      assert.equal(ended.code_sha256, crypto.createHash("sha256").update(code, "utf8").digest("hex"));
      assert.deepEqual([ended.ok, ended.exit, ended.calls], [true, 0, 3]);
      // another agent's program: its records in its own channel
      recs.length = 0;
      await g.call(ROWS, "c2", EXEC, { code: "import galaxia\ngalaxia.say('hi')" });
      assert.deepEqual([...new Set(recs.map((r) => r.channel))], ["c2"]);
    },
  );
});

describe("told.ts: galaxia_exec's description", () => {
  it("names only the executor's own tools and arguments, and galaxia.say as shown when the program ends", () => {
    const manifest = fs.readFileSync(new URL("../../../apps/executor/app.toml", import.meta.url), "utf8");
    const schemaOf = (tool: string): string => {
      const at = manifest.indexOf(`\nname = "${tool}"\n`);
      assert.ok(at >= 0, `the executor has no tool ${tool}`);
      return (
        manifest
          .slice(at)
          .split("\n")
          .find((l) => l.startsWith("input_schema = ")) ?? ""
      );
    };
    const named = [...MACHINE_CALLS.matchAll(/(\w+)\(([^)]*)\)/g)];
    assert.ok(named.length >= 6);
    for (const [, tool, args] of named) {
      const schema = schemaOf(tool);
      const required = (/required = \[([^\]]*)\]/.exec(schema)?.[1] ?? "").split(",").map((r) => r.trim());
      const given = args.split(",").map((a) => a.trim());
      for (const one of given) {
        const arg = one.replace(/=$/, "");
        assert.ok(new RegExp(`[{ ]${arg} = \\{`).test(schema), `${tool}'s ${arg} is not in the executor's schema`);
        // (an optional one, "arg=", is not required there; one with no "=" is)
        assert.equal(required.includes(`"${arg}"`), !one.endsWith("="), `${tool}'s ${arg}: required or not`);
      }
      // ... and they are its function's first arguments, in its order (galaxia.py's `_function`: the required ones,
      // then the rest, each in the schema's order; the executor's `at` and `call` not among them), so a program that
      // gives them by position as written gives each its own
      const props = [...schema.slice(schema.indexOf("properties = {")).matchAll(/[{,] (\w+) = \{/g)]
        .map((m) => m[1])
        .filter((p) => p !== "properties" && p !== "at" && p !== "call");
      const order = [
        ...props.filter((p) => required.includes(`"${p}"`)),
        ...props.filter((p) => !required.includes(`"${p}"`)),
      ];
      assert.deepEqual(
        given.map((a) => a.replace(/=$/, "")),
        order.slice(0, given.length),
        `${tool}: its arguments as its function takes them`,
      );
    }
    const description = AG_TOOLS.find((t) => t.name === EXEC)?.description ?? "";
    assert.ok(description.includes(MACHINE_CALLS) && description.includes("already loaded"));
    assert.ok(description.includes("galaxia.say(text, type) is chat_say") && description.includes("program ends"));
    assert.ok(!description.includes("help(galaxia) lists") && !PROGRAMS.includes("help(galaxia)`"));
  });
});
