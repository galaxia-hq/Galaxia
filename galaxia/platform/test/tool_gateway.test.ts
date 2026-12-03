// gateway/ (step 15.8), its own rules -- what the conformance suite does not reach black-box: MCP's answers to what
// no harness sends (mcp.ts), and the tool gateway on fake parts (tools.ts): a coordinator agent's every app, an app's
// edit guard given at launch, `instance` refused or taken, a group's app opened, what `galaxia apps` lists, the
// listings told the agent service, the calls back.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import type { Manifest } from "@galaxia/protocol";
import { endpoint, ToolGateway } from "../src/tool_gateway/tool_gateway.ts";
import { handle, Listings, result } from "../src/tool_gateway/mcp.ts";
import { AG_TOOL_NAMES, LEAD, NAME, AgentTools, urlencode } from "../src/tool_gateway/tools.ts";
import { Serving } from "../src/relationships/access/serving.ts";
import type { Caller, Instance, ToolResult } from "../src/protocols/apps.ts";
import { AppError } from "../src/protocols/dispatch.ts";
import type { ToolGatewayParts, Row } from "../src/protocols/tool_gateway.ts";
import type { Req } from "../src/protocols/http.ts";

const json = (v: unknown) => Buffer.from(JSON.stringify(v));

describe("mcp.ts: the protocol's answers", () => {
  const listings = new Listings(() => 1000);
  const served = {
    tools: [{ name: "t", description: "a tool", inputSchema: { type: "object" as const, properties: {} } }],
    call: (name: string, args: Record<string, unknown>) => {
      if (args.fail) throw new TypeError("it broke");
      return result(`${name} ${JSON.stringify(args)}`);
    },
    at: "apps/x",
    instructions: "use t",
  };

  it("answers initialize with the version asked, or its own; ping; a notification nothing", async () => {
    const [status, first] = await handle(
      json({ jsonrpc: "2.0", id: 1, method: "initialize", params: {} }),
      served,
      listings,
    );
    assert.equal(status, 200);
    let got = first;
    assert.deepEqual(got, {
      jsonrpc: "2.0",
      id: 1,
      result: {
        protocolVersion: "2025-06-18",
        capabilities: { tools: { listChanged: false } },
        serverInfo: { name: "ag-platform", version: "1" },
        instructions: "use t",
      },
    });
    [, got] = await handle(
      json({ jsonrpc: "2.0", id: "a", method: "initialize", params: { protocolVersion: "2025-03-26" } }),
      { ...served, instructions: "" },
      listings,
    );
    assert.equal((got as unknown as { result: { protocolVersion: string } }).result.protocolVersion, "2025-03-26");
    assert.ok(!("instructions" in (got as { result: object }).result));
    assert.deepEqual(await handle(json({ jsonrpc: "2.0", method: "notifications/initialized" }), served, listings), [
      202,
      null,
    ]);
    assert.deepEqual(await handle(json({ jsonrpc: "2.0", id: null, method: "ping" }), served, listings), [
      200,
      { jsonrpc: "2.0", id: null, result: {} },
    ]);
  });

  it("refuses what is not JSON-RPC 2.0, a method no one answers, a body not JSON", async () => {
    assert.deepEqual(await handle(Buffer.from("{nope"), served, listings), [
      400,
      { jsonrpc: "2.0", id: null, error: { code: -32700, message: "not JSON" } },
    ]);
    assert.deepEqual(await handle(Buffer.alloc(0), served, listings), [
      200,
      { jsonrpc: "2.0", id: null, error: { code: -32600, message: "not a JSON-RPC 2.0 message" } },
    ]);
    const [, got] = await handle(json({ jsonrpc: "2.0", id: 2, method: "resources/list" }), served, listings);
    assert.deepEqual(got, { jsonrpc: "2.0", id: 2, error: { code: -32601, message: "no method 'resources/list'" } });
    const [, none] = await handle(json({ jsonrpc: "2.0", id: 3 }), served, listings);
    assert.equal((none as { error: { message: string } }).error.message, "no method None");
  });

  it("answers a batch with its answers, notifications alone with nothing", async () => {
    const [status, got] = await handle(
      json([1, { jsonrpc: "2.0", method: "notifications/x" }, { jsonrpc: "2.0", id: 9, method: "ping" }]),
      served,
      listings,
    );
    assert.equal(status, 200);
    assert.deepEqual(got, [
      { jsonrpc: "2.0", id: null, error: { code: -32600, message: "not a JSON-RPC 2.0 message" } },
      { jsonrpc: "2.0", id: 9, result: {} },
    ]);
    assert.deepEqual(await handle(json([]), served, listings), [202, null]);
  });

  it("keeps when an endpoint listed its tools, and tells it", async () => {
    const told: [string, number][] = [];
    const kept = new Listings(() => 1234.5);
    kept.onListed = (at, when) => told.push([at, when]);
    assert.equal(kept.listed("apps/x"), null);
    await handle(json({ jsonrpc: "2.0", id: 1, method: "ping" }), served, kept);
    assert.equal(kept.listed("apps/x"), null); // only a list of its tools counts
    await handle(json([{ jsonrpc: "2.0", id: 1, method: "tools/list" }]), served, kept); // in a batch too
    assert.equal(kept.listed("apps/x"), 1234.5);
    assert.deepEqual(told, [["apps/x", 1234.5]]);
    await handle(json({ jsonrpc: "2.0", id: 1, method: "tools/list" }), { ...served, at: null }, kept);
    assert.equal(told.length, 1); // no endpoint: kept nowhere
  });

  it("calls a tool listed; refuses another, as a result where it says how, else the protocol's error", async () => {
    let [, got] = await handle(
      json({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: "t", arguments: { a: 1 } } }),
      served,
      listings,
    );
    assert.deepEqual(got, { jsonrpc: "2.0", id: 1, result: { content: [{ type: "text", text: 't {"a":1}' }] } });
    [, got] = await handle(
      json({ jsonrpc: "2.0", id: 2, method: "tools/call", params: { name: "t", arguments: { fail: true } } }),
      served,
      listings,
    );
    assert.deepEqual((got as { result: unknown }).result, {
      content: [{ type: "text", text: "TypeError: it broke" }],
      isError: true,
    });
    [, got] = await handle(
      json({ jsonrpc: "2.0", id: 3, method: "tools/call", params: { name: "u" } }),
      served,
      listings,
    );
    assert.deepEqual((got as { error: unknown }).error, { code: -32602, message: "no tool 'u'" });
    [, got] = await handle(
      json({ jsonrpc: "2.0", id: 4, method: "tools/call", params: { name: null } }),
      { ...served, unknown: (n) => `${n}: gone` },
      listings,
    );
    assert.deepEqual((got as { result: unknown }).result, {
      content: [{ type: "text", text: "None: gone" }],
      isError: true,
    });
    [, got] = await handle(
      json({ jsonrpc: "2.0", id: 5, method: "tools/call", params: { name: "t", arguments: [1] } }),
      served,
      listings,
    );
    assert.deepEqual((got as { error: unknown }).error, { code: -32602, message: "arguments: an object, please" });
  });

  it("throws, as Python's AttributeError, for params not an object where they are read", async () => {
    await assert.rejects(
      handle(json({ jsonrpc: "2.0", id: 1, method: "initialize", params: [1] }), served, listings),
      (err: Error) => err.name === "AttributeError" && err.message === "'list' object has no attribute 'get'",
    );
    const [, got] = await handle(json({ jsonrpc: "2.0", id: 1, method: "ping", params: "x" }), served, listings);
    assert.deepEqual(got, { jsonrpc: "2.0", id: 1, result: {} });
  });
});

