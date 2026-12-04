// The executor rule (DESIGN.md, step 23, 6) on fake parts: which window runs an agent's machine tools -- its task's
// executor window, else its own Local executor at its folder (relationships/' serving.ts, and access.ts's "your
// executor") -- an executor's tools offered to no agent by name, called through the agent's MCP server all the same
// (tool_gateway/), the executor an agent is given at launch, and edits.check (live_docs/).
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import type { Manifest } from "@galaxia/protocol";
import { Access, EXECUTOR_WHY } from "../src/relationships/access/access.ts";
import {
  executorOf,
  heldExecutor,
  LOCAL_EXECUTOR,
  Serving,
  type ServingParts,
} from "../src/relationships/access/serving.ts";
import type { Agents } from "../src/relationships/agent_calls.ts";
import type { GroupTasks, Tasks } from "../src/relationships/tasks.ts";
import type { Host } from "../src/protocols/relationships.ts";
import type { Caller, Instance, ToolResult } from "../src/protocols/apps.ts";
import type { CallContext } from "../src/protocols/dispatch.ts";
import type { Row, ToolGatewayParts } from "../src/protocols/tool_gateway.ts";
import { handle, Listings } from "../src/tool_gateway/mcp.ts";
import { AgentTools, NAME } from "../src/tool_gateway/tools.ts";
import { answers } from "../src/live_docs/calls.ts";
import type { Rooms } from "../src/live_docs/rooms.ts";
import { checkedInsert } from "../src/apps/events.ts";

const tool = (name: string) => ({
  name,
  description: `${name}.`,
  input_schema: { type: "object", properties: {} },
  handled_by: "backend",
});
const app = (name: string, more: Record<string, unknown> = {}): Manifest =>
  ({
    name,
    label: name[0].toUpperCase() + name.slice(1),
    description: "",
    instructions: "",
    access: "task",
    slot: "panel",
    tools: [tool("add")],
    agent: { offered: false, name: "" },
    capabilities: { edit_guard: false },
    links: [],
    executor: false,
    ...more,
  }) as unknown as Manifest;
const EXECUTOR = app(LOCAL_EXECUTOR, { executor: true, tools: [tool("run"), tool("read")] });
const BOOK = app("book");

const inst = (id: string, appName: string, folder: string): Instance => ({
  id,
  app: appName,
  gatherer: "g",
  folder,
  title: "",
  data: {},
  name: "",
});

/** The home: the Local executor open at /w (l1) and at /t (t1, in task 1, with c1 and a book), task 2 (c2) with no
 * executor; c3 in no task, at /w; c4 in no task, at /elsewhere. */
function home(o: { every?: boolean; windows?: Instance[] } = {}) {
  const windows = o.windows ?? [
    inst("l1", LOCAL_EXECUTOR, "/w"),
    inst("t1", LOCAL_EXECUTOR, "/t"),
    inst("b1", "book", "/t"),
  ];
  const manifests = new Map([EXECUTOR, BOOK].map((m) => [m.name, m]));
  const known: GroupTasks = {
    tasks: [
      { id: 1, name: "" },
      { id: 2, name: "" },
    ],
    tasked: { c1: 1, "app:t1": 1, "app:b1": 1, c2: 2 },
  };
  const host = {
    app: (name: string) => manifests.get(name) ?? null,
    held: (id: string) => windows.find((w) => w.id === id),
    heldOf: (group: string) => windows.filter((w) => w.gatherer === group).map((w) => [w, []]),
    instancesOf: async (group: string, which: string | null = null) =>
      windows.filter((w) => w.gatherer === group && (which === null || w.app === which)),
  } as unknown as Host;
  const opened: string[] = [];
  const sp: ServingParts = {
    usable: async () => [],
    holders: async () => [],
    shown: (i) => `${manifests.get(i.app)?.label} (id ${i.id})`,
    instancesOf: async (g, which) => host.instancesOf(g, which),
    reusable: async () => null,
    open: async (a, _g, folder, _args, by) => {
      opened.push(`${a} ${folder} ${by}`);
      const made = inst(`n${opened.length}`, a, folder ?? "");
      windows.push(made);
      return made;
    },
    onTask: () => "join",
    host: () => host,
    tasksOf: () => known,
    everyAgent: () => !!o.every,
  };
  return { host, known, sp, serving: new Serving(sp), opened, manifests, windows };
}

