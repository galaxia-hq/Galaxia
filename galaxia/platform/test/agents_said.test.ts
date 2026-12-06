// Chat's send of an app's own message (agents/pane/pane.ts's saidOf): from the app the call is from -- its name, set
// from the call, never from the args -- its `said` as said, and with `note` kept as a note in the app's label's
// stream; a note without `said` refused, as it would be the user's; none of them, the user's own message.
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { Pane, saidOf } from "../src/agents/pane/pane.ts";
import type { AgentsParts } from "../src/interfaces/agents.ts";
import { AppError, type CallContext } from "../src/interfaces/dispatch.ts";
import { appSaid } from "../src/agents/said.ts";
import { Calls } from "../src/agents/calls.ts";

type Row = Record<string, unknown>;

function ctx(name = "chat", label = "Chat"): CallContext {
  return {
    who: {
      name,
      manifest: { name, label, capabilities: { chat: true } },
      firstParty: true,
      instanced: true,
      serves: null,
    },
    instance: null,
    seat: "s",
    panel: null,
    signal: new AbortController().signal,
  } as unknown as CallContext;
}

describe("an app's own message, as Chat sends it", () => {
  it("is from the app that calls, its said as said, a note in its label's stream", () => {
    const fields = { error: "SyntaxError: x", line: 2 };
    const got = saidOf(ctx(), {
      text: "The page failed.",
      said: { kind: "page_error", fields, by_user: false, extra: "dropped" },
      note: true,
      sender: "notes",
    } as Row);
    assert.deepEqual(got, { sender: "chat", said: { kind: "page_error", by_user: false, fields }, note: "Chat" });
  });

  it("without note, is the app's message typed; its label none, its name the stream", () => {
    assert.deepEqual(saidOf(ctx(), { said: { kind: "page_error", by_user: true } } as Row), {
      sender: "chat",
      said: { kind: "page_error", by_user: true },
    });
    assert.equal(saidOf(ctx("chat", ""), { said: {}, note: true } as Row).note, "chat");
    assert.deepEqual(saidOf(ctx(), { said: { kind: 3, fields: ["no"] } } as Row).said, { kind: null, by_user: false });
  });

  it("is none of it without said: the user's own; a note without said, or a said not an object, refused", () => {
    assert.deepEqual(saidOf(ctx(), { text: "hi" } as Row), {});
    for (const a of [{ note: true }, { said: "no" }, { said: [1] }] as Row[])
      assert.throws(
        () => saidOf(ctx(), a),
        (err) => err instanceof AppError && err.status === 400,
      );
  });
});

describe("Chat's send", () => {
  it("passes an app's own message on to the agent layer's send as so; the user's own, without", async () => {
    const asked: Row[] = [];
    const p = {
      agents: {
        call: async (op: string, args: Row = {}) => {
          if (op === "session") return { session_id: "a" };
          if (op === "send") return (asked.push(args), { queued: false });
          throw new Error(`no ${op} here`);
        },
      },
    } as unknown as AgentsParts;
    const pane = new Pane(p);
    const said = { kind: "page_error" };
    await pane.send(ctx(), { channel: "a", text: "x", said, note: true, cid: "pe1", sender: "notes" } as Row);
    await pane.send(ctx(), { channel: "a", text: "hi", cid: "u1" } as Row);
    assert.deepEqual(
      [asked[0].sender, asked[0].said, asked[0].note, asked[0].cid],
      ["chat", { kind: "page_error", by_user: false }, "Chat", "pe1"],
    );
    assert.deepEqual(
      ["sender", "said", "note"].filter((k) => k in asked[1]),
      [],
    );
  });
});

describe("(1.11) an app's message by its kind (apps.ts's appSaid)", () => {
  const notes = {
    label: "Notes",
    messages: [
      { kind: "line", shape: "yours", line: "Notes · {page}", open: "", by_user: true },
      { kind: "digest", shape: "notice", line: "", open: "", by_user: false },
    ],
  };
  it("is one of its [[messages]]: its fields as given, by_user as its manifest says, never the call's", () => {
    const fields = { page: "Todo", words: "water the plants", by_user: false };
    assert.deepEqual(appSaid(notes, "line", fields), { kind: "line", fields, by_user: true });
    assert.deepEqual(appSaid(notes, "digest", null), { kind: "digest", fields: {}, by_user: false });
  });
  it("refuses a kind it declares none of, and fields not an object", () => {
    assert.throws(
      () => appSaid(notes, "shout", {}),
      (e: unknown) =>
        e instanceof AppError &&
        e.status === 400 &&
        e.message === "agents.send: shout isn't a kind of message Notes declares ([[messages]])",
    );
    assert.throws(() => appSaid({ label: "Bare", messages: [] }, "line", {}), /isn't a kind of message Bare declares/);
    assert.throws(() => appSaid(notes, "line", ["x"]), /its fields, an object/);
    assert.throws(() => appSaid(notes, 3, {}), /3 isn't a kind of message/);
  });
});

describe("(1.11) agents.send of an app's message by its kind", () => {
  it("passes what it is on, on either path; none named, the user's", async () => {
    const sent: unknown[] = [];
    const p = {
      attached: () => ["c-attached"],
      coordinator: async () => ({ session_id: "coord" }),
      instance: (b: Row) => ({ title: "", data: {}, name: "", folder: null, ...b }),
      apps: {
        sendAgent: async (_a: string, _i: unknown, channel: unknown, _t: unknown, said: unknown) =>
          void sent.push(["attached", channel, said]),
        messenger: {
          send: async (_g: string, channel: string, _t: string, _s: unknown, said: unknown) =>
            void sent.push(["any", channel, said]),
        },
      },
    } as unknown as AgentsParts;
    const calls = new Calls(p, new Pane(p)).answers();
    const notes = {
      ...ctx("notes", "Notes"),
      instance: { id: "i", app: "notes", gatherer: "g", folder: "/w" },
      who: {
        name: "notes",
        manifest: {
          name: "notes",
          label: "Notes",
          capabilities: { message_agents: true, message_actors: true },
          messages: [{ kind: "line", by_user: true }],
        },
        firstParty: false,
        instanced: true,
        serves: null,
      },
    } as unknown as CallContext;
    const fields = { page: "Todo", words: "water the plants" };
    await calls["agents.send"](notes, {
      channel: "c-attached",
      text: "(From my Notes) water the plants",
      kind: "line",
      fields,
    });
    await calls["agents.send"](notes, { channel: "gatherer", text: "lead", kind: "line" });
    await calls["agents.send"](notes, { channel: "c-attached", text: "as the user" });
    await assert.rejects(
      Promise.resolve(calls["agents.send"](notes, { channel: "c-attached", text: "x", kind: "shout" })),
      {
        message: "agents.send: shout isn't a kind of message Notes declares ([[messages]])",
      },
    );
    assert.deepEqual(sent, [
      ["attached", "c-attached", { kind: "line", fields, by_user: true }],
      ["any", "coord", { kind: "line", fields: {}, by_user: true }],
      ["attached", "c-attached", undefined], // (none named: the user's)
    ]);
  });
});