// ---- the tool gateway, on fake parts

const app = (name: string, more: Record<string, unknown> = {}) =>
  ({
    name,
    label: name[0].toUpperCase() + name.slice(1),
    description: `${name}'s`,
    instructions: `Use ${name}.`,
    access: "task",
    slot: "panel",
    tools: [
      { name: "add", description: "Add.", input_schema: { type: "object", properties: {} }, handled_by: "backend" },
    ],
    agent: { offered: false, name: "" },
    capabilities: { edit_guard: false },
    links: [],
    ...more,
  }) as unknown as Manifest;

const inst = (id: string, appName: string, more: Partial<Instance> = {}): Instance => ({
  id,
  app: appName,
  gatherer: "g",
  folder: "/w",
  title: "",
  data: {},
  name: "",
  ...more,
});

function parts(
  o: {
    apps?: Manifest[];
    rows?: Row[];
    usable?: Record<string, [Instance, string][]>;
    reusable?: Record<string, Instance>;
  } = {},
) {
  const calls: [string, string, string, Record<string, unknown>, Caller, boolean][] = [];
  const opened: string[] = [];
  const apps = new Map((o.apps ?? [app("book"), app("notes", { access: "group" })]).map((m) => [m.name, m]));
  const usable = async (row: Row, which: string | null = null) =>
    (o.usable?.[String(row.session_id)] ?? []).filter(
      ([i]) => i.gatherer === row.gatherer && (which === null || i.app === which),
    );
  const shown = (i: Instance) => `${apps.get(i.app)?.label} (id ${i.id})`;
  const serving = new Serving({
    usable,
    holders: async (_g, a) => (a === "book" ? ["Book (id b1) on its own"] : []),
    shown,
    instancesOf: async (_g, a) => [inst("b1", "book"), inst("b2", "book")].filter((i) => i.app === a),
    reusable: async (_g, a, folder) => o.reusable?.[`${a} ${folder}`] ?? null,
    open: async (a, _g, folder, _args, by) => {
      opened.push(`${a} ${folder} ${by}`);
      return inst("n9", a, { folder });
    },
    onTask: (m) => (m.name === "book" ? "join" : "no"),
  });
  const p: ToolGatewayParts = {
    sessions: async () => o.rows ?? [],
    apps: () => apps,
    firstParty: (m) => m.name === "settings" || m.name === "chat",
    usable,
    shown,
    call: async (a, i, tool, args, caller, all): Promise<ToolResult> => {
      calls.push([a, i.id, tool, args, caller, all]);
      return { content: [{ type: "text", text: `${a}_${tool} on ${i.id}` }], isError: false };
    },
    tasks: () => ({ tasks: [{ id: 1, name: "" }], tasked: { c1: 1, c2: 1, "app:b1": 1, c3: 2 } }),
    treeText: async (actor, where) => {
      if (where === "nope") throw Object.assign(new Error(`no folder "nope"`), { name: "ValueError" });
      return `${actor} at ${where || "here"}`;
    },
    offered: (on, gatherer, channels, head) => serving.offered(on, gatherer, channels, head),
    resolve: (on, row, name, given) => serving.resolve(on, row, name, given),
  };
  return { p, calls, opened };
}