const ROWS: Row[] = [
  { session_id: "c1", gatherer: "g", cwd: "/t", harness: "claude" },
  { session_id: "c2", gatherer: "g", cwd: "/w", harness: "claude" },
  { session_id: "c3", gatherer: "g", cwd: "/w", harness: "codex" },
  { session_id: "c4", gatherer: "g", cwd: "/elsewhere", harness: "claude" },
];

function gateway(h: ReturnType<typeof home>) {
  const calls: [string, string, string, Record<string, unknown>, Caller][] = [];
  const p: ToolGatewayParts = {
    sessions: async () => ROWS,
    apps: () => h.manifests,
    firstParty: () => true,
    usable: async () => [],
    shown: h.sp.shown,
    offered: (on, g, channels, head) => h.serving.offered(on, g, channels, head),
    resolve: (on, row, name, given) => h.serving.resolve(on, row, name, given),
    executorApp: (executors, row) => h.serving.executorApp(executors, row),
    machine: (executors, row, name, given) => h.serving.machine(executors, row, name, given),
    call: async (a, i, t, args, caller): Promise<ToolResult> => {
      calls.push([a, i.id, t, args, caller]);
      return { content: [{ type: "text", text: `${a}_${t} on ${i.id}` }], isError: false };
    },
    tasks: () => h.known,
    treeText: async () => "",
  };
  const g = new AgentTools(p);
  g.origin = "http://127.0.0.1:4999";
  return { g, calls };
}
const text = (r: ToolResult) => (r.content[0] as { text: string }).text;

describe("the executor rule (serving.ts)", () => {
  it("picks the task's executor window, else the Local executor at the agent's folder, else none", () => {
    const { host, known } = home();
    const at = (row: Row, local = true) => heldExecutor(host, row, known, local)?.id ?? null;
    assert.equal(at(ROWS[0]), "t1"); // its task's
    assert.equal(at(ROWS[1]), "l1"); // a task with none: its own, at its folder
    assert.equal(at(ROWS[2]), "l1"); // in no task
    assert.equal(at(ROWS[3]), null); // none open at its folder
    assert.equal(at(ROWS[1], false), null); // (its task's alone)
    const [a, b] = [inst("x", "book", "/w"), inst("y", "executor", "/w")];
    assert.equal(
      executorOf([a, b], (n) => n === "executor", null),
      b,
    );
    assert.equal(
      executorOf([a], (n) => n === "executor", b),
      b,
    );
  });

  it("lets an agent use its own Local executor, and no other agent's (access.ts)", () => {
    const { host, known } = home();
    const tasks = { of: () => known } as unknown as Tasks;
    const access = new Access(
      () => host,
      tasks,
      {} as Agents,
      (row, k) => heldExecutor(host, row, k),
    );
    const [l1, t1] = [host.held("l1") as Instance, host.held("t1") as Instance];
    assert.equal(access.why(ROWS[2], l1), EXECUTOR_WHY);
    assert.equal(access.why(ROWS[0], t1), "your task (task:1)");
    assert.equal(access.why(ROWS[0], l1), null); // its task has one: not its
    assert.equal(access.why(ROWS[3], l1), null); // another folder's
  });
});

