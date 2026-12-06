// agents/closed_commands.ts: an agent closed for real (the list's x) has the commands it started in its executor stopped
// -- the executor asked `stop_agent` for its ids alone -- and Esc stops none; a refusal said, never thrown.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { Calls } from "../src/agents/calls.ts";
import { stopCommandsOf } from "../src/agents/closed_commands.ts";
import { Pane } from "../src/agents/pane/pane.ts";
import type { AgentsParts } from "../src/interfaces/agents.ts";
import type { Instance, ToolResult } from "../src/interfaces/apps.ts";
import type { CallContext } from "../src/interfaces/dispatch.ts";

type Row = Record<string, unknown>;

/** The platform's parts an agent's pane asks, its agent layer answering `calls` (anything else not found). */
function parts(o: { calls?: Record<string, (a: Row) => unknown> } = {}) {
  const said: string[] = [];
  const p = {
    saved: () => ({}),
    agents: {
      call: async (op: string, args: Row = {}) => {
        const fn = o.calls?.[op];
        if (!fn) throw Object.assign(new Error(`no ${op} here`), { name: "RpcError", kind: "not_found", details: {} });
        return fn(args);
      },
      feed: async () => {
        throw new Error("no feed");
      },
    },
    home: {
      read: async () => ({}),
      watch: () => {
        throw new Error("no watch");
      },
      drop: () => undefined,
      timing: { keepalive: 15, coalesce: 0 },
    },
    coordinator: async () => ({ session_id: "coord" }),
    attached: () => [],
    instance: (b: Row) => ({ title: "", data: {}, name: "", folder: null, ...b }),
    apps: {
      sendAgent: async () => undefined,
      startAgent: async () => "new",
      messenger: { send: async () => undefined },
    },
    uploads: "/tmp",
    now: () => 1000,
    say: (line: string) => void said.push(line),
  } as unknown as AgentsParts;
  return { p, said };
}

function ctx(): CallContext {
  return {
    who: {
      name: "chat",
      manifest: { name: "chat", label: "chat", capabilities: { chat: true } },
      firstParty: true,
      instanced: true,
      serves: null,
    },
    instance: null,
    seat: "s",
    panel: null,
    signal: new AbortController().signal,
  } as CallContext;
}

describe("an agent closed", () => {
  it("the list's x stops the commands it started in its executor, its own alone; Esc stops none", async () => {
    const row: Row = { session_id: "a", started_as: "a0", gatherer: "g", cwd: "/w", terminal: true };
    const asked: [string, Row][] = [];
    const { p, said } = parts({
      calls: { session: () => row, state: () => ({ code: "running" }), type: () => undefined, stop: () => 1 },
    });
    const window: Instance = { id: "ex1", app: "executor", gatherer: "g", folder: "/w", title: "", data: {}, name: "" };
    let answer: ToolResult = {
      content: [{ type: "text", text: '{"stopped": [{"id": "executor-1", "code": -15}]}' }],
      isError: false,
    };
    p.executorFor = async () => window;
    p.callTool = async (_inst, tool, args) => {
      asked.push([tool, args]);
      return answer;
    };
    const pane = new Pane(p);
    const calls = new Calls(p, pane).answers();
    const close = pane.answers()["agents.close"];
    assert.equal(await calls["agents.interrupt"](ctx(), { channel: "a" }), null);
    assert.deepEqual(asked, [], "Esc: nothing stopped");
    assert.equal(await close(ctx(), { channel: "a" }), null);
    assert.deepEqual(
      asked,
      [["stop_agent", { agents: ["a", "a0"] }]],
      "the agent's ids alone: the executor stops no other's",
    );
    assert.deepEqual(await stopCommandsOf(p, "a"), ["executor-1"]);
    answer = { content: [{ type: "text", text: "the supervisor: gone" }], isError: true };
    assert.equal(await close(ctx(), { channel: "a" }), null, "a refusal: closed all the same");
    assert.match(said.at(-1) ?? "", /a: its commands not stopped as it closed: the supervisor: gone/);
    p.executorFor = async () => null;
    asked.length = 0;
    assert.deepEqual(await stopCommandsOf(p, "a"), [], "no executor open: nothing asked");
    assert.deepEqual(asked, []);
  });
});