const ROWS: Row[] = [
  { session_id: "c1", gatherer: "g", cwd: "/w", harness: "claude" },
  { session_id: "c2", started_as: "tmp-2", gatherer: "g", cwd: "/w", harness: "codex" },
  { session_id: "lead", gatherer: "g", cwd: "/w", harness: "claude", role: "coordinator" },
];
const text = (r: ToolResult) => (r.content[0] as { text: string }).text;

describe("tools.ts: the apps' tools for an agent", () => {
  it("lists every app but the page's own and Galaxia's that give agents nothing; a coordinator agent every one", async () => {
    const { p } = parts({
      apps: [
        app("book"),
        app("notes", { access: "group" }),
        app("chat", { slot: "agent" }),
        app("settings", { tools: [], instructions: " \n" }),
      ],
      usable: { c1: [[inst("b1", "book"), "your task (task:1)"]] },
    });
    const g = new AgentTools(p);
    assert.deepEqual(
      g.on().map((m) => m.name),
      ["book", "notes"],
    );
    assert.deepEqual(
      (await g.offered("g", [])).map((m) => m.name),
      ["notes"],
    );
    assert.deepEqual(
      (await g.offered("g", ["c1"])).map((m) => m.name),
      ["book", "notes"],
    );
    assert.deepEqual(
      (await g.tools("g", [], true)).map((t) => t.name),
      [...AG_TOOL_NAMES, "book_add", "notes_add"],
    );
    assert.equal((await g.tools("g"))[5].description, "Notes: Add.");
    const said = g.instructions(true, true);
    assert.ok(said.includes(LEAD) && said.includes("## Book (book)\nUse book.") && said.includes("galaxia apps call"));
    assert.ok(!g.instructions().includes("## Book (book)")); // a task's app: told to its task's agents alone
    assert.equal(new AgentTools(parts({ apps: [] }).p).instructions(), "");
  });

  it("gives at launch the apps' server, a task's app's words and its edit guard; nothing without an origin", async () => {
    const { p } = parts({
      apps: [app("book", { capabilities: { edit_guard: true } }), app("notes", { access: "group" })],
      usable: { c1: [[inst("b1", "book"), "your task (task:1)"]] },
    });
    const g = new AgentTools(p);
    assert.deepEqual(await g.contributions(ROWS[0]), { tools: [], hooks: [], instructions: "", pollers: [] });
    g.origin = "http://127.0.0.1:4999";
    const got = await g.contributions({ ...ROWS[0], gatherer: "g h*~" });
    assert.equal(got.tools[0].url, "http://127.0.0.1:4999/mcp/c1");
    assert.equal(got.tools[0].name, NAME);
    assert.ok(got.tools[0].instead.includes("galaxia apps call"));
    assert.equal(got.instructions, ""); // (no instance of its group "g h*~")
    const mine = await g.contributions(ROWS[0]);
    assert.deepEqual(mine.hooks, [
      { when: "edit", url: "http://127.0.0.1:4999/api/apps/guard?gatherer=g&channel=c1", command: "" },
    ]);
    assert.equal(mine.instructions, "Use book.");
    assert.equal((await g.contributions(ROWS[1])).tools[0].url, "http://127.0.0.1:4999/mcp/tmp-2"); // as it started
    assert.deepEqual((await g.contributions(ROWS[2])).hooks, []); // a coordinator: instructions of its own
    assert.equal(urlencode({ gatherer: "g h*~", channel: "é/x" }), "gatherer=g+h%2A~&channel=%C3%A9%2Fx");
  });

  it("calls the one instance it may use; opens a group's app; refuses a task's app with where one is", async () => {
    const { p, calls, opened } = parts({ usable: { c1: [[inst("b1", "book"), "your task (task:1)"]] } });
    const g = new AgentTools(p);
    assert.equal(text(await g.call(ROWS, "c1", "book_add", { text: "x" })), "book_add on b1");
    assert.deepEqual(calls[0].slice(3), [
      { text: "x" },
      { channel: "c1", gatherer: "g", harness: "claude", folder: "/w" },
      false,
    ]);
    assert.equal(text(await g.call(ROWS, "tmp-2", "notes_add", {})), "notes_add on n9"); // by the id it started as
    assert.deepEqual(opened, ["notes /w c2"]);
    const refused = await g.call(ROWS, "c2", "book_add", {});
    assert.equal(refused.isError, true);
    assert.equal(
      text(refused),
      "Book: you may use none of its instances. One is yours to use once it is in your task: the user puts one in it " +
        'from the platform ("+" on your row, or dragging it onto your row). Open in your group: Book (id b1) on its own.',
    );
    assert.equal(text(await g.call(ROWS, "zzz", "book_add", {})), "zzz: not an actor this platform runs");
    assert.equal(
      text(await g.call(ROWS, "c1", "book_nope", {})),
      "book_nope: no such tool of the apps installed (book, notes)",
    );
  });

  it("a group's app with any number: its folder's one in no task, else the group's one if alone, else one opened", async () => {
    const shelf = app("shelf", { access: "group", instances: "many" });
    const notes = app("notes", { access: "group" }); // (its own `instances` finds the one for its folder)
    const [s1, s2, s3] = [inst("s1", "shelf"), inst("s2", "shelf", { folder: "/x" }), inst("s3", "shelf")];
    const group = (...is: Instance[]): [Instance, string][] => is.map((i) => [i, "your group"]);
    const on = async (usable: [Instance, string][], reusable: Record<string, Instance> = {}, tool = "shelf_add") => {
      const { p, calls, opened } = parts({ apps: [shelf, notes], usable: { c1: usable }, reusable });
      const said = text(await new AgentTools(p).call(ROWS, "c1", tool, {}));
      return [said, calls.length, opened];
    };
    assert.deepEqual(await on(group(s2, s1), { "shelf /w": s1 }), ["shelf_add on s1", 1, []]); // its folder's
    assert.deepEqual(await on(group(s2)), ["shelf_add on s2", 1, []]); // the group's one, alone
    assert.deepEqual(await on(group(s2, s3)), ["shelf_add on n9", 1, ["shelf /w c1"]]); // neither: opened for it
    assert.deepEqual(await on([]), ["shelf_add on n9", 1, ["shelf /w c1"]]); // none open
    assert.deepEqual(await on([[s3, "your task (task:1)"], ...group(s2)], { "shelf /w": s1 }), [
      "shelf_add on s3",
      1,
      [],
    ]); // its task's, first
    assert.deepEqual(await on(group(inst("n1", "notes", { folder: "/x" })), {}, "notes_add"), [
      "notes_add on n9",
      1,
      ["notes /w c1"],
    ]); // another kind: as its `instances` says
  });

  it("takes `instance`, refusing one not its, or not there; asks which of several; a coordinator reaches all", async () => {
    const two: [Instance, string][] = [
      [inst("b1", "book"), "your task (task:1)"],
      [inst("b2", "book", { folder: null }), "your task (task:1)"],
    ];
    const { p, calls } = parts({ usable: { c1: two, c2: [], lead: two } });
    const g = new AgentTools(p);
    assert.equal(
      text(await g.call(ROWS, "c1", "book_add", {})),
      "2 of Book you may use: say which with `instance` (Book (id b1) in /w; Book (id b2))",
    );
    assert.equal(text(await g.call(ROWS, "c1", "book_add", { instance: "b2", text: "y" })), "book_add on b2");
    assert.deepEqual(calls.at(-1)?.[3], { text: "y" });
    assert.equal(
      text(await g.call(ROWS, "c2", "book_add", { instance: "b2" })),
      "b2: you may not use Book (id b2): it is not in your task. Yours: none. The user can put it in your task from " +
        "the platform.",
    );
    assert.equal(
      text(await g.call(ROWS, "c1", "book_add", { instance: "b7" })),
      "b7: no Book of your group has that id. Yours: Book (id b1) in /w: your task (task:1); Book (id b2): your " +
        "task (task:1).",
    );
    await g.call(ROWS, "lead", "book_add", { instance: "b1" });
    assert.equal(calls.at(-1)?.[5], true); // reaches all, attached to none
  });

  it("answers the tools for the apps themselves", async () => {
    const { p, calls } = parts({ usable: { c1: [[inst("b1", "book", { name: "Trip" }), "your task (task:1)"]] } });
    const g = new AgentTools(p);
    assert.equal(
      text(await g.call(ROWS, "c1", "apps_list", {})),
      "Apps installed:\n- Book (book): book's. Used by the agents in its task. Tools: book_add.\n- Notes (notes): " +
        "notes's. Used by every agent of the group. Tools: notes_add.\n\napps_help <app> gives one's instructions and " +
        "its tools.",
    );
    const help = text(await g.call(ROWS, "c1", "apps_help", { app: "NOTES" }));
    assert.ok(help.startsWith("# Notes (notes)\nUsed by every agent of the group.\n\nUse notes.\n\n## Tools\n[\n {\n"));
    assert.equal((await g.call(ROWS, "c1", "apps_help", {})).isError, true);
    assert.equal(
      text(await g.call(ROWS, "c1", "apps_mine", {})),
      "The instances you may use now. Every agent of your group may also use the group's apps (Notes): one is " +
        "opened for you on first use.\n- Book (id b1) in /w: your task (task:1) (with actors c2)",
    );
    assert.equal(
      text(await g.call(ROWS, "lead", "apps_mine", {})),
      "You coordinate this group: you may use every instance of its apps.\nNone is open for you now.",
    );
    await g.call(ROWS, "c1", "apps_call", {
      app: " book ",
      tool: "add",
      text: "a",
      arguments: { n: 1 },
      instance: "b1",
    });
    assert.deepEqual(calls.at(-1)?.slice(1, 4), ["b1", "add", { text: "a", n: 1 }]);
    assert.equal(
      text(await g.call(ROWS, "c1", "apps_call", { app: "book" })),
      "apps_call: `app` and `tool` (apps_help lists an app's tools)",
    );
    assert.equal(text(await g.call(ROWS, "c1", "platform_ls", {})), "c1 at here");
    assert.equal(text(await g.call(ROWS, "tmp-2", "platform_ls", { path: "nope" })), 'no folder "nope"');
  });

  it("lists for `galaxia apps` what an agent is given and may use", async () => {
    const { p } = parts({ usable: { c1: [[inst("b1", "book", { title: "T" }), "your task (task:1)"]] } });
    const got = await new AgentTools(p).listed(ROWS, "c1");
    assert.deepEqual(Object.keys(got), ["gatherer", "instructions", "installed", "apps"]);
    assert.deepEqual(got.apps, [
      {
        name: "book",
        label: "Book",
        access: "task",
        tools: [
          {
            name: "book_add",
            inputSchema: {
              type: "object",
              properties: {
                instance: {
                  type: "string",
                  description: "Which one, if you are attached to more than one (its id); else leave out.",
                },
              },
            },
            description: "Add.",
          },
        ],
        usable: [{ id: "b1", name: "", title: "T", folder: "/w", why: "your task (task:1)" }],
      },
      {
        name: "notes",
        label: "Notes",
        access: "group",
        tools: [(got.apps as Row[])[1].tools as Row[]][0],
        usable: [],
      },
    ]);
    await assert.rejects(new AgentTools(p).listed(ROWS, "nobody"), (e: AppError) => e.status === 404);
  });
});