describe("an executor's tools (tool_gateway/)", () => {
  it("are offered to none by name, and called all the same: each to the agent's executor", async () => {
    const h = home();
    const { g, calls } = gateway(h);
    assert.deepEqual(
      g.on().map((m) => m.name),
      ["book"],
    );
    assert.ok(!(await g.tools("g", ["c1"], true)).some((t) => t.name.startsWith("executor_")));
    assert.ok(!g.appsList().includes("Executor") && !g.instructions().includes("Executor"));
    assert.ok(g.isMachine("executor_run") && !g.isMachine("executor_nope") && !g.isMachine("book_add"));
    assert.equal(
      text(await g.call(ROWS, "c1", "executor_run", { command: "ls", instance: "l1" })),
      "executor_run on t1",
    );
    assert.deepEqual(calls[0][3], { command: "ls" }); // (`instance` not its to give: the rule's)
    assert.equal(text(await g.call(ROWS, "c3", "executor_read", { path: "/w/a" })), "executor_read on l1");
    assert.equal(text(await g.call(ROWS, "c4", "executor_run", {})), "executor_run on n1"); // its own opened
    assert.deepEqual(h.opened, ["executor /elsewhere c4"]);
    const refused = await g.call(ROWS, "c1", "executor_nope", {});
    assert.equal(refused.isError, true);
  });

  it("through the agent's MCP server, though it lists none", async () => {
    const listings = new Listings(() => 0);
    const served = {
      tools: [],
      call: (name: string) => ({ content: [{ type: "text", text: name }] }),
      unlisted: (name: string) => name === "executor_run",
    };
    const ask = (name: string) =>
      handle(
        Buffer.from(JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name, arguments: {} } })),
        served,
        listings,
      );
    assert.deepEqual((await ask("executor_run"))[1], {
      jsonrpc: "2.0",
      id: 1,
      result: { content: [{ type: "text", text: "executor_run" }] },
    });
    assert.equal(((await ask("executor_read"))[1] as { error: { code: number } }).error.code, -32602);
  });

  it("gives an agent an executor at launch when its task has one, or when every agent is given one", async () => {
    const off = gateway(home()).g;
    assert.deepEqual((await off.contributions(ROWS[0])).executor, { server: NAME, prefix: "executor_" });
    assert.equal((await off.contributions(ROWS[1])).executor, undefined); // (the setting off: its harness's own)
    assert.equal((await off.contributions(ROWS[2])).executor, undefined);
    const on = gateway(home({ every: true })).g;
    assert.deepEqual((await on.contributions(ROWS[3])).executor, { server: NAME, prefix: "executor_" });
  });

  it("opens a new agent's Local executor where every agent is given one (openLocal)", async () => {
    const off = home();
    assert.equal(await off.serving.openLocal(ROWS[3]), null);
    const on = home({ every: true });
    assert.equal((await on.serving.openLocal(ROWS[3]))?.folder, "/elsewhere");
    assert.deepEqual(on.opened, ["executor /elsewhere c4"]);
  });
});

describe("edits.check (live_docs/)", () => {
  it("answers as the edit guard does, for an agent of the instance's group", async () => {
    const asked: string[] = [];
    const table = answers(
      {} as Rooms,
      {
        guard: async (group, channel, path) => {
          asked.push(`${group} ${channel} ${path}`);
          return path.endsWith(".tex") ? "LaTeX has it open" : null;
        },
        request: async () => ({ status: 200, body: Buffer.alloc(0) }),
      },
      null,
    );
    const c = { instance: { id: "e1", app: "executor", gatherer: "g" } } as unknown as CallContext;
    const check = (args: Record<string, unknown>) => table["edits.check"](c, args);
    assert.equal(await check({ path: "/w/a.tex", caller: { channel: "c1", gatherer: "g" } }), "LaTeX has it open");
    assert.equal(await check({ path: "/w/a.py", caller: { channel: "c1" } }), null);
    assert.equal(await check({ path: "/w/a.tex", caller: { channel: null } }), null); // (no agent's)
    await assert.rejects(
      Promise.resolve(check({ path: "/w/a.tex", caller: { channel: "c1", gatherer: "h" } })),
      /not of/,
    );
    assert.deepEqual(asked, ["g c1 /w/a.tex", "g c1 /w/a.py"]);
  });
});

describe("an executor's file_touched (apps/events.ts)", () => {
  it("goes into its caller's channel, its id as it gives it; refused without a channel, or from an app no executor", async () => {
    const touched = {
      type: "file_touched",
      id: "file_touched:c9:read:/w/a.py",
      payload: { call: "c9", path: "/w/a.py", how: "read", checked: true, named: true, detail: {} },
      properties: { call_id: "c9" },
    };
    const i = { id: "e1e1e1e1e1e1e1e1", app: "executor", gatherer: "g", folder: "/w", title: "", data: {}, name: "" };
    const ex = app("executor", { executor: true, events: [], capabilities: { context: true } });
    const [out, types] = await checkedInsert(
      ex,
      i,
      [touched],
      "c1",
      async () => true,
      () => 1,
    );
    assert.equal(out[0].id, "file_touched:c9:read:/w/a.py");
    assert.deepEqual(out[0].properties, { call_id: "c9", app: "executor", instance: i.id });
    assert.deepEqual(types, []); // (its type the agent layer's: none declared here)
    await assert.rejects(
      checkedInsert(
        ex,
        i,
        [touched],
        null,
        async () => true,
        () => 1,
      ),
      /the channel of the agent/,
    );
    const book = app("book", { events: [], capabilities: { context: true } });
    await assert.rejects(
      checkedInsert(
        book,
        i,
        [touched],
        "c1",
        async () => true,
        () => 1,
      ),
      /not an event type book/,
    );
  });
});