// ---- the part: its routes and its calls back

const req = (path: string, body: unknown, actor = ""): Req => ({
  method: "POST",
  path,
  query: {},
  headers: {},
  params: { actor },
  body: Buffer.isBuffer(body) ? body : json(body),
  port: 0,
  client: "127.0.0.1",
});

describe("gateway.ts: its routes and calls back", () => {
  function made() {
    const { p } = parts({ rows: ROWS, usable: { c1: [[inst("b1", "book"), "your task (task:1)"]] } });
    const gw = new ToolGateway({ parts: p, now: () => 77 });
    const routes = new Map<string, (r: Req) => unknown>();
    const answers: Record<string, (a: Row) => unknown> = {};
    const told: [string, number][] = [];
    gw.register(
      { add: (_m, path, handler) => void routes.set(path, handler) },
      { answer: (_s, calls) => Object.assign(answers, calls) },
      (url, at) => told.push([url, at]),
    );
    return { gw, routes, answers, told };
  }
  const body = (r: { body: Buffer }) => JSON.parse(r.body.toString());

  it("serves an actor's MCP server, refusing an actor it does not run", async () => {
    const { routes, told, gw } = made();
    const mcp = routes.get("/mcp/{actor}") as (r: Req) => Promise<{ status: number; body: Buffer }>;
    let got = await mcp(req("/mcp/zzz", { jsonrpc: "2.0", id: 1, method: "ping" }, "zzz"));
    assert.equal(got.status, 404);
    assert.deepEqual(body(got), {
      jsonrpc: "2.0",
      id: null,
      error: { code: -32001, message: "zzz: not an actor this platform runs" },
    });
    got = await mcp(req("/mcp/c1", { jsonrpc: "2.0", id: 1, method: "tools/list" }, "c1"));
    assert.ok(body(got).result.tools.some((t: Row) => t.name === "book_add"));
    assert.deepEqual(told, []); // no origin yet: the agent service told nothing
    gw.origin = "http://127.0.0.1:4999";
    await mcp(req("/mcp/c1", { jsonrpc: "2.0", id: 1, method: "tools/list" }, "c1"));
    assert.deepEqual(told, [["http://127.0.0.1:4999/mcp/c1", 77]]);
    got = await mcp(req("/mcp/c1", { jsonrpc: "2.0", method: "notifications/initialized" }, "c1"));
    assert.deepEqual([got.status, got.body.length], [202, 0]);
  });

  it("answers `galaxia apps`'s routes and refuses as the page reads a refusal", async () => {
    const { routes } = made();
    const agent = routes.get("/api/apps/agent") as (r: Req) => Promise<{ status: number; body: Buffer }>;
    const call = routes.get("/api/apps/agent/call") as (r: Req) => Promise<{ status: number; body: Buffer }>;
    assert.equal(body(await agent(req("/api/apps/agent", { actor: "c1" }))).gatherer, "g");
    const nobody = await agent(req("/api/apps/agent", { actor: "nobody" }));
    assert.deepEqual([nobody.status, body(nobody)], [404, { error: "nobody: not an actor this platform runs" }]);
    const none = await agent(req("/api/apps/agent", {}));
    assert.deepEqual([none.status, body(none)], [400, { error: "actor: required" }]);
    const got = await call(req("/api/apps/agent/call", { actor: "c1", tool: "book_add", args: [1] }));
    assert.deepEqual(body(got), { content: [{ type: "text", text: "book_add on b1" }], isError: false });
  });

  it("answers the agent service's calls back: what an agent is given at launch, when its server listed", async () => {
    const { answers, routes, gw } = made();
    gw.origin = "http://127.0.0.1:4999";
    const given = (await answers.launch({ session: ROWS[0] })) as Row;
    assert.deepEqual(
      (given.tools as Row[]).map((t) => t.url),
      ["http://127.0.0.1:4999/mcp/c1"],
    );
    const server = { name: NAME, url: "http://127.0.0.1:4999/mcp/c1", instead: "" };
    assert.equal(answers.listed({ session: ROWS[0], server }), null);
    const mcp = routes.get("/mcp/{actor}") as (r: Req) => Promise<unknown>;
    await mcp(req("/mcp/c1", { jsonrpc: "2.0", id: 1, method: "tools/list" }, "c1"));
    assert.equal(answers.listed({ session: ROWS[0], server }), 77);
    assert.equal(answers.listed({ session: ROWS[0], server: { ...server, name: "other" } }), null);
    assert.equal(endpoint("c1"), "apps/c1");
  });
});
